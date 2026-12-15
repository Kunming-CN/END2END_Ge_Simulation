"""Test whether fixed whole-record bands admit every candidate at the model centers."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

from gegi_stream_prediction_region import W, bind, read, prediction, model, preserve

KIND = 'gegi_stream_prediction_support_v1'


def certificate(declaration):
    cfg = read(declaration)
    for item in cfg['software']:
        prediction.bound(item)
    params = read(cfg['prediction'])
    cal = read(params['calibration'])
    geometry = read(params['geometry'])
    W.require(cfg['kind']==KIND+'_declaration' and params['kind']==prediction.KIND
              and params['producer']==bind(Path(prediction.__file__)) and params['geometry']==cal['response']
              and len(params['poses'])==len(cal['poses'])==3,'Use the original whole-record calibration.')
    nodes = [(side,profile,node) for side,profile in geometry['profiles'].items() for node in profile['nodes']]
    design,edges,offsets,scales,coordinates = [],[],[],[],[]
    for j,(pose,p) in enumerate(zip(cal['poses'],params['poses'],strict=True)):
        x = np.zeros((len(nodes),len(p['scale']),2))
        x[:,0,1] = pose['background']['known']
        for i,(_,profile,node) in enumerate(nodes):
            sign = model.side(node['local_mm'][j][0])
            idx = 1+pose['signs'].index(sign)
            x[i,idx,0] = model.endpoint_law(profile,pose,j,node)[0]
            h = np.asarray(p['hull'][sign])
            edges.extend(h[:,:2]@x[i,[idx,0]])
            offsets.extend(-h[:,2])
        design.append(x)
        scales.extend(p['scale'])
        coordinates.extend(dict(pose=j,name=name) for name in p['coordinates'])
    x = np.concatenate(design,axis=1)
    h,b = np.asarray(edges),np.asarray(offsets)
    rate = np.ones(2)
    W.require(np.all(h@rate<=b),'The nominal response leaves the training hull.')
    z = x@rate
    low,high = z.min(axis=0),z.max(axis=0)
    scale = np.asarray(scales)
    radius = params['threshold']*scale
    # Each expected coordinate varies affinely on a segment. The
    # extreme signed differences over two segments occur at knot pairs.
    span = (high-low)/scale
    for k,row in enumerate(coordinates):
        row.update(minimum=float(low[k]),maximum=float(high[k]),standardized_span=float(span[k]),
                   half_width=float(radius[k]),min_node=int(z[:,k].argmin()),max_node=int(z[:,k].argmax()))
    witness = None
    if np.all(high-low<=radius):
        witness = rate
    else:
        # Look for one common positive Co and initial Ba pair explaining
        # every center at every candidate. Failure of this stronger test
        # does not establish distinguishability with free nuisance rates.
        a = x.reshape(-1,2)
        rhs = np.r_[np.tile(low+radius,len(nodes)),np.tile(radius-high,len(nodes)),b]
        fit = linprog([-1.,0.],A_ub=np.vstack((a,-a,h)),b_ub=rhs,method='highs')
        W.require(fit.success or fit.status==2,'Unresolved common-rate calculation.')
        if fit.success and fit.x[0]>0:
            witness = fit.x
    result = dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),threshold=params['threshold'],
                  nominal_co_Bq=cal['co_Bq'],nominal_ba_initial_per_s=cal['ba_initial_per_s'],
                  coordinates=coordinates,maximum_span=float(max(span)),common_rates=None,
                  nodes=[dict(side=side,distance_mm=node['distance_mm']) for side,_,node in nodes],
                  scope=cfg['scope'])
    if witness is not None:
        error = np.abs(z[:,None,:]-(x@witness)[None,:,:])/scale
        W.require(np.max(error)<=params['threshold']+1e-9 and np.max(h@witness-b)<=1e-9,
                  'Check all knot pairs and every training edge.')
        result['common_rates'] = dict(co_Bq=float(cal['co_Bq']*witness[0]),
                                      ba_initial_per_s=float(cal['ba_initial_per_s']*witness[1]),
                                      maximum_discrepancy=float(error.max()),minimum_hull_slack=float(min(b-h@witness)))
    return result


def profiled(declaration):
    """Project compatible truth distances at each candidate knot with free rates."""
    from gegi_stream_prediction_region import system
    cfg = read(declaration)
    for item in cfg['software']:
        prediction.bound(item)
    saved = read(cfg['centers'])
    base = read(saved['declaration'])
    params = read(base['prediction'])
    cal = read(params['calibration'])
    profiles = read(params['geometry'])['profiles']
    W.require(cfg['kind']==KIND+'_profile' and saved['kind']==KIND
              and params['threshold']==saved['threshold'] and params['geometry']==cal['response']
              and params['producer']==bind(Path(prediction.__file__)), 'Use the sealed whole-record centers.')
    def center(profile,node):
        rows = []
        for j,pose in enumerate(cal['poses']):
            sign = model.side(node['local_mm'][j][0])
            mean = model.endpoint_law(profile,pose,j,node)[0]
            rows.append(np.array([pose['background']['known'],*[mean if s==sign else 0 for s in pose['signs']]]))
        return rows
    centers = {side:[center(p,n) for n in p['nodes']] for side,p in profiles.items()}
    rows = []
    for side,p in profiles.items():
        for i,(a,b) in enumerate(zip(p['nodes'],p['nodes'][1:])):
            for other,q in profiles.items():
                for j,node in enumerate(q['nodes']):
                    # At a candidate knot the two Co columns coincide.
                    # The third variable t interpolates the true mean.
                    def constraints(z):
                        mat,vec,hull,limits,_ = system(cal,params,z,q,node,node)
                        return np.vstack((mat,hull))[:,[0,2]],np.r_[vec,limits]
                    mat,start = constraints(centers[side][i])
                    _,end = constraints(centers[side][i+1])
                    matrix = np.column_stack((mat,start-end))
                    row = dict(truth=side,segment=i,candidate=other,node=j,ends=[])
                    for sign in (1,-1):
                        fit = linprog([0.,0.,sign],A_ub=matrix,b_ub=start,
                                      bounds=[(0,None),(0,None),(0,1)],method='highs')
                        if fit.status==2 and sign==1:
                            break
                        W.require(fit.success and np.max(matrix@fit.x-start)<1e-7,
                                  'Unresolved interval of compatible model centers.')
                        co,ba,t = map(float,fit.x)
                        row['ends'].append(dict(t=t,distance_mm=(1-t)*a['distance_mm']+t*b['distance_mm'],
                                                co_Bq=co*cal['co_Bq'],ba_initial_per_s=ba*cal['ba_initial_per_s']))
                    rows.append(row)
    # If all knots on a candidate ray fit a given center, all intermediate
    # distances also fit. Adjacent solutions combine by convexity in
    # endpoint amplitudes. Zero Co already permits the entire ray.
    ranges = {}
    for side,p in profiles.items():
        ranges[side] = {}
        for candidate in (*profiles,'both'):
            intervals = []
            for i in range(len(p['nodes'])-1):
                items = [r['ends'] for r in rows if r['truth']==side and r['segment']==i and
                         (candidate=='both' or r['candidate']==candidate)]
                if not all(items):
                    continue
                lo = max(pair[0]['distance_mm'] for pair in items)
                hi = min(pair[1]['distance_mm'] for pair in items)
                if lo<=hi:
                    if intervals and lo<=intervals[-1][1]:
                        intervals[-1][1] = max(hi,intervals[-1][1])
                    else:
                        intervals.append([lo,hi])
            ranges[side][candidate] = intervals
    return dict(kind=KIND+'_profiled',declaration=declaration,producer=bind(Path(__file__)),
                all_knots_retained_mm=ranges,intervals=rows,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--profile',action='store_true')
    args = parser.parse_args()
    path = args.declaration.resolve()
    target = path.parent/('profiled.json' if args.profile else 'support.json')
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Preserve the original support calculation.')
    result = profiled(bind(path)) if args.profile else certificate(bind(path))
    preserve(target,result)
    if args.profile:
        print(result['all_knots_retained_mm'])
    else:
        print(result['maximum_span'],result['threshold'],result['common_rates'])
