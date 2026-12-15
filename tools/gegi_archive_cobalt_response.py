"""Stream a sealed cobalt transport archive through the current cached drift model."""
from __future__ import annotations

import argparse
from contextlib import closing
import gzip
import json
from pathlib import Path
import time

import gegi_parent_history_native as parent

W,bind,bound,save=parent.W,parent.binding,parent.bound,parent.save
KIND='gegi_archive_cobalt_response_v1'


def read(item):
    return W.read(bound(item))


def prepare(declaration,folder):
    cfg=read(declaration)
    campaign=read(cfg['campaign'])
    original=read(cfg['campaign_plan'])
    ref=read(cfg['reference_library'])
    sample=read(ref['provenance']['transport_inputs']['prepared.json'])
    previous=read(cfg['reference_native'])
    response=read(previous['plan'])
    target=previous['native_response_identity']
    grid=read(cfg['matrix'])
    source=cfg['source_group']
    old=read(original['native_request'])
    expected=campaign['groups'][source]
    W.require(cfg['kind']==KIND+'_declaration' and campaign['plan_sha256']==cfg['campaign_plan']['sha256']
              and source=='co60-right' and cfg['case']==ref['library_id']
              and sample['source_id']=='co60_point_decay_v1'
              and sample['source_position_global_mm']==ref['source_position_global_mm']==grid['positions_mm'][cfg['case']]
              and target['analytic_semiconductor_boundary'] and target==response['native_response_identity']
              and old['source_sha256']['simulation/gegi_response.jl']!=target['source_sha256']['gegi_response.jl']
              and not (folder/'plan.json').exists(),'Use the current reference and independent archived transport.')
    for ref0 in cfg['inputs']:
        bound(ref0)
    offset=positive=0
    seeds={sample['seed']}
    blocks=[]
    for i,item in enumerate(cfg['blocks']):
        file=bound(item)
        done=W.read(file)
        ident=done['identity']
        batch=ident['batch']
        def artifact(name):
            path=file.parent/name
            return dict(ref=path.relative_to(W.ROOT).as_posix(),sha256=done['artifacts'][name]['sha256'])
        meta=read(artifact('transport/prepared.json'))
        manifest=read(artifact('transport/stream/manifest.json'))
        archive=artifact('transport/stream/events.jsonl.gz')
        name='transport/stream/events.jsonl'
        W.require(campaign['chunks'][str(ident['chunk_index'])]==item['sha256']
                  and batch['batch_index']==i and batch['global_initial_offset']==offset
                  and batch['radiation_seed']==meta['seed']==manifest['seed'] and meta['seed'] not in seeds
                  and manifest['events_sha256']==done['archives'][name]['original_sha256']
                  and manifest['primary_count']==meta['primary_count']==batch['primary_count']
                  and manifest['geometry_sha256']==sample['files_sha256']['geometry.gdml']==response['target_geometry']['sha256']
                  and all(meta[k]==sample[k] for k in ('source_contract','model_contract','coordinate_transform',
                      'material_tables','runtime','clock_policy','source_position_global_mm')),
                  'Keep the same cobalt source, original clocks, geometry and complete ordered blocks.')
        seeds.add(meta['seed'])
        n=meta['primary_count']
        hits=manifest['event_storage']['nonzero_primaries']
        blocks.append(dict(index=i,offset=offset,n=n,positive=hits,archive=archive,seed=meta['seed'],original=item))
        offset+=n
        positive+=hits
    W.require(offset==expected['initial_primaries'] and positive==expected['nonzero_primaries']==expected['pulse_groups'],
              'Retain the entire original exposure with one current group per positive parent.')
    folder.mkdir(exist_ok=True,parents=True)
    path=folder/'native-request.json'
    if not path.exists():
        parent.mixed.native_request(folder,offset,response_mode='native_signals_only_v1',
            event_id_policy=parent.mixed.STREAMING_EVENT_ID_POLICY,corrected_native=True,
            drift_cap_ns=(target['max_steps']-1)*target['drift_dt_ns'])
    request=W.read(path)
    actual=parent.admission.native_response_identity(request,field_precision_bits=target['field_precision_bits'])
    coordinates=parent.bridge.coordinate_evidence({'bindings':{'geometry':response['target_geometry']}},request)
    W.require(actual==target and request['selection']==dict(threads=1,primary_count=offset)
              and request['numerics']['field_policy']=='reuse-only' and request['response_mode']=='native_signals_only_v1'
              and coordinates['status']=='verified_exact_identity' and coordinates['coordinate_transform']==sample['coordinate_transform'],
              'Reproduce the current native identity with the original coordinates.')
    plan=dict(kind=KIND+'_plan',declaration=declaration,producer=bind(Path(__file__)),
              blocks=blocks,parents=offset,positive=positive,zero=offset-positive,
              native_request=bind(path),native_response_identity=target,native_channels=response['native_channels'],
              coordinate_evidence=coordinates,source_id=sample['source_id'],source_mm=sample['source_position_global_mm'])
    save(folder/'plan.json',plan)
    print(bind(folder/'plan.json'),offset,positive,flush=True)


def groups(block,plan):
    last=-1
    with gzip.open(bound(block['archive']),'rb') as stream:
        for line in stream:
            e=json.loads(line)
            local=e['event_id']
            W.require(last<local<block['n'] and e['initial_primary_id']==local and e['source_id']==plan['source_id']
                      and e['vertex']['time']==0. and len(e['pulse_groups'])==1,
                      'Preserve sparse original event IDs and one full prompt decay.')
            last=local
            e['transport_event_id']=local
            e['event_id']=block['offset']+local
            context=dict(source_library=block['original'],source_parent_identity=[block['index'],local],
                         transport_parent_origin_absolute_ns=0.,native_input_clock='parent_relative_ns')
            group,=parent.response.pulse_groups(e,plan['source_id'],context)
            yield group


def block_run(folder,plan,planref,b,worker):
    file=folder/f"block-{b['index']:03d}"
    complete=file/'COMPLETE.json'
    if complete.exists():
        result=W.read(complete)
        W.require(result['plan']==planref and result['index']==b['index'] and result['positive']==b['positive'],
                  'Resume a matching completed block.')
        bound(result['store'])
        return result
    file.mkdir(exist_ok=True)
    path=file/'native.sqlite'
    identity=dict(plan=planref,index=b['index'],archive=b['archive'])
    records=[]
    with closing(parent.storage.Store(path,identity,create=not path.exists())) as store:
        for group in groups(b,plan):
            event=worker.process_group(group,store)
            eid=group['event_id']
            gid=group['group_id']
            stored,signals=store.read(eid,gid,with_signals=True)
            digest=parent.storage.sha(parent.storage.encoded(group))
            W.require(stored['input_group']==group and stored['input_event_sha256']==event['input_event_sha256']==digest,
                      'Use exact transport inputs and retain every saved failure.')
            ok=signals is not None and parent.digital.terminal_contacts_complete(stored)
            records.append(dict(event_id=eid,group_id=gid,input_sha256=digest,native_status=stored['status'],
                                native_qualified=ok,source_parent_identity=group['source_parent_identity']))
        W.require(len(records)==b['positive'] and list(store.keys())==[(r['event_id'],r['group_id']) for r in records],
                  'Keep each original positive parent once.')
        if store.db.execute('SELECT 1 FROM completion').fetchone() is None:
            store.seal(identity)
    result=dict(plan=planref,index=b['index'],offset=b['offset'],parents=b['n'],positive=len(records),
                qualified=sum(r['native_qualified'] for r in records),store=bind(path),records=records)
    save(complete,result)
    return result


def collect(folder):
    planref=bind(folder/'plan.json')
    plan=read(planref)
    cfg=read(plan['declaration'])
    for item in cfg['inputs']:
        bound(item)
    W.require(plan['producer']==bind(Path(__file__)) and not (folder/'COMPLETE.json').exists(),
              'Use the same in-progress archive collection.')
    request=read(plan['native_request'])
    worker=parent.response.ResidentWorker(bound(plan['native_request']),folder/'native-spool')
    started=time.perf_counter()
    blocks=[]
    qualified=completed=0
    try:
        ready=worker.start()
        actual=parent.admission.native_response_identity(request,field_precision_bits=ready['fields']['precision_bits'])
        W.require(actual==plan['native_response_identity'] and ready['new_field_solve'] is False
                  and ready['channels']==plan['native_channels'] and ready['field_cache_sha256']==actual['field_cache_sha256'],
                  'Keep the original detector, wiring and cached fields.')
        if not (folder/'native-ready.json').exists():
            save(folder/'native-ready.json',ready)
        print('ready',time.perf_counter()-started,flush=True)
        for b in plan['blocks']:
            if (folder/'STOP').exists():
                return
            result=block_run(folder,plan,planref,b,worker)
            blocks.append(bind(folder/f"block-{b['index']:03d}"/'COMPLETE.json'))
            qualified+=result['qualified']
            completed+=result['positive']
            print('block',b['index'],'groups',completed,'qualified',qualified,'seconds',time.perf_counter()-started,flush=True)
    except Exception as error:
        with (folder/'failures.jsonl').open('a',encoding='utf8') as log:
            log.write(json.dumps(dict(plan=planref,completed_blocks=len(blocks),error=str(error)))+'\n')
        raise
    finally:
        worker.close()
    W.require(completed==plan['positive'],'Keep all native groups including unknowns.')
    save(folder/'COMPLETE.json',dict(kind=KIND,plan=planref,blocks=blocks,positive=completed,
         qualified=qualified,unknown=completed-qualified,new_field_solve=False,status='archive_native_complete'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['prepare','collect'])
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--declaration',type=Path)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep original records under .local.')
    if args.stage=='prepare':
        prepare(bind(args.declaration),folder)
    else:
        collect(folder)
