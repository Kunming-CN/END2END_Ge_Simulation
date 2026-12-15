"""Invert paired continuous-record discrepancies over activity and both source rays."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

import gegi_observed_stream_range as observed
import gegi_stream_prediction as prediction
from gegi_observation_control import preserve
from gegi_pose_range_response import W, bind, read
from gegi_position_region import segment

KIND = 'gegi_stream_prediction_region_v1'
model = prediction.model


def system(cal,params,centers,profile,a,b):
    """Variables are Co intensities at adjacent nodes and one initial Ba intensity,
    in units of their reference rates. Each cell uses the same three variables.
    """
    lhs,rhs,hull,limits = [],[],[],[]
    unknown = []
    for j,(pose,p,z) in enumerate(zip(cal['poses'],params['poses'],centers,strict=True)):
        direction = model.side(a['local_mm'][j][0])
        idx = 1+pose['signs'].index(direction)
        rates = np.array([model.endpoint_law(profile,pose,j,node) for node in (a,b)])
        bg = pose['background']
        x = np.zeros((len(p['scale']),3))
        x[0,2] = bg['known']
        x[idx,:2] = rates[:,0]
        # An open view can have any full-record projection. Eliminating
        # that vector drops its discrepancy constraints. All three input
        # hulls still define the domain of the original complete model.
        if z is not None:
            radius = params['threshold']*np.array(p['scale'])
            lhs.extend([x,-x])
            rhs.extend([radius+z,radius-z])
        # The training support uses [Co, Ba] in input-count coordinates.
        edges = np.array(p['hull'][direction])
        hull.append(edges[:,:2]@x[[idx,0]])
        limits.append(-edges[:,2])
        unknown.append([*rates[:,1],bg['unavailable']])
    return np.vstack(lhs),np.concatenate(rhs),np.vstack(hull),np.concatenate(limits),np.asarray(unknown)


def project(cal,params,centers,profile,a,b):
    mat,vec,hull,limits,unknown = system(cal,params,centers,profile,a,b)
    full = np.vstack((mat,hull))
    bounds = np.r_[vec,limits]
    row = segment(full,bounds,a,b,1.)
    if row['status']=='excluded':
        # Separate a loss of reference support from a discrepancy with
        # the record. Never report an extrapolated distance as measured.
        relaxed = linprog(np.zeros(3),A_ub=mat,b_ub=vec,method='highs')
        if relaxed.success:
            row.update(status='undecided',reason='outside_support')
        elif relaxed.status!=2:
            row.update(status='undecided',reason=relaxed.message)
        return row
    if row['status']=='undecided':
        return row
    # The base projector names its last variable mean_ba_per_s. In this
    # clock it multiplies the *initial* rate, with decay already integrated.
    ba = row.pop('mean_ba_per_s')
    co = row['co_Bq']
    row['unavailable_mean_upper'] = [
        float(max(x,y)*co[1]+z*ba[1]) if co[1] is not None and ba[1] is not None else None
        for x,y,z in unknown]
    row['co_Bq'] = [v*cal['co_Bq'] if v is not None else None for v in co]
    row['ba_initial_per_s'] = [v*cal['ba_initial_per_s'] if v is not None else None for v in ba]
    return row


def invert(cal,params,geometry,centers):
    regions = {}
    for side,profile in geometry['profiles'].items():
        nodes = profile['nodes']
        regions[side] = [project(cal,params,centers,profile,a,b) for a,b in zip(nodes,nodes[1:])]
    all_rows = [r for rows in regions.values() for r in rows]
    supported = [side for side,rows in regions.items() if any('distance_mm' in r for r in rows)]
    missing = [r for r in all_rows if r['status']=='undecided']
    zero = any(r['status']=='background_permitted' for r in all_rows)
    if zero:
        status = 'background_permitted'
    elif supported:
        status = 'supported'
    elif missing:
        status = 'outside_support' if all(r['reason']=='outside_support' for r in missing) else 'undecided'
    else:
        status = 'no_compatible_fit'
    return dict(status=status,regions=regions,supported_sides=supported,undecided_segments=len(missing),
                zero_co_in_support=zero)


def infer(reference,path):
    params = read(reference)
    cal = read(params['calibration'])
    W.require(params['kind']==prediction.KIND and params['producer']==bind(Path(prediction.__file__))
              and cal['response']==params['geometry'] and cal['kind']==model.calibration.KIND,
              'Use a matching whole-record calibration and geometry.')
    template = observed.template(cal['prepared'])
    W.require(cal['live_ns']==template['live_time_ns'] and cal['exposure_ns']==template['exposure_ns'],
              'Match the exposure and readout clocks.')
    views = observed.measurements(W.read(path),template)
    summary = [{k:v[k] for k in ('committed','count','missing')} for v in views]
    report = dict(kind=KIND,prediction=reference,calibration=params['calibration'],producer=bind(Path(__file__)),
                  observation_sha256=W.sha(path),views=summary,rank=params['rank'],blocks=len(params['scores']),
                  threshold=params['threshold'],reference_level=params['confidence'],scope=params['scope'])
    complete = [i for i,v in enumerate(summary) if v['count'] is not None]
    if not complete:
        return dict(report,status='open_observation')
    centers,diagnostics = [],[]
    for pose,p,v in zip(cal['poses'],params['poses'],views,strict=True):
        if v['count'] is None:
            centers.append(None)
            diagnostics.append(None)
            continue
        marks = model.calibration.marks(v['cards'])
        z, = prediction.coordinates(p,pose,[marks],cal['scale_keV'])
        centers.append(z)
        diagnostics.append(dict(projected=z.tolist(),**{k:p[k] for k in (
            'coordinates','observation_sd','calibration_sd','scale','outside','schedules')}))
    geometry = read(params['geometry'])
    profiles = {k:[dict(distance_mm=n['distance_mm']) for n in r['nodes']] for k,r in geometry['profiles'].items()}
    bounds = invert(cal,params,geometry,centers)
    if len(complete)<len(views):
        outer = dict(bounds,complete_views=complete,profiles=profiles,projections=diagnostics,
                     scope='Within the full training domain, every compatible completion lies inside '
                           'this outer set. Open records contribute no discrepancy constraints. '
                           'A remaining distance need not admit a physically possible completion.')
        return dict(report,status='open_observation',completion_envelope=outer)
    return dict(report,projections=diagnostics,profiles=profiles,**bounds)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('prediction','observation','output'):
        parser.add_argument('--'+name,type=Path,required=True)
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep continuous results local.')
    preserve(args.output,infer(bind(args.prediction),args.observation))
