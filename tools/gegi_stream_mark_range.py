"""Independent range fit for complete continuous Co and initial Ba acquisitions."""
from __future__ import annotations

import argparse
from collections import defaultdict
import math
from pathlib import Path

import numpy as np
from scipy.optimize import nnls
from scipy.spatial import ConvexHull

import gegi_stream_mark_calibration as calibration
from gegi_marked_pose_range import side
from gegi_pose_range_response import W, bind, read, save

KIND = 'gegi_stream_mark_range_v1'


def contractions(cards, weights, scale):
    """Multiply the spectral/contact kernel by trace weights without an event-pair matrix."""
    bits = np.array([c['mask'] for c in cards],dtype=np.int64)
    features = np.column_stack((np.ones(len(cards)),[c['guard'] for c in cards],
        [c['energy_keV'] is None for c in cards],(bits[:,None]>>np.arange(34))&1))
    features /= np.linalg.norm(features,axis=1,keepdims=True)
    known = np.array([c['energy_keV'] is not None for c in cards],bool)
    z = np.array([math.atan((c['energy_keV'] or 0.)/scale)/math.pi for c in cards])
    answer = np.broadcast_to(weights.sum(axis=0),weights.shape).copy()
    ids = np.flatnonzero(known)
    ids = ids[np.argsort(z[ids])]
    points = z[ids,None]
    x = features[ids]
    # For each threshold coordinate t, sum |t-z| as the sum of its
    # left and right weighted differences using two cumulative sums.
    for j in range(weights.shape[1]):
        if len(ids):
            a = x*weights[ids,j,None]
            left = np.cumsum(a,axis=0)
            first = np.cumsum(a*points,axis=0)
            delta = points*(2*left-left[-1])-(2*first-first[-1])
            answer[ids,j] += np.einsum('ij,ij->i',x,left[-1]-delta)
    missing = features[~known]
    answer[~known] += missing@(missing.T@weights[~known])
    return answer/2.


def response(pose, observed, scale):
    """Contract one pose. Keep separate projections for the original paired simulations."""
    traces = [observed]+[r['marks'] for r in pose['rows']]
    weights = np.zeros((len(traces),len(pose['signs'])+3))
    weights[0,0] = 1.
    weights[1:,1:] = np.asarray(pose['inverse']).T
    index = np.repeat(np.arange(len(traces)),[len(t) for t in traces])
    dataset = [c for row in traces for c in row]
    cross = np.zeros_like(weights)
    np.add.at(cross,index,contractions(dataset,weights[index],scale))
    gram = weights.T@cross
    deviations = cross[1:]-np.asarray(pose['design'])@gram[1:]
    hull = {}
    for sign,rows in pose['support'].items():
        if np.linalg.matrix_rank(np.column_stack((np.ones(len(rows)),rows)))==3:
            hull[sign] = ConvexHull(rows).equations
    return dict(gram=(gram+gram.T)/2,deviations=deviations,hull=hull,weights=weights[1:,1:])


def endpoint_law(profile,pose,j,node):
    """Carry actual qualified and missing rates through the saved geometric interpolation."""
    a,b = profile['nodes'][0],profile['nodes'][-1]
    start,end = [pose['endpoint'][k] for k in profile['endpoints']]
    t = (node['distance_mm']-a['distance_mm'])/(b['distance_mm']-a['distance_mm'])
    W.require(start['side']==end['side']==side(node['local_mm'][j][0]),'Keep the incident side in detector coordinates.')
    return np.array([node['offsets'][j]*((1-t)*start[k]/a['offsets'][j]+t*end[k]/b['offsets'][j])
                     for k in ('known','unavailable')])


def segment(cal, stats, profile, i):
    a,b = profile['nodes'][i:i+2]
    pieces = []
    q = np.zeros((4,4))
    for j,(pose,stat) in enumerate(zip(cal['poses'],stats,strict=True)):
        direction = side(a['local_mm'][j][0])
        channel = 3+pose['signs'].index(direction)
        mu = np.array([endpoint_law(profile,pose,j,node) for node in (a,b)])
        ba = np.array([pose['background'][k] for k in ('known','unavailable')])
        design = np.zeros((len(stat['gram']),4))
        design[0,0],design[1,0] = 1.,-1.
        design[2,3] = ba[0]
        design[channel,1:3] = mu[:,0]
        q += design.T@stat['gram']@design
        pieces.append((direction,design,mu,ba))
    normal = q[1:,1:]
    if np.linalg.matrix_rank(normal)!=3:
        return dict(status='unidentified')
    root = np.linalg.cholesky(normal)
    beta = nnls(root.T,np.linalg.solve(root,q[1:,0]))[0]
    residual = np.r_[1.,-beta]
    co = float(beta[0]+beta[1])
    output = dict(score=float(residual@q@residual),co_Bq=co*cal['co_Bq'],
                  ba_initial_per_s=float(beta[2]*cal['ba_initial_per_s']),views=[])
    changes = defaultdict(float)
    # The same noise and Ba draw drive all four source hypotheses in a replicate.
    for pose,stat,(direction,design,mu,ba) in zip(cal['poses'],stats,pieces,strict=True):
        active,missing = beta[:2]@mu
        expected = np.array([active,beta[2]*ba[0]])
        hull = stat['hull'].get(direction)
        supported = hull is not None and bool(np.all(hull[:,:2]@expected+hull[:,2]<=0.))
        output['views'].append(dict(means=expected.tolist(),inside=supported,
                                    unavailable=[float(missing),float(beta[2]*ba[1])]))
        r = design@residual
        influence = 2*(stat['weights']@r[1:])*(stat['deviations']@r)
        for row,v in zip(pose['rows'],influence,strict=True):
            changes[row['view'],row['replicate']] += float(v)
    output['paired_changes'] = [changes[k] for k in sorted(changes)]
    if not co:
        return dict(output,status='no_cobalt')
    t = float(beta[1]/co)
    xyz = [(1-t)*x+t*y for x,y in zip(a['source_mm'],b['source_mm'],strict=True)]
    supported = all(v['inside'] for v in output['views'])
    return dict(output,status='local_fit' if supported else 'extrapolated',
                fraction=t,source_mm=xyz,distance_mm=math.hypot(*xyz))


def estimate(cal, geometry, views):
    report = dict(views=[dict(committed=v['committed'],count=v['count'],missing=v['missing']) for v in views])
    if any(v['count'] is None for v in views):
        return dict(report,status='open_observation',best=[])
    stats = [response(pose,calibration.marks(v['cards']),cal['scale_keV'])
             for pose,v in zip(cal['poses'],views,strict=True)]
    fits = []
    for name,profile in geometry['profiles'].items():
        for i in range(len(profile['nodes'])-1):
            fits.append(dict(side=name,index=i,**segment(cal,stats,profile,i)))
    if any(r['status']=='unidentified' for r in fits):
        return dict(report,status='unidentified',segments=fits,best=[])
    minimum = min(r['score'] for r in fits)
    best = []
    for r in fits:
        if r['score']==minimum and not any(b.get('source_mm')==r.get('source_mm') for b in best):
            best.append(r)
    ref = np.array(best[0]['paired_changes'])
    for r in fits:
        delta = np.array(r.pop('paired_changes'))-ref
        r.update(score_gap=r['score']-minimum,paired_reference_se=float(np.linalg.norm(delta)))
    status = best[0]['status'] if len(best)==1 else 'ambiguous'
    return dict(report,status=status,best=best,segments=fits)


def run(calibration_ref, recording_ref, folder):
    cal = read(calibration_ref)
    recording = read(recording_ref)
    schedule = read(recording['schedule'])
    decl = read(schedule['declaration'])
    transport = read(decl['transport'])
    cfg = read(transport['declaration'])
    geometry = read(cal['response'])
    protocol = read(read(cal['clock'])['declaration'])
    original = read(protocol['co_recordings'])
    W.require(cal['kind']==calibration.KIND and recording['kind']=='gegi_interior_stream_v1'
              and cfg['response']==cal['response'] and recording['live_time_ns']==cal['live_ns']
              and schedule['exposure_ns']==cal['exposure_ns'] and decl['protocol']==original['declaration']
              and cfg['cobalt']==read(read(decl['protocol'])['schedule'])['declaration']
              and not (folder/'COMPLETE.json').exists(),'Require the same detector, live and exposure clocks.')
    views = []
    for j,item in enumerate(cfg['views']):
        key = item['id']
        row = recording['recordings'][key]
        part = read(row['record'])
        r = part['recording']
        W.require(key not in cal['poses'][j]['background']['donors'] and part['view']==key
                  and part['schedule']==recording['schedule'] and part['native']==recording['native']
                  and r['count']==row['count'] and r['committed']==len(r['cards'])==row['committed']
                  and r['missing']==row['missing'] and r['count']==(None if r['missing'] else r['committed']),
                  'Keep independent measured cards and incomplete prefixes.')
        views.append(r)
    report = estimate(cal,geometry,views)
    truth = cfg['source_mm']
    errors = [dict(position_error_mm=math.dist(row['source_mm'],truth),
                   distance_error_mm=row['distance_mm']-math.hypot(*truth)) if 'source_mm' in row else None
              for row in report['best']]
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=bind(Path(__file__)),calibration=calibration_ref,
         recording=recording_ref,source_mm=truth,errors=errors,**report,
         scope='Conditional local continuous response. Fit inputs exclude simulated parent labels and truth. '
               'Paired score changes quantify reference simulation variability alone. Retain extrapolation, '
               'unknown current rates and every open prefix. No coverage claim.'))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--calibration',type=Path,required=True)
    parser.add_argument('--recording',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep continuous records local.')
    run(bind(args.calibration),bind(args.recording),args.output.resolve())
