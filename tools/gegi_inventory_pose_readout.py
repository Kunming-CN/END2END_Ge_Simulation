"""Combine initial Ba137m with each frozen Cs137 and Co60 recording."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from pathlib import Path

import gegi_mixed_pose_readout as mixed

W,bind,read,save=mixed.W,mixed.bind,mixed.read,mixed.save
KIND='gegi_inventory_pose_readout_v1'


def run(schedule,completion,folder):
    data=read(schedule)
    cfg=read(data['declaration'])
    empty=read(cfg['empty'])
    cs_clock=read(empty['schedule'])
    pure=read(empty['prior'])
    setup=read(pure['declaration'])
    fixed=read(setup['calibration'])
    co_clock=read(setup['schedule'])
    co=read(read(pure['reference'])['native'])
    cs=read(empty['native'])
    ba=read(completion)
    plan=read(ba['plan'])
    live=data['live_time_ns']
    for dep in cfg['inputs']:
        mixed.model.bound(dep)
    W.require(plan['initial_pose_inventory'] and read(plan['library'])['schedule']==schedule
              and live==empty['live_time_ns']==plan['live_time_ns']
              and ba['native_response_identity']==co['native_response_identity']==cs['native_response_identity']
              and sorted(v['view'] for v in data['views'].values())==sorted(empty['recordings'])
              and not (folder/'COMPLETE.json').exists(),'Keep the original readout and independent views.')
    producer=bind(Path(__file__))
    folder.mkdir(parents=True,exist_ok=True)
    records={}
    with ExitStack() as stack:
        stores=mixed.Currents()
        cobalt=stores.attach(stack,'Co60',co,read(co['plan']),{r['id']:r for r in co_clock['exposures']})
        cesium=stores.attach(stack,'Cs137',cs,read(cs['plan']),{r['id']:r for r in cs_clock['exposures']})
        inventory=stores.attach(stack,'Ba137m',ba,plan,data['views'])
        for name,view in data['views'].items():
            key=view['view']
            old=empty['recordings'][key]
            previous=read(old['record'])['recording']
            added=inventory[name]
            W.require(old['cesium_block']==view['cs_id'] and len(added)==plan['census'][name]['in_window'],
                      'Keep all groups in their original exposure.')
            end=min([live]+[r['onset_ns'] for r in previous['missing']])
            changed=any(t<end for t,_ in added)
            if changed:
                path=folder/(key+'.json')
                identity=dict(key=key,schedule=schedule,native=completion,prior=old['record'],producer=producer)
                if not path.exists():
                    items=cobalt[key]+cesium[view['cs_id']]+added
                    rec=mixed.continuous.record(items,stores,plan['native_channels'],live,setup['noise_seeds'][key])
                    save(path,dict(**identity,recording=rec))
                row=W.read(path)
                W.require(all(row[k]==v for k,v in identity.items()),'Resume the original inventory exposure.')
                binding=bind(path)
                rec=row['recording']
            else:
                binding=old['record']
                rec=previous
            records[key]=dict(record=binding,prior=old['record'],inventory=name,in_window=len(added),
                reused=not changed,prior_count=old['count'],count=rec['count'],committed=rec['committed'],
                candidates=sum(c['candidate'] for c in rec['cards']),status=rec['status'],missing=rec['missing'])
            print(key,len(added),rec['status'],rec['committed'],flush=True)
    cases=[]
    for before in empty['cases']:
        counts=[records[k]['count'] for k in before['views']]
        result=(mixed.continuous.transfer(fixed,counts) if counts!=before['counts'] else
                {k:before[k] for k in ('counts','order_signs','retained','distances_mm')})
        cases.append(dict(case_id=before['case_id'],example=before['example'],views=before['views'],**result,
                          prior_retained=before['retained'],contains_example=before['example'] in result['retained']))
    summary={k:sum(r[k] for r in plan['census'].values()) for k in
             ('deaths','zeros','positive','in_window','after_window')}
    closed=[r for r in records.values() if r['count'] is not None]
    summary.update(closed=len(closed),reused=sum(r['reused'] for r in records.values()),
                   closed_triggers=sum(r['count'] for r in closed),closed_candidates=sum(r['candidates'] for r in closed))
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=producer,schedule=schedule,native=completion,
         prior=cfg['empty'],recordings=records,cases=cases,summary=summary,live_time_ns=live,
         positions_mm=empty['positions_mm'],poses=empty['poses'],cesium_world_mm=empty['cesium_world_mm'],
         scope=cfg['scope'],status='inventory_view_response_only'))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--schedule',type=Path,required=True)
    parser.add_argument('--native',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep recordings under .local.')
    run(bind(args.schedule),bind(args.native),folder)
