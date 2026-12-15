"""Evaluate a frozen three-pose estimator on paired Co positions with the same Ba data."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import gegi_paired_measurement as paired
import gegi_position_mark_range as estimator
from gegi_paired_interior import W, bind, bound, fixed, read, save
from gegi_pose_range_response import local

KIND = 'gegi_position_pair_v1'


def evaluate(cfg,decl,side,case,old,marks,cal,folder):
    batch = read(case['transport'])
    native = read(case['native'])
    schedule = read(batch['declaration'])
    prior = read(cfg['original'][side])
    before = read(prior['co_schedule'])
    geo = read(cfg['geometry'])
    source = cfg['source_mm'][side]
    right = read(old['transport'])
    original = read(right['declaration'])
    W.require(schedule['side']==side and schedule['declaration']==decl
              and schedule['original']==prior['co_schedule']
              and prior['ba_schedule']==right['ba_schedule']
              and native['native_response_identity']==read(old['ba_native'])['native_response_identity']
              and cfg['geometry']==original['calibration']
              and old['views']==[v['id'] for v in schedule['exposures']]
              and all(set(old['views']).isdisjoint(d) for d in cal['donors']),
              'Keep the registered clocks, geometry, detector and separate Ba donors.')
    clocks = {}
    for v,r,p,a in zip(schedule['exposures'],before['exposures'],geo['poses_mm'],geo['rotation_y_deg'],strict=True):
        xyz = local(source,p,a)
        W.require(v==dict(r,source_mm=xyz) and r['source_mm']!=xyz,
                  'Move only the Co position at each detector pose.')
        clocks[v['id']] = v['births_ns']
    folder.mkdir(parents=True,exist_ok=True)
    measurement = folder/'measurement'
    measurement.mkdir(exist_ok=True)
    inputs = dict(native_reference=right['native_reference'],batches=dict(co=case['transport']))
    co = paired.isolated.reduce_store(case['native'],inputs,'co',clocks,read(original['template']),
                                      geo['window_keV'],measurement)
    ref = fixed(measurement/'COMPLETE.json',dict(declaration=decl,side=side,co_native=case['native'],
        ba_native=old['ba_native'],columns=dict(co=co,ba=old['columns']['ba']),right_marks=marks,
        views=old['views'],seconds=old['seconds']))
    raw,parts = paired.records(ref)
    observation = fixed(folder/'observation.json',raw)
    path = folder/'fit.json'
    if not path.exists():
        fit = estimator.infer(cal,raw)
        save(path,dict(fit,observation=observation,calibration=cfg['calibration']))
    result = W.read(path)
    W.require(result['observation']==observation and result['calibration']==cfg['calibration']
              and result['producer']==cal['producer'],'Resume the same frozen fit only.')
    truth = math.hypot(*source)
    errors = [dict(side_correct=row['side']==side,distance_error_mm=row['distance_mm']-truth,
                   position_error_mm=math.dist(source,row['source_mm'])) if 'source_mm' in row else None
              for row in result['best']]
    return dict(side=side,source_mm=source,distance_mm=truth,measurement=ref,observation=observation,
                records=parts,fit=bind(path),observed=result['observed'],unknown=result['unknown'],
                status=result['status'],best=result['best'],completion=result.get('completion'),errors=errors)


def run(inputs,folder):
    data = read(inputs)
    cfg = read(data['declaration'])
    model = read(cfg['estimator'])
    cal = read(cfg['calibration'])
    for item in cfg['inputs']+model['inputs']+data['inputs']:
        bound(item)
    old = read(cfg['measurement'])
    marks = data['right_marks']
    W.require(cfg['kind']==KIND+'_declaration' and model['matched']==cal['matched']
              and cal['producer']==bind(Path(estimator.__file__))
              and read(read(marks)['count_fit'])['measurement']==cfg['measurement']
              and cfg['original']['right']==old['transport'] and set(data['cases'])=={'left','right'}
              and not (folder/'COMPLETE.json').exists(),'Keep the declared positions and frozen calibration.')
    cases = [evaluate(cfg,data['declaration'],side,data['cases'][side],old,marks,cal,folder/side)
             for side in ('left','right')]
    save(folder/'COMPLETE.json',dict(kind=KIND,status='paired_positions',producer=bind(Path(__file__)),
         inputs=inputs,calibration=cfg['calibration'],matched=cal['matched'],cases=cases,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep paired measurements local.')
    run(bind(args.inputs),args.output.resolve())
