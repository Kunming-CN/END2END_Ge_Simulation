"""Measure selected Co decays and combine their responses with the paired complement."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from fractions import Fraction
import math
from pathlib import Path
import sqlite3

import gegi_archive_cobalt_marks as measured
import gegi_direct_pair_complement as complement
import gegi_paired_trigger_region as paired
from gegi_isolated_line_response import W, bind, bound, read, save

base = paired.base
KIND = 'gegi_direct_pair_response_v1'


def component(records,col,window,tail,membership):
    """The direct conditional response includes non-triggering and incomplete parents."""
    marks,ids,unknown = [],[],[]
    for value in records:
        if value['triggered'] is None:
            unknown.append(value['id'])
        elif value['triggered']:
            ids.append(value['id'])
            marks.append(base.estimator.model.mark(dict(value,key=value['mark'])))
    n = col['selected']
    obs = base.counts(marks,len(unknown),window)
    conditional = base.outer.matrix.limits(dict(obs,n=n),tail)
    scaled = {k:[a*b for a,b in zip(v,membership,strict=True)] for k,v in conditional.items()}
    return dict(n=n,marks=marks,ids=ids,unknown_ids=unknown,weight=col['weight'],
                conditional=conditional,limits=scaled)


def combine(previous,rest,direct):
    """No independence between detector columns or between the two operands is needed."""
    limits = rest['fixed'].copy()
    differences = {}
    for key,d in direct.items():
        old = rest['limits'][key]
        limits[key] = {k:[min(1.,a+b) for a,b in zip(old[k],d['limits'][k],strict=True)]
                       for k in base.INDICATORS}
        # Lower bound for the contrast of total triggers. Opposite signs
        # require opposite endpoints from the conditional contributions.
        differences[key] = {other:v+d['limits']['trigger'][0]-direct[other]['limits']['trigger'][1]
                            for other,v in rest['lower'][key].items()}
    W.require(limits.keys()==previous['limits'].keys() and all(0<=a<=b<=1 for row in limits.values()
              for a,b in row.values()),'Keep every physical position, background and trigger category.')
    return limits,differences


def run(declaration,folder):
    cfg = read(declaration)
    rest = read(cfg['complement'])
    original = read(rest['previous'])
    support = read(read(rest['declaration'])['support'])
    tr = read(read(support['declaration'])['transport'])
    aligned = read(read(original['source'])['aligned'])
    template = read(aligned['template'])
    old = read(aligned['native'])
    native = read(cfg['native'])
    plan = read(native['plan'])
    db = bound(native['plan']).parent/'native.sqlite'
    W.require(cfg['kind']==KIND+'_declaration' and rest['producer']==bind(Path(complement.__file__))
              and native['plan']==cfg['plan'] and read(plan['library'])['transport']==read(support['declaration'])['transport']
              and native['native_response_identity']==old['native_response_identity'] and not native['new_field_solve']
              and plan['native_channels']==read(old['plan'])['native_channels'] and W.sha(db)==native['artifacts']['native.sqlite']
              and template['noise_seed'] is None and template['phase_ns']==0 and template['trigger_profile']=='standard'
              and original['window_keV']==read(aligned['geometry'])['window_keV'],
              'Use the sealed current store and the original isolated measurement.')
    groups = {tuple(g['source_parent_identity']):g for g in plan['groups']}
    rows = {tuple(r['source_parent_identity']):r for r in native['records']}
    W.require(len(groups)==len(plan['groups'])==len(rows)==len(native['records']) and groups.keys()==rows.keys(),
              'Keep each positive parent on its one measured group.')
    direct,summary,records = {},{},{}
    tail = float(Fraction(rest['tail']))
    producer = bind(Path(__file__))
    checkpoint = folder/'marks'
    checkpoint.mkdir(exist_ok=True)
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as conn:
        store = object.__new__(measured.model.counts.storage.Store)
        store.db,store.path = conn,db
        for ref in tr['positions']:
            position = read(ref)
            key = position['id'].removeprefix('pair-')
            col = support['columns'][key]
            W.require(ref==col['transport'] and key not in direct,'Keep the declared physical position.')
            signals,records[key] = [],[]
            double = Counter()
            for index in sorted(map(int,col['positive'])):
                parent = (position['id'],index)
                row,group = rows.pop(parent),groups.pop(parent)
                W.require(row['input_sha256']==group['input_sha256'] and row['event_id']==group['group']['event_id'],
                          'Preserve the original group input and event.')
                path = checkpoint/f"parent-{row['event_id']}.json"
                if not path.exists():
                    value = measured.measure(row,store,plan['native_channels'],template,original['window_keV'])
                    save(path,dict(declaration=declaration,producer=producer,record=value,mass=col['weight']))
                item = W.read(path)
                signal = item['record']
                W.require(item['declaration']==declaration and item['producer']==producer and item['mass']==col['weight']
                          and (signal['block'],signal['id'])==parent and signal['event_id']==row['event_id']
                          and (signal['triggered'] is None)==(not row['native_qualified']),
                          'Resume measured first triggers on their original parents.')
                signals.append(signal)
                records[key].append(bind(path))
                if col['positive'][str(index)]['category']=='both':
                    double['unknown' if signal['triggered'] is None else 'triggered' if signal['triggered'] else 'quiet'] += 1
            d = component(signals,col,original['window_keV'],tail,rest['membership'][key])
            direct[key] = d
            outside = rest['columns'][key]
            triggered,unknown = len(d['ids']),len(d['unknown_ids'])
            summary[key] = dict(positive=len(signals),zeros=col['zeros'],triggered=triggered,unknown=unknown,
                quiet=len(signals)-triggered-unknown,double=dict(double),direct_mass=triggered*d['weight'],
                total_mass=math.fsum(outside['weights'])+triggered*d['weight'],
                total_missing=outside['missing']+unknown*d['weight'])
            print(key,summary[key],flush=True)
    W.require(not groups and not rows and direct.keys()==rest['columns'].keys(),'Retain all seven direct columns.')
    bounds,differences = combine(original,rest,direct)
    calibration = dict(kind=KIND+'_calibration',producer=producer,solver=bind(Path(paired.__file__)),
                       declaration=declaration,confidence=rest['confidence'],tail=tail,limits=bounds,lower=differences,
                       profiles=original['profiles'],roster=original['roster'],window_keV=original['window_keV'],
                       scope=cfg['scope'])
    target = folder/'calibration.json'
    if not target.exists():
        save(target,calibration)
    W.require(W.read(target)==calibration,'Resume the original simultaneous calibration.')
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=producer,declaration=declaration,
         direct=direct,records=records,summary=summary,calibration=bind(target),scope=cfg['scope']))


def infer(cal,raw):
    """Only measured categories enter the calibrated pair constraints."""
    W.require(cal['kind']==KIND+'_calibration' and cal['producer']==bind(Path(__file__))
              and cal['solver']==bind(Path(paired.__file__)),'Keep the matched three-view solver.')
    views = base.estimator.measured.observation(raw)
    counts = [base.counts(v['marks'],v['unknown'],cal['window_keV']) for v in views]
    observed = [base.outer.count_limits(row,cal['tail']) for row in counts]
    regions = {}
    for key,p in cal['profiles'].items():
        regions[key] = [base.segment(*paired.constraints(cal,observed,p,a,b),a,b,raw['seconds'])
                        for a,b in zip(p['nodes'],p['nodes'][1:])]
    states = {r['status'] for group in regions.values() for r in group}
    status = ('undecided' if 'undecided' in states else 'background_permitted' if 'background_permitted' in states
              else 'excluded' if states=={'excluded'} else 'outer_projection')
    result = dict(kind=KIND+'_region',observations=counts,observation_limits=observed,seconds=raw['seconds'],
                  status=status,regions=regions,confidence=cal['confidence'],producer=cal['producer'],scope=cal['scope'])
    return dict(result,decision=paired.decision(result))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest='mode',required=True)
    prepare = cmds.add_parser('export')
    prepare.add_argument('--declaration',type=Path,required=True)
    solve = cmds.add_parser('infer')
    for name in ('calibration','observation','output'):
        solve.add_argument('--'+name,type=Path,required=True)
    args = parser.parse_args()
    if args.mode=='export':
        path = args.declaration.resolve()
        W.require(path.is_relative_to(W.ROOT/'.local') and not (path.parent/'COMPLETE.json').exists(),
                  'Store isolated responses in the declared local folder.')
        run(bind(path),path.parent)
    else:
        W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep measured data local.')
        result = infer(W.read(args.calibration),W.read(args.observation))
        save(args.output,dict(result,calibration_sha256=W.sha(args.calibration),observation_sha256=W.sha(args.observation)))
