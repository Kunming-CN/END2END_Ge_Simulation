"""Independent physical parents for the frozen mixed-source card comparison."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import gegi_mixed_position_readout as mixed

W,bind,read,save=mixed.W,mixed.bind,mixed.read,mixed.save
KIND='gegi_independent_mixed_cases_v1'


def inputs(declaration):
    cfg=read(declaration)
    ref=read(cfg['reference'])
    test=read(ref['declaration'])
    report=read(test['acquisition'])
    old=read(read(test['cobalt'])['declaration'])
    templates=[read(test['cesium']),read(old['reference_library'])]
    W.require(cfg['kind']==KIND+'_declaration' and ref['kind']==mixed.KIND
              and ref['producer']==bind(Path(mixed.__file__))
              and sorted(c['configured_position'] for c in cfg['cases'])==sorted(ref['positions_mm'])
              and len({c['case_id'] for c in cfg['cases']})==len(cfg['cases'])
              and len({c[k] for c in cfg['cases'] for k in ('cs_seed','co_seed','clock_seed','noise_seed')})
                  ==4*len(cfg['cases']),'Use the sealed comparison and separate physical cases.')
    for item in cfg['inputs']:
        mixed.bound(item)
    return cfg,ref,report,templates


def transport(declaration,folder):
    sys.path.insert(0,str(W.ROOT/'transport'))
    import gegi_source as source
    import gegi_parent_history_input as parents
    cfg,ref,report,templates=inputs(declaration)
    W.require(not (folder/'batch.json').exists(),'Keep the sealed independent transport.')
    blocks=[]
    for i,case in enumerate(cfg['cases']):
        times,cesium,_=mixed._clock(report,case['clock_seed'],0)
        for j,(is_cs,lib) in enumerate(zip((True,False),templates)):
            # The order inside each fresh transport stream is arrival order.
            indices=[k for k,v in enumerate(cesium) if bool(v)==is_cs]
            key=f'physical-{i+1}-'+('cs' if is_cs else 'co')
            dest=folder/key
            target=dest/'transport'
            data=lib['provenance']['transport_inputs']
            base=read(data['prepared.json'])['selection']
            pos=base['source_position_mm'] if is_cs else ref['positions_mm'][case['configured_position']]
            sel=dict(base,name=key,source_position_mm=pos,primary_count=len(indices),
                     seed=case['cs_seed' if is_cs else 'co_seed'])
            if not target.exists():
                source.prepare(sel,target,source.check(sel))
            W.require(W.read(target/'checked-plan.json')['selection']==sel
                      and W.sha(target/'geometry.gdml')==data['geometry.gdml']['sha256'],
                      'Keep the original detector and independent parent assignment.')
            if not (target/'run.json').exists():
                source.run(target)
            local=dest/'input.json'
            parents.declare(W.ROOT,target,local,library_id=key)
            records=dest/'arrivals.json'
            if not records.exists():
                meta=W.read(target/'prepared.json')
                events=[]
                n=0
                for e in source.events(target/'truth.lh5',meta):
                    W.require(n==e['event_id']==e['initial_primary_id']==e['global_decay_id']
                              and e['source_id']==sel['source'] and e['vertex']['time']==0.,
                              'Keep each physical parent and all relative group times.')
                    if e['steps']:
                        events.append(dict(ordinal=indices[n],event=e))
                    n+=1
                W.require(n==len(indices),'Keep the complete initial parent roster.')
                save(records,dict(declaration=declaration,case_id=case['case_id'],block=key,source=bind(local),
                    ordinals=indices,events=events,producer=bind(Path(__file__))))
            saved=W.read(records)
            W.require(saved['source']==bind(local) and saved['declaration']==declaration and
                      saved['ordinals']==indices,'Retain completed physical blocks and original arrival order.')
            live=sum(float(times[r['ordinal']])+g['origin_time_ns']<report['live_time_ns']
                     for r in saved['events'] for g in r['event']['pulse_groups'])
            print(key,len(indices),len(saved['events']),live,flush=True)
            blocks.append(bind(records))
    save(folder/'batch.json',dict(kind=KIND+'_batch',declaration=declaration,blocks=blocks,
                                 native_reference=cfg['native_reference'],producer=bind(Path(__file__))))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep the held-out cases in the scientific workspace.')
    transport(bind(args.declaration),folder)
