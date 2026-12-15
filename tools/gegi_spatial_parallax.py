"""Compare finite-vertex and centered cone information on sealed isolated response columns."""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path

from gegi_incident_geometry import angular_residual_deg
from gegi_pose_range_response import local
from gegi_spatial_inputs import W, bind, bound, read, save

KIND = 'gegi_spatial_parallax_v1'


def cones(row):
    """Keep all complete geometries. A missing fit cannot remove a competing order."""
    if row['status']!='conditional_positions':
        return []
    result = []
    for choice in row['alternatives']:
        if 'waveform' not in choice:
            continue
        wf = choice['waveform']
        for mode in [wf['fit'],*wf['sampled_near_ties']]:
            if not mode['optimizer_success'] or 'geometry' not in mode:
                return []
            geometry = mode['geometry']
            orders = list(geometry['observed_sum_full_absorption_orders'])
            for item in geometry['incident_line_hypotheses']:
                orders.extend(item['two_resolved_scatter_escape_orders'])
            result.extend(order['cone'] for order in orders if order['cone'] is not None)
    return result


def preference(lo,hi):
    return 'near' if lo>0 else 'far' if hi<0 else 'ambiguous'


def compare(options,near,far,parallel):
    """Parallel is the limit along the world ray, even at a rotated pose."""
    center,finite,limit = [],[],[]
    for cone in options:
        centered = dict(cone,vertex_mm=[0.,0.,0.])
        center.append(abs(angular_residual_deg(centered,far))-abs(angular_residual_deg(centered,near)))
        a = abs(angular_residual_deg(cone,near))
        b = abs(angular_residual_deg(cone,far))
        finite.append(b-a)
        limit.append(abs(angular_residual_deg(centered,parallel))-min(a,b))
    def interval(values):
        return [min(values),max(values)]
    return dict(center_deg=interval(center),vertex_deg=interval(finite),
                parallel_minus_best_deg=interval(limit),cones=len(options))


def project(column,near,far):
    parallel = [f-n for n,f in zip(near,far,strict=True)]
    rows = []
    masses = Counter()
    counts = Counter()
    for row in column['rows']:
        choices = cones(row)
        if not choices:
            continue
        out = compare(choices,near,far,parallel)
        center = preference(*out['center_deg'])
        vertex = preference(*out['vertex_deg'])
        key = center+'/'+vertex
        mass = 1/column['n'] if 'n' in column else row['mass']
        masses[key] += mass
        counts[key] += 1
        rows.append(dict(component=row['component'],block=row.get('block'),parent=row['parent'],
                         mass=mass,key=key,**out))
    W.require(len({(r['component'],r['block'],r['parent']) for r in rows})==len(rows),
              'A parent can contribute to the spatial comparison only once.')
    remainder = column['trigger']-math.fsum(masses.values())
    masses['unavailable/unavailable'] = remainder
    counts['unavailable/unavailable'] = column['triggered']-len(rows)
    W.require(remainder>=0 and min(counts.values())>=0,'Spatial records must be a subset of measured triggers.')
    return dict(column=column['key'],trigger_mass=column['trigger'],unknown_mass=column['unknown'],
                counts=counts,mass=masses,rows=rows)


def fractions(projection,feature):
    """Condition only on a known isolated first trigger in this view."""
    result = Counter()
    for key,value in projection['mass'].items():
        center,vertex = key.split('/')
        label = dict(center=center,vertex=vertex,joint=key)[feature]
        result[label] += value/projection['trigger_mass']
    W.require(math.isclose(math.fsum(result.values()),1.),'Use the original trigger mass.')
    return result


def contrast(projections):
    near,far,background = projections
    def tv(a,b):
        return .5*math.fsum(abs(a[k]-b[k]) for k in sorted(a.keys()|b.keys()))
    result = {}
    for feature in ('center','vertex','joint'):
        a,b,c = [fractions(p,feature) for p in projections]
        result[feature] = dict(near=a,far=b,background=c,tv=tv(a,b))
    added = result['joint']['tv']-result['center']['tv']
    W.require(added>=-1e-12,'Marginalizing a measured mark cannot increase total variation.')
    # Each unresolved outcome can contribute at most its own mass to any cell.
    loss = math.fsum(p['unknown_mass']/(p['trigger_mass']+p['unknown_mass']) for p in (near,far))
    result.update(added_tv=max(0.,added),unknown_tv_bound=loss)
    return result


def calibration(cfg):
    fitted = read(cfg['sites'])
    inputs = read(read(fitted['declaration'])['measurements'])
    response = read(read(inputs['declaration'])['response'])
    archive = read(cfg['archive'])
    bg = read(cfg['background'])
    declaration = read(bg['declaration'])
    source = read(declaration['source'])
    geometry = read(read(source['aligned'])['geometry'])
    matrix = read(geometry['matrix'])
    locations = {**matrix['local_positions_mm'],**geometry['positions_mm']}
    W.require(declaration['sites']==read(archive['declaration'])['sites']==cfg['sites']
              and source['roster']==geometry['roster'] and geometry['donors']==bg['donors']
              and fitted['columns'].keys()==response['summary'].keys()==inputs['columns'].keys()
              and archive['key'] not in fitted['columns'] and archive['position_mm']==locations[archive['key']],
              'Use the same isolated detector calibration, physical poses and first triggers.')
    cobalt = {}
    for key,ref in fitted['columns'].items():
        col = read(ref)
        summary = response['summary'][key]
        # The response summary counts direct samples but sums both strata's mass.
        measured = read(inputs['columns'][key])
        W.require(col['measurements']==inputs['columns'][key] and len(col['rows'])==measured['counts']['triggered']
                  and sum(r['component']=='direct' for r in col['rows'])==summary['triggered']
                  and math.isclose(math.fsum(r['mass'] for r in col['rows']),summary['total_mass']),
                  'Preserve direct and complementary weights.')
        cobalt[key] = dict(key=key,rows=col['rows'],trigger=summary['total_mass'],
                           triggered=len(col['rows']),unknown=summary['total_missing'])
    def uniform(key,n,counts,rows):
        trigger = n-sum(counts.get(k,0) for k in ('unknown','quiet','silent'))
        return dict(key=key,n=n,rows=rows,trigger=trigger/n,triggered=trigger,unknown=counts.get('unknown',0)/n)
    key = archive['key']
    records = [r for part in archive['parts'] for r in read(part)['rows']]
    cobalt[key] = uniform(key,archive['denominator'],archive['counts'],records)
    background = []
    for group in bg['donors']:
        donors = [bg['columns'][k] for k in group]
        n = sum(c['denominator'] for c in donors)
        counts = sum((Counter(c['counts']) for c in donors),Counter())
        background.append(uniform(group,n,counts,[r for c in donors for r in c['rows']]))
    W.require(set(cobalt)=={k for group in geometry['roster'].values() for k in group},
              'The source roster must use every calibration column.')
    return source,geometry,locations,cobalt,background


def build(declaration):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    W.require(cfg['kind']==KIND+'_declaration','Use an explicit spatial calibration.')
    source,geometry,locations,cobalt,background = calibration(cfg)
    views = []
    for side,ray in source['profiles'].items():
        near,far = ray['nodes'][0],ray['nodes'][-1]
        nodes = [near,far]
        for j,(origin,angle,bg) in enumerate(zip(geometry['poses_mm'],geometry['rotation_y_deg'],background,strict=True)):
            keys = [source['roster'][endpoint][j] for endpoint in ray['endpoints']]
            points = [local(node['source_mm'],origin,angle) for node in nodes]
            W.require(points==[node['local_mm'][j] for node in nodes]==[locations[k] for k in keys],
                      'Use the declared pose of each calibration column.')
            projections = [project(col,*points) for col in (cobalt[keys[0]],cobalt[keys[1]],bg)]
            result = contrast(projections)
            if j==0:
                W.require(all(set(result['center'][key])<={'ambiguous','unavailable'}
                              for key in ('near','far','background')),'Centered rays at A must coincide.')
            views.append(dict(side=side,pose=j,origin_mm=origin,rotation_y_deg=angle,local_mm=points,
                              radius_mm=[node['distance_mm'] for node in nodes],
                              projections=projections,comparison=result))
    return dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,
                views=views,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep the original comparison.')
    out = build(bind(path))
    save(target,out)
    for view in out['views']:
        c = view['comparison']
        print(view['side'],view['pose'],[len(p['rows']) for p in view['projections']],
              c['center']['tv'],c['vertex']['tv'],c['added_tv'],c['unknown_tv_bound'])
