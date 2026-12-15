"""Compare observed trigger cards with mixed finite-parent continuous readout."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
import time
import zlib

import numpy as np

import gegi_candidate_storage as selection
import gegi_dual_source as dual
import gegi_event_store as storage
import gegi_isolated_line_response as io
import gegi_pulse_stream as pulse
import gegi_streaming_readout as stream

W,bind,bound,read,save=io.W,io.bind,io.bound,io.read,io.save
KIND='gegi_mixed_position_readout_v1'


def _marked(card):
    return any(1<=i<=8 for i in card['x_collecting_strips'])


def _observed(cfg,report):
    """Take the common recorded fields of both retained and rejected cards."""
    rows=[]
    path=bound(cfg['archive'])
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        for i,blob in db.execute('SELECT trigger_id,record FROM triggers ORDER BY trigger_id'):
            r=json.loads(zlib.decompress(blob))
            card=r['card'] if r['decision']=='candidate' else r['summary']
            rows.append(dict(id=i,decision=r['decision'],marked=_marked(card)))
    W.require(not report['excluded_intervals_ns'] and report['readout']['rejected_rise_count']==0
              and len(rows)==report['counts']['qualified_triggers']==report['readout']['accepted_trigger_count']
              and sum(r['decision']=='candidate' for r in rows)==report['storage_counts']['saved_candidates'],
              'This count analysis requires the full qualified trigger roster.')
    marked=sum(r['marked'] for r in rows)
    return dict(rows=rows,counts=[marked,len(rows)-marked])


def _banks(cfg):
    result=read(cfg['cobalt'])
    original=read(result['declaration'])
    co=read(original['reference_library'])
    cs=read(cfg['cesium'])
    extra=read(result['native'])
    batch=read(read(extra['plan'])['library'])
    blocks=[cs,co]+[read(x) for x in batch['blocks']]
    banks={lib['library_id']:[[] for _ in range(lib['initial_parent_count'])] for lib in blocks}
    expected={lib['library_id']:lib['census']['nonzero_parents'] for lib in blocks}
    layout=read(extra['plan'])['native_channels']
    W.require(len(banks)==len(blocks) and cs['source_id']=='cs137_point_decay_v1'
              and cs['source_position_global_mm']==[-40.,0.,40.]
              and {lib['library_id']:lib['source_position_global_mm'] for lib in blocks[1:]}==result['positions_mm'],
              'Use separate complete parent libraries on the sealed position grid.')
    for done in (read(cs['provenance']['parent_native_response']['completion']),
                 read(original['reference_native']),extra):
        plan=read(done['plan'])
        file=bound(done['plan']).parent/'native.sqlite'
        W.require(plan['native_channels']==layout and done['native_response_identity']==extra['native_response_identity']
                  and W.sha(file)==done['artifacts']['native.sqlite'] and len(done['records'])==len(plan['groups']),
                  'Use every original response with the same fields and channel layout.')
        with closing(sqlite3.connect(file.as_uri()+'?mode=ro',uri=True)) as db:
            store=object.__new__(storage.Store)
            store.path,store.db=file,db
            for r in done['records']:
                key,i=r['source_parent_identity']
                W.require(r['native_qualified'],'An unqualified parent response makes this grid unavailable.')
                event,signals=store.read(r['event_id'],r['group_id'],with_signals=True)
                group=event['input_group']
                W.require(group['source_parent_identity']==[key,i] and r['input_sha256']==event['input_event_sha256']
                          and pulse.D.terminal_contacts_complete(event),'Use the recorded full group.')
                native=pulse.prepare_native(signals,layout,terminal_complete=True)
                banks[key][i].append((group['group_origin_time_ns'],native))
    W.require({k:sum(bool(x) for x in rows) for k,rows in banks.items()}==expected,
              'Every nonzero parent must have its response.')
    return banks.pop(cs['library_id']),banks,layout,result['positions_mm']


def _clock(report,seed,index):
    ident=report['identity']
    source=ident['source_config']
    n=source['stop']['parent_count']
    cs,co=source['sources']
    W.require(source['stop']['mode']=='count' and source['initial_state']['policy']=='new_parent_decays_empty_daughters_at_start'
              and cs['id']=='cs137_point_decay_v1' and cs['position_global_mm']==[-40,0,40]
              and co['id']=='co60_point_decay_v1' and report['source']['initial_parents']==n,
              'Retain the known count stop and empty initial daughter inventory.')
    # Given the time of the Nth Poisson arrival, only the first N-1
    # arrival times have the ordered uniform law.
    last=report['live_time_ns']-ident['readout_tail_ns']
    rng=np.random.Generator(np.random.PCG64([seed,index]))
    times=np.append(np.sort(rng.uniform(0,last,n-1)),last)
    cesium=rng.random(n)<cs['activity_Bq']/(cs['activity_Bq']+co['activity_Bq'])
    return times,cesium,rng.random(n)


def _simulate(clock,cs,co,layout,noise_seed,live):
    times,cesium,u=clock
    groups=[]
    after=zeros=0
    for ordinal,(t,is_cs,q) in enumerate(zip(times,cesium,u,strict=True)):
        library=cs if is_cs else co
        parent=library[int(q*len(library))]
        zeros+=not parent
        for delay,signal in parent:
            onset=float(t)+delay
            if onset<live:
                groups.append((onset,ordinal,signal))
            else:
                after+=1
    neighbors=dual._strip_neighbors(layout)
    counts=[0,0]
    candidates=0
    def observe(event,context):
        nonlocal candidates
        if context['readout_rejection_reason'] is None:
            card=dual._trigger_card(event,neighbors,geometry=layout)
            counts[0 if _marked(card) else 1]+=1
            candidates+=int(selection.candidate_decision(card)[0])
    adc=stream.StreamingReadout(noise_seed=noise_seed,on_readout_context=observe)
    for onset,_,signal in sorted(groups,key=lambda x:x[:2]):
        adc.advance(onset)
        adc.push(signal,onset)
    stats=adc.finalize(live)
    W.require(sum(counts)==stats['accepted_trigger_count'],'Keep every accepted trigger.')
    return dict(counts=counts,candidates=candidates,parents=len(times),cs_parents=int(cesium.sum()),
                zero_parents=zeros,groups_in_window=len(groups),groups_after_window=after,readout=stats)


def _rank(observed,draws):
    # Integer distances to the pooled centroid, multiplied by N squared.
    pairs=[observed]+draws
    n=len(pairs)
    sums=list(map(sum,zip(*pairs)))
    residuals=[sum((n*v-s)**2 for v,s in zip(pair,sums,strict=True)) for pair in pairs]
    rank=sum(d>=residuals[0] for d in residuals)
    return dict(upper_rank=rank,denominator=n,p=rank/n,scaled_squared_distances=residuals)


def run(declaration,folder):
    cfg=read(declaration)
    report=read(cfg['acquisition'])
    W.require(cfg['kind']==KIND+'_declaration' and cfg['replicates']==19 and cfg['confidence']==.95
              and cfg['mark']=='accepted_card_any_x_collecting_strip_1_through_8'
              and cfg['statistic']=='squared_euclidean_distance_to_pooled_count_centroid'
              and report['readout']['producer_sha256']==stream.PRODUCER_SHA256
              and not (folder/'COMPLETE.json').exists(),'Keep the declared clock, mark, readout and rank test.')
    for ref in cfg['inputs']:
        bound(ref)
    folder.mkdir(parents=True,exist_ok=True)
    observed=_observed(cfg,report)
    cs,banks,layout,positions=_banks(cfg)
    producer=bind(Path(__file__))
    cases={k:[] for k in banks}
    for i in range(cfg['replicates']):
        clock=_clock(report,cfg['random_seed'],i)
        for j,(key,co) in enumerate(banks.items()):
            path=folder/f'case-{j}-{i:02d}.json'
            if not path.exists():
                start=time.perf_counter()
                value=_simulate(clock,cs,co,layout,cfg['noise_seed_base']+i,report['live_time_ns'])
                save(path,dict(declaration=declaration,producer=producer,key=key,index=i,value=value,
                               numpy_version=np.__version__,elapsed_s=time.perf_counter()-start))
            row=W.read(path)
            W.require(row['key']==key and row['index']==i and row['declaration']==declaration
                      and row['producer']==producer and row['numpy_version']==np.__version__,
                      'Resume only the same declared empirical comparison.')
            cases[key].append(bind(path))
        print('Complete mixed readout replicates per position',i+1,flush=True)
    fits={k:_rank(observed['counts'],[read(ref)['value']['counts'] for ref in refs]) for k,refs in cases.items()}
    keep=[key for key,v in fits.items() if v['upper_rank']>1]
    summary=dict(retained=keep,distance_set_mm=sorted({math.hypot(*positions[k]) for k in keep}),
                 unique_mm=positions[keep[0]] if len(keep)==1 else None)
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=producer,declaration=declaration,observed=observed,
         positions_mm=positions,cases=cases,comparisons=fits,summary=summary,scope=cfg['scope'],
         status='exploratory_finite_empirical_model'))
    print(observed['counts'],summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Save readout comparisons under .local.')
    run(bind(args.declaration),folder)
