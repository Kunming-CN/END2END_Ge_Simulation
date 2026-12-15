"""Separate total activity timing from isotope assignment in mixed position sets."""
from __future__ import annotations

import argparse
from copy import deepcopy
import math
from pathlib import Path
import time

from scipy.special import gammaincinv
import gegi_mixed_position_readout as model

W,bind,read,save=model.W,model.bind,model.read,model.save
KIND='gegi_mixed_position_activity_v1'


def total_rate(report,confidence):
    """For a homogeneous Poisson process rate*T_N has unit-rate Gamma(N) law."""
    ident=report['identity']
    source=ident['source_config']
    n=source['stop']['parent_count']
    t=(report['live_time_ns']-ident['readout_tail_ns'])*1e-9
    W.require(source['stop']['mode']=='count' and n==report['source']['initial_parents'] and n>0
              and source['initial_state']['acquisition_start_ns']==0 and t>0 and 0<confidence<1,
              'Use birth count and last arrival time from the original count stop.')
    tail=(1-confidence)/2
    return dict(parent_count=n,last_birth_s=t,mle_Bq=n/t,confidence=confidence,
                interval_Bq=[float(gammaincinv(n,p))/t for p in (tail,1-tail)],
                scope='Marginal timing interval for the sum of activities at known parent count.')


def _project(original,changed,grid):
    allowed={k:[] for k in grid}
    for name,tests in (('as_configured',original),('exchange_activities',changed)):
        W.require(tests.keys()==grid.keys() and all(r['denominator']==20 for r in tests.values()),
                  'Compare the same grid and rank resolution under both assignments.')
        for key,result in tests.items():
            if result['upper_rank']>1:
                allowed[key].append(name)
    retained=[k for k,values in allowed.items() if values]
    return dict(retained=retained,compatible_assignments=allowed,
                distance_set_mm=sorted({math.hypot(*grid[k]) for k in retained}),
                unique_mm=grid[retained[0]] if len(retained)==1 else None)


def run(declaration,folder):
    cfg=read(declaration)
    for inp in cfg['inputs']:
        model.bound(inp)
    ref=read(cfg['reference'])
    base=read(ref['declaration'])
    control=read(cfg['control'])
    report=read(base['acquisition'])
    W.require(cfg['kind']==KIND+'_declaration' and cfg['source_rate_order']==['as_configured','exchange_activities']
              and ref['kind']==model.KIND and ref['producer']==bind(Path(model.__file__))
              and read(control['declaration'])['reference']==cfg['reference']
              and base['replicates']==19 and base['confidence']==.95 and not (folder/'COMPLETE.json').exists(),
              'Use the same conditional grid, observation and independent cases.')
    folder.mkdir(parents=True,exist_ok=True)
    clock=total_rate(report,cfg['clock_confidence'])
    swapped=deepcopy(report)
    cs,co=swapped['identity']['source_config']['sources']
    rates=[cs['activity_Bq'],co['activity_Bq']]
    W.require(0<min(rates)<max(rates),'Require two distinct positive activity magnitudes.')
    cs['activity_Bq'],co['activity_Bq']=reversed(rates)
    cs_bank,banks,layout,grid=model._banks(base)
    producer=bind(Path(__file__))
    new={k:[] for k in grid}
    pairs={k:[] for k in grid}
    print('Total activity',clock,flush=True)
    for i in range(base['replicates']):
        # Same PCG64 streams. Only the isotope threshold changes.
        draw=model._clock(swapped,base['random_seed'],i)
        for j,(key,bank) in enumerate(banks.items()):
            prior=read(ref['cases'][key][i])
            W.require(prior['key']==key and prior['index']==i and prior['numpy_version']==model.np.__version__
                      and prior['declaration']==ref['declaration'],'Use the original pairing and numerical environment.')
            path=folder/f'exchange-{j}-{i:02d}.json'
            if not path.exists():
                start=time.perf_counter()
                value=model._simulate(draw,cs_bank,bank,layout,base['noise_seed_base']+i,report['live_time_ns'])
                save(path,dict(declaration=declaration,key=key,index=i,producer=producer,value=value,
                               original=ref['cases'][key][i],elapsed_s=time.perf_counter()-start))
            record=W.read(path)
            W.require(record['declaration']==declaration and record['producer']==producer
                      and record['original']==ref['cases'][key][i],'Resume the same exchanged-rate recording.')
            new[key].append(bind(path))
            pairs[key].append(record['value']['counts'])
        print('Completed shared indices',i+1,flush=True)
    def score(counts,original):
        changes={k:model._rank(counts,rows) for k,rows in pairs.items()}
        return dict(counts=counts,as_configured=original,exchange_activities=changes,
                    projection=_project(original,changes,grid))
    observed=score(ref['observed']['counts'],ref['comparisons'])
    held=[]
    for row in control['rows']:
        entry=dict(case_id=row['case_id'],status=row['status'],recording=row['recording'])
        if row['status']=='available':
            measurement=read(row['recording'])['recording']
            entry.update(score(measurement['counts'],row['ranks']))
            entry['covered']=row['configured_position'] in entry['projection']['retained']
        held.append(entry)
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=producer,declaration=declaration,clock=clock,
        isotope_order=[cs['id'],co['id']],activities_Bq=dict(as_configured=rates,exchange_activities=rates[::-1]),
        positions_mm=grid,exchanged_cases=new,observed=observed,independent=held,scope=cfg['scope'],
        status='conditional_two_assignments_only'))
    print(observed['projection'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep the activity comparison under .local.')
    run(bind(args.declaration),folder)
