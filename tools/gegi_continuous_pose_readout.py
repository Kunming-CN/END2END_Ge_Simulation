"""Transfer the three-pose decision to measured continuous trigger counts."""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import closing
import math
from pathlib import Path
import sqlite3

import gegi_equal_time_location as isolated
import gegi_mixed_position_readout as model

W,read,save,bind=model.W,model.read,model.save,model.bind
KIND='gegi_continuous_pose_readout_v1'


def record(items,store,layout,live,noise_seed):
    """Emit only closed trigger contexts before the earliest missing current."""
    cards=[]
    neighbors=model.dual._strip_neighbors(layout)
    def observe(event,context):
        if context['readout_rejection_reason'] is not None:
            return
        card=model.dual._trigger_card(event,neighbors,geometry=layout)
        # Keep energy flags, guard hits and strip sets even for noncandidates.
        keys=('trigger_time_ns','rise_end_ns','x_collecting_strips','y_collecting_strips',
              'guard_contact_ids','x_sum_keV','y_sum_keV','energy_keV','flags','event_energy_flags')
        cards.append(dict(id=context['readout_trigger_id'],candidate=bool(model.selection.candidate_decision(card)[0]),
                          **{k:card[k] for k in keys}))
    adc=model.stream.StreamingReadout(noise_seed=noise_seed,on_readout_context=observe)
    ordered=sorted(items,key=lambda item:item[0])
    missing=[dict(onset_ns=t,parent=r['source_parent_identity'],group=r['original_group_id'],
                  status=r['native_status']) for t,r in ordered if t<live and not r['native_qualified']]
    stop=missing[0]['onset_ns'] if missing else live
    used=0
    for onset,row in ordered:
        if onset>=stop:
            break
        event,signals=store.read(row['event_id'],row['group_id'],with_signals=True)
        W.require(row['native_qualified'] and row['input_sha256']==event['input_event_sha256']
                  and row['source_parent_identity']==event['input_group']['source_parent_identity']
                  and model.pulse.D.terminal_contacts_complete(event),'Keep the complete current for each original group.')
        adc.advance(onset)
        adc.push(model.pulse.prepare_native(signals,layout,terminal_complete=True),onset)
        used+=1
    stats=adc.advance(stop) if missing else adc.finalize(live)
    W.require(stats['accepted_trigger_count']==len(cards) and stats['status']==('open' if missing else 'completed'),
              'Do not close a prefix with unresolved later signal.')
    return dict(status=stats['status'],committed=len(cards),count=None if missing else len(cards),
                readout=stats,cards=cards,groups_used=used,groups_after_window=sum(t>=live for t,_ in ordered),
                missing=missing,checkpoint=adc.checkpoint() if missing else None)


def transfer(fixed,counts):
    """Apply the frozen count rule without interpreting its tails as probabilities."""
    signs=[]
    for i,j in isolated.views.PAIRS:
        a,b=counts[i],counts[j]
        signs.append(None if a is None or b is None else
                     isolated.views.pair.order([a,a],[b,b],(1-fixed['confidence'])/3)['order'])
    keep=[k for k,tests in fixed['orders'].items() if all(s is None or s*c['order']!=-1
                                                       for s,c in zip(signs,tests,strict=True))]
    return dict(counts=counts,order_signs=signs,retained=keep,
                distances_mm=sorted({math.hypot(*fixed['positions_mm'][k]) for k in keep}))


def run(declaration,reference,folder):
    cfg=read(declaration)
    old=read(reference)
    protocol,fixed,_,exposures,plan=isolated.inputs(cfg['schedule'],old['native'])
    report=read(cfg['report'])
    for dep in cfg['inputs']:
        model.bound(dep)
    seeds=cfg['noise_seeds']
    W.require(cfg['kind']==KIND+'_declaration' and old['kind']==isolated.KIND
              and cfg['schedule']==old['schedule'] and old['fixed']==cfg['calibration']==protocol['fixed']
              and set(seeds)==set(exposures) and len(set(seeds.values()))==len(seeds)
              and report['identity']['readout_tail_ns']==cfg['tail_ns']
              and report['readout']['producer_sha256']==model.stream.PRODUCER_SHA256
              and not (folder/'COMPLETE.json').exists(),'Preserve all independent clocks, noise and detector settings.')
    live=protocol['exposure_seconds']*1e9+cfg['tail_ns']
    native=read(old['native'])
    file=model.bound(native['plan']).parent/'native.sqlite'
    W.require(W.sha(file)==native['artifacts']['native.sqlite'],'Use the original sealed current store.')
    folder.mkdir(parents=True,exist_ok=True)
    groups=defaultdict(list)
    for r,g in zip(native['records'],plan['groups'],strict=True):
        W.require(r['input_sha256']==g['input_sha256'] and r['source_parent_identity']==g['source_parent_identity'],
                  'Keep group identity and arrival order.')
        group=g['group']
        t=group['transport_parent_origin_absolute_ns']+group['group_origin_time_ns']
        groups[r['source_parent_identity'][0]].append((t,r))
    producer=bind(Path(__file__))
    recordings={}
    with closing(sqlite3.connect(file.as_uri()+'?mode=ro',uri=True)) as db:
        store=object.__new__(model.storage.Store)
        store.path,store.db=file,db
        for key in exposures:
            item=folder/(key+'.json')
            identity=dict(key=key,declaration=declaration,reference=reference,producer=producer)
            if not item.exists():
                value=record(groups[key],store,plan['native_channels'],live,seeds[key])
                save(item,dict(**identity,recording=value))
            row=W.read(item)
            W.require(all(row[k]==v for k,v in identity.items()),'Resume only this declared exposure.')
            rec=row['recording']
            recordings[key]=dict(record=bind(item),count=rec['count'],committed=rec['committed'],
                                 candidates=sum(c['candidate'] for c in rec['cards']),missing=rec['missing'],
                                 isolated=isolated.views.pair.interval(old['census'][key]))
            print(key,rec['status'],rec['committed'],flush=True)
    cases=[]
    for case in old['cases']:
        ids=case['views']
        result=transfer(fixed,[recordings[k]['count'] for k in ids])
        cases.append(dict(case_id=case['case_id'],example=case['example'],views=ids,**result,
                          isolated_retained=case['retained'],contains_example=case['example'] in result['retained']))
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=producer,declaration=declaration,reference=reference,
         recordings=recordings,cases=cases,live_time_ns=live,positions_mm=fixed['positions_mm'],poses=fixed['poses'],
         status='exploratory_continuous_pose_transfer',scope=cfg['scope']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--reference',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep the recordings under .local.')
    run(bind(args.declaration),bind(args.reference),folder)
