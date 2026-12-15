"""Fit independent mixed Co and Ba exposures from measured first-trigger records."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

import gegi_marked_pose_range as model
from gegi_pose_range_response import W, bind, bound, read, save

KIND = 'gegi_measured_mark_range_v1'
POSES = ('a','b_minus','b_plus')


def observation(raw):
    """Drop all simulation metadata before estimating either source strength."""
    W.require(raw['kind']==KIND+'_observation' and set(raw['views'])==set(POSES)
              and math.isfinite(raw['seconds']) and raw['seconds']>0,
              'Supply three isolated views with the same positive exposure in seconds.')
    result = []
    for key in POSES:
        view = raw['views'][key]
        marks = []
        for r in view['triggers']:
            ids = r['first_step_contacts']
            flags = r['energy_flags']
            W.require(len(set(ids))==len(ids) and all(type(c) is int and 1<=c<=34 for c in ids)
                      and isinstance(flags,list) and all(isinstance(f,str) for f in flags)
                      and type(r['guard']) is bool and ('guard_collection' not in flags or r['guard']),
                      'Keep the original contacts, guard classification and energy flags.')
            category = 'guard' if r['guard'] else 'other'
            mask = sum(1<<(i-1) for i in ids)
            marks.append(model.mark(dict(key=f'{category}/{mask:x}',energy_keV=r['energy_keV'],energy_flags=flags)))
        W.require(type(view['unknown']) is int and view['unknown']>=0,
                  'Keep a separate count of unresolved parents per view.')
        result.append(dict(marks=marks,unknown=view['unknown']))
    return result


def completion(cal, result):
    """Enclose possible winning segments for every completion of unknown parents.

    A trigger has norm one and a constant coordinate 1/sqrt(2). At the
    known best coefficients the triangle inequality bounds the optimum
    after completing all unknowns. The constant coordinate then bounds
    each pose's predicted trigger count at any possible optimum. Applying
    the largest unknown/known ratio in that pose bounds the reverse shift.
    """
    groups = {'left':[], 'right':[]}
    for key,c in cal['train'].items():
        groups[model.side(cal['positions'][key][0])].append((c,cal['offsets'][key]))
    for j,donors in enumerate(cal['donors']):
        groups[j] = [(cal['ba'][key],1.) for key in donors]
    rates = {}
    for name,cols in groups.items():
        denom = math.fsum(c['n']*scale for c,scale in cols)
        known = sum(len(c['marks']) for c,_ in cols)
        missing = sum(c['unknown'] for c,_ in cols)
        if known==0:
            return dict(status='unresolved_calibration')
        rates[name] = (missing/denom,missing/known)
    if not result['best']:
        return dict(status='unidentified')
    if not any(result['unknown']) and not any(v[0] for v in rates.values()):
        return dict(status='no_unknowns')
    counts,unknown = result['observed'],result['unknown']

    def endpoints(row):
        i = row['index']
        return cal['profiles'][row['side']]['nodes'][i:i+2]

    def upper(row):
        left,right = endpoints(row)
        x,y,b = row['weights']
        additions = []
        for j in range(3):
            a = model.side(left['local_mm'][j][0])
            shift = (x*left['offsets'][j]+y*right['offsets'][j])*rates[a][0]+b*rates[j][0]
            additions.append(unknown[j]+shift)
        return math.sqrt(max(0.,row['score']))+math.hypot(*additions)

    limit = min(map(upper,result['best']))
    retained = []
    for row in result['segments']:
        left,right = endpoints(row)
        additions = []
        for j in range(3):
            a = model.side(left['local_mm'][j][0])
            W.require(a==model.side(right['local_mm'][j][0]),'Split any change in incident side.')
            max_count = counts[j]+unknown[j]+math.sqrt(2.)*limit
            additions.append(unknown[j]+max(rates[a][1],rates[j][1])*max_count)
        low = math.sqrt(max(0.,row['score']))-math.hypot(*additions)
        if low<=limit or math.isclose(low,limit,rel_tol=1e-12,abs_tol=1e-12):
            retained.append(dict(side=row['side'],index=row['index'],
                                 distance_mm=[left['distance_mm'],right['distance_mm']]))
    return dict(status='outer_segments',retained=retained,norm_bound=limit)


def infer(cal,raw):
    W.require(cal['kind']==model.KIND+'_calibration','Use the saved independent mark calibration.')
    views = observation(raw)
    result = model.estimate(cal,views,raw['seconds'])
    result['completion'] = completion(cal,result)
    return dict(kind=KIND,status=result['status'],profile=result,seconds=raw['seconds'],
                solver=bind(Path(model.__file__)),producer=bind(Path(__file__)),
                scope='Isolated first triggers only. Fits omit unknown marks. Completion bounds concern '
                      'unresolved parents alone. Local standard deviations condition on the selected ray '
                      'and segment. Neither measure establishes coverage or detector accuracy.')


def independent(measurement):
    """Read each original first mark once. Retain no parent labels in the estimator input."""
    data = read(measurement)
    folder = bound(measurement).parent
    W.require(data['kind']=='gegi_interior_pose_v1_measurement','Use the completed isolated observations.')
    views = {k:dict(triggers=[],unknown=0) for k in data['views']}
    parts = []
    for isotope in ('co','ba'):
        ref = data[isotope+'_native']
        marks = {k:Counter() for k in data['columns'][isotope]}
        missing = {k:[] for k in marks}
        for item in read(ref)['records']:
            path = folder/f'{isotope}-{item["event_id"]}.json'
            saved = W.read(path)
            row = saved['record']
            key = row['block']
            W.require(saved['native']==ref and [key,row['id']]==item['source_parent_identity']
                      and row['event_id']==item['event_id'],'Preserve measured parent identity.')
            parts.append(bind(path))
            view = views[key if isotope=='co' else key.removeprefix('ba-')]
            if row['triggered'] is None:
                missing[key].append(row['id'])
                view['unknown'] += 1
            elif row['triggered']:
                marks[key][row['mark']] += 1
                view['triggers'].append(dict(first_step_contacts=row['first_step_contacts'],
                     energy_keV=row['energy_keV'],energy_flags=row['energy_flags'],guard=row['mark'].startswith('guard/')))
        for key,col in data['columns'][isotope].items():
            W.require(marks[key]==col['marks'] and sorted(missing[key])==sorted(col['unknown_ids']),
                      'The marked and count measurements must use the same parent partition.')
    return dict(kind=KIND+'_observation',views=dict(zip(POSES,views.values(),strict=True)),
                seconds=data['seconds']),parts


def evaluate(calibration, count_fit, folder):
    previous = read(count_fit)
    cal = read(calibration)
    cfg = read(cal['declaration'])
    measured = read(previous['measurement'])
    W.require(previous['kind']=='gegi_interior_pose_v1_result' and previous['response']==cfg['response']
              and previous['calibration']==cfg['calibration'] and previous['counts']==measured['counts']
              and all(set(measured['views']).isdisjoint(d) for d in cal['donors'])
              and not (folder/'COMPLETE.json').exists(),'Use the same held-out exposure and calibration.')
    raw,parts = independent(previous['measurement'])
    result = infer(cal,raw)
    profile = result['profile']
    W.require([sum(n[:-1]) for n in previous['counts']]==profile['observed']
              and [n[-1] for n in previous['counts']]==profile['unknown'],'Retain all measured outcomes.')
    truth = previous['source_mm']
    errors = [dict(distance_error_mm=r['distance_mm']-math.hypot(*truth),
                   position_error_mm=math.dist(r['source_mm'],truth)) if 'source_mm' in r else None
              for r in profile['best']]
    folder.mkdir(exist_ok=True,parents=True)
    path = folder/'observation.json'
    if not path.exists():
        save(path,raw)
    W.require(W.read(path)==raw,'Resume the same measured input.')
    observed = bind(path)
    save(folder/'COMPLETE.json',dict(result,calibration=calibration,count_fit=count_fit,observation=observed,
                                     records=parts,source_mm=truth,errors=errors))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--calibration',type=Path,required=True)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--observation',type=Path)
    inputs.add_argument('--count-fit',type=Path)
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    if args.observation:
        result = infer(W.read(args.calibration),W.read(args.observation))
        result.update(calibration_sha256=W.sha(args.calibration),observation_sha256=W.sha(args.observation))
        if args.output:
            save(args.output,result)
        else:
            print(json.dumps(result,indent=2,allow_nan=False))
    else:
        W.require(args.output and args.output.resolve().is_relative_to(W.ROOT/'.local'),
                  'Specify a local study directory for the paired evaluation.')
        evaluate(bind(args.calibration),bind(args.count_fit),args.output.resolve())
