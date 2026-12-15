"""Reduce isolated off-grid acquisitions and score the sealed count-only estimator."""
from __future__ import annotations

import argparse
from contextlib import closing
import math
from pathlib import Path
import sqlite3

import gegi_archive_cobalt_marks as marks
import gegi_measured_pose_inference as inference
from gegi_guided_cobalt import W, bind, bound, save
from gegi_interior_pose import KIND, read


def reduce_store(complete, transport, isotope, clocks, template, window, folder):
    result = read(complete)
    plan = read(result['plan'])
    path = bound(result['plan']).parent/'native.sqlite'
    W.require(plan['library']==transport['batches'][isotope]
              and plan['reference_full']==transport['native_reference']
              and plan['initial_parent_count']==sum(map(len,clocks.values()))
              and plan['native_response_identity']==result['native_response_identity']
              and not result['new_field_solve'] and W.sha(path)==result['artifacts']['native.sqlite'],
              'The current store and exposure must belong to the same independent observation.')
    groups = {key:{} for key in clocks}
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        store = object.__new__(marks.model.counts.storage.Store)
        store.db,store.path = db,path
        for row,item in zip(result['records'],plan['groups'],strict=True):
            key,i = row['source_parent_identity']
            group = item['group']
            W.require(row['source_parent_identity']==item['source_parent_identity']==group['source_parent_identity']
                      and i not in groups[key] and 0<=i<len(clocks[key])
                      and group['transport_parent_origin_absolute_ns']==clocks[key][i]
                      and row['input_sha256']==item['input_sha256'],
                      'Keep exactly one current per positive parent with its actual birth clock.')
            target = folder/f'{isotope}-{row["event_id"]}.json'
            if not target.exists():
                measured = marks.measure(row,store,plan['native_channels'],template,window)
                save(target,dict(native=complete,record=measured))
            saved = W.read(target)
            W.require(saved['native']==complete and saved['record']['block']==key
                      and saved['record']['id']==i,'Resume only the original measured groups.')
            groups[key][i] = saved['record']
    columns = {}
    for name,births in clocks.items():
        rows = groups[name]
        census = plan['census'][name]
        n = census['nonzero_deposit_parents'] if isotope=='co' else census['positive']
        W.require(n==len(rows) and not census.get('after_window',0),
                  'An unmeasured positive cannot enter the silent category.')
        columns[name] = marks.model.column(rows,len(births))
    return columns


def reduce(transport_ref, co_ref, ba_ref, folder):
    source = read(transport_ref)
    cfg = read(source['declaration'])
    for item in cfg['inputs']:
        bound(item)
    template = read(cfg['template'])
    cal = read(cfg['calibration'])
    co = read(source['co_schedule'])
    ba = read(source['ba_schedule'])
    exposure = read(cfg['cobalt'])['exposure_seconds']
    W.require(source['kind']==KIND+'_transport' and co['declaration']==source['declaration']
              and read(ba['declaration'])['declaration']==source['declaration']
              and ba['exposure_ns']==exposure*1e9 and template['phase_ns']==0
              and template['noise_seed'] is None and template['trigger_profile']=='standard'
              and read(co_ref)['native_response_identity']==read(ba_ref)['native_response_identity'],
              'Use the same isolated electronics and live duration at all three poses.')
    views = [r['id'] for r in co['exposures']]
    W.require(views==[v['id'] for v in cfg['views']] and all(set(views).isdisjoint(d) for d in cal['donors']),
              'The original calibration exposures cannot enter an independent measurement.')
    folder.mkdir(parents=True,exist_ok=True)
    cobalt = reduce_store(co_ref,source,'co',{v['id']:v['births_ns'] for v in co['exposures']},
                          template,cal['window_keV'],folder)
    inventory = reduce_store(ba_ref,source,'ba',{k:v['births_ns'] for k,v in ba['views'].items()},
                             template,cal['window_keV'],folder)
    counts = []
    for key in views:
        column = marks.model.pool([cobalt[key],inventory['ba-'+key]])
        indicators = marks.model.indicators(column['marks'])
        counts.append([indicators[c] for c in marks.model.CATEGORIES]+[column['unknown']])
    save(folder/'COMPLETE.json',dict(kind=KIND+'_measurement',transport=transport_ref,producer=bind(Path(__file__)),
         co_native=co_ref,ba_native=ba_ref,columns=dict(co=cobalt,ba=inventory),seconds=exposure,
         counts=counts,fields=list(inference.FIELDS),views=views))


def evaluate(measurement,folder):
    data = read(measurement)
    cfg = read(read(data['transport'])['declaration'])
    for item in cfg['inputs']:
        bound(item)
    W.require(data['kind']==KIND+'_measurement' and data['fields']==list(inference.FIELDS),
              'Use the frozen measured category counts.')
    calibration = read(cfg['calibration'])
    response = read(cfg['response'])
    # Source identity and individual parent labels are absent from the fit.
    result = inference.estimate(calibration,data['counts'],data['seconds'],response)
    profile = result['continuous_range']
    truth,side = cfg['source_mm'],cfg['side']
    distance = math.hypot(*truth)
    errors = [dict(distance_error_mm=m['distance_mm']-distance,position_error_mm=math.dist(truth,m['source_mm']),
                   side_correct=side==m['side']) for m in profile['maxima']]
    regions = profile['regions'][side]
    contained = any(r['distance_mm'][0]<=distance<=r['distance_mm'][1] for r in regions if 'distance_mm' in r)
    if not contained and any(r['status']=='undecided' for r in regions):
        contained = None
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND+'_result',status='single_independent_exposure',
         producer=bind(Path(__file__)),measurement=measurement,calibration=cfg['calibration'],response=cfg['response'],
         counts=data['counts'],fields=data['fields'],seconds=data['seconds'],estimate=result,source_mm=truth,
         distance_mm=distance,errors=errors,retains_source=contained,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    stages = parser.add_mutually_exclusive_group(required=True)
    stages.add_argument('--transport',type=Path)
    stages.add_argument('--measurement',type=Path)
    parser.add_argument('--co-native',type=Path)
    parser.add_argument('--ba-native',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    target = args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local'),'Keep independent measurements local.')
    if args.transport:
        W.require(args.co_native and args.ba_native,'Supply both completed current stores.')
        reduce(bind(args.transport),bind(args.co_native),bind(args.ba_native),target)
    else:
        evaluate(bind(args.measurement),target)
