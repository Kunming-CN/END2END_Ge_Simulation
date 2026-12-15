"""Continuous spectra of independent cobalt libraries in measured background views."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from pathlib import Path

import numpy as np

import gegi_mixed_pose_readout as mixed

W,read,bind,save=mixed.W,mixed.read,mixed.bind,mixed.save
KIND='gegi_continuous_spectra_v1'


def sources(declaration):
    cfg=read(declaration)
    inventory=read(cfg['inventory'])
    clock=read(inventory['schedule'])
    empty=read(inventory['prior'])
    cobalt=read(empty['prior'])
    protocol=read(cobalt['declaration'])
    fixed=read(cfg['fixed'])
    for item in cfg['inputs']:
        mixed.model.bound(item)
    W.require(cfg['kind']==KIND+'_declaration' and cfg['report']==protocol['report']
              and cfg['fixed']==protocol['calibration'] and empty['summary']['in_window']==0
              and clock['live_time_ns']==clock['exposure_ns']+protocol['tail_ns']
              and sorted(cfg['seeds'])==sorted(inventory['recordings'])==sorted(protocol['noise_seeds'])
              and len(set(cfg['seeds'].values()))==len(cfg['seeds'])
              and read(cfg['report'])['readout']['producer_sha256']==mixed.model.stream.PRODUCER_SHA256,
              'Keep the original clock, readout, geometry and no active new-cesium groups.')
    return cfg,inventory,clock,protocol,fixed


def calibration(stack,stores,fixed,ba,layout):
    """Use only the original calibration half. Shift its relative pulse times once."""
    cfg=read(fixed['declaration'])
    cobalt=read(cfg['cobalt'])
    refs=[cfg['reference_native'],cobalt['native'],fixed['native']]
    banks={key:[] for key in fixed['calibration']}
    for i,ref in enumerate(refs):
        done=read(ref)
        plan=read(done['plan'])
        W.require(done['native_response_identity']==ba['native_response_identity']
                  and plan['native_channels']==layout,'Require the same electrodes and drift model.')
        origins={k:{'births_ns':[0.]*(v['n']+fixed['evaluation'][k]['n'])}
                 for k,v in fixed['calibration'].items()}
        groups=stores.attach(stack,'co-'+str(i),done,plan,origins)
        for key,items in groups.items():
            n=fixed['calibration'][key]['n']
            banks[key].extend((t,r) for t,r in items if r['source_parent_identity'][1]<n)
    W.require(all(len(rows)==fixed['calibration'][k]['positive']
                  and all(r['native_qualified'] for _,r in rows) for k,rows in banks.items()),
              'Include the complete frozen cobalt calibration.')
    return banks


def run(declaration,folder):
    cfg,study,clock,protocol,fixed=sources(declaration)
    pure=read(read(study['prior'])['prior'])
    ba=read(study['native'])
    plan=read(ba['plan'])
    live=clock['live_time_ns']
    layout=plan['native_channels']
    producer=bind(Path(__file__))
    folder.mkdir(parents=True,exist_ok=True)
    W.require(not (folder/'COMPLETE.json').exists(),'Keep the completed calibration.')
    n,={c['n'] for c in fixed['calibration'].values()}
    schedule=folder/'schedule.json'
    if not schedule.exists():
        births={}
        for view,seed in cfg['seeds'].items():
            rng=np.random.Generator(np.random.PCG64(seed))
            births[view]=np.sort(rng.uniform(0.,clock['exposure_ns'],n)).tolist()
        save(schedule,dict(declaration=declaration,n=n,births_ns=births,numpy_version=np.__version__))
    sampled=W.read(schedule)
    W.require(sampled['declaration']==declaration and sampled['n']==n,'Resume these calibration clocks.')
    schedule_ref=bind(schedule)
    records={}
    with ExitStack() as stack:
        stores=mixed.Currents()
        background=stores.attach(stack,'Ba137m',ba,plan,clock['views'])
        banks=calibration(stack,stores,fixed,ba,layout)
        for case in study['cases']:
            for j,key in enumerate(case['views']):
                view=study['recordings'][key]
                noise=protocol['noise_seeds'][key]
                times=sampled['births_ns'][key]
                base=background[view['inventory']]
                stop=min([live]+[t for t,r in base if not r['native_qualified']])
                original=read(pure['recordings'][key]['record'])['recording']
                background_only=original['count'] is not None and original['groups_used']==0
                records[key]={}
                for pos,ids in fixed['roster'].items():
                    block=ids[j]
                    signals=[(times[r['source_parent_identity'][1]]+t,r) for t,r in banks[block]]
                    active=any(t<stop for t,_ in signals)
                    if not active and background_only:
                        records[key][pos]=dict(record=view['record'],block=block,status=view['status'],
                            committed=view['committed'],count=view['count'],cobalt_groups=len(signals),cobalt_before_stop=0)
                        continue
                    # Templates with no cobalt current before censoring share
                    # a single Ba-only trace for the given clock and noise.
                    name=block if active else 'background'
                    path=folder/(key+'-'+name+'.json')
                    identity=dict(schedule=schedule_ref,producer=producer,key=key,block=name,noise_seed=noise)
                    if not path.exists():
                        rec=mixed.continuous.record(base+(signals if active else []),stores,layout,live,noise)
                        save(path,dict(**identity,recording=rec))
                    value=W.read(path)
                    W.require(all(value[k]==v for k,v in identity.items()),'Keep the original template.')
                    rec=value['recording']
                    records[key][pos]=dict(record=bind(path),block=block,status=rec['status'],
                        committed=rec['committed'],count=rec['count'],cobalt_groups=len(signals),
                        cobalt_before_stop=sum(t<stop for t,_ in signals))
                print(key,[r['committed'] for r in records[key].values()],flush=True)
    save(folder/'COMPLETE.json',dict(kind=KIND+'_calibration',declaration=declaration,schedule=schedule_ref,
         producer=producer,records=records,scope=cfg['scope']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep continuous spectra under .local.')
    run(bind(args.declaration),folder)
