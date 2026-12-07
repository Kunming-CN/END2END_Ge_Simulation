"""Explicit resumable native collection of one already prepared photon chain.

The existing resident worker, event store, field admission and pulse qualification
own the computation. No transport, noise, ADC or density evaluation runs here.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import time

import gegi_calibration_admission as admission
import gegi_campaign_response as response
import gegi_digital_readout as digital
import gegi_event_store as storage
import gegi_physical_history_native as bridge
import scenario_workflow as W

KIND = 'gegi_ordered_photon_chain_native_v1'
PLAN_KIND = KIND+'_plan'
PREPARED_KIND = 'gegi_ordered_photon_chain_preparation_v1'
PASSIVE_PREPARED_KIND = 'gegi_declared_passive_photon_chain_preparation_v1'
PASSIVE_KIND = 'gegi_declared_passive_photon_chain_native_v1'
NATIVE_KINDS = {PREPARED_KIND: KIND, PASSIVE_PREPARED_KIND: PASSIVE_KIND}


def binding(root, path):
    return {'ref':path.relative_to(root).as_posix(),'sha256':W.sha(path)}


def bound(root, item):
    path = W.safe_path(root,item['ref'])
    W.require(W.sha(path)==item['sha256'],'A declared chain/native input changed: '+item['ref'])
    return path


def save(path, value):
    body = W.encoded(value)+b'\n'
    if path.exists():
        W.require(path.read_bytes()==body,'Preserve a different existing chain-native artifact: '+path.name)
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as stream:stream.write(body)


def _sources(root):
    modules = (admission,response,digital,storage,bridge,bridge.pulse,W)
    return {Path(module.__file__).resolve().relative_to(root).as_posix():W.sha(module.__file__) for module in modules} | {
        Path(__file__).resolve().relative_to(root).as_posix():W.sha(__file__)}


def _prepared(root, path):
    item = binding(root,path);prepared = W.read(path)
    W.require(prepared['kind'] in NATIVE_KINDS,'Collect an independently prepared active or passive/active photon chain.')
    for entry in prepared['input_bindings']:bound(root,entry)
    for ref,digest in prepared['source_sha256'].items():bound(root,{'ref':ref,'sha256':digest})
    request_path = bound(root,prepared['native_request']);request = W.read(request_path)
    W.require(prepared['native_model']=={'ref':request['model_ref'],'sha256':request['model_sha256']} and
              request['field_cache']['model_sha256']==request['model_sha256'] and
              request['numerics']['field_policy']=='reuse-only' and request['selection']['threads']==1 and
              request['response_mode']=='native_signals_only_v1',
              'Keep the actual model, reuse-only cached fields and single-worker native-signals-only request.')
    bound(root,prepared['native_model'])
    bound(root,{'ref':request['profile_ref'],'sha256':request['profile_sha256']})
    for name in admission.SHARED_NATIVE+admission.BOUNDARY_NATIVE+('Manifest.toml','Project.toml'):
        ref='simulation/'+name
        bound(root,{'ref':ref,'sha256':request['source_sha256'][ref]})
    history = prepared['history'];group = prepared['native_input']['group']
    clock = history['clock']
    W.require((clock is None and group is None and prepared['kind'] == PASSIVE_PREPARED_KIND) or
              (clock is not None and clock['interaction_offsets_ns'][-1]<=prepared['horizon_ns']),
              'The complete prepared chain must fit its declared horizon, including zero-energy vertices.')
    if group is not None:
        coordinates = bridge.coordinate_evidence({'bindings':{'geometry':prepared['geometry']}},request)
        W.require(history['native_requestable'] and prepared['native_input']['coordinate_evidence']==coordinates and
                  coordinates['status']=='verified_exact_identity' and
                  group['steps']==history['native_steps_transport_world_mm'] and
                  group['physical_history_sha256']==storage.sha(storage.encoded(history)) and
                  group['horizon_ns']==prepared['horizon_ns'],
                  'Use exactly the prepared complete group, clocks and proven geometry/native coordinates.')
    return item,prepared,request_path,request,group


def _ready(request, ready, request_sha):
    identity = admission.native_response_identity(request,field_precision_bits=ready['fields']['precision_bits'])
    W.require(ready['request_sha256']==request_sha and ready['new_field_solve'] is False and
              ready['field_cache_sha256']==identity['field_cache_sha256'] and len(ready['channels'])==34 and
              ready['fields']['drift_precision_bits']==identity['drift_precision_bits'] and
              ready['native_boundary_policy']['analytic_semiconductor_boundary']==identity['analytic_semiconductor_boundary'] and
              all(ready['source_code_sha256'].get(key)==digest for key,digest in identity['source_sha256'].items()),
              'Native readiness must retain the actual field precision, all34 channels, boundary and native producer identity.')
    return identity


def collect(root, prepared_path, output):
    """Collect once or reuse the exact saved group, including saved failures."""
    root,prepared_path,output = (Path(path).resolve() for path in (root,prepared_path,output))
    W.require(root==W.ROOT and prepared_path.is_relative_to(root) and
              output.is_relative_to(root/'.local') and output!=root/'.local',
              'Keep this explicit native calculation in the existing project-local output.')
    prepared_binding,prepared,request_path,request,group = _prepared(root,prepared_path)
    output.mkdir(parents=True,exist_ok=True)
    request_body = request_path.read_bytes();local_request = output/'native-request.json'
    if local_request.exists():
        W.require(local_request.read_bytes()==request_body,'Preserve the existing exact chain-native request.')
    else:
        with local_request.open('xb') as stream:stream.write(request_body)
    input_sha = None if group is None else storage.sha(storage.encoded(group))
    native_kind = NATIVE_KINDS[prepared['kind']]
    plan = {'kind':native_kind+'_plan','prepared':prepared_binding,'native_request':prepared['native_request'],
        'local_native_request':binding(root,local_request),'geometry':prepared['geometry'],
        'native_model':prepared['native_model'],'group':deepcopy(group),'input_sha256':input_sha,
        'physical_status':prepared['status'],'native_input_status':prepared['native_input']['status'],
        'source_sha256':_sources(root),'scope':'One unchanged prepared photon chain. Native response only; no transport, noise, ADC, density resampling or source inference.'}
    save(output/'plan.json',plan);plan_binding = binding(root,output/'plan.json')
    complete_path = output/'COMPLETE.json'
    if complete_path.exists():
        complete = W.read(complete_path)
        W.require(complete['plan']==plan_binding and complete['prepared']==prepared_binding and
                  all(W.sha(output/name)==digest for name,digest in complete['artifacts'].items()),
                  'The completed chain-native inputs or artifacts changed.')
        return complete
    worker = store = None;started = time.perf_counter();ready = identity = None
    executed = reused = False;record = None;load_seconds = 0.
    try:
        path = output/'native.sqlite'
        store = storage.Store(path,{'plan_sha256':plan_binding['sha256'],
            'request_sha256':prepared['native_request']['sha256'],'prepared_sha256':prepared_binding['sha256']},
            create=not path.exists())
        if group is not None:
            event_id,group_id = group['event_id'],group['group_id']
            reused = store.has(event_id,group_id,input_sha)
            if reused:
                W.require((output/'native-ready.json').exists(),'Saved native nodes require their original readiness identity.')
                ready = W.read(output/'native-ready.json')
                identity = _ready(request,ready,prepared['native_request']['sha256'])
            else:
                worker = response.ResidentWorker(local_request,output/'native-spool')
                loading = time.perf_counter();actual_ready = worker.start();load_seconds = time.perf_counter()-loading
                identity = _ready(request,actual_ready,prepared['native_request']['sha256'])
                if (output/'native-ready.json').exists():
                    ready = W.read(output/'native-ready.json')
                    W.require(_ready(request,ready,prepared['native_request']['sha256'])==identity and
                              ready['channels']==actual_ready['channels'],'Interrupted readiness changed its scientific identity.')
                else:
                    ready = actual_ready;save(output/'native-ready.json',ready)
                worker.process_group(group,store);executed = True
            saved,signals = store.read(event_id,group_id,with_signals=True)
            W.require(saved['input_group']==group and saved['input_event_sha256']==input_sha,
                      'The native event store must retain the exact prepared input group.')
            terminal = digital.terminal_contacts_complete(saved)
            qualified = terminal and signals is not None;qualification_error = None
            if qualified:
                try:
                    bridge.pulse.prepare_native(signals,ready['channels'],terminal_complete=True)
                except (ValueError,W.ControlError) as error:
                    qualified = False;qualification_error = str(error)
            record = {'event_id':event_id,'group_id':group_id,'input_sha256':input_sha,
                'native_status':saved['status'],'native_qualified':qualified,'terminal_contacts_complete':terminal,
                'status':'native_qualified' if qualified else 'unknown_native_response',
                'reused_saved_group':reused,'physical_status':prepared['status'],
                **({'native_error':saved['error']} if 'error' in saved else {}),
                **({'qualification_error':qualification_error} if qualification_error is not None else {})}
            W.require(list(store.keys())==[(event_id,group_id)],'Keep exactly the one declared chain group, including failures.')
        else:
            W.require(not list(store.keys()),'A nonrequestable chain must not contain fabricated native nodes.')
            record = {'status':prepared['native_input']['status'],'native_qualified':False,
                'physical_status':prepared['status'],'input_sha256':None,'event_id':None,'group_id':None,
                'reason':'No native group was prepared; physical zero/unknown/unsupported stays explicit without a waveform.'}
        W.write(output/'progress.json',{'plan':plan_binding,'prepared':prepared_binding,'record':record})
        if store.db.execute('SELECT 1 FROM completion').fetchone() is None:
            store.seal({'plan':plan_binding,'prepared':prepared_binding,'record':record})
        store.close();store = None
        if worker is not None:worker.close();worker = None
        complete = {'kind':native_kind,'status':record['status'],'prepared':prepared_binding,'plan':plan_binding,
            'record':record,'physical_status':prepared['status'],'native_input_status':prepared['native_input']['status'],
            'native_response_identity':identity,'native_channels':None if ready is None else ready['channels'],
            'native_ready':None if ready is None else binding(root,output/'native-ready.json'),
            'native_store':binding(root,path),'native_request':binding(root,local_request),
            'newly_executed_native_groups':int(executed),'reused_saved_native_groups':int(reused),
            'native_started':executed,'new_field_solve':False,'load_seconds':load_seconds,
            'elapsed_seconds':time.perf_counter()-started,'new_transport':0,'new_noise':0,'new_adc':0,
            'artifacts':{name:W.sha(output/name) for name in ('native-request.json','native-ready.json','native.sqlite','progress.json')
                         if (output/name).exists()},'scope':plan['scope']}
        save(complete_path,complete);return complete
    except BaseException as error:
        with (output/'failures.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps({'plan':plan_binding,'prepared':prepared_binding,
                'error_type':type(error).__name__,'error':str(error)},allow_nan=False)+'\n')
        raise
    finally:
        if store is not None:store.close()
        if worker is not None:worker.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('collect',))
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--prepared',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    result = collect(args.root,args.prepared,args.output)
    print(json.dumps({key:result[key] for key in ('kind','status','prepared','plan','record',
        'newly_executed_native_groups','reused_saved_native_groups','elapsed_seconds')},allow_nan=False))


if __name__=='__main__':
    main()
