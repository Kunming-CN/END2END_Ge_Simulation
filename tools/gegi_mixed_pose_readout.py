"""Combine independent Cs137 emission clocks with recorded Co60 source views."""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import ExitStack, closing
from pathlib import Path
import sqlite3

import gegi_continuous_pose_readout as continuous

model=continuous.model
W,bind,read,save=continuous.W,continuous.bind,continuous.read,continuous.save
KIND='gegi_mixed_pose_readout_v1'


class Currents:
    """Keep the two native stores separate even when their local IDs overlap."""
    def __init__(self):
        self.stores={}

    def attach(self,stack,isotope,done,plan,clocks):
        groups=defaultdict(list)
        if done['records']:
            file=model.bound(done['plan']).parent/'native.sqlite'
            W.require(W.sha(file)==done['artifacts']['native.sqlite'],'Use sealed response currents.')
            store=object.__new__(model.storage.Store)
            store.path=file
            store.db=stack.enter_context(closing(sqlite3.connect(file.as_uri()+'?mode=ro',uri=True)))
            self.stores[isotope]=store
        for row,item in zip(done['records'],plan['groups'],strict=True):
            name,index=row['source_parent_identity']
            group=item['group']
            W.require(row['input_sha256']==item['input_sha256']
                      and row['source_parent_identity']==item['source_parent_identity']
                      and group['transport_parent_origin_absolute_ns']==clocks[name]['births_ns'][index],
                      'Retain each original decay and its internal delay.')
            onset=group['transport_parent_origin_absolute_ns']+group['group_origin_time_ns']
            groups[name].append((onset,dict(row,event_id=(isotope,row['event_id']))))
        return groups

    def read(self,key,group_id,*,with_signals):
        isotope,event_id=key
        return self.stores[isotope].read(event_id,group_id,with_signals=with_signals)


def run(schedule,completion,folder):
    clock=read(schedule)
    cfg=read(clock['declaration'])
    prior=read(cfg['continuous'])
    cold=read(prior['declaration'])
    fixed=read(cold['calibration'])
    isolated=read(prior['reference'])
    old=read(isolated['native'])
    base=read(old['plan'])
    new=read(completion)
    plan=read(new['plan'])
    live=prior['live_time_ns']
    co={r['id']:r for r in read(cold['schedule'])['exposures']}
    cs={r['id']:r for r in clock['exposures']}
    for item in cfg['inputs']:
        model.bound(item)
    W.require(clock['kind']=='gegi_cesium_pose_exposure_v1_schedule' and plan['cesium_pose_batch']
              and read(plan['library'])['declaration']==schedule and prior['kind']==continuous.KIND
              and prior['producer']==bind(Path(continuous.__file__))
              and clock['live_time_ns']==plan['live_time_ns']==live
              and base['native_channels']==plan['native_channels']
              and old['native_response_identity']==new['native_response_identity']
              and sorted(r['view'] for r in cs.values())==sorted(co)==sorted(prior['recordings'])
              and sum(r['n'] for r in cs.values())==plan['initial_parent_count']
              and not (folder/'COMPLETE.json').exists(),'Preserve the continuous detector, clocks and poses.')
    folder.mkdir(parents=True,exist_ok=True)
    producer=bind(Path(__file__))
    records={}
    with ExitStack() as stack:
        stores=Currents()
        cobalt=stores.attach(stack,'Co60',old,base,co)
        cesium=stores.attach(stack,'Cs137',new,plan,cs)
        for label,view in cs.items():
            key=view['view']
            previous=prior['recordings'][key]
            original=read(previous['record'])['recording']
            extra=cesium[label]
            W.require(view['pose']==co[key]['pose'] and view['case_id']==co[key]['case_id']
                      and len(extra)==(plan['census'][label]['in_window'] if view['n'] else 0)
                      and all(t<live for t,_ in extra),'Preserve the view and every eligible group.')
            end=min([live]+[x['onset_ns'] for x in original['missing']])
            changed=any(t<end for t,_ in extra)
            if changed:
                path=folder/(key+'.json')
                identity=dict(key=key,schedule=schedule,native=completion,prior=previous['record'],producer=producer)
                if not path.exists():
                    rec=continuous.record(cobalt[key]+extra,stores,plan['native_channels'],live,cold['noise_seeds'][key])
                    save(path,dict(**identity,recording=rec))
                row=W.read(path)
                W.require(all(row[k]==v for k,v in identity.items()),'Resume only the original superposition.')
                binding=bind(path)
                rec=row['recording']
            else:
                binding=previous['record']
                rec=original
            records[key]=dict(record=binding,prior=previous['record'],cesium_block=label,
                 cesium_in_window=len(extra),reused=not changed,count=rec['count'],committed=rec['committed'],
                 candidates=sum(c['candidate'] for c in rec['cards']),status=rec['status'],missing=rec['missing'],
                 prior_count=previous['count'],prior_committed=previous['committed'])
            print(key,len(extra),'mixed' if changed else 'reused',rec['status'],rec['committed'],flush=True)
    cases=[]
    for before in prior['cases']:
        ids=before['views']
        counts=[records[k]['count'] for k in ids]
        if counts==before['counts']:
            result={k:before[k] for k in ('counts','order_signs','retained','distances_mm')}
        else:
            result=continuous.transfer(fixed,counts)
        cases.append(dict(case_id=before['case_id'],example=before['example'],views=ids,**result,
                          prior_retained=before['retained'],contains_example=before['example'] in result['retained']))
    summary={k:sum(v[k] for v in plan['census'].values()) for k in
             ('initial_source_parents','zero_deposit_parents','nonzero_deposit_parents',
              'original_drift_groups','in_window','after_window')}
    summary.update(reused=sum(r['reused'] for r in records.values()),
                   recalculated=sum(not r['reused'] for r in records.values()),
                   closed=sum(r['count'] is not None for r in records.values()),
                   closed_triggers=sum(r['count'] for r in records.values() if r['count'] is not None))
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=producer,schedule=schedule,native=completion,
         prior=cfg['continuous'],recordings=records,cases=cases,summary=summary,live_time_ns=live,
         positions_mm=fixed['positions_mm'],poses=fixed['poses'],cesium_world_mm=cfg['source_world_mm'],
         scope=cfg['scope'],status='mixed_view_response_only'))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--schedule',type=Path,required=True)
    parser.add_argument('--native',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep acquisition records under .local.')
    run(bind(args.schedule),bind(args.native),folder)
