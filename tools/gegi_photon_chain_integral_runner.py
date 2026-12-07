"""Explicit shared-native and conditional-ADC execution for one fixed stratum.

Windows collect imports only the existing NumPy/native stack. SciPy-dependent
ADC likelihood and posterior noise run only in the explicit score stage.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from contextlib import closing
import json
import math
import os
from pathlib import Path
import secrets
import signal
import sqlite3
import threading
import time

import numpy as np

import gegi_calibration_admission as admission
import gegi_campaign_response as native
import gegi_digital_readout as digital
import gegi_event_store as storage
import gegi_pulse_stream as pulse
import scenario_workflow as W

KIND='gegi_photon_chain_integral_execution_v1'
PREPARATION_KIND='gegi_fixed_stratum_photon_chain_proposal_preparation_v1'
ATOM_PREPARATION_KIND='gegi_complete_atom_photon_chain_proposal_preparation_v1'
RESPONSE_KIND='gegi_declared_photon_chain_response_v1'


def binding(root,path):return {'ref':path.relative_to(root).as_posix(),'sha256':W.sha(path)}


def bound(root,item):
    path=W.safe_path(root,item['ref'])
    W.require(path.is_file() and W.sha(path)==item['sha256'],'A fixed-stratum execution input changed: '+item['ref'])
    return path


def read(root,item):return W.read(bound(root,item))


def save(path,value):
    if path.exists():W.require(W.read(path)==value,'Preserve a different saved scientific step: '+path.name)
    else:W.write(path,value,fresh=True)


def save_npz(path,metadata,**arrays):
    W.require(not path.exists(),'Preserve the saved scientific arrays: '+path.name)
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.pending-'+secrets.token_hex(12))
    with temporary.open('xb') as stream:
        np.savez_compressed(stream,metadata_utf8=np.frombuffer(W.encoded(metadata),dtype=np.uint8),**arrays)
        stream.flush();os.fsync(stream.fileno())
    os.rename(temporary,path)


def _array_sha(value):return storage.sha(np.asarray(value,dtype='<f8',order='C'))


def sources(root):
    result={Path(module.__file__).resolve().relative_to(root).as_posix():W.sha(module.__file__)
            for module in (admission,native,digital,storage,pulse,W)}
    for name in ('gegi_photon_chain_integral_runner.py','gegi_photon_chain_integral.py','gegi_photon_chain_adc.py',
                 'gegi_photon_chain_response.py','gegi_known_history_context.py','gegi_candidate_adc_window.py',
                 'gegi_adc_measurement_kernel.py','gegi_conditional_adc_selector.py','gegi_full_context_selection_mass.py',
                 'gegi_physical_history_native.py','gegi_paired_log_moments.py','gegi_candidate_latent_integral.py',
                 'gegi_candidate_storage.py','gegi_exposure_stream.py'):
        result['tools/'+name]=W.sha(root/'tools'/name)
    return result


def _preparation(root,item):
    prepared=read(root,item)
    complete_atoms=prepared['kind']==ATOM_PREPARATION_KIND
    W.require((prepared['kind']==PREPARATION_KIND and prepared['status'] in
              ('prepared_fixed_stratum_samples','unavailable_proposal_no_samples')) or
              (complete_atoms and prepared['status'] in
               ('prepared_complete_atom_samples','unavailable_complete_atom_proposal_no_samples')),
              'Use a sealed fixed-stratum preparation, including an explicit unavailable proposal.')
    atom_uniforms=None
    if complete_atoms and prepared['retained_sample_count']:
        atom_uniforms=read(root,prepared['atom_uniforms'])
        uniform_source_plan=prepared.get('atom_uniform_source_plan',prepared['plan'])
        uniform_plan=read(root,uniform_source_plan)
        if uniform_source_plan!=prepared['plan']:
            preparation_plan=read(root,prepared['plan']);source_item=prepared['saved_atom_preparation']
            source_preparation=read(root,source_item);bound(root,source_preparation['plan'])
            W.require(preparation_plan['configuration']['saved_atom_preparation']==source_item and
                      preparation_plan['saved_atom_preparation']==source_item and
                      preparation_plan['atom_uniform_source_plan']==uniform_source_plan and
                      source_preparation['kind']==ATOM_PREPARATION_KIND and
                      source_preparation['atom_uniforms']==prepared['atom_uniforms'] and
                      source_preparation.get('atom_uniform_source_plan',source_preparation['plan'])==uniform_source_plan and
                      all(item in preparation_plan['input_bindings'] for item in
                          (source_item,source_preparation['plan'],uniform_source_plan,prepared['atom_uniforms'])),
                      'Authenticate the original atom-uniform plan through the actual saved preparation, not an unbound plan label.')
        bound(root,prepared['continuous_proposal_samples']);bound(root,prepared['proposal_samples'])
        W.require(prepared['proposal_seed']==prepared['seed'] and prepared['atom_seed']!=prepared['seed'] and
                  uniform_plan['kind']==ATOM_PREPARATION_KIND+'_plan' and
                  uniform_plan['configuration']['atom_seed']==atom_uniforms['seed']==prepared['atom_seed'] and
                  uniform_plan['configuration']['draw_count']==prepared['original_stratum_denominator'] and
                  atom_uniforms['plan']==uniform_source_plan and
                  atom_uniforms['declared_samples']==prepared['original_stratum_denominator'],
                  'Keep the complete independently declared atom stream and original continuous proposal seed.')
    records=[]
    for spec in prepared['records']:
        record=read(root,spec['record'])
        W.require(record['sample_index']==spec['sample_index']==len(records) and
                  record['seed']==prepared['seed'] and record['plan']==prepared['plan'] and
                  record['proposal_samples']==prepared['proposal_samples'] and record['stratum']==prepared['stratum'],
                  'Keep all original fixed-stratum indices, seeds, source/atom identities and raw weights.')
        if complete_atoms:
            atom=read(root,record['atom_proposal_binding']);selected=atom['result'];index=record['sample_index']
            W.require(record['kind']==ATOM_PREPARATION_KIND+'_sample' and record['target_family']==prepared['target_family'] and
                      record['atom_seed']==prepared['atom_seed'] and record['atom_uniforms']==prepared['atom_uniforms'] and
                      record['atom_uniform']==atom_uniforms['uniforms'][index] and
                      record['atom_proposal_binding']==spec['atom_proposal'] and
                      atom['bindings']=={'plan':prepared['plan'],'proposal_samples':prepared['proposal_samples'],
                        'sample_id':record['sample_id'],'sample_index':index,'atom_seed':prepared['atom_seed'],
                        'uniform':record['atom_uniform']} and
                      selected['status']==record['atom_proposal_status'] and
                      selected['selected_identity']==record['selected_atom_identity'] and
                      selected['q_atom']==record['q_atom'] and selected['logq_atom']==record['logq_atom'],
                      'Bind this actual complete-roster selection and uniform; never substitute the old fixed reference atom or old physical-zero result.')
        records.append(record)
    W.require(len(records)==prepared['retained_sample_count'] and
              (len(records)==prepared['declared_draw_count'] or prepared['status'] in
               ('unavailable_proposal_no_samples','unavailable_complete_atom_proposal_no_samples')),
              'No zero, native-unknown or numerical-unknown preparation row may be dropped.')
    return prepared,records


def prepare(root,declaration_path,output):
    import gegi_photon_chain_adc as adc
    import gegi_physical_history_native as bridge
    root,declaration_path,output=(Path(path).resolve() for path in (root,declaration_path,output))
    W.require(root==W.ROOT and declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local') and
              output!=root/'.local' and (not output.exists() or not any(output.iterdir())),
              'Declare a new project-local execution; preserve old science and partial outputs.')
    item=binding(root,declaration_path);decl=W.read(declaration_path)
    W.require(decl.get('kind')==KIND+'_declaration' and
              all(type(decl[key]) is dict and set(decl[key])=={'ref','sha256'} for key in
                  ('preparation_result','full_context_prepared')) and
              type(decl['original_trigger_id']) is int and decl['original_trigger_id']>0 and
              len(decl['onset_support_ns'])==2 and
              all(type(value) in (int,float) and math.isfinite(value) for value in decl['onset_support_ns']) and
              decl['onset_support_ns'][0]<decl['onset_support_ns'][1],
              'Declare this execution with exact source/ADC bindings, original ID and original finite pre-frame support.')
    prepared,records=_preparation(root,decl['preparation_result']);n=prepared['original_stratum_denominator']
    W.require(type(n) is int and n>0 and n==prepared['declared_draw_count'],
              'Keep the denominator from the authenticated original preparation, never a repeated caller count.')
    seeds=decl['noise_seeds'];m=decl['noise_draws_per_history']
    W.require(type(m) is int and m>0 and type(decl['noise_batch_size']) is int and decl['noise_batch_size']>0 and
              type(seeds) is list and len(seeds)==n and len(set(seeds))==n and
              all(type(seed) is int and 0<=seed<2**64 and seed!=prepared['seed'] for seed in seeds),
              'Fix one independent uint64 conditional-noise stream per original index and its full positive M/batch size.')
    if prepared['kind']==ATOM_PREPARATION_KIND:
        W.require(prepared['atom_seed'] not in seeds,
                  'The new conditional-noise streams must differ from both the original continuous and atom-proposal streams.')
    orders=decl['quadrature_orders'];tol=decl['quadrature_log_tolerance']
    W.require(len(orders)>=2 and all(type(value) is int and value>0 for value in orders) and
              all(b>a for a,b in zip(orders,orders[1:])) and type(tol) in (int,float) and math.isfinite(tol) and tol>0,
              'Explicitly declare the increasing quadrature orders and positive log tolerance.')
    if prepared['original_trigger_id'] is not None:
        W.require(prepared['original_trigger_id']==decl['original_trigger_id'],'Keep the original fixed-stratum ADC ID.')
    files={item['ref']:item,decl['preparation_result']['ref']:decl['preparation_result']}
    observation=metadata=codes=times=adc_contract=None
    if records:
        observation,metadata,codes,times=adc._observation(root,decl,files)
        pre=observation['pre_indices'];step=digital._LSB_V
        adc_contract={'observed_codes_sha256':storage.sha(np.asarray(codes,dtype='<i2',order='C')),
        'sample_times_ns_sha256':_array_sha(times),'trigger_time_ns':observation['trigger_time_ns'],
        'onset_support_ns':deepcopy(decl['onset_support_ns']),'pre_signal_indices':pre,
        'pre_mean_coordinate_indices':pre[:2],'pre_mean_coordinate_times_ns':times[pre[:2]].tolist(),
        'pole_taus_ns':[float(digital._TAU),float(digital._BANDWIDTH_TAU)],
        'noise_sigma_V':digital._PROFILE['optional_noise_rms_V'],'lsb_V':step,
            'conditioned_codes':34*len(pre),'predicted_codes':int(codes.size-34*len(pre))}
    design={'original_trigger_id':decl['original_trigger_id'],'anchor_index':None if observation is None else observation['anchor_index'],
        'draw_count_per_history':m,'noise_seeds':deepcopy(seeds),'original_adc_contract':adc_contract,
        'native_response_identity':None if observation is None else observation['native_response_identity'],
        'native_channels':None if observation is None else observation['native_channels']}
    execution_status='unavailable_preparation_no_samples' if not records else 'prepared_not_executed'
    request_binding=coordinates=None;groups=[]
    if records:
        preparation_plan=read(root,prepared['plan']);configuration=preparation_plan['configuration']
        request_binding=configuration['native_request'];request=read(root,request_binding)
        reference=read(root,observation['native_plan'])
        W.require(configuration['geometry']==reference['physical_inputs']['geometry'] and
                  request['event_id_policy']=='streaming_transport_driver_v1' and
                  request['response_mode']=='native_signals_only_v1' and request['selection']['threads']==1 and
                  request['numerics']['field_policy']=='reuse-only' and
                  admission.native_response_identity(request,field_precision_bits=observation['native_response_identity']['field_precision_bits'])==
                      observation['native_response_identity'],
                  'Keep the actual geometry, all34 native identity and one reuse-only streaming worker; no count ceiling or new field solve.')
        coordinates=bridge.coordinate_evidence({'bindings':{'geometry':configuration['geometry']}},request)
        for spec,record in zip(prepared['records'],records,strict=True):
            W.require(record['native_request']==request_binding and record['geometry']==configuration['geometry'],
                      'Every sample must retain the same bound actual request and detector geometry.')
            group=record['native_input']['group']
            if group is not None:
                W.require(record['importance']['weight_status']=='known_positive' and group['event_id']==record['sample_index'] and
                          group['group_id']==record['native_group_id'] and
                          group['steps']==record['history']['native_steps_transport_world_mm'] and
                          group['physical_history_sha256']==storage.sha(storage.encoded(record['history'])) and
                          record['native_input']['coordinate_evidence']==coordinates,
                          'Prepare exactly the full original positive chain group; keep zero/unknown gaps in original indices.')
                groups.append({'sample_index':record['sample_index'],'source_record':spec['record'],
                    'input_sha256':storage.sha(storage.encoded(group)),'group':deepcopy(group)})
            files[spec['record']['ref']]=spec['record']
        files[request_binding['ref']]=request_binding
        files[configuration['geometry']['ref']]=configuration['geometry']
    output.mkdir(parents=True,exist_ok=True)
    observation_binding=None
    if observation is not None:
        save_npz(output/'observation.npz',{'observation_identity':observation},codes=codes,times_ns=times,
                 context_metadata_utf8=np.frombuffer(W.encoded(metadata),dtype=np.uint8))
        observation_binding=binding(root,output/'observation.npz')
    local_request=None
    if request_binding is not None:
        with (output/'native-request.json').open('xb') as stream:stream.write(bound(root,request_binding).read_bytes())
        local_request=binding(root,output/'native-request.json')
    plan={'kind':KIND+'_plan','status':execution_status,'declaration':item,'configuration':deepcopy(decl),
        'preparation_result':deepcopy(decl['preparation_result']),'declared_draw_count':n,
        'retained_sample_count':len(records),'preparation_status':prepared['status'],
        'unavailable_reason':prepared.get('model_reason'),'observation_identity':observation,
        'observation':observation_binding,'selection_design':design,'groups':groups,
        'native_request':local_request,'original_native_request':request_binding,'coordinate_evidence':coordinates,
        'native_response_identity':design['native_response_identity'],'native_channels':design['native_channels'],
        'input_bindings':list(files.values()),'source_sha256':sources(root),
        'scope':'One explicitly declared fixed-stratum raw physical target/q integral with the original conditional ADC/pre measure and fixed-anchor selection. No self-normalization, old selection reuse, source posterior or full-source claim.'}
    if prepared['kind']==ATOM_PREPARATION_KIND:
        plan.update(preparation_kind=ATOM_PREPARATION_KIND,target_family=deepcopy(prepared['target_family']),
            atom_measure=prepared['atom_measure'],atom_seed=prepared['atom_seed'],
            scope='One complete-current-original-atom counting family with actual joint q_cont*q_atom, original conditional ADC/pre target and fresh fixed-anchor conditional noise. Reference fixed-atom zero/response/selection evidence is not reused; this is not a full source or N/order mixture.')
    W.require(binding(root,declaration_path)==item,'The execution declaration changed during preparation.')
    save(output/'plan.json',plan)
    return {'kind':KIND,'status':execution_status,'plan':binding(root,output/'plan.json'),
        'declared_draw_count':n,'retained_sample_count':len(records),'native_groups':len(groups),'new_science':0}


def checked(root,output):
    W.require(root==W.ROOT and output.is_relative_to(root/'.local') and output!=root/'.local','Use this existing local execution.')
    plan=W.read(output/'plan.json');W.require(plan['kind']==KIND+'_plan','Use the fixed-stratum integral execution plan.')
    for item in plan['input_bindings']:bound(root,item)
    if plan['observation'] is not None:bound(root,plan['observation'])
    for ref,digest in plan['source_sha256'].items():bound(root,{'ref':ref,'sha256':digest})
    return plan,binding(root,output/'plan.json')


def _stop(root,output,item,resume):
    marker=output/'STOP.json'
    if marker.exists():
        W.require(W.read(marker)['plan']==item,'The stop marker belongs to another execution.')
        if resume:marker.unlink()
    return marker


def request_stop(root,output):
    root,output=Path(root).resolve(),Path(output).resolve();_,item=checked(root,output)
    save(output/'STOP.json',{'kind':KIND+'_stop','plan':item})
    return {'kind':KIND,'status':'stop_requested','plan':item}


def _ready(plan,request,ready):
    actual=admission.native_response_identity(request,field_precision_bits=ready['fields']['precision_bits'])
    W.require(actual==plan['native_response_identity'] and ready['channels']==plan['native_channels'] and
              ready['request_sha256']==plan['native_request']['sha256'] and ready['new_field_solve'] is False and
              ready['field_cache_sha256']==actual['field_cache_sha256'] and
              ready['fields']['drift_precision_bits']==actual['drift_precision_bits'] and
              ready['native_boundary_policy']['analytic_semiconductor_boundary']==actual['analytic_semiconductor_boundary'] and
              all(ready['source_code_sha256'].get(key)==digest for key,digest in actual['source_sha256'].items()),
              'The shared worker must retain the exact actual model/field/arithmetic and all34 channels.')
    return actual


def collect(root,output,*,resume=False,stop=None):
    root,output=Path(root).resolve(),Path(output).resolve();plan,item=checked(root,output)
    marker=_stop(root,output,item,resume);complete_path=output/'native-complete.json'
    if complete_path.exists():
        value=W.read(complete_path);W.require(value['plan']==item,'Saved native collection belongs to another plan.')
        for entry in value['artifacts'].values():bound(root,entry)
        return value
    if plan['status'].startswith('unavailable_preparation'):
        value={'kind':KIND+'_native_completion','status':plan['status'],'plan':item,'unavailable_reason':plan['unavailable_reason'],
            'records':[],'artifacts':{},'native_store':None,'native_ready':None,'newly_executed_native_groups':0,
            'native_started':False,'new_field_solve':False}
        save(complete_path,value);return value
    worker=store=None;ready=None;started=False;executed=0;records=[];began=time.perf_counter();load_seconds=0.
    prepared,source_records=_preparation(root,plan['preparation_result']);groups={entry['sample_index']:entry for entry in plan['groups']}
    request=read(root,plan['native_request'])
    try:
        if (output/'native-ready.json').exists():ready=W.read(output/'native-ready.json');_ready(plan,request,ready)
        path=output/'native.sqlite';store=storage.Store(path,{'plan_sha256':item['sha256'],
            'request_sha256':plan['native_request']['sha256'],'preparation_sha256':plan['preparation_result']['sha256']},create=not path.exists())
        for source in source_records:
            if marker.exists() or (stop is not None and stop()):
                return {'kind':KIND,'status':'stopped_native_at_group_boundary','plan':item,'completed_samples':len(records)}
            index=source['sample_index'];entry=groups.get(index)
            record={'sample_index':index,'sample_id':source['sample_id'],'seed':source['seed'],
                'source_record':prepared['records'][index]['record'],'native_qualified':False,
                'status':'not_requested_known_zero' if source['importance']['weight_status']=='known_zero' else 'unknown_native_input',
                'input_sha256':None,'event_id':None,'group_id':None}
            if entry is not None:
                group=entry['group'];eid,gid=group['event_id'],group['group_id'];digest=entry['input_sha256']
                reused=store.has(eid,gid,digest)
                if not reused:
                    if worker is None:
                        worker=native.ResidentWorker(bound(root,plan['native_request']),output/'native-spool')
                        loading=time.perf_counter();actual_ready=worker.start();load_seconds+=time.perf_counter()-loading;started=True
                        _ready(plan,request,actual_ready)
                        if ready is None:ready=actual_ready;save(output/'native-ready.json',ready)
                        else:W.require(ready['channels']==actual_ready['channels'],'Shared native channels changed on resume.')
                    worker.process_group(group,store);executed+=1
                W.require(ready is not None,'Saved native groups require their actual original readiness.')
                event,signals=store.read(eid,gid,with_signals=True)
                W.require(event['input_group']==group and event['input_event_sha256']==digest,'Shared native input group identity changed.')
                terminal=digital.terminal_contacts_complete(event);qualified=terminal and signals is not None;error=None
                if qualified:
                    try:pulse.prepare_native(signals,ready['channels'],terminal_complete=True)
                    except (ValueError,W.ControlError) as failure:qualified=False;error=str(failure)
                record.update(native_qualified=qualified,status='native_qualified' if qualified else 'unknown_native_response',
                    event_id=eid,group_id=gid,input_sha256=digest,native_status=event['status'],terminal_contacts_complete=terminal,
                    reused_saved_group=reused,**({'native_error':event['error']} if 'error' in event else {}),
                    **({'qualification_error':error} if error is not None else {}))
            records.append(record);W.write(output/'native-progress.json',{'plan':item,'records':records,'declared_samples':plan['declared_draw_count']})
        keys=sorted((entry['group']['event_id'],entry['group']['group_id']) for entry in plan['groups'])
        W.require(list(store.keys())==keys,'Retain every original requested native group, including failures and index gaps.')
        seal={'plan':item,'input_groups':[{'event_id':entry['group']['event_id'],'group_id':entry['group']['group_id'],
            'input_sha256':entry['input_sha256']} for entry in plan['groups']]}
        if store.db.execute('SELECT 1 FROM completion').fetchone() is None:store.seal(seal)
        store.close();store=None
        if worker is not None:worker.close();worker=None
        artifacts={name:binding(root,output/name) for name in ('native.sqlite','native-ready.json','native-request.json') if (output/name).exists()}
        value={'kind':KIND+'_native_completion','status':'completed_shared_native_collection','plan':item,
            'preparation_result':plan['preparation_result'],'records':records,'native_store':binding(root,path),
            'native_ready':None if ready is None else binding(root,output/'native-ready.json'),'native_request':plan['native_request'],
            'store_seal':seal,'native_response_identity':None if ready is None else plan['native_response_identity'],
            'native_channels':None if ready is None else ready['channels'],'artifacts':artifacts,
            'native_started':started,'newly_executed_native_groups':executed,'new_field_solve':False,
            'load_seconds':load_seconds,'elapsed_seconds':time.perf_counter()-began,'new_transport':0,'new_noise':0,'new_adc_scores':0}
        save(complete_path,value);return value
    except BaseException as error:
        _failure(output,item,'collect',error);raise
    finally:
        if store is not None:store.close()
        if worker is not None:worker.close()


def _failure(output,item,stage,error):
    with (output/'failures.jsonl').open('a',encoding='utf-8') as stream:
        stream.write(json.dumps({'plan':item,'stage':stage,'error_type':type(error).__name__,'error':str(error)},allow_nan=False)+'\n')


def _shared_response(root,output,plan,item,completion,completion_binding,source,native_record,codes,times,store_path,ready):
    folder=output/'evaluations'/str(source['sample_index']);path=folder/'response.json'
    if path.exists():
        saved=W.read(path);W.require(saved['plan']==item and saved['source_record']==native_record['source_record'],
                                    'Saved response belongs to another source/plan.')
        mean=None
        if saved['arrays'] is not None:
            with np.load(bound(root,saved['arrays']),allow_pickle=False) as arrays:mean=arrays['mean_V'].copy()
        return saved['response'],mean
    mean_path=folder/'mean.npz'
    if mean_path.exists():
        with np.load(mean_path,allow_pickle=False) as arrays:
            saved_metadata=json.loads(arrays['metadata_utf8'].tobytes());mean=arrays['mean_V'].copy()
        receipt=saved_metadata['response']
        W.require(saved_metadata['plan']==item and saved_metadata['source_record']==native_record['source_record'] and
                  receipt['identity']['shared_native_completion']==completion_binding and
                  receipt['identity']['mean_V_sha256']==_array_sha(mean),
                  'Recover only the exact already sampled complete-chain mean and shared-store receipt.')
        save(path,{'kind':KIND+'_response','plan':item,'source_record':native_record['source_record'],
                   'response':receipt,'arrays':binding(root,mean_path)})
        return receipt,mean
    observation=plan['observation_identity'];trigger=observation['trigger_time_ns'];absolute=times+trigger
    onset=source.get('first_interaction_onset_absolute_ns');history=source.get('history');mean=None;unavailable=[]
    group_receipt=None
    try:
        W.require(native_record['native_qualified'] and history is not None and type(onset) in (int,float) and math.isfinite(onset),
                  'This fixed original index has no qualified, placeable complete native chain response.')
        W.require(store_path is not None and ready is not None,'The authenticated shared native store/readiness is unavailable.')
        with closing(sqlite3.connect(store_path.as_uri()+'?mode=ro',uri=True)) as db:
            store=object.__new__(storage.Store);store.path=store_path;store.db=db
            seal=db.execute('SELECT body FROM completion WHERE singleton=1').fetchone()
            store_identity=db.execute('SELECT body FROM identity WHERE singleton=1').fetchone()
            W.require(seal is not None and json.loads(seal[0])==completion['store_seal'] and store_identity is not None and
                      json.loads(store_identity[0])['identity']=={'plan_sha256':item['sha256'],
                        'request_sha256':plan['native_request']['sha256'],'preparation_sha256':plan['preparation_result']['sha256']},
                      'Read the exact sealed shared native store and its declared request/preparation identity.')
            eid,gid=native_record['event_id'],native_record['group_id'];event,signals=store.read(eid,gid,with_signals=True)
            group=source['native_input']['group']
            W.require(event['input_group']==group and event['input_event_sha256']==native_record['input_sha256'] and
                      digital.terminal_contacts_complete(event) and signals is not None and ready['channels']==plan['native_channels'],
                      'The shared response retains its complete original group, terminal contacts and all34 channels.')
            prepared=pulse.prepare_native(signals,ready['channels'],terminal_complete=True)
            mean=np.zeros(codes.shape);active=absolute>=onset
            mean[:,active]=pulse._sample_pulse(prepared,absolute[active]-onset)
            W.require(np.isfinite(mean).all(),'The sampled complete-chain mean is unavailable, not a zero substitute.')
            group_receipt={'native_store':completion['native_store'],'native_ready':completion['native_ready'],
                'native_request':completion['native_request'],'event_id':eid,'group_id':gid,
                'input_sha256':native_record['input_sha256'],'terminal_contacts_complete':True,
                'signed_native_waveforms_sha256':storage.sha(storage.encoded(signals)),
                'coordinate_evidence':source['native_input']['coordinate_evidence']}
    except (OSError,ValueError,sqlite3.Error,W.ControlError) as error:
        mean=None;unavailable=[{'status':'unknown_shared_store_chain_response','reason':str(error)}]
    chain=None if history is None else {key:deepcopy(history[key]) for key in
        ('history_id','source_id','branch','vertex_count','incident_keV','source_mm','status','coordinate_frame','clock')}
    if chain is not None:chain['original_atom_identity']=deepcopy(history.get('original_atom_identity'))
    identity={'kind':RESPONSE_KIND,'source_provenance_kind':KIND+'_shared_native_store',
        'shared_native_completion':completion_binding,'execution_plan':item,'source_record':native_record['source_record'],
        'chain':chain,'first_interaction_onset_absolute_ns':onset,'trigger_time_ns':float(trigger),
        'sample_times_from_trigger_ns':times.tolist(),'sample_times_from_trigger_ns_sha256':_array_sha(times),
        'absolute_sample_times_ns_sha256':_array_sha(absolute),'full_shape':list(codes.shape),
        'native_response_identity':plan['native_response_identity'],'channels':plan['native_channels'],'group':group_receipt,
        'unavailable_components':unavailable,'role':'one_declared_ordered_single_photon_chain','clock':'acquisition_absolute_ns',
        'mean_V_sha256':None if mean is None else _array_sha(mean),
        'onset_rule':'Original trigger plus relative first onset once; internal L/c already in native group, no source-first flight added.'}
    receipt={'kind':RESPONSE_KIND,'status':'available_chain_response' if mean is not None else 'unknown_chain_response',
        'identity':identity,'physical_status':None if history is None else history['status'],'unavailable_components':unavailable,
        'source_sha256':plan['source_sha256'],'new_native':0,'new_noise':0,'new_scores':0}
    arrays_binding=None
    if mean is not None:
        save_npz(folder/'mean.npz',{'plan':item,'source_record':native_record['source_record'],
                                  'response':receipt},mean_V=mean)
        arrays_binding=binding(root,folder/'mean.npz')
    save(path,{'kind':KIND+'_response','plan':item,'source_record':native_record['source_record'],'response':receipt,'arrays':arrays_binding})
    return receipt,mean


class _Stopped(Exception):pass


def score(root,output,*,resume=False,stop=None):
    import gegi_photon_chain_response as chain_response
    import gegi_photon_chain_integral as integral
    from gegi_conditional_adc_selector import ConditionalSelector
    from gegi_full_context_selection_mass import anchor_event
    root,output=Path(root).resolve(),Path(output).resolve();plan,item=checked(root,output)
    marker=_stop(root,output,item,resume)
    if (output/'COMPLETE.json').exists():
        value=W.read(output/'COMPLETE.json');W.require(value['plan']==item,'Completed execution plan changed.')
        for entry in value['artifacts'].values():bound(root,entry)
        return value
    prepared,records=_preparation(root,plan['preparation_result']);evaluations=[]
    new_conditional_calls=new_noise_draws=new_selector_calls=0
    def boundary():
        if marker.exists() or (stop is not None and stop()):raise _Stopped()
    try:
        boundary()
        if records:
            completion_path=output/'native-complete.json';completion_binding=binding(root,completion_path);completion=W.read(completion_path)
            W.require(completion['plan']==item and len(completion['records'])==len(records),'Complete native collection must retain every original index.')
            authenticated={entry['ref']:bound(root,entry) for entry in completion['artifacts'].values()}
            store_path=authenticated[completion['native_store']['ref']]
            ready=None if completion['native_ready'] is None else W.read(authenticated[completion['native_ready']['ref']])
            if ready is not None:
                request=W.read(authenticated[completion['native_request']['ref']]);_ready(plan,request,ready)
            with np.load(bound(root,plan['observation']),allow_pickle=False) as arrays:
                codes,times=arrays['codes'].copy(),arrays['times_ns'].copy()
                metadata=json.loads(arrays['context_metadata_utf8'].tobytes())
            selector=ConditionalSelector(metadata,plan['native_channels']);anchor=plan['selection_design']['anchor_index']
            W.require(selector.clock.sample_time_ns(anchor)==plan['observation_identity']['trigger_time_ns'],
                      'Use the exact original fixed anchor, never at-least-one retained activity.')
            for source,native_record,spec in zip(records,completion['records'],prepared['records'],strict=True):
                boundary();index=source['sample_index'];folder=output/'evaluations'/str(index);evaluation_path=folder/'evaluation.json'
                W.require(native_record['sample_index']==index and native_record['sample_id']==source['sample_id'] and
                          native_record['seed']==source['seed'] and native_record['source_record']==spec['record'],
                          'Native collection and mathematical evaluation must keep the same original sample identity.')
                if evaluation_path.exists():
                    evaluation=W.read(evaluation_path)
                    W.require(evaluation['plan']==item and evaluation['source_record']==spec['record'],'Saved evaluation source changed.')
                    for key in ('response_binding','conditional_response_binding','selection_binding'):
                        if evaluation.get(key) is not None:bound(root,evaluation[key])
                    if evaluation.get('conditional_response_binding') is not None:
                        document=W.read(W.safe_path(root,evaluation['conditional_response_binding']['ref']))
                        W.require(evaluation['conditional_response']==document['response'],'Saved conditional evidence differs from its bound source.')
                    if evaluation.get('selection_binding') is not None:
                        document=W.read(W.safe_path(root,evaluation['selection_binding']['ref']))
                        W.require(evaluation['selection']==document,'Saved selection evidence differs from its bound source.')
                        if document.get('noise') is not None:bound(root,document['noise'])
                    evaluation['evaluation_binding']=binding(root,evaluation_path)
                    evaluations.append(evaluation);continue
                basis={'plan':item,'source_record':spec['record'],'sample_index':index,'sample_id':source['sample_id'],'seed':source['seed']}
                conditional=selection=None;context=None;response_binding=conditional_binding=selection_binding=None
                if source['importance']['weight_status']=='known_positive':
                    receipt,mean=_shared_response(root,output,plan,item,completion,completion_binding,source,native_record,codes,times,store_path,ready)
                    response_binding=binding(root,folder/'response.json')
                    boundary();probability_path=folder/'conditional.json'
                    if probability_path.exists():
                        document=W.read(probability_path);W.require(document['bindings']==basis,'Saved conditional source/plan changed.')
                        conditional=document['response']
                    else:
                        context=chain_response.ChainHistoryContext(receipt,mean,metadata,onset_support_ns=plan['configuration']['onset_support_ns'],
                            quadrature_orders=tuple(plan['configuration']['quadrature_orders']),
                            quadrature_log_tolerance=plan['configuration']['quadrature_log_tolerance'])
                        conditional=context.log_likelihood();new_conditional_calls+=1
                        save(probability_path,{'kind':KIND+'_conditional','bindings':basis,'response':conditional})
                    conditional_binding=binding(root,probability_path)
                    W.require(conditional['conditioning']['chain_response_identity']==receipt['identity'],
                              'Saved conditional/pre evidence must use this exact same shared-store chain mean and measure.')
                    boundary();selection_path=folder/'selection.json'
                    if selection_path.exists():selection=W.read(selection_path)
                    elif mean is not None:
                        noise_path=folder/'noise.npz';m=plan['selection_design']['draw_count_per_history'];seed=plan['selection_design']['noise_seeds'][index]
                        if noise_path.exists():
                            with np.load(noise_path,allow_pickle=False) as arrays:
                                noise_metadata=json.loads(arrays['metadata_utf8'].tobytes());noise_codes=arrays['codes'].copy()
                        else:
                            if context is None:
                                context=chain_response.ChainHistoryContext(receipt,mean,metadata,onset_support_ns=plan['configuration']['onset_support_ns'],
                                    quadrature_orders=tuple(plan['configuration']['quadrature_orders']),
                                    quadrature_log_tolerance=plan['configuration']['quadrature_log_tolerance'])
                            drawn=context.draw(count=m,seed=seed,batch_size=plan['configuration']['noise_batch_size'])
                            values={key:drawn[key] for key in ('codes','analog_V','pre_means_V') if drawn.get(key) is not None}
                            noise_metadata={'bindings':basis,'draw':{key:value for key,value in drawn.items() if key not in ('codes','analog_V','pre_means_V')}}
                            W.require('codes' in values,'An available complete mean must retain its actual conditional noise samples.')
                            save_npz(noise_path,noise_metadata,**values);noise_codes=values['codes'];new_noise_draws+=m
                        noise_binding=binding(root,noise_path);draw=noise_metadata['draw']
                        W.require(noise_metadata['bindings']==basis and draw['conditioning']==conditional['conditioning'] and
                                  draw['seed']==seed and draw['count']==m and noise_codes.shape==(m,*codes.shape),
                                  'Preserve every newly declared conditional-noise sample and the numerator pre target.')
                        boundary();decisions=[]
                        for ordinal,trial in enumerate(noise_codes):
                            boundary();decision_path=folder/'decisions'/('draw-'+str(ordinal)+'.json')
                            if decision_path.exists():decision=W.read(decision_path)
                            else:
                                raw=selector.evaluate(trial);new_selector_calls+=1
                                decision={'kind':KIND+'_anchor_decision','bindings':basis,
                                    'noise':noise_binding,'draw_ordinal':ordinal,
                                    'original_trigger_id':plan['configuration']['original_trigger_id'],'anchor_index':anchor,
                                    'selected_at_original_anchor':anchor_event(raw,anchor),'selection':raw}
                                save(decision_path,decision)
                            W.require(decision['bindings']==basis and decision['draw_ordinal']==ordinal and decision['noise']==noise_binding,
                                      'Do not repeat or substitute a saved original-anchor noise decision.')
                            decisions.append(decision)
                        selected=sum(row['selected_at_original_anchor'] is True for row in decisions)
                        unknown=sum(row['selected_at_original_anchor'] is None for row in decisions)+m-len(decisions)
                        selection={'kind':KIND+'_selection','bindings':basis,'conditioning':conditional['conditioning'],
                            'original_trigger_id':plan['configuration']['original_trigger_id'],'anchor_index':anchor,
                            'declared_draws':m,'evaluated_draws':len(decisions),'selected_count':selected,'unknown_count':unknown,
                            'noise_seed':seed,'noise':noise_binding,'rows':decisions,
                            'scope':'New direct pre-conditioned posterior/noise draws. Finite K/M is a numerical selection estimate, not a proven zero or calibrated probability.'}
                        save(selection_path,selection)
                    else:
                        m=plan['selection_design']['draw_count_per_history']
                        selection={'kind':KIND+'_selection','bindings':basis,'conditioning':conditional['conditioning'],
                            'original_trigger_id':plan['configuration']['original_trigger_id'],'anchor_index':anchor,
                            'declared_draws':m,'evaluated_draws':0,'selected_count':0,'unknown_count':m,
                            'noise_seed':plan['selection_design']['noise_seeds'][index],'noise':None,'rows':[],'status':'unknown_native_no_noise_draws'}
                        save(selection_path,selection)
                    W.require(selection['bindings']==basis and selection['conditioning']==conditional['conditioning'],
                              'Saved selection and numerator must retain the same original-index conditional measure.')
                    selection_binding=binding(root,selection_path)
                evaluation={'kind':KIND+'_evaluation',**basis,'native_status':native_record['status'],
                    'conditional_response':conditional,'selection':selection,'response_binding':response_binding,
                    'conditional_response_binding':conditional_binding,'selection_binding':selection_binding}
                save(evaluation_path,evaluation);evaluation['evaluation_binding']=binding(root,evaluation_path);evaluations.append(evaluation)
                W.write(output/'score-progress.json',{'plan':item,'completed_samples':len(evaluations),'declared_samples':plan['declared_draw_count']})
                boundary()
        result=integral.summarize(prepared,records,evaluations,selection_design=plan['selection_design'])
        result['execution_plan']=item;result['preparation_result']=plan['preparation_result']
        result['evaluation_bindings']=[binding(root,output/'evaluations'/str(row['sample_index'])/'evaluation.json') for row in evaluations]
        result['source_sha256']=plan['source_sha256'];save(output/'integral-result.json',result)
        complete={'kind':KIND+'_completion','status':('completed_declared_complete_atom_execution' if
            prepared['kind']==ATOM_PREPARATION_KIND else 'completed_declared_fixed_stratum_execution'),'plan':item,
            'preparation_result':plan['preparation_result'],'original_trigger_id':plan['configuration']['original_trigger_id'],
            'declared_draw_count':plan['declared_draw_count'],'evaluated_sample_count':len(evaluations),
            'result':binding(root,output/'integral-result.json'),'artifacts':{'result':binding(root,output/'integral-result.json'),
                'plan':item,**{'evaluation-'+str(row['sample_index']):row['evaluation_binding'] for row in evaluations}},
            'execution_counts_this_score_activation':{'conditional_factor_calls':new_conditional_calls,
                'noise_draws':new_noise_draws,'selector_evaluations':new_selector_calls},
            'noise_draws_in_saved_evidence':result.get('noise_draws_evaluated_in_evidence',0),
            'source_posterior_computed':False}
        if prepared['kind']==ATOM_PREPARATION_KIND:
            complete.update(preparation_kind=ATOM_PREPARATION_KIND,target_family=deepcopy(prepared['target_family']),
                            atom_measure=prepared['atom_measure'],atom_seed=prepared['atom_seed'])
        for name in ('observation.npz','native-complete.json'):
            if (output/name).exists():complete['artifacts'][name]=binding(root,output/name)
        save(output/'COMPLETE.json',complete);return complete
    except _Stopped:
        return {'kind':KIND,'status':'stopped_after_saved_scientific_step','plan':item,'completed_samples':len(evaluations)}
    except BaseException as error:
        _failure(output,item,'score',error);raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('prepare','collect','score','stop'))
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--declaration',type=Path)
    parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    if args.stage=='prepare':
        W.require(args.declaration is not None,'Bind the new explicit execution declaration.')
        result=prepare(args.root,args.declaration,args.output)
    elif args.stage=='stop':result=request_stop(args.root,args.output)
    else:
        event=threading.Event();previous=signal.signal(signal.SIGINT,lambda *_:event.set())
        try:result=(collect if args.stage=='collect' else score)(args.root,args.output,resume=args.resume,stop=event.is_set)
        finally:signal.signal(signal.SIGINT,previous)
    print(json.dumps(result,allow_nan=False))


if __name__=='__main__':main()
