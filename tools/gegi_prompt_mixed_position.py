"""Propagate the archived Cs-137 parents through the frozen mixed-source clocks."""
from __future__ import annotations

import argparse
from contextlib import closing
from copy import deepcopy
import math
from pathlib import Path
import sqlite3

import gegi_mixed_position_readout as model
import gegi_prompt_cesium as prompt

W,read,bind,save=model.W,model.read,model.bind,model.save
KIND='gegi_prompt_mixed_position_v1'


def _bank(done,plan,batch,layout):
    dbfile=model.bound(done['plan']).parent/'native.sqlite'
    W.require(W.sha(dbfile)==done['artifacts']['native.sqlite'] and plan['native_channels']==layout
              and plan['prompt_cesium'] and done['census']==batch['census'],
              'Require the complete prompt cesium signal store.')
    bank=[()] * batch['census']['parents']
    unknown={}
    records={(r['event_id'],r['original_group_id']):r for r in done['records']}
    with closing(sqlite3.connect(dbfile.as_uri()+'?mode=ro',uri=True)) as db:
        store=object.__new__(model.storage.Store)
        store.path,store.db=dbfile,db
        for item in batch['blocks']:
            block=read(item)
            for row in block['positive']:
                parent=block['offset']+row['local_id']
                pulses=[]
                for j,delay in enumerate(row['delays_ns']):
                    native=None
                    if delay<batch['live_time_ns']:
                        gid=row['event']['pulse_groups'][j]['group_id']
                        r=records.pop((parent,gid))
                        if r['native_qualified']:
                            ev,data=store.read(parent,r['group_id'],with_signals=True)
                            W.require(ev['input_event_sha256']==r['input_sha256']
                                      and ev['input_group']['group_origin_time_ns']==delay
                                      and model.pulse.D.terminal_contacts_complete(ev),
                                      'Keep the verified current and original daughter clock.')
                            native=model.pulse.prepare_native(data,layout,terminal_complete=True)
                        else:
                            unknown[parent,j]=r['source_parent_identity']+[gid,r['native_status']]
                    # Late groups remain in the roster. The readout never
                    # receives them at a nonnegative parent time.
                    pulses.append((delay,native))
                bank[parent]=pulses
    W.require(not records,'Keep each early group exactly once.')
    return bank,unknown


def _active(clock,bank,unknown,live):
    times,cs,u=clock
    active=[]
    for index in model.np.flatnonzero(cs):
        parent=int(u[index]*len(bank))
        for j,(delay,signal) in enumerate(bank[parent]):
            onset=float(times[index])+delay
            if onset<live:
                active.append(dict(ordinal=int(index),parent=parent,group_index=j,onset_ns=onset,
                                   missing=None if signal is not None else unknown[parent,j]))
    return active


def _test(counts,rows):
    known=[r['counts'] for r in rows if r['counts'] is not None]
    if len(known)==19:
        result=model._rank(counts,known)
        result['status']='retained' if result['upper_rank']>1 else 'excluded'
        return result
    # With missing references the centroid has componentwise minimum
    # (observation + known sum)/20. For y<=observation the squared-distance
    # difference D(y)-D(observation) is nondecreasing in each coordinate.
    sums=list(map(sum,zip(counts,*known)))
    def gap(y):
        return sum((v-u)*(20*(v+u)-2*s) for v,u,s in zip(y,counts,sums))
    certain=sum(all(v<=u for v,u in zip(y,counts)) and gap(y)>=0 for y in known)
    return dict(status='retained_for_all_completions' if certain else 'unresolved_reference',
                missing=len(rows)-len(known),rank_lower=1+certain,denominator=20)


def _score(counts,pairs,grid):
    tests={a:{key:_test(counts,rows) for key,rows in block.items()} for a,block in pairs.items()}
    possible=[k for k in grid if any(rows[k]['status']!='excluded' for rows in tests.values())]
    certain=[k for k in grid if any(rows[k]['status'].startswith('retained') for rows in tests.values())]
    return dict(counts=counts,tests=tests,possible=possible,certain=certain,
                possible_radii_mm=sorted({math.hypot(*grid[k]) for k in possible}))


def run(declaration,completion,folder):
    cfg=read(declaration)
    for item in cfg['inputs']:
        model.bound(item)
    activity=read(cfg['activity'])
    acfg=read(activity['declaration'])
    initial=read(acfg['reference'])
    base=read(initial['declaration'])
    report=read(base['acquisition'])
    done=read(completion)
    plan=read(done['plan'])
    batch=read(plan['library'])
    old,banks,layout,grid=model._banks(base)
    live=report['live_time_ns']
    cobalt=read(read(base['cobalt'])['native'])
    W.require(cfg['kind']==prompt.KIND+'_declaration' and batch['declaration']==declaration
              and done['native_response_identity']==cobalt['native_response_identity']
              and batch['live_time_ns']==live and all(t>=live for groups in old for t,_ in groups)
              and base['replicates']==19 and base['confidence']==.95 and not (folder/'COMPLETE.json').exists(),
              'Original cesium must have no in-window current at this clock.')
    folder.mkdir(parents=True,exist_ok=True)
    bank,unknown=_bank(done,plan,batch,layout)
    pairs={}
    producer=bind(Path(__file__))
    summary=dict(reused=0,simulated=0,unavailable=0)
    for assignment,refs in [('as_configured',initial['cases']),('exchange_activities',activity['exchanged_cases'])]:
        new=deepcopy(report)
        for src,rate in zip(new['identity']['source_config']['sources'],activity['activities_Bq'][assignment],strict=True):
            src['activity_Bq']=rate
        pairs[assignment]={key:[] for key in grid}
        for i in range(19):
            clock=model._clock(new,base['random_seed'],i)
            active=_active(clock,bank,unknown,live)
            for j,(key,co) in enumerate(banks.items()):
                previous=refs[key][i]
                value=read(previous)
                W.require(value['key']==key and value['index']==i and value['value']['cs_parents']==int(clock[1].sum()),
                          'Keep every original stream and isotope assignment.')
                row=dict(index=i,previous=previous,active_cs=active)
                if not active:
                    row.update(status='reused',counts=value['value']['counts'])
                elif any(g['missing'] is not None for g in active):
                    row.update(status='unavailable',counts=None)
                else:
                    path=folder/f'{assignment}-{j}-{i:02d}.json'
                    if not path.exists():
                        result=model._simulate(clock,bank,co,layout,base['noise_seed_base']+i,live)
                        save(path,dict(native=completion,previous=previous,producer=producer,value=result,
                                       active_cs=active,numpy_version=model.np.__version__))
                    result=W.read(path)
                    W.require(result['native']==completion and result['previous']==previous and result['producer']==producer
                              and result['active_cs']==active and result['numpy_version']==model.np.__version__,
                              'Resume only the original prompt comparison.')
                    row.update(status='simulated',counts=result['value']['counts'],record=bind(path))
                summary[row['status']]+=1
                pairs[assignment][key].append(row)
            print(assignment,i+1,summary,flush=True)
    observed=_score(initial['observed']['counts'],pairs,grid)
    controls=[]
    for row in activity['independent']:
        result={k:row[k] for k in ('case_id','status','recording')}
        if row['status']=='available':
            result.update(_score(row['counts'],pairs,grid))
        controls.append(result)
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=producer,declaration=declaration,native=completion,
        census=batch['census'],summary=summary,positions_mm=grid,observed=observed,independent=controls,
        pairs=pairs,scope=cfg['scope'],status='finite_prompt_bank_only'))
    print(observed['possible'],observed['certain'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--native',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep the comparison under .local.')
    run(bind(args.declaration),bind(args.native),folder)
