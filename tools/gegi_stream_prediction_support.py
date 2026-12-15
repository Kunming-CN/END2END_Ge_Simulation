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


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'support.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Preserve the original support calculation.')
    result = certificate(bind(path))
    preserve(target,result)
    print(result['maximum_span'],result['threshold'],result['common_rates'])
