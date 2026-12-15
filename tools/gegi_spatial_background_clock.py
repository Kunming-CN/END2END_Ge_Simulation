"""Reserved background-only comparison with the same ADC clocks and training inventories."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack
import math
from pathlib import Path

import gegi_spatial_paired_background as controls
import gegi_spatial_prefix_calibration as prefix
from gegi_continuous_source_clock import W,bind,bound,read,save

KIND = 'gegi_spatial_background_clock_v1'


def training(index,rate):
    """At zero Co every position has the same pure Ba law on a given clock."""
    curves = {}
    for key,rows in index['banks'].items():
        weights = rate['banks'][key]['background']
        w = weights[rate['points'][0]]
        W.require(all(v['background_weights']==[1/len(rows)]*len(rows)
                      and not any(v['mixed_weights']) and v['mean']==w['mean'] for v in weights.values()),
                  'Keep every training background with equal mass and no cobalt signal.')
        steps = prefix.curve(index,key,0,w)
        totals = [math.fsum(a for _,k,a in steps if k==i) for i in range(len(index['labels']))]
        W.require(all(math.isclose(a,b,abs_tol=1e-12) for a,b in zip(totals,w['mean'],strict=True)),
                  'Keep the original full-time background mean.')
        curves[key] = dict(initial_ba=steps)
    return curves


def recover(block,result,original,library,live,templates,lines,segments):
    batch = read(block['schedule'])
    links = {}
    for key,ref in block['recordings'].items():
        trace = read(ref)
        added = trace.get('added',batch['cobalt'][key])
        W.require(trace['schedule']==block['schedule'] and (trace['point'] is None)==(not added),
                  'Identify background by the actual absence of Co inputs.')
        if not added:
            links[ref['sha256']] = ref
    W.require(len(links)<=1,'All empty columns must share the same readout.')
    row = dict(schedule=block['schedule'],ba=len(batch['background']),background_record=next(iter(links.values()),None))
    return controls.control(row,original,result['records'],library,live,templates,lines,segments)


def run(declaration,folder):
    cfg = read(declaration)
    for item in cfg['software']:
        bound(item)
    mixed = read(cfg['mixed'])
    index = read(mixed['timeline'])
    rate = read(read(index['declaration'])['transfer'])
    paired = read(read(rate['declaration'])['paired'])
    setup = read(paired['declaration'])
    training_ba = read(setup['background'])
    initial = read(read(training_ba['declaration'])['original'])
    activity = read(read(setup['activity'])['declaration'])
    inputs = read(activity['prediction'])
    source = read(read(inputs['declaration'])['angles'])
    split = read(activity['split'])
    clock = read(paired['clock'])
    n = split['replicates']
    W.require(cfg['kind']==KIND+'_declaration' and mixed['kind']==prefix.KIND
              and mixed['producer']==bind(Path(prefix.__file__)) and mixed['labels']==index['labels']==source['labels']
              and mixed['rates_per_s']==rate['rates_per_s'] and initial['clock']==clock['base_clock']
              and mixed['curves'].keys()==index['banks'].keys() and len(mixed['groups'])==n,
              'Use the sealed paired background, reserved cohort and measured clock calibration.')
    curves = training(index,rate)
    trained = {r['schedule']['sha256'] for bank in paired['banks'].values() for r in bank['rows']}
    _,templates,_,_ = controls.angles.positions.sites.calibration.load(bound(inputs['center']))
    lines = inputs['settings']['incident_energies_keV']
    segments = read(inputs['segments'])['segments']
    producer = bind(Path(__file__))
    stop = prefix.times.horizon(index['live_ns'])
    parts,stats,seen = {},Counter(),set()
    groups = [[] for _ in range(n)]
    with ExitStack() as stack:
        library = controls.windows.reference.Library(stack,clock)
        for pose in range(3):
            key = f"{split['reserved_cohort']}-{pose}"
            W.require(key not in curves and len(source['parts'][key])==n,'Use every held clock once.')
            parts[key] = []
            for i,ref in enumerate(source['parts'][key]):
                result = read(ref)
                block = read(result['block'])
                uid = block['schedule']['sha256']
                W.require(block['role']=='reserved' and block['view']==key and block['replicate']==i
                          and block['pose']==pose and uid not in trained and uid not in seen,
                          'Separate reserved and training schedules.')
                seen.add(uid)
                path = folder/f'{key}-{i:02d}.json'
                ident = dict(declaration=declaration,producer=producer,angular=ref,schedule=block['schedule'],
                             view=key,replicate=i)
                if not path.exists():
                    ctrl = recover(block,result,initial['parts'][key][i],library,index['live_ns'],
                                   templates,lines,segments[pose])
                    save(path,dict(**ident,**ctrl))
                ctrl = W.read(path)
                W.require(all(ctrl[k]==v for k,v in ident.items()),'Resume the same reserved control.')
                parts[key].append(bind(path))
                raw = read(ctrl['record']) if ctrl['record'] else ctrl['measured']
                tape = prefix.times.tape(raw,ctrl['result'],index['labels'],index['live_ns'])
                stats[ctrl['origin']] += 1
                stats.update(accepted=len(tape['entries']),rejected=tape['rejected'])
                for bank,model in curves.items():
                    if paired['banks'][bank]['pose']==pose:
                        peak = prefix.maximum(model['initial_ba'],tape['entries'],stop)
                        groups[i].append(dict(peak,point='initial_ba',bank=bank,view=key))
            print(key,dict(stats),flush=True)
    W.require(all(stats[k]==v for k,v in cfg['expected'].items()) and all(len(g)==len(curves) for g in groups),
              'Account for every paired clock, training inventory and reused recording.')
    scores = [max(v['value'] for v in g) for g in groups]
    rank = mixed['rank']
    return dict(kind=KIND,producer=producer,declaration=declaration,timeline=mixed['timeline'],mixed=cfg['mixed'],
                rates_per_s=[0.,rate['rates_per_s'][1]],labels=index['labels'],curves=curves,parts=parts,counts=stats,
                groups=groups,scores=scores,rank=rank,threshold=sorted(scores)[rank-1],scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Preserve completed control records.')
    result = run(bind(path),path.parent)
    save(dest,result)
    print(result['rank'],result['threshold'])
