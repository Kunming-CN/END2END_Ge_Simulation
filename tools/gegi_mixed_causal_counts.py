"""Full-record exclusions from counts already committed before a missing current."""
from __future__ import annotations

import argparse
from contextlib import closing
import math
from pathlib import Path
import sqlite3

import gegi_mixed_position_readout as model

W,bind,read,save=model.W,model.bind,model.read,model.save
KIND='gegi_mixed_causal_counts_v1'


def support(floor,pairs):
    """Invert the original rank>1 rule over all integer count extensions.

    For a reference pair y let b be the sum of the other 18 pairs. Its
    squared distance from the pooled 20-point mean exceeds or ties that
    of x exactly when |18*x-b|² <= |18*y-b|². Minimize the left side on
    the integer orthant by rounding each centre coordinate then clamping.
    """
    W.require(len(pairs)==19 and all(len(v)==2 and all(type(t) is int and t>=0 for t in v)
                                    for v in [floor,*pairs]),'Use the frozen 19 nonnegative card pairs.')
    totals=list(map(sum,zip(*pairs)))
    best=None
    for i,y in enumerate(pairs):
        b=[s-t for s,t in zip(totals,y)]
        x=[max(lo,(c+9)//18) for c,lo in zip(b,floor)]
        gap=sum((18*u-c)**2-(18*v-c)**2 for u,v,c in zip(x,y,b))
        if best is None or gap<best[0]:
            best=gap,i,x
    gap,i,x=best
    answer=dict(excluded=gap>0,minimum_scaled_gap=gap,reference_index=i)
    if gap<=0:
        rank=model._rank(x,pairs)['upper_rank']
        W.require(rank>1,'The integer witness must pass the original full-count rule.')
        answer.update(integer_witness=x,witness_rank=rank)
    return answer


def prefix(case,items,layout,store):
    records=[]
    for item in items:
        group=item['group']
        onset=group['transport_parent_origin_absolute_ns']+group['group_origin_time_ns']
        records.append((onset,item))
    stop=min(t for t,item in records if not item['native_qualified'])
    emitted=[]
    neighbors=model.dual._strip_neighbors(layout)
    def observe(event,context):
        if context['readout_rejection_reason'] is None:
            card=model.dual._trigger_card(event,neighbors,geometry=layout)
            emitted.append(dict(id=context['readout_trigger_id'],time_ns=event['trigger_time_ns'],
                                marked=model._marked(card)))
    adc=model.stream.StreamingReadout(noise_seed=case['noise_seed'],on_readout_context=observe)
    used=0
    for onset,item in sorted(records,key=lambda r:r[0]):
        if onset>=stop:
            break
        e,signal=store.read(item['event_id'],item['group_id'],with_signals=True)
        W.require(e['input_event_sha256']==item['input_sha256'] and e['input_group']==item['group']
                  and model.pulse.D.terminal_contacts_complete(e),'Use the original complete currents only.')
        adc.advance(onset)
        adc.push(model.pulse.prepare_native(signal,layout,terminal_complete=True),onset)
        used+=1
    # No finalize: the unknown future may still affect open trigger windows.
    stats=adc.advance(stop)
    marked=sum(r['marked'] for r in emitted)
    W.require(stats['status']=='open' and stats['accepted_trigger_count']==len(emitted),
              'Only irrevocably emitted accepted cards supply lower bounds.')
    return dict(case_id=case['case_id'],stop_before_ns=stop,groups_used=used,emitted=emitted,
                lower_counts=[marked,len(emitted)-marked],state=adc.checkpoint(),
                unknown=[r['source_parent_identity']+[r['group_id']] for _,r in records if not r['native_qualified']])


def run(declaration,folder):
    cfg=read(declaration)
    for item in cfg['inputs']:
        model.bound(item)
    initial=read(cfg['independent'])
    cases=read(initial['declaration'])
    ref=read(cases['reference'])
    done=read(initial['native'])
    plan=read(done['plan'])
    dbfile=model.bound(done['plan']).parent/'native.sqlite'
    W.require(cfg['kind']==KIND+'_declaration' and cfg['rule']=='all_integer_extensions_of_committed_card_counts'
              and initial['kind']=='gegi_independent_mixed_cases_v1' and ref['kind']==model.KIND
              and ref['producer']==bind(Path(model.__file__)) and read(plan['library'])['declaration']==initial['declaration']
              and W.sha(dbfile)==done['artifacts']['native.sqlite'] and not (folder/'COMPLETE.json').exists(),
              'Preserve the original readout, native groups and rank experiment.')
    pairs={k:[read(x)['value']['counts'] for x in refs] for k,refs in ref['cases'].items()}
    roster=ref['positions_mm']
    folder.mkdir(parents=True,exist_ok=True)
    rows=[]
    with closing(sqlite3.connect(dbfile.as_uri()+'?mode=ro',uri=True)) as db:
        store=object.__new__(model.storage.Store)
        store.path,store.db=dbfile,db
        groups={case['case_id']:[] for case in cases['cases']}
        for r,g in zip(done['records'],plan['groups'],strict=True):
            W.require(r['input_sha256']==g['input_sha256'] and r['source_parent_identity']==g['source_parent_identity'],
                      'Keep the original group order and missing outcomes.')
            key=plan['census'][r['source_parent_identity'][0]]['case_id']
            groups[key].append(dict(r,group=g['group']))
        for i,(case,old) in enumerate(zip(cases['cases'],initial['rows'],strict=True)):
            name=case['case_id']
            W.require(old['case_id']==name,'Keep the frozen case roster.')
            if old['status']=='available':
                rows.append(dict(case_id=name,status='reused_full_record',original=old))
                continue
            path=folder/f'prefix-{i}.json'
            if not path.exists():
                trace=prefix(case,groups[name],plan['native_channels'],store)
                save(path,dict(declaration=declaration,producer=bind(Path(__file__)),
                               numpy_version=model.np.__version__,trace=trace))
            saved=W.read(path)
            trace=saved['trace']
            W.require(saved['declaration']==declaration and saved['producer']==bind(Path(__file__))
                      and trace['case_id']==name and trace['unknown']==read(old['recording'])['recording']['unknown'],
                      'Keep the saved partial readout and original failure identities.')
            tests={k:support(trace['lower_counts'],p) for k,p in pairs.items()}
            possible=[k for k,t in tests.items() if not t['excluded']]
            rows.append(dict(case_id=name,status='partial_count_support_only',original=old,checkpoint=bind(path),
                stop_before_ns=trace['stop_before_ns'],lower_counts=trace['lower_counts'],tests=tests,
                possible=possible,possible_radii_mm=sorted({math.hypot(*roster[k]) for k in possible})))
            print(name,trace['lower_counts'],possible,flush=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),
         rows=rows,original_summary=initial['summary'],positions_mm=roster,scope=cfg['scope']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep the readout under .local.')
    run(bind(args.declaration),folder)
