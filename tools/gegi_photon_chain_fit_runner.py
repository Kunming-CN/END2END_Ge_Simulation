"""Explicit prepare/run/stop for one fixed-atom ordered-chain numerical fit.

Preparation reads original ADC metadata and validates a caller-fixed declaration.
Only run can lazily start one existing cached-field native worker. No exact ADC
likelihood, noise, transport, source/order/atom search or old science is run.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import secrets
import threading
import signal
import time

import numpy as np

import gegi_photon_chain_adc as adc
import gegi_photon_chain_fit as solver
import gegi_photon_chain_initialization as initialization
import gegi_photon_chain_initialization_runner as initialization_runner
import gegi_native_forward_refinement as F
from gegi_source_native_response import SourceNativeResponses

W=F.W
KIND='gegi_declared_photon_chain_fit_v1'
DECLARATION_KIND=KIND+'_declaration'
ARRAY_KEYS=('free_vector','point5N','embedding','prediction_volts','residual',
            'projected_jacobian','raw_jacobian_V','jacobian_free_V')


def binding(root,path):
    return {'ref':path.relative_to(root).as_posix(),'sha256':W.sha(path)}


def bound(root,item):
    path=W.safe_path(root,item['ref'])
    W.require(path.is_file() and W.sha(path)==item['sha256'],'A declared fit input changed: '+item['ref'])
    return path


def save(path,value):
    body=W.encoded(value)+b'\n'
    if path.exists():W.require(path.read_bytes()==body,'Preserve a different existing fit artifact: '+path.name)
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as stream:stream.write(body)


def sources(root):
    modules=(adc,solver,F,F.native,F.native.center,F.native.response,F.native.mixed,F.admission,F.storage,F.digital,F.pulse,W)
    result={Path(module.__file__).resolve().relative_to(root).as_posix():W.sha(module.__file__) for module in modules}
    for name in ('gegi_photon_chain_embedding.py','gegi_photon_chain_forward.py','gegi_empirical_atom_anchors.py',
                 'gegi_bounded_gauss_newton.py','gegi_source_native_response.py','gegi_photon_chain_fit_runner.py',
                 'gegi_full_context_proposal.py','gegi_conditional_proposal_metric.py','gegi_candidate_adc_window.py',
                 'gegi_adc_measurement_kernel.py','gegi_photon_chain_response.py','gegi_candidate_storage.py',
                 'gegi_physical_history_native.py'):
        path=root/'tools'/name;result['tools/'+name]=W.sha(path)
    for module in (initialization,initialization_runner):
        result['tools/'+Path(module.__file__).name]=W.sha(module.__file__)
    return result


def _initialization(root,decl):
    """Resolve one explicitly indexed saved numerical start; never rank starts."""
    if 'saved_initialization' not in decl:
        return decl,None,[],None
    W.require('cells' not in decl and 'start_free_vector' not in decl,
              'Declare saved_initialization or explicit cells/start_free_vector, never both.')
    item=decl['saved_initialization']
    W.require(type(item) is dict and set(item)=={'hypothesis_result','alternative_index'} and
              type(item['alternative_index']) is int and item['alternative_index']>=0,
              'Bind one completed initialization hypothesis and an explicit alternative index.')
    saved,observed,plan,inputs=initialization_runner.read_hypothesis(root,item['hypothesis_result'])
    alternatives=saved['initialization']['alternatives'];index=item['alternative_index']
    W.require(saved['original_trigger_id']==decl['original_trigger_id'] and
              saved['site_count']==decl['vertex_count'] and index<len(alternatives),
              'Keep the same original ID, declared site count and existing initializer alternative.')
    start=initialization.chain_start(alternatives[index],decl['interaction_order'],decl['branch'])
    W.require(start['vertex_count']==decl['vertex_count'] and start['cells']==saved['hypothesis']['cells'],
              'Keep the original initializer cells and complete declared chain count.')
    resolved=deepcopy(decl)
    resolved.update(cells=start['cells'],start_free_vector=start['start_free_vector'])
    provenance={'kind':KIND+'_saved_measured_initialization',
        'hypothesis_result':deepcopy(item['hypothesis_result']),'alternative_index':index,
        'initialization_plan':deepcopy(saved['plan']),'initialization_observation':deepcopy(saved['observation']),
        'initializer_status':saved['initialization']['status'],
        'initializer_unknown_reasons':deepcopy(saved['initialization'].get('unknown_reasons',[])),
        'alternative_optimizer_success':alternatives[index]['optimizer_success'],
        'mapping':start,'center_projection':deepcopy(observed['center_projection']),
        'scope':'One explicitly indexed numerical start, not a selected physical source/order, successful reconstruction or calibrated alternative probability.'}
    return resolved,provenance,inputs,(observed,plan)


def _same_initial_observation(root,initial,observation,codes,times):
    if initial is None:return
    observed,plan=initial;full=observed['full_context_identity']
    W.require(plan['candidate_archive']==observation['archive'] and
              observed['original_trigger_id']==observation['original_trigger_id'] and
              full['archive_adc_sha256']==observation['original_archive_adc_sha256'] and
              full['archive_record_sha256']==observation['original_archive_record_sha256'] and
              full['trigger_time_ns']==observation['trigger_time_ns'] and
              full['full_shape']==observation['full_shape'] and
              plan['center_calibration_identity']['native_response_identity']==observation['native_response_identity'] and
              plan['center_calibration_identity']['channels']==observation['native_channels'],
              'The saved initializer must belong to this exact original ADC, clock, native model and all34 channels.')
    with np.load(bound(root,observed['arrays']),allow_pickle=False) as arrays:
        W.require(np.array_equal(arrays['full_adc_codes'],codes) and
                  np.array_equal(arrays['sample_times_from_trigger_ns'],times),
                  'Retain the full original ADC and sample clock beyond the center-template projection.')


def _request(root,item,geometry,expected):
    request=W.read(bound(root,item))
    W.require(request['event_id_policy']==F.native.mixed.STREAMING_EVENT_ID_POLICY and
              request['response_mode']=='native_signals_only_v1' and request['selection']['threads']==1 and
              request['numerics']['field_policy']=='reuse-only',
              'Use the declared single-worker reuse-only streaming request; primary_count is not a native-node limit.')
    actual=F.admission.native_response_identity(request,field_precision_bits=expected['field_precision_bits'])
    W.require(actual==expected,'Keep the original all34 ADC native response/model/field/arithmetic identity.')
    # This is the existing actual GDML/model placement proof, not an assumed transform.
    import gegi_physical_history_native as bridge
    coordinates=bridge.coordinate_evidence({'bindings':{'geometry':geometry}},request)
    return request,coordinates


def prepare(root,declaration_path,output):
    root,declaration_path,output=(Path(path).resolve() for path in (root,declaration_path,output))
    W.require(root==W.ROOT and declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local') and
              output!=root/'.local' and (not output.exists() or not any(output.iterdir())),
              'Use this existing project and a new local fixed-chain fit root.')
    declaration_binding=binding(root,declaration_path);decl=W.read(declaration_path)
    W.require(decl.get('kind')==DECLARATION_KIND,'Declare one fixed ordered-chain fit explicitly.')
    decl,initialization_source,initialization_inputs,initial_observation=_initialization(root,decl)
    n=decl['vertex_count'];branch=decl['branch']
    W.require(type(n) is int and n>=2 and branch in ('absorption','escape') and
              sorted(decl['interaction_order'])==list(range(n)) and len(decl['cells'])==n and
              all(len(cell)==2 and all(type(value) is int for value in cell) and
                  1<=cell[0]<=17 and 18<=cell[1]<=34 for cell in decl['cells']),
              'Keep the explicit N, branch, fixed permutation and original site-slot contact cells.')
    d=3*n+(branch=='escape')+1
    free=np.asarray(decl['start_free_vector'],dtype=float);bounds=np.asarray(decl['free_bounds'],dtype=float)
    scales=np.asarray(decl['parameter_scales'],dtype=float);source=np.asarray(decl['source_mm'],dtype=float)
    W.require(free.shape==(d,) and bounds.shape==(2,d) and scales.shape==(d,) and source.shape==(3,) and
              np.isfinite(free).all() and np.isfinite(bounds).all() and np.all(bounds[1]>bounds[0]) and
              np.isfinite(scales).all() and np.all(scales>0) and np.isfinite(source).all(),
              'Declare all finite free parameters, unmodified bounds and positive physical parameter scales.')
    config=solver.checked_config(decl['config'])
    kernel=W.read(bound(root,decl['kernel']));atom=decl['atom_identity'];incident=decl['incident_keV']
    W.require(type(incident) in (int,float) and math.isfinite(incident) and incident>0 and
              atom['incident_keV']==incident and type(atom['angular_bin_index']) is int and atom['angular_bin_index']>=0 and
              type(atom['residual_index']) is int and atom['residual_index']>=0 and
              incident in kernel['incident_energies_keV'] and
              decl['electron_rest_keV']==kernel['native_metadata']['native_electron_rest_keV'],
              'Use the fixed incident line and original empirical atom/kernel electron-rest identity.')
    group=kernel['incident_groups'][kernel['incident_energies_keV'].index(incident)]['livermore_bins']
    W.require(atom['angular_bin_index']<len(group),'The original angular-bin identity is absent from this kernel.')
    residuals=group[atom['angular_bin_index']]['development_residual_atoms']
    W.require(atom['residual_index']<len(residuals) and residuals[atom['residual_index']]==atom['residual_value'],
              'Keep the exact original residual identity/value; do not select a new conditional-roster index.')
    files={declaration_binding['ref']:declaration_binding,decl['kernel']['ref']:deepcopy(decl['kernel'])}
    for item in initialization_inputs:
        W.require(item['ref'] not in files or files[item['ref']]==item,'Conflicting initializer/fit input bindings.')
        files[item['ref']]=deepcopy(item)
    observation,metadata,codes,times=adc._observation(root,decl,files)
    _same_initial_observation(root,initial_observation,observation,codes,times)
    original_plan=W.read(bound(root,observation['native_plan']))
    W.require(decl['geometry']==original_plan['physical_inputs']['geometry'],
              'The actual source-chain/native geometry must match the original ADC detector geometry.')
    request,coordinates=_request(root,decl['native_request'],decl['geometry'],observation['native_response_identity'])
    for item in (decl['native_request'],decl['geometry']):files[item['ref']]=deepcopy(item)
    observed=np.asarray(codes,dtype=float)*F.digital._LSB_V
    output.mkdir(parents=True,exist_ok=True)
    with (output/'observation.npz').open('xb') as stream:
        np.savez_compressed(stream,codes=codes,times_ns=times,observed_volts=observed,
                            context_metadata_utf8=np.frombuffer(W.encoded(metadata),dtype=np.uint8))
    request_path=output/'native-request.json'
    with request_path.open('xb') as stream:stream.write(bound(root,decl['native_request']).read_bytes())
    clock_contract={'kind':KIND+'_original_trigger_relative_clock','external_origin':'original_trigger',
        'original_trigger_id':decl['original_trigger_id'],'trigger_time_ns':observation['trigger_time_ns'],
        'sample_time_coordinates':'original ADC times_from_trigger_ns',
        'free_last_parameter':'first_interaction_onset_ns_relative_to_original_trigger',
        'native_site_time_rule':'relative first onset plus the complete internal cumulative L/c offsets',
        'absolute_onset_rule':'Add the original trigger_time_ns once to the accepted free last parameter for a future absolute-time ADC factor.',
        'source_to_first_flight_added':False,
        'onset_support_role':'Original ADC pre-frame partition/provenance only; no uniform onset prior or density is applied.'}
    plan={'kind':KIND+'_plan','declaration':declaration_binding,'configuration':deepcopy(decl),
        'initialization_source':initialization_source,
        'config':config,'observation_identity':observation,'observation':binding(root,output/'observation.npz'),
        'observed_volts_sha256':F.storage.sha(np.asarray(observed,dtype='<f8',order='C')),
        'sample_times_ns':times.tolist(),'native_request':binding(root,request_path),
        'native_response_identity':observation['native_response_identity'],'native_channels':observation['native_channels'],
        'coordinate_evidence':coordinates,'input_bindings':list(files.values()),'source_sha256':sources(root),
        'sigma_V':F.SIGMA_V,'injection_energy_keV':F.native.ENERGY_KEV,
        'clock_contract':clock_contract,
        'atom_rule':'Original incident/bin/residual-index/residual-value are fixed; no new angular roster ordinal is selected.',
        'scope':'One declared N/order/source/line/atom numerical native proposal fit. No exact ADC score, density/prior, source posterior, event recovery or scientific convergence is supplied.'}
    W.require(binding(root,declaration_path)==declaration_binding,'The fit declaration changed during preparation.')
    save(output/'plan.json',plan)
    return {'kind':KIND,'status':'prepared_metadata_only','plan':binding(root,output/'plan.json'),
            'original_trigger_id':decl['original_trigger_id'],'new_native':0,'new_noise':0,'new_scores':0}


def _checked(root,output):
    W.require(root==W.ROOT and output.is_relative_to(root/'.local') and output!=root/'.local',
              'Run, stop and resume only this existing project-local fit output.')
    plan=W.read(output/'plan.json')
    W.require(plan['kind']==KIND+'_plan','Use the explicit fixed-chain fit plan.')
    for item in plan['input_bindings']:bound(root,item)
    for ref,digest in plan['source_sha256'].items():bound(root,{'ref':ref,'sha256':digest})
    bound(root,plan['native_request']);bound(root,plan['observation'])
    return plan,binding(root,output/'plan.json')


class _Stopped(Exception):
    pass


def _save_arrays(root,output,state,arrays):
    token=W.digest(state['current_arrays_sha256']);path=output/'checkpoints'/('arrays-'+token+'.npz')
    if not path.exists():
        path.parent.mkdir(parents=True,exist_ok=True)
        temporary=path.with_name(path.name+'.pending-'+secrets.token_hex(12))
        values={key:np.asarray(arrays[key],dtype=float) for key in ARRAY_KEYS if arrays.get(key) is not None}
        with temporary.open('xb') as stream:
            np.savez_compressed(stream,**values,metadata_utf8=np.frombuffer(W.encoded(state['current_arrays_sha256']),dtype=np.uint8))
            stream.flush();os.fsync(stream.fileno())
        os.replace(temporary,path)
    return binding(root,path)


def _resume(root,output,plan_binding):
    path=output/'checkpoint.json'
    if not path.exists():return None
    saved=W.read(path);W.require(saved['plan']==plan_binding,'The solver checkpoint belongs to another plan.')
    with np.load(bound(root,saved['arrays']),allow_pickle=False) as archive:
        hashes=json.loads(archive['metadata_utf8'].tobytes())
        W.require(hashes==saved['solver_state']['current_arrays_sha256'],'Checkpoint array identities changed.')
        arrays={key:archive[key].copy() if key in archive else None for key in ARRAY_KEYS}
    return {'state':saved['solver_state'],'arrays':arrays}


class _Worker:
    def __init__(self,root,output,plan,monitor):
        self.root,self.output,self.plan,self.monitor=root,output,plan,monitor
        self.worker=None;self.ready=None;self.load_seconds=0.;self.started=False
        if (output/'native-ready.json').exists():
            self.ready=W.read(output/'native-ready.json');self._validate(self.ready)

    def _validate(self,ready):
        request=W.read(bound(self.root,self.plan['native_request']))
        actual=F.admission.native_response_identity(request,field_precision_bits=ready['fields']['precision_bits'])
        W.require(actual==self.plan['native_response_identity'] and ready['channels']==self.plan['native_channels'] and
                  ready['request_sha256']==self.plan['native_request']['sha256'] and ready['new_field_solve'] is False and
                  ready['field_cache_sha256']==actual['field_cache_sha256'] and
                  ready['fields']['drift_precision_bits']==actual['drift_precision_bits'] and
                  ready['native_boundary_policy']['analytic_semiconductor_boundary']==actual['analytic_semiconductor_boundary'] and
                  all(ready['source_code_sha256'].get(key)==digest for key,digest in actual['source_sha256'].items()),
                  'Reuse exactly the declared native model/fields/arithmetic and all34 original channels.')

    def process_group(self,group,store):
        if self.worker is None:
            self.worker=F.native.response.ResidentWorker(bound(self.root,self.plan['native_request']),self.output/'native-spool')
            began=time.perf_counter();ready=self.worker.start();self.load_seconds+=time.perf_counter()-began;self.started=True
            self._validate(ready)
            if self.ready is not None:W.require(self.ready['channels']==ready['channels'],'Restored native channels changed.')
            else:self.ready=ready;save(self.output/'native-ready.json',ready)
            self.monitor.pids['native']=self.worker.process.pid;self.monitor.sample()
        return self.worker.process_group(group,store)

    def close(self):
        if self.worker is not None:self.worker.close();self.worker=None


def request_stop(root,output):
    root,output=Path(root).resolve(),Path(output).resolve();_,item=_checked(root,output)
    save(output/'STOP.json',{'kind':KIND+'_stop','plan':item})
    return {'kind':KIND,'status':'stop_requested','plan':item}


def run(root,output,*,resume=False,stop=None):
    root,output=Path(root).resolve(),Path(output).resolve();plan,plan_binding=_checked(root,output)
    complete_path=output/'COMPLETE.json'
    if complete_path.exists():
        complete=W.read(complete_path);W.require(complete['plan']==plan_binding,'Completed fit plan changed.')
        for item in complete['artifacts'].values():bound(root,item)
        return complete
    marker=output/'STOP.json'
    if marker.exists():
        W.require(W.read(marker)['plan']==plan_binding,'The stop marker belongs to another plan.')
        if resume:marker.unlink()
        else:return {'kind':KIND,'status':'stopped_before_run','plan':plan_binding}
    with np.load(bound(root,plan['observation']),allow_pickle=False) as archive:
        observed,times=archive['observed_volts'].copy(),archive['times_ns'].copy()
    W.require(F.storage.sha(np.asarray(observed,dtype='<f8',order='C'))==plan['observed_volts_sha256'] and
              times.tolist()==plan['sample_times_ns'] and plan['sigma_V']==F.SIGMA_V,
              'Keep the original full measured ADC volts, clock and nominal residual scale.')
    saved=_resume(root,output,plan_binding);store=worker=responses=None
    monitor=F.Monitor(output);monitor.data['available_memory_before_worker_bytes']=F.available_memory()
    began=time.perf_counter();decl=plan['configuration'];stopped=False
    def checkpoint(state,arrays):
        item=_save_arrays(root,output,state,arrays)
        W.write(output/'checkpoint.json',{'kind':KIND+'_checkpoint','plan':plan_binding,
                                        'solver_state':state,'arrays':item})
        if marker.exists() or (stop is not None and stop()):raise _Stopped()
    try:
        with monitor:
            path=output/'native.sqlite'
            store=F.storage.Store(path,{'plan_sha256':plan_binding['sha256'],
                'request_sha256':plan['native_request']['sha256']},create=not path.exists())
            W.require(not list(store.keys()) or (output/'native-ready.json').exists(),
                      'Previously committed native nodes require their original readiness identity.')
            worker=_Worker(root,output,plan,monitor)
            responses=SourceNativeResponses(worker,store,plan['native_channels'],output,monitor,times)
            identity={'plan':plan_binding,'original_trigger_id':decl['original_trigger_id'],
                'observation_identity':plan['observation_identity'],'native_response_identity':plan['native_response_identity'],
                'kernel':decl['kernel'],'atom_identity':decl['atom_identity'],
                'external_origin':'original_trigger','clock_contract':plan['clock_contract']}
            result,arrays=solver.solve_case(decl['start_free_vector'],decl['cells'],observed,times,responses,
                vertex_count=decl['vertex_count'],interaction_order=decl['interaction_order'],branch=decl['branch'],
                source_mm=decl['source_mm'],incident_keV=decl['incident_keV'],atom_identity=decl['atom_identity'],
                electron_rest_keV=decl['electron_rest_keV'],bounds=decl['free_bounds'],
                parameter_scales=decl['parameter_scales'],config=plan['config'],checkpoint=checkpoint,
                sigma_V=plan['sigma_V'],identity=identity,resume=saved)
            relative_onset=result['accepted_free_vector'][-1]
            save(output/'result.json',{'kind':KIND+'_result','plan':plan_binding,'result':result,
                'clock_contract':plan['clock_contract'],
                'accepted_first_interaction_onset_relative_ns':relative_onset,
                'accepted_first_interaction_onset_absolute_ns':plan['clock_contract']['trigger_time_ns']+relative_onset,
                'checkpoint':binding(root,output/'checkpoint.json'),'scientific_status':'numerical_proposal_only_accuracy_unresolved',
                'source_posterior_computed':False,'exact_adc_likelihood_computed':False})
            keys=list(store.keys())
            W.require(keys==[(row['event_id'],0) for row in responses.records],'Retain all successful and failed native nodes.')
            if store.db.execute('SELECT 1 FROM completion').fetchone() is None:
                store.seal({'plan':plan_binding,'native_group_keys':keys})
            store.close();store=None
    except _Stopped:
        stopped=True
    except BaseException as error:
        with (output/'failures.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps({'plan':plan_binding,'error_type':type(error).__name__,'error':str(error)},allow_nan=False)+'\n')
        raise
    finally:
        if store is not None:store.close()
        if worker is not None:worker.close()
    receipt={} if responses is None else responses.receipt()
    W.write(output/'native-reuse.json',receipt)
    if stopped:
        return {'kind':KIND,'status':'stopped_at_solver_checkpoint','plan':plan_binding,
                'checkpoint':binding(root,output/'checkpoint.json'),'native_reuse':receipt}
    artifacts={name:binding(root,output/name) for name in
        ('result.json','checkpoint.json','native.sqlite','native-request.json','native-ready.json','forward-progress.json','native-reuse.json')
        if (output/name).exists()}
    checkpoint_document=W.read(output/'checkpoint.json');artifacts['accepted-arrays']=checkpoint_document['arrays']
    complete={'kind':KIND,'status':'completed_numerical_proposal_accuracy_unresolved','plan':plan_binding,
        'original_trigger_id':decl['original_trigger_id'],'source_mm':decl['source_mm'],'vertex_count':decl['vertex_count'],
        'optimization_status':result['optimization_status'],'result':binding(root,output/'result.json'),
        'clock_contract':plan['clock_contract'],
        'accepted_first_interaction_onset_relative_ns':result['accepted_free_vector'][-1],
        'accepted_first_interaction_onset_absolute_ns':plan['clock_contract']['trigger_time_ns']+result['accepted_free_vector'][-1],
        'native_reuse':receipt,'native_started':worker is not None and worker.started,
        'native_load_seconds':0. if worker is None else worker.load_seconds,
        'elapsed_seconds':time.perf_counter()-began,'artifacts':artifacts,
        'new_transport':0,'new_noise':0,'new_exact_adc_scores':0,'source_posterior_computed':False}
    save(complete_path,complete);return complete


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('prepare','run','stop'))
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--declaration',type=Path)
    parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    if args.stage=='prepare':
        W.require(args.declaration is not None,'Bind the explicit fixed-chain fit declaration.')
        result=prepare(args.root,args.declaration,args.output)
    elif args.stage=='stop':result=request_stop(args.root,args.output)
    else:
        event=threading.Event();previous=signal.signal(signal.SIGINT,lambda *_:event.set())
        try:result=run(args.root,args.output,resume=args.resume,stop=event.is_set)
        finally:signal.signal(signal.SIGINT,previous)
    print(json.dumps(result,allow_nan=False))


if __name__=='__main__':main()
