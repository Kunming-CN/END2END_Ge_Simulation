"""Calibrate the joint intersection pattern of measured cones with two finite source segments."""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
import math
from pathlib import Path

from scipy.optimize import brentq

import gegi_spatial_angular as angular
import gegi_spatial_calibration as strata
from gegi_pose_leakage_bound import lower, upper
from gegi_position_region import weighted_limits
from gegi_spatial_inputs import W, bind, bound, read, save

KIND = 'gegi_spatial_crossings_v1'
MASKS = ('neither','left','right','both')
LABELS = (*MASKS,'other')


def dot(a,b):
    return math.fsum(u*v for u,v in zip(a,b,strict=True))


def subtract(a,b):
    return [u-v for u,v in zip(a,b,strict=True)]


def crossings(first,second,cosine,segment):
    """Return world radii in mm. Solve the signed single cone, never its opposite nappe."""
    near,far = segment['local_mm']
    lo,hi = segment['radius_mm']
    axis = angular.direction(first,second)
    start,d = subtract(near,first),subtract(far,near)
    a,b = dot(axis,d),dot(axis,start)
    c,h,e = dot(d,d),dot(start,d),dot(start,start)
    # All points of the registered segments are outside the detector.
    t0 = min(1.,max(0.,-h/c))
    def length(t):
        return math.hypot(*(x+t*y for x,y in zip(start,d,strict=True)))
    W.require(length(t0)>0,'A segment through the vertex has no defined sight line there.')
    def f(t):
        return (a*t+b)/length(t)-cosine
    # The derivative of (a*t+b)/|start+t*d| has a linear numerator.
    slope,offset = a*h-b*c,a*e-b*h
    knots = [0.,1.]
    if slope and 0 < -offset/slope < 1:
        knots.insert(1,-offset/slope)
    values = [f(t) for t in knots]
    if not slope and not offset and not values[0]:
        return dict(interval_mm=[lo,hi])
    ts = [t for t,v in zip(knots,values,strict=True) if v==0]
    for i in range(len(knots)-1):
        if values[i]*values[i+1]<0:
            ts.append(brentq(f,knots[i],knots[i+1]))
    return dict(roots_mm=[lo+t*(hi-lo) for t in sorted(ts)]) if ts else None


def classify(mark,model,segments):
    """One observable per first trigger. Each bit means at least one conditional cone crosses."""
    if angular.availability(mark,model)!='angular':
        return 'other',[]
    hits = []
    mask = 0
    for k,mode in enumerate(mark['modes']):
        sites = mode[model]
        for j,hyp in enumerate(mode['orders']):
            if hyp['half_angle_deg'] is None:
                continue
            a,b = hyp['order']
            for i,side in enumerate(('left','right')):
                roots = crossings(sites[a],sites[b],hyp['raw_cosines'][0],segments[side])
                if roots:
                    mask |= 1<<i
                    hits.append(dict(mode_index=k,order_index=j,side=side,**roots))
    return MASKS[mask],hits


def design(data,source):
    segments,points = [],{}
    for j,bg in enumerate(data['background']):
        paths = {}
        for side in ('left','right'):
            ray = source['profiles'][side]
            nodes = [ray['nodes'][0],ray['nodes'][-1]]
            path = dict(local_mm=[n['local_mm'][j] for n in nodes],
                        radius_mm=[n['distance_mm'] for n in nodes])
            for name,node in zip(ray['endpoints'],nodes,strict=True):
                keys = source['roster'][name]
                W.require(node['local_mm'][j]==data['locations_mm'][keys[j]],
                          'Use the correct local position after translation and rotation.')
                points[name] = dict(side=side,distance_mm=node['distance_mm'],source_mm=node['source_mm'],keys=keys)
            paths[side] = path
        segments.append(paths)
    return segments,points


def rates(col,projection,sampling,membership,cap,tail):
    """Apply direct population weights after bounding probabilities conditional on membership."""
    terms = []
    for sample in sampling:
        name,n,triggered,missing,weights = sample
        if weights is None:
            triggers = [lower(triggered,n,tail),upper(triggered+missing,n,tail)]
        else:
            triggers = weighted_limits(list(weights.values()),n,missing,cap,tail)
        raw = strata.table(*sample,projection,[*MASKS,strata.OTHER],cap,tail)
        cells = raw['cells']
        cells['other'] = cells.pop(strata.OTHER)
        cells['trigger'] = dict(mass=math.fsum(c['mass'] for c in cells.values()),limits=triggers)
        if name=='direct':
            for c in cells.values():
                c['mass'] *= membership['mass']
                c['limits'] = [x*y for x,y in zip(c['limits'],membership['limits'],strict=True)]
        terms.append(cells)
    mass = {k:math.fsum(t[k]['mass'] for t in terms) for k in (*LABELS,'trigger')}
    limits = {k:[min(1.,math.fsum(t[k]['limits'][i] for t in terms)) for i in (0,1)] for k in mass}
    W.require(math.isclose(mass['trigger'],col['trigger_mass']) and
              all(limits[k][0]<=v<=limits[k][1] for k,v in mass.items()),
              'Preserve all known trigger probabilities and include missing currents in the bounds.')
    return dict(mass=mass,limits=limits,unknown_mass=col['unknown_mass'])


def inputs(data):
    parent = read(read(read(data['declaration'])['inventory_axes'])['declaration'])
    axes = read(parent['axes'])
    measurements = read(read(read(axes['sites'])['declaration'])['measurements'])
    response = read(read(measurements['declaration'])['response'])
    rest = read(read(response['declaration'])['complement'])
    original = read(rest['previous'])
    support = read(read(rest['declaration'])['support'])
    W.require(original['source']==data['source'] and data['producer']==bind(Path(angular.__file__)),
              'Keep the two original strata, archive and pooled Ba donors.')
    return (read(axes['archive']),read(parent['background']),response,rest),original,read(support['partition'])

def build(declaration,folder):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    data = read(cfg['angular'])
    source = read(data['source'])
    bundle,original,partition = inputs(data)
    direct = bundle[2]['direct']
    segments,points = design(data,source)
    W.require(cfg['kind']==KIND+'_declaration' and data['kind']==angular.KIND and
              cfg['confidence']==original['confidence'] and len(points)==4 and len(segments)==3,
              'Keep the registered rays, activity model and confidence level.')
    plan = []
    for j,bg in enumerate(data['background']):
        for key in sorted({p['keys'][j] for p in points.values()}|{bg}):
            col = data['columns'][key]
            name = source['donors'][j] if key==bg else key
            projection = dict(column=name,counts=dict(trigger=col['counts']['triggers']))
            plan.append((j,key,col,projection))
    # Include all calibration indicators and reserve both measured models on three poses.
    # The union bound allows coupled columns and re-use of the same triggers across models.
    components = sum(1+int(key in direct) for _,key,_,_ in plan)
    tails = 2*(len(direct)+len(angular.MODELS)*(components+len(segments))*(len(LABELS)+1))
    alpha = (1-Fraction(str(cfg['confidence'])))/tails
    tail = float(alpha)
    membership = {}
    for key,d in direct.items():
        k,n = len(partition['columns'][key]['archive']),partition['parents']
        W.require(math.isclose(k/n,d['n']*d['weight']),'Keep population and conditional weights distinct.')
        membership[key] = dict(mass=k/n,limits=[lower(k,n,tail),upper(k,n,tail)])
    producer = bind(Path(__file__))
    models = {m:[{} for s in segments] for m in angular.MODELS}
    parts = []
    for j,key,col,projection in plan:
        path = folder/f'view-{j}-{key}.json'
        if not path.exists():
            rows = []
            for r in read(col['part'])['rows']:
                row = dict(id=r['id'],mass=r['mass'])
                for model in angular.MODELS:
                    label,hits = classify(r,model,segments[j])
                    if label!='other':
                        row[model] = dict(label=label,hits=hits)
                if len(row)>2:
                    rows.append(row)
            save(path,dict(producer=producer,declaration=declaration,pose=j,key=key,source=col['part'],rows=rows))
        entry = W.read(path)
        W.require(entry['source']==col['part'] and entry['producer']==producer and entry['key']==key
                  and entry['pose']==j and entry['declaration']==declaration,'Resume the same response and pose.')
        parts.append(bind(path))
        for model in angular.MODELS:
            rows = [dict(component=r['id'][0],parent=r['id'][2],mass=r['mass'],key=r[model]['label'])
                    for r in entry['rows'] if model in r]
            sample = list(strata.samples(projection,*bundle))
            estimate = rates(col,dict(projection,rows=rows),sample,membership.get(key),original['importance_cap'],tail)
            counts = Counter(r['key'] for r in rows)
            counts['other'] = col['counts']['triggers']-len(rows)
            W.require(len(rows)==col['counts'][model] and all(math.isclose(
                math.fsum(r['mass'] for r in rows if r['key']==k),estimate['mass'][k]) for k in MASKS),
                'Check every weighted pattern against the original parent ledger.')
            models[model][j][key] = dict(counts=counts,**estimate)
    return dict(kind=KIND,declaration=declaration,producer=producer,models=models,segments=segments,
                endpoints=points,background=data['background'],poses_mm=data['poses_mm'],
                rotation_y_deg=data['rotation_y_deg'],parts=parts,labels=LABELS,membership=membership,
                tails=tails,tail=str(alpha),confidence=cfg['confidence'],scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Preserve the sealed response.')
    result = build(bind(path),path.parent)
    save(target,result)
    print(result['tails'],result['tail'],len(result['parts']))
