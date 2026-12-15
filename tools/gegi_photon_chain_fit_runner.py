"""Explicit measured position/onset fits or fixed-atom chain fits.

Preparation reads original ADC metadata and validates a caller-fixed declaration.
Only run can lazily start one existing cached-field native worker. No exact ADC
likelihood, noise, transport, source/order/atom search or old science is run.
run-cases shares only the lazy worker and sealed exact-node cache sources;
each case retains its own scientific plan, Store and solver checkpoint.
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
import gegi_measured_position_onset as measured
import gegi_photon_chain_initialization as initialization
import gegi_photon_chain_initialization_runner as initialization_runner
import gegi_native_forward_refinement as F
from gegi_source_native_response import SourceNativeResponses

W=F.W
KIND='gegi_declared_photon_chain_fit_v1'
DECLARATION_KIND=KIND+'_declaration'
SESSION_KIND='gegi_photon_chain_native_fit_session_v1'
SESSION_DECLARATION_KIND=SESSION_KIND+'_declaration'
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


def _saved_native_sources(root,specifications,geometry,native_identity,channels,request_binding):
    """Authenticate explicitly declared old native stores, not their old J/fit.

    The saved bounded run's producer versions are historical provenance. Its
    actual model/fields/channel/injection identity and sealed input hashes must
    agree. SourceNativeResponses verifies each exact node and its qualification
    when requested, retaining saved failures without retrying native work.
    """
    W.require(type(specifications) is list and
              all(type(spec) is dict and set(spec)=={'completion'} for spec in specifications) and
              len({spec['completion']['ref'] for spec in specifications})==len(specifications),
              'Explicitly bind each distinct sealed native source by its real run completion.')
    retained=[];files={}
    def read(item):
        path=bound(root,item)
        W.require(item['ref'] not in files or files[item['ref']]==item,'Conflicting saved native input hashes.')
        files[item['ref']]=deepcopy(item)
        return W.read(path)
    for spec in specifications:
        item=spec['completion'];complete=read(item);source=W.safe_path(root,item['ref']).parent
        old_plan=read(complete['plan']);artifacts=complete['artifacts']
        W.require(complete['kind']=='gegi_multimode_bounded_native_v1_run' and
                  complete['status']=='completed_bounded_native_refinement' and
                  old_plan['kind']=='gegi_multimode_bounded_native_v1_plan' and
                  complete['native_response_identity']==old_plan['native_response_identity']==native_identity and
                  old_plan['physical_inputs']['geometry']==geometry,
                  'Use the actual completed bounded native run with unchanged detector/native identity; its old fit/J is not imported.')
        source_files={name:deepcopy(artifacts[name]) for name in
                      ('native.sqlite','native-request.json','native-ready.json','forward-progress.json')}
        for name,value in source_files.items():
            W.require(W.safe_path(root,value['ref'])==source/name,'The saved native artifacts must belong to their real completed source store.')
        request=read(source_files['native-request.json']);ready=read(source_files['native-ready.json'])
        progress=read(source_files['forward-progress.json']);groups=progress['groups']
        bound(root,source_files['native.sqlite']);files[source_files['native.sqlite']['ref']]=source_files['native.sqlite']
        actual=F.admission.native_response_identity(request,field_precision_bits=ready['fields']['precision_bits'])
        W.require(source_files['native-request.json']['sha256']==request_binding['sha256'] and
                  ready['request_sha256']==source_files['native-request.json']['sha256'] and actual==native_identity and
                  ready['channels']==channels and ready['new_field_solve'] is False and
                  ready['field_cache_sha256']==actual['field_cache_sha256'] and
                  ready['fields']['drift_precision_bits']==actual['drift_precision_bits'] and
                  ready['native_boundary_policy']['analytic_semiconductor_boundary']==actual['analytic_semiconductor_boundary'] and
                  all(ready['source_code_sha256'].get(key)==digest for key,digest in actual['source_sha256'].items()),
                  'Saved node requests, all34 channels, cached fields and native arithmetic must match this actual fit request exactly.')
        store=F.native.open_store(source)
        try:
            identity=store.db.execute('SELECT body FROM identity WHERE singleton=1').fetchone()
            seal=store.db.execute('SELECT body FROM completion WHERE singleton=1').fetchone()
            expected={'kind':F.storage.KIND,'identity':{'plan_sha256':complete['plan']['sha256'],
                'request_sha256':source_files['native-request.json']['sha256'],'algorithm_identity':old_plan['algorithm_identity']}}
            W.require(identity is not None and identity[0]==F.storage.encoded(expected) and seal is not None,
                      'Reuse only the exact old bounded native store with its original completion seal.')
            sealed=json.loads(seal[0]);keys=list(store.keys())
            W.require(sealed['plan_sha256']==complete['plan']['sha256'] and
                      sealed['algorithm_identity']==old_plan['algorithm_identity'] and
                      sealed['native_group_keys']==[list(key) for key in keys] and
                      keys==[(row['event_id'],row.get('group_id',0)) for row in groups] and
                      all(row.get('group_id',0)==0 and type(row['qualified']) is bool and
                          row['native_injection_energy_keV']==F.native.ENERGY_KEV and
                          row['refinement_role']=='source_constrained_forward_response' and
                          store.has(row['event_id'],0,row['input_sha256']) for row in groups),
                      'Retain every exact saved 500keV node, input hash and failure flag; do not select only qualified nodes.')
        finally:store.close()
        retained.append({'completion':deepcopy(item),'plan':deepcopy(complete['plan']),
            'source_ref':source.relative_to(root).as_posix(),'files':source_files,
            'injection_energy_keV':F.native.ENERGY_KEV,'native_response_identity':deepcopy(native_identity),
            'native_group_count':len(groups),'native_unavailable_groups':sum(not row['qualified'] for row in groups),
            'source_producer_sha256':deepcopy(old_plan['source_sha256']),
            'scope':'Saved native nodes only. No old accepted-point arrays, Jacobian, fit result or ADC score is reused as a new chain evaluation.'})
    return retained,list(files.values())


def _native_source_inputs(root,plan):
    """Files were hash-authenticated by _checked; do not rehash shared SQLite."""
    values=[]
    initial=plan.get('initialization_source') or {}
    sources=list(plan.get('saved_native_sources',[]))
    if initial.get('kind')==KIND+'_saved_position_onset':
        # The measured run already requested the starting nodes. Its own store
        # contains only new groups. Exact hits can also live in its bound donors.
        path=bound(root,initial['completion'])
        complete=W.read(path)
        profile=W.read(bound(root,initial['plan']))
        W.require(complete['kind']==measured.KIND and complete['plan']==initial['plan']
                  and _session_signature(profile)==_session_signature(plan),
                  'The measured cache must match every physical native request and channel field.')
        artifacts=complete['artifacts']
        groups=_sealed_case_groups(root,path.parent,initial['plan'],profile,artifacts)
        if groups:
            W.require('native-ready.json' in artifacts,'Keep the native readiness evidence for the measured nodes.')
            ready=_Worker(root,path.parent,profile,None).ready
            values.append(dict(source=path.parent,groups=groups,channels=ready['channels'],
                               injection_energy_keV=profile['injection_energy_keV']))
        donors=profile.get('saved_native_sources',[])
        W.require(donors==complete['native_reuse'].get('saved_native_sources',[]) and
                  all(d['native_response_identity']==plan['native_response_identity']
                      and d['injection_energy_keV']==plan['injection_energy_keV']
                      and d['files']['native-request.json']['sha256']==plan['native_request']['sha256']
                      and all(item in profile['input_bindings'] for item in d['files'].values()) for d in donors),
                  'Keep every declared measured cache source and its exact request and injection identity.')
        sources=donors+sources
    seen=set()
    for source in sources:
        if source['source_ref'] in seen:continue
        seen.add(source['source_ref'])
        ready=W.read(W.safe_path(root,source['files']['native-ready.json']['ref']))
        progress=W.read(W.safe_path(root,source['files']['forward-progress.json']['ref']))
        values.append({'source':W.safe_path(root,source['source_ref']),'groups':progress['groups'],
            'channels':ready['channels'],'injection_energy_keV':source['injection_energy_keV']})
    return values


def _prepare_measured(root,declared,decl,output):
    """Resolve exactly one measured start, including the full original ID clock."""
    import gegi_passive_terminal_integral as terminal

    required={'kind','original_trigger_id','initialization','saved_initialization','interaction_order','anchor',
              'geometry','native_request','free_bounds','parameter_scales','config'}
    W.require(required<=set(decl)<=required|{'saved_native_sources','scope','declared_utc'},
              'Declare a measured case without a source, kernel, line, physical terminal or truth assignment.')
    tid=decl['original_trigger_id'];order=decl['interaction_order'];spec=decl['saved_initialization']
    W.require(type(tid) is int and tid==decl['anchor']['original_trigger_id'] and
              all(type(i) is int for i in order) and sorted(order)==[0,1,2] and
              set(spec)=={'hypothesis_result','alternative_index'} and type(spec['alternative_index']) is int,
              'Declare the original ID, physical permutation of measured slots and one saved alternative.')
    saved,initial,init_plan,inputs=initialization_runner.read_hypothesis(root,spec['hypothesis_result'])
    complete=W.read(bound(root,decl['initialization']))
    census=W.read(bound(root,complete['result']))
    W.require(complete['kind']==initialization_runner.KIND and complete['status']=='completed_center_initialization_only'
              and complete['plan']==saved['plan']==census['plan'] and
              complete['selected_original_trigger_ids']==init_plan['selected_original_trigger_ids'] and
              saved['original_trigger_id']==tid and saved['site_count']==3,
              'Use an actual completed three-site measured hypothesis from its original ID roster.')
    group_item,=[g['result'] for ev in census['events'] if ev['original_trigger_id']==tid
                 for g in ev['groups'] if g['site_count']==3]
    group=W.read(bound(root,group_item))
    index=spec['alternative_index']
    W.require(group['plan']==saved['plan'] and group['original_trigger_id']==tid and
              spec['hypothesis_result'] in [h['result'] for h in group['hypotheses']] and
              0<=index<len(saved['initialization']['alternatives']),
              'Preserve the full measured group including repeated cells and unsupported alternatives.')
    choice=saved['initialization']['alternatives'][index]
    cells=choice['cells']
    W.require(cells==saved['hypothesis']['cells'] and len(cells)==len(choice['positions_mm'])==3
              and all(len(c)==2 and all(type(v) is int for v in c) and 1<=c[0]<=17 and 18<=c[1]<=34 for c in cells),
              'Preserve each original strip slot without sorting the chosen physical order.')
    start=[v for j in order for v in choice['positions_mm'][j]]+[choice['onset_relative_to_trigger_ns']]
    limits=np.asarray(decl['free_bounds'],dtype=float);scales=np.asarray(decl['parameter_scales'],dtype=float)
    W.require(len(start)==10 and np.isfinite(start).all() and limits.shape==(2,10) and
              np.isfinite(limits).all() and np.all(limits[1]>limits[0]) and scales.shape==(10,)
              and np.isfinite(scales).all() and np.all(scales>0.),
              'Keep the actual start, strict original position/onset box and positive parameter scales.')
    config=solver.checked_config(decl['config'])
    observation,metadata,times,files=terminal.observation(decl['anchor'])
    codes=np.asarray(metadata['adc_codes'])
    _same_initial_observation(root,(initial,init_plan),observation,codes,times)
    admission=W.read(bound(root,decl['anchor']['anchor_admission']))
    channel_plan=admission.get('original_native_channel_plan') or observation['native_plan']
    original=W.read(bound(root,channel_plan))
    identity=observation['native_response_identity']
    W.require(decl['geometry']==original['physical_inputs']['geometry'] and
              identity['diffusion'] is False and identity['self_repulsion'] is False and
              metadata['volts_per_code']==F.digital._LSB_V and np.all(np.diff(times)>0.),
              'Require the identical independent-carrier detector, ADC scale and full sample clock.')
    _,coordinates=_request(root,decl['native_request'],decl['geometry'],identity)
    W.require(coordinates['status']=='verified_exact_identity' and coordinates['positions_copied_without_transform'] is True,
              'Require the exact transport-to-native frame proof.')
    sources_used,old_inputs=_saved_native_sources(root,decl.get('saved_native_sources',[]),decl['geometry'],
        identity,observation['native_channels'],decl['native_request'])
    for item in [declared,decl['initialization'],complete['result'],group_item,decl['geometry'],channel_plan,
                 decl['native_request'],*inputs,*old_inputs]:
        bound(root,item)
        W.require(item['ref'] not in files or files[item['ref']]==item,'Conflicting measured case bindings.')
        files[item['ref']]=item
    observed=codes.astype(float)*F.digital._LSB_V
    config_input=dict(decl,cells=cells,start_free_vector=start,vertex_count=3)
    clock=dict(external_origin='original_trigger',original_trigger_id=tid,trigger_time_ns=observation['trigger_time_ns'],
               first_active_onset_unit='ns',internal_flight='Cumulative ordered Ge separations divided by c exactly once.',
               source_to_first_flight_added=False,onset_prior_applied=False)
    hashes=sources(root)
    for module in (measured,terminal):
        hashes['tools/'+Path(module.__file__).name]=W.sha(module.__file__)
    plan=dict(kind=measured.KIND+'_plan',declaration=declared,configuration=config_input,config=config,
        initialization_source=dict(selected_original_trigger_ids=complete['selected_original_trigger_ids'],
            hypothesis=spec['hypothesis_result'],alternative_index=index,group=group_item,
            initialization_status=saved['initialization']['status'],unknown_reasons=saved['initialization'].get('unknown_reasons',[]),
            alternative_optimizer_success=choice['optimizer_success'],center_projection=initial['center_projection']),
        observation_identity=observation,observation=initial['arrays'],
        observed_volts_sha256=F.storage.sha(np.asarray(observed,dtype='<f8',order='C')),
        rail_codes=int(np.count_nonzero((codes==F.digital._ADC_MIN)|(codes==F.digital._ADC_MAX))),
        sample_times_ns=times.tolist(),native_response_identity=identity,native_channels=observation['native_channels'],
        native_request=decl['native_request'],coordinate_evidence=coordinates,input_bindings=list(files.values()),
        source_sha256=hashes,numpy_version=np.__version__,sigma_V=F.SIGMA_V,injection_energy_keV=F.native.ENERGY_KEV,
        clock_contract=clock,saved_native_sources=sources_used,scope=measured.SCOPE)
    W.require(W.read(bound(root,declared))==decl,'The measured case changed during preparation.')
    save(output/'plan.json',plan)
    return dict(kind=measured.KIND,status='prepared_metadata_only',plan=binding(root,output/'plan.json'),
                original_trigger_id=tid,new_native=0,new_noise=0,new_scores=0)


def _position_start(root,decl):
    """Bind the sealed measured point without importing any of its fitted amplitudes into the chain."""
    import gegi_study_artifacts as studies

    files={}
    def read(item):
        path=adc._bound(root,item,files)
        return path,W.read(path)

    source,profile=studies.measured_chain_start(decl,read)
    _,complete=read(source['completion'])
    _,original=read(profile['declaration'])
    _,result=read(source['result'])
    state=result['result']
    spec=original['saved_initialization']
    saved,observed,plan,inputs=initialization_runner.read_hypothesis(root,spec['hypothesis_result'])
    init=profile['initialization_source']
    W.require(type(spec['alternative_index']) is int and 0<=spec['alternative_index']<len(saved['initialization']['alternatives']),
              'The original measured alternative is unavailable.')
    choice=saved['initialization']['alternatives'][spec['alternative_index']]
    start=[v for j in decl['interaction_order'] for v in choice['positions_mm'][j]]+[choice['onset_relative_to_trigger_ns']]
    W.require(profile['configuration']==dict(original,cells=choice['cells'],start_free_vector=start,vertex_count=3)
              and choice['cells']==saved['hypothesis']['cells'] and saved['site_count']==3
              and saved['original_trigger_id']==decl['original_trigger_id'] and profile['observation']==observed['arrays']
              and spec==dict(hypothesis_result=init['hypothesis'],alternative_index=init['alternative_index'])
              and init['selected_original_trigger_ids']==plan['selected_original_trigger_ids']
              and profile['coordinate_evidence']['status']=='verified_exact_identity'
              and profile['coordinate_evidence']['positions_copied_without_transform'] is True,
              'Keep the exact measured case declaration, slot identities, original hypothesis and native coordinate frame.')
    for item in inputs:
        W.require(files.get(item['ref'],item)==item,'Conflicting measured initialization binding.')
        files[item['ref']]=item
    for item in profile['input_bindings']+list(complete['artifacts'].values()):
        if files.get(item['ref'])!=item:adc._bound(root,item,files)
    with np.load(bound(root,source['arrays']),allow_pickle=False) as arrays:
        hashes=state['current_arrays_sha256']
        W.require(set(hashes)==set(measured.ARRAY_KEYS) and json.loads(arrays['metadata_utf8'].tobytes())==hashes
                  and all((solver._hash_array(arrays[key]) if key in arrays else None)==digest for key,digest in hashes.items())
                  and arrays['free_vector'].tolist()==state['accepted_free_vector']
                  and (arrays['energies_keV'].tolist() if 'energies_keV' in arrays else None)==state['accepted_energies_keV'],
                  'Use only the final accepted measured coordinates and their unchanged checkpoint.')
    mapping=source['mapping']
    resolved=dict(decl,cells=mapping['cells'],start_free_vector=mapping['start_free_vector'])
    return resolved,source,list(files.values()),(observed,plan),profile


def _position_observation(root,profile,files):
    """Keep the actual trigger even when a separate trigger supplied the channel plan."""
    import gegi_passive_terminal_integral as terminal

    anchor=profile['configuration']['anchor']
    observation,metadata,times,bindings=terminal.observation(anchor)
    W.require(observation==profile['observation_identity'] and times.tolist()==profile['sample_times_ns']
              and profile['sigma_V']==F.SIGMA_V and profile['injection_energy_keV']==F.native.ENERGY_KEV,
              'Retain the measured full ADC, sample clock and native response scale.')
    for item in bindings.values():adc._bound(root,item,files)
    admission=W.read(bound(root,anchor['anchor_admission']))
    if admission['kind']=='gegi_finite_parent_history_evaluation_v1':
        observation=dict(observation,native_plan=admission['original_native_channel_plan'],
                         sample_times_from_trigger_ns_sha256=solver._hash_array(times))
    codes=np.asarray(metadata['adc_codes'])
    W.require(solver._hash_array(codes.astype(float)*F.digital._LSB_V)==profile['observed_volts_sha256'],
              'Retain the exact unmodified measured voltages for the new physical fit.')
    return observation,metadata,codes,times


def prepare(root,declaration_path,output):
    root,declaration_path,output=(Path(path).resolve() for path in (root,declaration_path,output))
    W.require(root==W.ROOT and declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local') and
              output!=root/'.local' and (not output.exists() or not any(output.iterdir())),
              'Use this existing project and a new local fixed-chain fit root.')
    declaration_binding=binding(root,declaration_path);decl=W.read(declaration_path)
    if decl.get('kind')==measured.KIND+'_declaration':
        return _prepare_measured(root,declaration_binding,decl,output)
    W.require(decl.get('kind')==DECLARATION_KIND,'Declare one fixed ordered-chain fit explicitly.')
    profile=None
    if 'saved_position_onset' in decl:
        decl,initialization_source,initialization_inputs,initial_observation,profile=_position_start(root,decl)
        if initialization_source['mapping']['status']=='unavailable_measured_start':
            result=dict(kind=KIND,status='unavailable_measured_start',plan=None,declaration=declaration_binding,
                        original_trigger_id=decl['original_trigger_id'],initialization_source=initialization_source,
                        new_native=0,new_noise=0,new_scores=0)
            W.require(binding(root,declaration_path)==declaration_binding,'The physical case declaration changed.')
            save(output/'UNAVAILABLE.json',result)
            return result
    else:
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
    if profile is not None:
        observation,metadata,codes,times=_position_observation(root,profile,files)
    else:
        observation,metadata,codes,times=adc._observation(root,decl,files)
    _same_initial_observation(root,initial_observation,observation,codes,times)
    original_plan=W.read(bound(root,observation['native_plan']))
    W.require(decl['geometry']==original_plan['physical_inputs']['geometry'],
              'The actual source-chain/native geometry must match the original ADC detector geometry.')
    request,coordinates=_request(root,decl['native_request'],decl['geometry'],observation['native_response_identity'])
    for item in (decl['native_request'],decl['geometry']):files[item['ref']]=deepcopy(item)
    saved_native_sources=[]
    if 'saved_native_sources' in decl:
        saved_native_sources,saved_native_inputs=_saved_native_sources(root,decl['saved_native_sources'],decl['geometry'],
            observation['native_response_identity'],observation['native_channels'],decl['native_request'])
        for item in saved_native_inputs:
            W.require(item['ref'] not in files or files[item['ref']]==item,'Conflicting original/saved native bindings.')
            files[item['ref']]=deepcopy(item)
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
    if profile is not None:
        for name in ('gegi_study_artifacts.py','gegi_passive_terminal_integral.py'):
            plan['source_sha256']['tools/'+name]=W.sha(root/'tools'/name)
    if 'saved_native_sources' in decl:plan['saved_native_sources']=saved_native_sources
    W.require(binding(root,declaration_path)==declaration_binding,'The fit declaration changed during preparation.')
    save(output/'plan.json',plan)
    return {'kind':KIND,'status':'prepared_metadata_only','plan':binding(root,output/'plan.json'),
            'original_trigger_id':decl['original_trigger_id'],'new_native':0,'new_noise':0,'new_scores':0}


def _checked(root,output,*,allow_measured=False):
    W.require(root==W.ROOT and output.is_relative_to(root/'.local') and output!=root/'.local',
              'Run, stop and resume only this existing project-local fit output.')
    plan=W.read(output/'plan.json')
    W.require(plan['kind']==KIND+'_plan' or (allow_measured and plan['kind']==measured.KIND+'_plan'),
              'Use the declared fit kind. Measured case execution is separate from fixed-atom sessions.')
    for item in plan['input_bindings']:bound(root,item)
    for ref,digest in plan['source_sha256'].items():bound(root,{'ref':ref,'sha256':digest})
    bound(root,plan['native_request']);bound(root,plan['observation'])
    return plan,binding(root,output/'plan.json')


class _Stopped(Exception):
    pass


def _save_arrays(root,output,state,arrays,keys=ARRAY_KEYS):
    token=W.digest(state['current_arrays_sha256']);path=output/'checkpoints'/('arrays-'+token+'.npz')
    if not path.exists():
        path.parent.mkdir(parents=True,exist_ok=True)
        temporary=path.with_name(path.name+'.pending-'+secrets.token_hex(12))
        values={key:np.asarray(arrays[key],dtype=float) for key in keys if arrays.get(key) is not None}
        with temporary.open('xb') as stream:
            np.savez_compressed(stream,**values,metadata_utf8=np.frombuffer(W.encoded(state['current_arrays_sha256']),dtype=np.uint8))
            stream.flush();os.fsync(stream.fileno())
        os.replace(temporary,path)
    return binding(root,path)


def _resume(root,output,plan_binding,keys=ARRAY_KEYS):
    path=output/'checkpoint.json'
    if not path.exists():return None
    saved=W.read(path);W.require(saved['plan']==plan_binding,'The solver checkpoint belongs to another plan.')
    with np.load(bound(root,saved['arrays']),allow_pickle=False) as archive:
        hashes=json.loads(archive['metadata_utf8'].tobytes())
        W.require(hashes==saved['solver_state']['current_arrays_sha256'],'Checkpoint array identities changed.')
        arrays={key:archive[key].copy() if key in archive else None for key in keys}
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

    def _ensure_started(self):
        if self.worker is None:
            self.worker=F.native.response.ResidentWorker(bound(self.root,self.plan['native_request']),self.output/'native-spool')
            began=time.perf_counter();ready=self.worker.start();self.load_seconds+=time.perf_counter()-began;self.started=True
            self._validate(ready)
            if self.ready is not None:W.require(self.ready['channels']==ready['channels'],'Restored native channels changed.')
            else:self.ready=ready;save(self.output/'native-ready.json',ready)
            self.monitor.pids['native']=self.worker.process.pid;self.monitor.sample()

    def process_group(self,group,store):
        self._ensure_started()
        return self.worker.process_group(group,store)

    def close(self):
        if self.worker is not None:self.worker.close();self.worker=None


def _session_signature(plan):
    return {'request_sha256':plan['native_request']['sha256'],
        'native_response_identity':deepcopy(plan['native_response_identity']),
        'native_channels':deepcopy(plan['native_channels']),
        'injection_energy_keV':plan['injection_energy_keV']}


def _sealed_case_groups(root,output,item,plan,artifacts):
    """Read all committed groups from a measured or physical case, including failed nodes."""
    for name in ('native.sqlite','forward-progress.json','native-ready.json'):
        if name in artifacts:
            W.require(W.safe_path(root,artifacts[name]['ref'])==output/name,
                      'Use the authenticated native artifacts of this exact completed case.')
    W.require('native.sqlite' in artifacts,'Keep the sealed native store even when all nodes were reused.')
    store=F.native.open_store(output)
    try:
        expected={'kind':F.storage.KIND,'identity':{'plan_sha256':item['sha256'],
                  'request_sha256':plan['native_request']['sha256']}}
        actual=store.db.execute('SELECT body FROM identity WHERE singleton=1').fetchone()
        seal=store.db.execute('SELECT body FROM completion WHERE singleton=1').fetchone()
        W.require(actual is not None and actual[0]==F.storage.encoded(expected) and seal is not None,
                  'Only the exact completed case Store can become a read-only native cache source.')
        groups=W.read(bound(root,artifacts['forward-progress.json']))['groups'] if 'forward-progress.json' in artifacts else []
        keys=list(store.keys());sealed=json.loads(seal[0])
        W.require(sealed['plan']==item and sealed['native_group_keys']==[list(key) for key in keys] and
                  keys==[(row['event_id'],0) for row in groups] and
                  all(type(row['qualified']) is bool and store.has(row['event_id'],0,row['input_sha256']) for row in groups),
                  'Retain every completed native node and its explicit success/failure input identity.')
        return groups
    finally:store.close()


def _saved_case(root,output,plan_binding):
    """Authenticate sealed outputs without asking old producers to run again."""
    item=binding(root,output/'COMPLETE.json');complete=W.read(bound(root,item))
    W.require(complete.get('kind')==KIND and complete['plan']==plan_binding,
              'The sealed chain-fit completion belongs to another explicitly declared case.')
    for artifact in complete['artifacts'].values():bound(root,artifact)
    result=W.read(bound(root,complete['result']))
    W.require(result['plan']==plan_binding,'The sealed chain-fit result belongs to another case plan.')
    return complete,item


class _SessionCaseWorker(_Worker):
    """A case owns readiness evidence, but never owns the shared process."""
    def __init__(self,session,output,plan,monitor):
        super().__init__(session.root,output,plan,monitor)
        self.session=session;self.requests=0;self.session_ready_checked=False

    def process_group(self,group,store):
        session=self.session
        W.require(not session.closed and session.active is self,
                  'Use the shared native session serially, one case store at a time.')
        if session.worker is None:
            session.worker=_Worker(session.root,session.output,self.plan,self.monitor)
        shared=session.worker;shared.monitor=self.monitor
        before=shared.load_seconds;shared._ensure_started()
        self.load_seconds+=shared.load_seconds-before
        if not self.session_ready_checked:
            self._validate(shared.ready)
            if self.ready is None:
                self.ready=shared.ready;save(self.output/'native-ready.json',self.ready)
            self.monitor.pids['native']=shared.worker.process.pid
            self.session_ready_checked=True
        # Publish the truthful readiness before the Store transaction can commit.
        # A crash after that transaction must not orphan already saved nodes.
        self.started=True
        result=shared.worker.process_group(group,store)
        self.requests+=1;session.new_groups_this_call+=1
        return result

    def close(self):
        W.require(self.session.active in (None,self),'Another case owns this native session.')
        self.session.active=None


class NativeFitSession:
    """One lazy worker; independent sequential case stores and sealed cache sources.

    All case plans are explicit bindings. Raw request bytes, native arithmetic,
    fields, channels and fixed injection energy must be identical. ADC, source,
    atom, clock and accepted-point state remain in each independent case plan.
    """
    def __init__(self,root,output,case_plan_bindings,*,declaration_binding=None):
        self.root,self.output=Path(root).resolve(),Path(output).resolve()
        W.require(self.root==W.ROOT and self.output.is_relative_to(self.root/'.local') and
                  self.output!=self.root/'.local' and type(case_plan_bindings) is list and case_plan_bindings,
                  'Declare a project-local native session with an explicit ordered list of case plan bindings.')
        self.case_plans=[];self.outputs=[];signature=None
        for item in case_plan_bindings:
            path=bound(self.root,item);plan=W.read(path)
            W.require(path.name=='plan.json' and plan.get('kind')==KIND+'_plan' and
                      path.parent.is_relative_to(self.root/'.local') and path.parent!=self.root/'.local',
                      'Bind actual independent fixed-chain case plans under this project local directory.')
            bound(self.root,plan['native_request'])
            current=_session_signature(plan)
            W.require(signature is None or signature==current,
                      'A shared session requires identical actual request bytes, native response identity, channels and injection energy.')
            request=W.read(bound(self.root,plan['native_request']))
            W.require(request['event_id_policy']==F.native.mixed.STREAMING_EVENT_ID_POLICY and
                      request['response_mode']=='native_signals_only_v1' and request['selection']['threads']==1 and
                      request['numerics']['field_policy']=='reuse-only' and
                      current['injection_energy_keV']==F.native.ENERGY_KEV,
                      'Share only the original streaming single-worker cached-field fixed-energy native response.')
            signature=current;self.outputs.append(path.parent);self.case_plans.append(plan)
        W.require(len(set(self.outputs))==len(self.outputs) and all(
            not self.output.is_relative_to(case) and self.output!=case for case in self.outputs) and all(
            not left.is_relative_to(right) for i,left in enumerate(self.outputs) for j,right in enumerate(self.outputs) if i!=j),
            'Keep one distinct session directory and independent non-nested case outputs.')
        if declaration_binding is not None:bound(self.root,declaration_binding)
        document={'kind':SESSION_KIND+'_plan','case_plans':deepcopy(case_plan_bindings),
            'declaration':deepcopy(declaration_binding),'native_signature':signature,
            'source_sha256':sources(self.root),
            'case_order_rule':'The explicitly declared order is preserved, including unknown and already completed cases.',
            'cache_rule':'Only sealed earlier case stores supply exact nodes; qualified and failed nodes remain authoritative.',
            'store_rule':'Each case owns its native.sqlite/checkpoint/COMPLETE; the session owns only one lazy resident worker.'}
        path=self.output/'plan.json'
        if path.exists():
            W.require(W.read(path)==document,'Preserve a different native session plan or frozen producer identity.')
        else:
            W.require(not self.output.exists() or not any(self.output.iterdir()),
                      'Preserve partial shared-session metadata; use an explicitly new output.')
            save(path,document)
        self.plan=document;self.plan_binding=binding(self.root,path)
        self.worker=None;self.active=None;self.closed=False;self.next_case=0
        self.old_sources=[];self.source_bindings=[];self.completions=[];self.new_groups_this_call=0

    def __enter__(self):
        return self

    def __exit__(self,*_):
        self.close()

    def close(self):
        if self.worker is not None:self.worker.close()
        self.closed=True

    def case(self,root,output):
        W.require(not self.closed and Path(root).resolve()==self.root and self.active is None and
                  self.next_case<len(self.outputs) and Path(output).resolve()==self.outputs[self.next_case],
                  'Run every explicitly declared native-session case in order, with no simultaneous writable Store.')
        item=self.plan['case_plans'][self.next_case]
        bound(self.root,item)
        return self.case_plans[self.next_case],deepcopy(item)

    def attach(self,output,plan,plan_binding,monitor):
        expected,item=self.case(self.root,output)
        W.require(plan==expected and plan_binding==item,'The active case differs from its explicit session plan.')
        inputs={'kind':SESSION_KIND+'_case_inputs','session_plan':self.plan_binding,'case_plan':item,
            'native_signature':self.plan['native_signature'],'sealed_prior_sources':deepcopy(self.source_bindings)}
        path=Path(output)/'native-session-inputs.json';save(path,inputs)
        worker=_SessionCaseWorker(self,Path(output),plan,monitor);self.active=worker
        if self.worker is not None and self.worker.worker is not None:
            monitor.pids['native']=self.worker.worker.process.pid
        return worker,tuple(self.old_sources),binding(self.root,path)

    def retain(self,output,plan_binding):
        plan,item=self.case(self.root,output)
        W.require(plan_binding==item,'The completed native-session case plan changed.')
        output=Path(output);complete,completion_binding=_saved_case(self.root,output,item)
        artifacts=complete['artifacts']
        groups=_sealed_case_groups(self.root,output,item,plan,artifacts)
        files={'case_plan':deepcopy(item),'COMPLETE.json':completion_binding,
               **{name:deepcopy(artifacts[name]) for name in
                  ('native.sqlite','native-request.json','native-ready.json','forward-progress.json') if name in artifacts}}
        W.require('native.sqlite' in files and files['native-request.json']==plan['native_request'],
                  'The completed case must retain its own exact native store and actual request binding.')
        if groups:
            ready=W.read(bound(self.root,files['native-ready.json']))
            verifier=_Worker(self.root,output,plan,None);verifier._validate(ready)
            self.old_sources.append({'source':output,'groups':groups,'channels':ready['channels'],
                                     'injection_energy_keV':plan['injection_energy_keV']})
        self.source_bindings.append({'case_plan':deepcopy(item),'completion':completion_binding,
            'files':files,'native_group_count':len(groups),'native_unavailable_groups':sum(not row['qualified'] for row in groups)})
        self.completions.append({'case_plan':deepcopy(item),'completion':completion_binding,
            'original_trigger_id':complete['original_trigger_id'],'vertex_count':complete['vertex_count'],
            'optimization_status':complete['optimization_status'],'status':complete['status']})
        self.next_case+=1
        return complete

    def stopped(self):
        path=self.output/'STOP.json'
        if not path.exists():return False
        W.require(W.read(path)['plan']==self.plan_binding,'The session stop marker belongs to another plan.')
        return True


def request_stop(root,output):
    root,output=Path(root).resolve(),Path(output).resolve()
    plan,item=_checked(root,output,allow_measured=True)
    kind=plan['kind'].removesuffix('_plan')
    save(output/'STOP.json',{'kind':kind+'_stop','plan':item})
    return {'kind':kind,'status':'stop_requested','plan':item}


def run(root,output,*,resume=False,stop=None,native_session=None):
    root,output=Path(root).resolve(),Path(output).resolve()
    if native_session is None:plan,plan_binding=_checked(root,output,allow_measured=True)
    else:plan,plan_binding=native_session.case(root,output)
    kind=plan['kind'].removesuffix('_plan')
    is_measured=kind==measured.KIND
    array_keys=measured.ARRAY_KEYS if is_measured else ARRAY_KEYS
    complete_path=output/'COMPLETE.json'
    if complete_path.exists():
        if native_session is not None:return native_session.retain(output,plan_binding)
        complete=W.read(complete_path);W.require(complete['plan']==plan_binding,'Completed fit plan changed.')
        for item in complete['artifacts'].values():bound(root,item)
        return complete
    W.require(native_session is not None or not (output/'native-session-inputs.json').exists(),
              'Resume an unfinished shared-session case through its original declared native session, retaining its sealed cache sources.')
    if native_session is not None:
        actual,actual_binding=_checked(root,output)
        W.require(actual==plan and actual_binding==plan_binding,'The unfinished shared-session case plan changed.')
    marker=output/'STOP.json'
    if marker.exists():
        W.require(W.read(marker)['plan']==plan_binding,'The stop marker belongs to another plan.')
        if resume:marker.unlink()
        else:return {'kind':kind,'status':'stopped_before_run','plan':plan_binding}
    with np.load(bound(root,plan['observation']),allow_pickle=False) as archive:
        if is_measured:
            W.require(plan['numpy_version']==np.__version__,'Resume with the original NumPy implementation.')
            observed=archive['full_adc_codes'].astype(float)*F.digital._LSB_V
            times=archive['sample_times_from_trigger_ns'].copy()
        else:
            observed,times=archive['observed_volts'].copy(),archive['times_ns'].copy()
    W.require(F.storage.sha(np.asarray(observed,dtype='<f8',order='C'))==plan['observed_volts_sha256'] and
              times.tolist()==plan['sample_times_ns'] and plan['sigma_V']==F.SIGMA_V,
              'Keep the original full measured ADC volts, clock and nominal residual scale.')
    saved=_resume(root,output,plan_binding,array_keys);store=worker=responses=None;session_inputs=None
    monitor=F.Monitor(output);monitor.data['available_memory_before_worker_bytes']=F.available_memory()
    began=time.perf_counter();decl=plan['configuration'];stopped=False
    def checkpoint(state,arrays):
        item=_save_arrays(root,output,state,arrays,array_keys)
        W.write(output/'checkpoint.json',{'kind':kind+'_checkpoint','plan':plan_binding,
                                        'solver_state':state,'arrays':item})
        if marker.exists() or (stop is not None and stop()) or (native_session is not None and native_session.stopped()):
            raise _Stopped()
    try:
        with monitor:
            path=output/'native.sqlite'
            store=F.storage.Store(path,{'plan_sha256':plan_binding['sha256'],
                'request_sha256':plan['native_request']['sha256']},create=not path.exists())
            W.require(not list(store.keys()) or (output/'native-ready.json').exists(),
                      'Previously committed native nodes require their original readiness identity.')
            if native_session is None:
                worker=_Worker(root,output,plan,monitor);old_sources=()
            else:
                worker,old_sources,session_inputs=native_session.attach(output,plan,plan_binding,monitor)
            old_sources=(*old_sources,*_native_source_inputs(root,plan))
            responses=SourceNativeResponses(worker,store,plan['native_channels'],output,monitor,times,old_sources=old_sources)
            if is_measured:
                result,arrays=measured.solve_case(plan,plan_binding,observed,times,responses,checkpoint,saved)
            else:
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
            relative_onset=(None if is_measured and result['accepted_response_status']=='unavailable'
                            else result['accepted_free_vector'][-1])
            absolute_onset=None if relative_onset is None else plan['clock_contract']['trigger_time_ns']+relative_onset
            save(output/'result.json',{'kind':kind+'_result','plan':plan_binding,'result':result,
                'clock_contract':plan['clock_contract'],
                'accepted_first_interaction_onset_relative_ns':relative_onset,
                'accepted_first_interaction_onset_absolute_ns':absolute_onset,
                'checkpoint':binding(root,output/'checkpoint.json'),
                'scientific_status':'measured_profile_only_unresolved' if is_measured else 'numerical_proposal_only_accuracy_unresolved',
                'source_posterior_computed':False,'exact_adc_likelihood_computed':False,
                **({'saved_native_sources':deepcopy(plan['saved_native_sources'])} if 'saved_native_sources' in plan else {})})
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
    if 'saved_native_sources' in plan:receipt['saved_native_sources']=deepcopy(plan['saved_native_sources'])
    session_evidence={} if native_session is None else {'native_session':{
        'plan':native_session.plan_binding,'inputs':session_inputs,
        'native_requests_this_case_activation':0 if worker is None else worker.requests,
        'worker_loaded_this_case_activation':worker is not None and worker.load_seconds>0.,
        'scope':'One shared worker only; each case retains its own Store and all exact-node cache/failure evidence.'}}
    receipt.update(session_evidence)
    W.write(output/'native-reuse.json',receipt)
    if stopped:
        return {'kind':kind,'status':'stopped_at_solver_checkpoint','plan':plan_binding,
                'checkpoint':binding(root,output/'checkpoint.json'),'native_reuse':receipt}
    artifacts={name:binding(root,output/name) for name in
        ('result.json','checkpoint.json','native.sqlite','native-request.json','native-ready.json','forward-progress.json',
         'native-reuse.json','native-session-inputs.json')
        if (output/name).exists()}
    checkpoint_document=W.read(output/'checkpoint.json');artifacts['accepted-arrays']=checkpoint_document['arrays']
    complete={'kind':kind,'plan':plan_binding,
        'status':'completed_measured_profile_unresolved' if is_measured else 'completed_numerical_proposal_accuracy_unresolved',
        'original_trigger_id':decl['original_trigger_id'],'vertex_count':decl['vertex_count'],
        **({'energy_face':result['energy_face'],'scope':measured.SCOPE} if is_measured else {'source_mm':decl['source_mm']}),
        'optimization_status':result['optimization_status'],'result':binding(root,output/'result.json'),
        'clock_contract':plan['clock_contract'],
        'accepted_first_interaction_onset_relative_ns':relative_onset,
        'accepted_first_interaction_onset_absolute_ns':absolute_onset,
        'native_reuse':receipt,'native_started':worker is not None and worker.started,
        'native_load_seconds':0. if worker is None else worker.load_seconds,
        'elapsed_seconds':time.perf_counter()-began,'artifacts':artifacts,
        'new_transport':0,'new_noise':0,'new_exact_adc_scores':0,'source_posterior_computed':False,**session_evidence}
    save(complete_path,complete)
    if native_session is not None:return native_session.retain(output,plan_binding)
    return complete


def request_stop_cases(root,output):
    root,output=Path(root).resolve(),Path(output).resolve();path=output/'plan.json'
    W.require(root==W.ROOT and output.is_relative_to(root/'.local') and output!=root/'.local' and
              W.read(path).get('kind')==SESSION_KIND+'_plan','Stop this explicitly prepared shared native session.')
    item=binding(root,path);save(output/'STOP.json',{'kind':SESSION_KIND+'_stop','plan':item})
    return {'kind':SESSION_KIND,'status':'stop_requested','plan':item}


def run_cases(root,output,case_plan_bindings,*,resume=False,stop=None,declaration_binding=None):
    """Run only the explicit ordered cases, closing the one worker on exit."""
    with NativeFitSession(root,output,case_plan_bindings,declaration_binding=declaration_binding) as session:
        complete_path=session.output/'COMPLETE.json'
        if complete_path.exists():
            complete=W.read(complete_path)
            W.require(complete.get('kind')==SESSION_KIND and complete['plan']==session.plan_binding,
                      'The completed native session belongs to another explicit case list.')
            result=W.read(bound(session.root,complete['result']))
            W.require(result['plan']==session.plan_binding and result['case_plans']==session.plan['case_plans'],
                      'The completed native session changed its declared case order.')
            W.require(len(result['cases'])==len(session.outputs) and complete['cases']==result['cases'],
                      'Retain all original declared native-session cases and their exact completion bindings.')
            for index,row in enumerate(result['cases']):
                W.require(row['case_plan']==session.plan['case_plans'][index],
                          'A completed native-session case was removed, reordered or replaced.')
                bound(session.root,row['completion'])
                _,saved_binding=_saved_case(session.root,session.outputs[index],row['case_plan'])
                W.require(saved_binding==row['completion'],'A sealed case completion changed after session completion.')
            return complete
        marker=session.output/'STOP.json'
        if marker.exists():
            session.stopped()
            if resume:marker.unlink()
            else:return {'kind':SESSION_KIND,'status':'stopped_before_run','plan':session.plan_binding}
        started=time.perf_counter()
        def progress(status,active=None):
            document={'kind':SESSION_KIND+'_progress','status':status,'plan':session.plan_binding,
                'completed_cases':deepcopy(session.completions),'declared_case_count':len(session.outputs),
                'active_case_plan':active,'native_worker_loads_this_call':int(session.worker is not None and session.worker.started),
                'native_load_seconds_this_call':0. if session.worker is None else session.worker.load_seconds,
                'new_native_groups_this_call':session.new_groups_this_call,'elapsed_seconds_this_call':time.perf_counter()-started}
            W.write(session.output/'progress.json',document);return document
        try:
            for index,case_output in enumerate(session.outputs):
                item=session.plan['case_plans'][index]
                if session.stopped() or (stop is not None and stop()):
                    return progress('stopped_at_case_boundary',item)
                progress('running_case',item)
                case=run(session.root,case_output,resume=resume,stop=stop,native_session=session)
                if case['status'].startswith('stopped'):
                    return progress('stopped_at_solver_checkpoint',item)
                progress('completed_case')
        except BaseException as error:
            with (session.output/'failures.jsonl').open('a',encoding='utf-8') as stream:
                stream.write(json.dumps({'plan':session.plan_binding,'completed_case_plans':[
                    row['case_plan'] for row in session.completions],'error_type':type(error).__name__,'error':str(error)},allow_nan=False)+'\n')
            progress('failed_case',session.plan['case_plans'][session.next_case] if session.next_case<len(session.outputs) else None)
            raise
        result={'kind':SESSION_KIND+'_result','status':'completed_numerical_proposals_accuracy_unresolved',
            'plan':session.plan_binding,'case_plans':deepcopy(session.plan['case_plans']),
            'cases':deepcopy(session.completions),'case_count':len(session.outputs),
            'scientific_status':'numerical_proposals_only_accuracy_unresolved',
            'native_worker_loads_this_call':int(session.worker is not None and session.worker.started),
            'native_load_seconds_this_call':0. if session.worker is None else session.worker.load_seconds,
            'new_native_groups_this_call':session.new_groups_this_call,'elapsed_seconds_this_call':time.perf_counter()-started,
            'new_transport':0,'new_noise':0,'new_exact_adc_scores':0,
            'scope':'Explicit serial independent chain fits with a shared lazy worker and sealed exact-node caches; no cross-case likelihood, source selection, physical event product or scientific convergence.'}
        save(session.output/'result.json',result)
        complete={'kind':SESSION_KIND,'status':result['status'],'plan':session.plan_binding,
            'result':binding(session.root,session.output/'result.json'),'case_count':len(session.outputs),
            'cases':deepcopy(session.completions),'scientific_status':result['scientific_status']}
        save(complete_path,complete);progress('completed_numerical_proposals_accuracy_unresolved')
        return complete


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('prepare','run','stop','run-cases','stop-cases'))
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--declaration',type=Path)
    parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    if args.stage=='prepare':
        W.require(args.declaration is not None,'Bind the explicit measured or fixed-chain fit declaration.')
        result=prepare(args.root,args.declaration,args.output)
    elif args.stage=='stop':result=request_stop(args.root,args.output)
    elif args.stage=='stop-cases':result=request_stop_cases(args.root,args.output)
    else:
        event=threading.Event();previous=signal.signal(signal.SIGINT,lambda *_:event.set())
        try:
            if args.stage=='run-cases':
                W.require(args.declaration is not None,'Bind the explicit ordered native-session declaration.')
                decl=W.read(args.declaration)
                W.require(decl.get('kind')==SESSION_DECLARATION_KIND,'Use the explicit native-session declaration kind.')
                result=run_cases(args.root,args.output,decl['case_plans'],resume=args.resume,stop=event.is_set,
                                 declaration_binding=binding(Path(args.root).resolve(),args.declaration.resolve()))
            else:result=run(args.root,args.output,resume=args.resume,stop=event.is_set)
        finally:signal.signal(signal.SIGINT,previous)
    print(json.dumps(result,allow_nan=False))


if __name__=='__main__':main()
