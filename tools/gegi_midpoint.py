"""Joint-region evaluation at the two symmetry points and on initial Ba alone."""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

import gegi_interior_measurement as isolated
import gegi_joint_position as combined
import gegi_position_region as region
from gegi_pose_range_response import W, bind, bound, local, read, save
from gegi_paired_interior import fixed

KIND = 'gegi_midpoint_v1'


def measured(native,columns,folder,isotope,views):
    """Read the full isolated store in order, including silent and unknown outcomes."""
    observed = {k:dict(triggers=[],unknown=0) for k in views}
    labels = {k:Counter() for k in columns}
    unknown = {k:[] for k in columns}
    parts = []
    for item in read(native)['records']:
        ref = bind(folder/f"{isotope}-{item['event_id']}.json")
        stored = read(ref)
        row = stored['record']
        k,i = item['source_parent_identity']
        W.require(stored['native']==native and [row['block'],row['id']]==[k,i]
                  and row['event_id']==item['event_id'],'Keep each recorded parent with its original current.')
        parts.append(ref)
        view = observed[k.removeprefix('ba-') if isotope=='ba' else k]
        if row['triggered'] is None:
            view['unknown'] += 1
            unknown[k].append(i)
        elif row['triggered']:
            labels[k][row['mark']] += 1
            view['triggers'].append(dict(guard=row['mark'].startswith('guard/'),
                first_step_contacts=row['first_step_contacts'],energy_keV=row['energy_keV'],
                energy_flags=row['energy_flags']))
    for k,v in columns.items():
        W.require(labels[k]==v['marks'] and sorted(unknown[k])==sorted(v['unknown_ids']),
                  'Preserve all first triggers and unresolved records.')
    return list(observed.values()),parts


def cobalt(cfg,decl,side,case,old,geo,template,folder):
    batch = read(case['transport'])
    schedule = read(batch['declaration'])
    prior = read(cfg['original'][side])
    before = read(prior['co_schedule'])
    source = cfg['source_mm'][side]
    W.require(schedule['side']==side and schedule['declaration']==decl
              and schedule['original']==prior['co_schedule'] and batch['declaration']==case['schedule']
              and prior['ba_schedule']==read(old['transport'])['ba_schedule']
              and old['views']==[v['id'] for v in schedule['exposures']]
              and read(case['native'])['native_response_identity']==read(old['ba_native'])['native_response_identity'],
              'Use the declared paired acquisition with the same detector.')
    clocks = {}
    for v,r,p,a in zip(schedule['exposures'],before['exposures'],geo['poses_mm'],geo['rotation_y_deg'],strict=True):
        xyz = local(source,p,a)
        W.require(v==dict(r,source_mm=xyz) and xyz!=r['source_mm'],'Only the source coordinate changes.')
        clocks[v['id']] = v['births_ns']
    data = dict(native_reference=prior['native_reference'],batches=dict(co=case['transport']))
    folder.mkdir(parents=True,exist_ok=True)
    columns = isolated.reduce_store(case['native'],data,'co',clocks,template,geo['window_keV'],folder)
    return measured(case['native'],columns,folder,'co',old['views'])


def joint(cal,limits,side,source,rate,ba,seconds):
    """After estimation, test both configured rates at the actual node in one program."""
    profile = cal['profiles'][side or 'left']
    nodes = profile['nodes']
    index = next(i for i,n in enumerate(nodes) if n['source_mm']==source) if side else 0
    lhs,rhs = region.constraints(cal,limits,profile,*nodes[index:index+2])
    n = lhs.shape[1]
    fit = linprog(np.zeros(n),A_ub=lhs,b_ub=rhs,A_eq=np.eye(3,n),b_eq=[rate*seconds,0.,ba*seconds],
                  bounds=(0,None),method='highs')
    return True if fit.success else False if fit.status==2 else None


def evaluate(raw,source,limits,folder):
    """Only the three measured streams enter the two frozen estimators."""
    observed = fixed(folder/'observation.json',raw)
    path = folder/'estimate.json'
    if not path.exists():
        result = combined.infer(bound(source),bound(limits),bound(observed))
        save(path,dict(result,observation=observed))
    estimate = W.read(path)
    point,bounds = estimate['point'],estimate['region']
    W.require(estimate['observation']==observed and estimate['calibration_sha256']==source['sha256']
              and estimate['region_sha256']==limits['sha256'] and estimate['producer']==bind(Path(combined.__file__)),
              'Resume the original observation with its fixed response.')
    return observed,bind(path),point,bounds


def run(inputs,folder):
    data = read(inputs)
    cfg = read(data['declaration'])
    model,cal,geo,old = [read(cfg[k]) for k in ('calibration','region','geometry','measurement')]
    for item in cfg['inputs']+data['inputs']:
        bound(item)
    original = read(cfg['original']['right'])
    experiment = read(original['declaration'])
    template = read(experiment['template'])
    ba = read(original['ba_schedule'])
    seconds = old['seconds']
    W.require(cfg['kind']==KIND+'_declaration' and old['transport']==cfg['original']['right']
              and cfg['calibration']==cal['source'] and cfg['geometry']==cal['geometry']==experiment['calibration']
              and set(data['cases'])==set(cfg['source_mm'])=={'left','right'}
              and template['noise_seed'] is None and template['phase_ns']==0 and template['trigger_profile']=='standard'
              and ba['exposure_ns']==seconds*1e9 and all(set(old['views']).isdisjoint(d) for d in model['donors'])
              and not (folder/'COMPLETE.json').exists(),'Preserve the frozen response and separate observation.')
    background,parts = measured(old['ba_native'],old['columns']['ba'],bound(cfg['measurement']).parent,'ba',old['views'])
    cases = []
    for side in (None,'left','right'):
        output = folder/(side or 'background')
        output.mkdir(exist_ok=True,parents=True)
        views,refs = background,[]
        if side:
            co,refs = cobalt(cfg,data['declaration'],side,data['cases'][side],old,geo,template,output/'measured')
            views = [dict(triggers=x['triggers']+y['triggers'],unknown=x['unknown']+y['unknown'])
                     for x,y in zip(co,background,strict=True)]
        raw = dict(kind=region.estimator.measured.KIND+'_observation',seconds=seconds,
                   views=dict(zip(region.estimator.measured.POSES,views,strict=True)))
        obs,fit,point,bounds = evaluate(raw,cfg['calibration'],cfg['region'],output)
        # Score with the mean number of decays over the actual finite live time.
        mean = []
        for v in ba['views'].values():
            law = v['start']['contract']
            mean.append(law['mean_initial_nuclei']*(-math.expm1(-ba['exposure_ns']*law['parameters']['lambda_per_ns']))/seconds)
        W.require(len(set(mean))==1,'Keep the same initial inventory law at all poses.')
        source = cfg['source_mm'].get(side)
        rate = read(experiment['cobalt'])['activity_Bq'] if side else 0.
        admitted = joint(cal,bounds['observation_limits'],side,source,rate,mean[0],seconds)
        errors = [dict(side_correct=m['side']==side,position_error_mm=math.dist(source,m['source_mm']),
                       distance_error_mm=m['distance_mm']-math.hypot(*source)) if side and 'source_mm' in m else None
                  for m in point['best']]
        cases.append(dict(side=side,source_mm=source,co_Bq=rate,mean_ba_per_s=mean[0],joint_retained=admitted,
                          point={k:point[k] for k in ('observed','unknown','best','status')},
                          region={k:bounds[k] for k in ('status','regions','confidence')},
                          observation=obs,estimate=fit,co_records=refs,errors=errors))
        print(side or 'background',bounds['status'],admitted,point['observed'],point['unknown'],flush=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='frozen_controls',producer=bind(Path(__file__)),
         inputs=inputs,calibration=cfg['calibration'],region=cfg['region'],ba_records=parts,cases=cases,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep the measurements local.')
    run(bind(args.inputs),args.output.resolve())
