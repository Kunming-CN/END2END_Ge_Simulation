"""Explicit resumable q7 times native-guided joint(atom,E2) preparation.

prepare saves declared metadata. run is a NEW SCIENTIFIC STAGE: it constructs
the exact saved-model q7 marginal, forms native numerical energy inputs/models,
draws one atom/E2 pair per original point and evaluates each new true target.
No new position, native, ADC likelihood or conditional-noise draw runs here.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import signal
import threading
import time

import numpy as np

import gegi_photon_chain_integral_runner as shared
from gegi_photon_chain_atom_marginal_runner import _write_progress

W=shared.W
KIND='gegi_native_energy_joint_photon_chain_preparation_v1'
DECLARATION_KIND=KIND+'_declaration'
AVAILABLE_STATUS='prepared_native_joint_energy_samples'
UNAVAILABLE_STATUS='unavailable_native_joint_energy_proposal_no_samples'
FAMILY_FIELDS=('source_mm','incident_keV','vertex_count','branch','interaction_order')
binding=shared.binding
bound=shared.bound
save=shared.save
save_npz=shared.save_npz
SCOPE=('Reuse every original saved position/first-onset point under its exact normalized q7 marginal; '
    'replace only its numerical joint(original atom,E_second) draw with an explicitly declared native-linear energy guide. '
    'The true target is unchanged rho_j times the original explicit uniform-onset density, divided by '
    'q7*q(atom,E_second|position,time). Original physical p_j is included in rho_j exactly once. '
    'No old q8, E_second, selected atom, ADC score or selection denominator enters the new estimator. '
    'Every original point/zero/unknown and original N remains; no source/N/order/line prior, self-normalization, '
    'source posterior, event recovery, numerical convergence or calibrated precision is supplied.')


def _finite(value):return type(value) in (int,float) and math.isfinite(value)


def _read(root,item,files):
    path=bound(root,item)
    W.require(item['ref'] not in files or files[item['ref']]==item,'Conflicting joint-energy input hashes.')
    files[item['ref']]=deepcopy(item)
    return W.read(path)


def _source(root,decl,files):
    prepared,records=shared._preparation(root,decl['source_preparation'])
    files[decl['source_preparation']['ref']]=deepcopy(decl['source_preparation'])
    W.require(prepared['kind']==shared.ATOM_PREPARATION_KIND,'Use the genuine saved complete original-atom preparation as position/roster provenance.')
    plan=_read(root,prepared['plan'],files);configuration=plan['configuration']
    W.require(decl['source_model']==prepared['mixture_model']==configuration['mixture_model'] and
              decl['original_trigger_id']==prepared['original_trigger_id'] and decl['onset_prior']==prepared['onset_prior'] and
              prepared['target_family']['vertex_count']==2 and prepared['target_family']['branch']=='escape',
              'Keep the same source/line/N2/escape/order, exact original q8 model and explicit physical onset prior.')
    model=_read(root,decl['source_model'],files)
    W.require(_read(root,prepared['model'],files)==model,'The original numerical model body changed; do not substitute a new fitted shape.')
    packet=None;rosters=[]
    if prepared['status']=='prepared_complete_atom_samples':
        packet=_read(root,prepared['continuous_proposal_samples'],files);n=prepared['original_stratum_denominator']
        W.require(packet['proposal']==model and packet['proposal_sha256']==W.digest(model) and packet['seed']==prepared['proposal_seed'] and
                  packet['declared_samples']==len(packet['samples'])==len(records)==n and
                  [row['sample_index'] for row in packet['samples']]==list(range(n)),
                  'Reuse the whole original continuous packet/body/semantic digest and every index; do not sample or reweight old q8.')
        for spec in prepared['records']:rosters.append(_read(root,spec['atom_proposal'],files)['result'])
    else:W.require(not records,'An unavailable source has no invented position samples.')
    return prepared,records,configuration,model,packet,rosters


def _versions(root,prepared):
    names=('gegi_photon_chain_native_energy_prepare.py','gegi_photon_chain_native_energy_input.py',
        'gegi_photon_chain_native_energy_guide.py','gegi_photon_chain_position_time_proposal.py',
        'gegi_photon_chain_atom_marginal_runner.py','gegi_photon_chain_integral_runner.py',
        'gegi_photon_chain_basis_response.py','gegi_photon_chain_response.py','gegi_photon_chain_adc.py',
        'gegi_photon_chain_fit.py','gegi_photon_chain_proposal_prepare.py','gegi_photon_chain_target.py',
        'gegi_photon_chain_density.py','gegi_photon_vertex_density.py','gegi_physical_history_native.py',
        'gegi_candidate_latent_prepare.py','gegi_full_context_proposal.py','gegi_conditional_proposal_metric.py',
        'gegi_latent_history_proposal.py','gegi_geometry_history_proposal.py','gegi_photon_chain_proposal.py',
        'gegi_photon_chain_proposal_mixture.py','gegi_digital_readout.py','gegi_pulse_stream.py','gegi_event_store.py',
        'scenario_workflow.py')
    result={'tools/'+name:W.sha(root/'tools'/name) for name in names}
    if 'physical-context' in prepared['artifacts']:
        summary=W.read(bound(root,prepared['artifacts']['physical-context']))
        for ref in summary.get('source_sha256',{}):result[ref]=W.sha(W.safe_path(root,ref))
    return result


def prepare(root,declaration_path,output):
    root,declaration_path,output=(Path(path).resolve() for path in (root,declaration_path,output))
    W.require(root==W.ROOT and declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local') and
              output!=root/'.local' and (not output.exists() or not any(output.iterdir())),
              'Declare a new independent project-local native-energy preparation; preserve old operations.')
    item=binding(root,declaration_path);decl=W.read(declaration_path);files={item['ref']:item}
    seed=decl['joint_energy_seed'];df=decl['df'];epsilon=decl['physical_mass_fraction']
    W.require(decl.get('kind')==DECLARATION_KIND and type(seed) is int and 0<=seed<2**64 and
              _finite(df) and df>0. and _finite(epsilon) and 0.<epsilon<=1.,
              'Explicitly declare a uint64 joint-energy seed, positive df and positive numerical physical-mass fraction <=1.')
    prepared,records,configuration,model,packet,rosters=_source(root,decl,files)
    prior=decl['onset_prior'];support=prior['support_ns'];width=support[1]-support[0]
    W.require(prior['kind']=='uniform_first_interaction_relative_to_original_trigger' and len(support)==2 and
              all(_finite(value) for value in support) and _finite(width) and width>0.,
              'Retain the bound explicit physical uniform onset model; original pre-frame support is a different contract.')
    basis=_read(root,decl['site_basis_complete'],files);basis_plan=_read(root,basis['plan'],files)
    W.require(basis['kind']=='gegi_photon_chain_site_basis_v1' and basis['status']=='completed_site_basis_collection' and
              basis['preparation_result']==basis_plan['preparation_result']==decl['source_preparation'] and
              basis['target_family']==prepared['target_family'] and basis['slots']==basis_plan['slots'],
              'Use the actual sealed independent site bases for the original preparation, including all unknown/zero slots.')
    for artifact in basis['artifacts'].values():bound(root,artifact);files[artifact['ref']]=deepcopy(artifact)
    previous=_read(root,decl['previous_marginal_plan'],files)
    W.require(previous['kind']=='gegi_photon_chain_atom_marginal_execution_v1_plan' and
              previous['preparation_result']==decl['source_preparation'] and
              previous['configuration']['atom_noise_policy']=='independent_per_atom' and len(previous['slots'])==len(records),
              'Bind the real previous marginal plan to authenticate occupied noise streams; do not assume a hard-coded seed range.')
    occupied=set();ordinal=0
    for index,(old,spec,roster) in enumerate(zip(previous['slots'],prepared['records'],rosters,strict=True)):
        W.require(old['sample_index']==spec['sample_index']==index and old['source_record']==spec['record'] and
                  old['roster_binding']==spec['atom_proposal'] and len(old['atoms'])==len(roster.get('full_roster') or []),
                  'Read all original occupied atom-noise streams, never a selected-positive subset.')
        for j,row in enumerate(old['atoms']):
            value=row['noise_seed']
            W.require(row['atom_index']==j and row['noise_seed_ordinal']==ordinal and type(value) is int and
                      0<=value<2**64 and value not in occupied,'Keep the actual distinct saved marginal-noise seed ledger.')
            occupied.add(value);ordinal+=1
    W.require(seed not in occupied and seed not in (prepared['seed'],prepared['atom_seed']),
              'The new joint-energy stream collides with an authenticated previous noise/position/atom stream.')
    from gegi_photon_chain_adc import _observation
    observation,_,_,_=_observation(root,decl,files)
    W.require(observation['native_response_identity']==basis['native_response_identity'] and
              observation['native_channels']==basis['native_channels'],
              'Keep the exact all34 original ADC/native/field/clock identity without changing gain or cropping samples.')
    plan={'kind':KIND+'_plan','declaration':item,'configuration':deepcopy(decl),'physical_configuration':deepcopy(configuration),
        'source_preparation':deepcopy(decl['source_preparation']),'source_model':deepcopy(decl['source_model']),
        'source_continuous_packet':deepcopy(prepared['continuous_proposal_samples']),
        'site_basis_complete':deepcopy(decl['site_basis_complete']),'full_context_prepared':deepcopy(decl['full_context_prepared']),
        'target_family':deepcopy(prepared['target_family']),'original_stratum_denominator':prepared['original_stratum_denominator'],
        'original_position_time_seed':prepared['proposal_seed'],'joint_energy_seed':seed,'observation_identity':observation,
        'random_stream_exclusion':{'previous_marginal_plan':deepcopy(decl['previous_marginal_plan']),
            'occupied_noise_seed_count':len(occupied),'original_position_time_seed':prepared['proposal_seed'],
            'original_atom_seed':prepared['atom_seed'],'new_joint_seed_has_no_collision':True},
        'input_bindings':list(files.values()),'source_sha256':_versions(root,prepared),
        'prepare_status':'metadata_only_scientific_run_not_started',
        'run_operations':['exact_saved_q8_marginal_model','native_projected_energy_inputs','numerical_energy_guide_models',
                          'fresh_joint_atom_energy_draws','true_original_atom_targets'],
        'scope':SCOPE}
    output.mkdir(parents=True,exist_ok=True);save(output/'plan.json',plan)
    return {'kind':KIND,'status':'prepared_metadata_only','plan':binding(root,output/'plan.json'),'new_scientific_operations':0}


def checked(root,output):
    root,output=Path(root).resolve(),Path(output).resolve()
    W.require(root==W.ROOT and output.is_relative_to(root/'.local') and output!=root/'.local','Use the explicit saved native-energy output.')
    plan=W.read(output/'plan.json');W.require(plan['kind']==KIND+'_plan','Use the declared native joint-energy plan.')
    for item in plan['input_bindings']:bound(root,item)
    for ref,digest in plan['source_sha256'].items():bound(root,{'ref':ref,'sha256':digest})
    return plan,binding(root,output/'plan.json')


def request_stop(root,output):
    root,output=Path(root).resolve(),Path(output).resolve();_,item=checked(root,output)
    save(output/'STOP.json',{'kind':KIND+'_stop','plan':item})
    return {'kind':KIND,'status':'stop_requested','plan':item}


class _Stopped(Exception):pass


def _input(root,folder,index,provider,plan,item,point):
    path=folder/'input.json';array_path=folder/'input.npz';basis={'plan':item,'sample_index':index}
    if path.exists():
        document=W.read(path);W.require(document['bindings']==basis,'The saved energy input belongs to another slot/plan.')
        y=A=None
        if document['arrays'] is not None:
            with np.load(bound(root,document['arrays']),allow_pickle=False) as arrays:y,A=arrays['y'].copy(),arrays['A'].copy()
            W.require(shared._array_sha(y)==document['identity']['y_sha256'] and shared._array_sha(A)==document['identity']['A_sha256'],
                      'The saved same-slot numerical energy arrays changed their canonical hashes.')
        return document,y,A,False
    if array_path.exists():
        with np.load(array_path,allow_pickle=False) as arrays:
            metadata=json.loads(arrays['metadata_utf8'].tobytes());y,A=arrays['y'].copy(),arrays['A'].copy()
        W.require(metadata['bindings']==basis,'Recover only the same already saved numerical energy arrays.')
        document={**metadata['input'],'arrays':binding(root,array_path)};formed=False
        W.require(shared._array_sha(y)==document['identity']['y_sha256'] and shared._array_sha(A)==document['identity']['A_sha256'],
                  'The pending numerical input arrays do not match their saved identity.')
    else:
        began=time.perf_counter();value=provider.for_slot(index);elapsed=time.perf_counter()-began
        document={key:deepcopy(value[key]) for key in ('kind','status','reason','identity','roster_binding','position_time_point',
                   'input_bindings','source_sha256')}
        W.require(document['position_time_point']==point or
                  document['status']!='available_native_energy_guide_input' and document['position_time_point'] is None,
                  'The numerical input changed an original position/onset coordinate.')
        document.update(bindings=basis,elapsed_seconds=elapsed,arrays=None);y,A=value['y'],value['A'];formed=True
        if y is not None and A is not None:
            save_npz(array_path,{'bindings':basis,'input':document},y=y,A=A);document['arrays']=binding(root,array_path)
    save(path,document)
    return document,y,A,formed


def _target(source,sample,plan,item,packet_binding,context,context_error,request):
    import gegi_photon_chain_proposal_prepare as physical
    family=plan['target_family'];branch=family['branch'];cfg=plan['physical_configuration'];prior=plan['configuration']['onset_prior']
    record={'kind':KIND+'_sample','plan':item,'proposal_samples':packet_binding,'sample_index':sample['sample_index'],
        'sample_id':sample['sample_id'],'seed':sample['seed'],'joint_energy_seed':sample['seed'],
        'original_position_time_seed':plan['original_position_time_seed'],'source_continuous_record':sample['source_continuous_record'],
        'position_time_source_packet':plan['source_continuous_packet'],'roster_binding':sample['roster_binding'],
        'original_trigger_id':source['original_trigger_id'],'source_id':cfg['source_id'],
        'stratum':deepcopy(family),'target_family':deepcopy(family),'proposal_draw':deepcopy(sample),
        'selected_atom_identity':deepcopy(sample['selected_atom_identity']),'selected_atom_index':sample['selected_atom_index'],
        'selected_physical_atom_mass':sample['selected_physical_atom_mass'],
        'logq_position_time':sample['logq_position_time'],'logq_atom_energy':sample['logq_atom_energy'],'logq_joint':sample['logq_joint'],
        'guide_binding':sample['guide_binding'],'joint_draw':sample['joint_draw'],'joint_uniforms':sample['joint_uniforms'],
        'clock_contract':deepcopy(source['clock_contract']),'onset_prior':deepcopy(prior),
        'onset_relative_ns':source['onset_relative_ns'],'first_interaction_onset_absolute_ns':source.get('first_interaction_onset_absolute_ns'),
        'native_request':deepcopy(cfg['native_request']),'geometry':deepcopy(cfg['geometry']),
        'native_model':{'ref':request['model_ref'],'sha256':request['model_sha256']},'horizon_ns':cfg['horizon_ns'],
        'native_input':{'kind':physical.chain.NATIVE_KIND,'status':'saved_site_basis_composition_only','group':None,
                        'site_basis_complete':plan['site_basis_complete']},
        'native_status':'unknown_joint_proposal_or_target','evaluation':None,'history':None,
        'physical_branch_density':None,'target_flags':None,'importance':physical._unknown('unknown_joint_energy_proposal'),
        'target_evaluation_attempted':False,'physical_context_error':deepcopy(context_error),
        'position_time_reused_without_new_draw':True,'old_energy_selected_atom_score_or_q8_reused':False,
        'new_native':0,'new_noise':0,'new_adc_scores':0}
    if sample['status']!='sampled_native_joint_energy' or not _finite(sample['logq_joint']):return record
    free=sample['free_vector'];lo,hi=prior['support_ns'];width=hi-lo
    record.update(vertices_mm=np.asarray(free[:6]).reshape(2,3).tolist(),last_deposit_keV=free[6],
                  onset_in_declared_target_support=lo<=free[-1]<=hi)
    if not record['onset_in_declared_target_support']:
        record.update(importance=physical._zero('outside_explicit_physical_uniform_onset_target',sample['logq_joint']),
                      native_status='not_requested_known_zero_onset_target')
        return record
    if context is None:return record
    record['target_evaluation_attempted']=True
    try:
        evaluation=physical.target.evaluate(crystal=context['crystal'],source_mm=family['source_mm'],vertices_mm=record['vertices_mm'],
            incident_keV=family['incident_keV'],kernel=context['kernel'],atom_identity=sample['selected_atom_identity'],
            rate_at=context['rate_at'],outgoing_total=context['outgoing_total'],coefficient_support_keV=context['coefficient_support_keV'],
            last_deposit_keV=free[6],source_model=context['source_model'],azimuth_samples=cfg['azimuth_samples'],
            angular_model=context['angular_models'][family['incident_keV']])
        flags=evaluation['target_flags'][branch];factor=evaluation[branch]
        history=physical.target.canonical_history(evaluation,branch=branch,history_id=sample['sample_id'],source_id=cfg['source_id'])
        record.update(evaluation=evaluation,history=history,physical_branch_density=factor,target_flags=flags,
            importance=physical._weight(factor,flags,sample['logq_joint'],width),
            native_status='not_requested_physical_zero' if flags['is_physical_zero'] else
                          'unknown_physical_target' if flags['is_unknown'] else 'awaiting_site_basis_composition')
    except (ValueError,FloatingPointError,OverflowError,W.ControlError) as error:
        record['physical_evaluation_error']={'error_type':type(error).__name__,'reason':str(error)}
    return record


def _complete(root,output,item,result):
    result_binding=binding(root,output/'result.json')
    complete={'kind':KIND+'_completion','status':result['status'],'plan':item,'result':result_binding,
        'original_stratum_denominator':result['original_stratum_denominator'],'retained_sample_count':result['retained_sample_count'],
        'execution_counts_this_activation':result['execution_counts_this_activation'],
        'completed_scientific_steps':result['completed_scientific_steps'],'saved_phase_elapsed_seconds':result['saved_phase_elapsed_seconds'],
        'artifacts':{**result['artifacts'],'result':result_binding},'new_native':0,'new_adc_scores':0,'new_noise':0,'scope':SCOPE}
    save(output/'COMPLETE.json',complete);return complete


def run(root,output,*,resume=False,stop=None):
    import gegi_photon_chain_position_time_proposal as q7
    import gegi_photon_chain_native_energy_guide as guide
    import gegi_photon_chain_proposal_prepare as physical
    from gegi_photon_chain_native_energy_input import NativeEnergyInputs
    root,output=Path(root).resolve(),Path(output).resolve();plan,item=checked(root,output);decl=plan['configuration']
    marker=output/'STOP.json'
    if marker.exists():
        W.require(W.read(marker)['plan']==item,'The stop marker belongs to another joint-energy preparation.')
        if resume:marker.unlink()
    if (output/'COMPLETE.json').exists():
        complete=W.read(output/'COMPLETE.json');W.require(complete['plan']==item,'The completed preparation changed its plan.')
        for value in complete['artifacts'].values():bound(root,value)
        return complete
    if (output/'result.json').exists():
        result=W.read(output/'result.json');W.require(result['plan']==item,'The saved result belongs to another native-energy plan.')
        for value in result['artifacts'].values():bound(root,value)
        return _complete(root,output,item,result)
    def boundary():
        if marker.exists() or (stop is not None and stop()):raise _Stopped()
    prepared,source_records,cfg,model,source_packet,rosters=_source(root,decl,{})
    artifacts={};samples=[];records=[];counts={'q7_models_constructed':0,'native_energy_inputs':0,'energy_guide_models_fitted':0,
        'joint_energy_draws':0,'q7_density_evaluations':0,'target_evaluations':0}
    completed={key:0 for key in counts};times={key:0. for key in ('q7_model_seconds','input_seconds','energy_guide_seconds','draw_seconds','q7_density_seconds','target_seconds')}
    active={'phase':'starting','sample_index':None}
    def progress(phase,index):
        active.update(phase=phase,sample_index=index)
        _write_progress(output/'progress.json',{'kind':KIND+'_progress','plan':item,**active,
            'saved_joint_draws':len(samples),'saved_target_records':len(records),'original_stratum_denominator':plan['original_stratum_denominator'],
            'execution_counts_this_activation':counts,'completed_scientific_steps':completed,'saved_phase_elapsed_seconds':times})
    try:
        boundary();path=output/'position-time-model.json'
        if path.exists():position_model=W.read(path)
        else:
            progress('construct_q7',None);began=time.perf_counter();position_model=q7.model(root,decl['source_model'])
            position_model.update(preparation_plan=item,construction_elapsed_seconds=time.perf_counter()-began)
            counts['q7_models_constructed']+=1;save(path,position_model)
        W.require(position_model['source_model']==decl['source_model'] and position_model['preparation_plan']==item,
                  'Keep the one saved normalized position-time marginal and its actual source binding.')
        completed['q7_models_constructed']=1;times['q7_model_seconds']=position_model['construction_elapsed_seconds']
        position_model_binding=binding(root,path);artifacts['position-time-model']=position_model_binding
        mapped_binding=None
        if source_packet is not None and position_model['status']==q7.AVAILABLE:
            path=output/'position-time-samples.json'
            if path.exists():mapped=W.read(path)
            else:mapped=q7.map_saved_packet(root,plan['source_continuous_packet'],position_model_binding);save(path,mapped)
            W.require(mapped['source_packet']==plan['source_continuous_packet'] and mapped['position_time_model']==position_model_binding,
                      'Keep the exact original complete coordinate packet and q7 model binding.')
            mapped_binding=binding(root,path);artifacts['position-time-samples']=mapped_binding
        seed=plan['joint_energy_seed'];rng=np.random.Generator(np.random.PCG64(seed))
        if source_packet is not None:
            with NativeEnergyInputs(root,preparation_result=decl['source_preparation'],site_basis_complete=decl['site_basis_complete'],
                full_context_prepared=decl['full_context_prepared'],original_trigger_id=decl['original_trigger_id'],
                onset_support_ns=decl['onset_support_ns']) as provider:
                for index,old in enumerate(source_packet['samples']):
                    boundary();folder=output/'slots'/str(index);free=old['free_vector']
                    point=[free[k] for k in (0,1,2,3,4,5,7)] if type(free) is list and len(free)==8 and all(_finite(free[k]) for k in (0,1,2,3,4,5,7)) else None
                    path=folder/'position-time-density.json'
                    if path.exists():density=W.read(path)
                    else:
                        value=None;reason=None;attempted=False;elapsed=0.
                        if point is not None and position_model['status']==q7.AVAILABLE:
                            began=time.perf_counter();attempted=True;counts['q7_density_evaluations']+=1
                            try:
                                progress('q7_density',index);raw=q7.logq(position_model,point)
                                if _finite(raw):value=float(raw)
                                else:reason='The original saved point has no finite q7 density; retain numerical unknown.'
                            except (ValueError,FloatingPointError,OverflowError,W.ControlError) as error:reason=str(error)
                            elapsed=time.perf_counter()-began
                        else:reason='The original point or complete normalized q7 model is unavailable.'
                        density={'kind':KIND+'_position_time_density','plan':item,'sample_index':index,'model':position_model_binding,
                            'position_time_point':point,'logq_position_time':value,'reason':reason,
                            'evaluation_attempted':attempted,'elapsed_seconds':elapsed};save(path,density)
                    W.require(density['plan']==item and density['model']==position_model_binding and density['position_time_point']==point,
                              'Keep this saved point and its one q7 density evaluation.')
                    artifacts['q7-'+str(index)]=binding(root,path);guide_path=folder/'guide.json'
                    completed['q7_density_evaluations']+=int(density['evaluation_attempted']);times['q7_density_seconds']+=density['elapsed_seconds']
                    if guide_path.exists():energy_model=W.read(guide_path)
                    else:
                        if density['logq_position_time'] is not None:
                            progress('native_energy_input',index);input_doc,y,A,formed=_input(root,folder,index,provider,plan,item,point)
                            counts['native_energy_inputs']+=int(formed);artifacts['input-'+str(index)]=binding(root,folder/'input.json')
                        else:input_doc={'status':'not_evaluated_unavailable_q7','reason':density['reason'],'identity':{
                            'sample_index':index,'original_trigger_id':decl['original_trigger_id'],'position_time_point':point,
                            'target_family':{key:deepcopy(plan['target_family'][key]) for key in FAMILY_FIELDS},
                            'observed_shape':plan['observation_identity']['full_shape']}};y=A=None
                        if y is not None and A is not None:
                            progress('fit_native_energy_guide',index);began=time.perf_counter()
                            energy_model=guide.build_model(y,A,rosters[index],df=decl['df'],physical_mass_fraction=decl['physical_mass_fraction'],identity=input_doc['identity'])
                            energy_model['elapsed_seconds']=time.perf_counter()-began;counts['energy_guide_models_fitted']+=1
                            energy_model['numerical_model_constructed']=True
                        else:energy_model={'kind':guide.KIND,'status':'unavailable_native_energy_guide','reason':input_doc['reason'],
                            'identity':input_doc['identity'],'numerical_model_constructed':False,'elapsed_seconds':0.}
                        energy_model.update(preparation_plan=item,input_binding=binding(root,folder/'input.json') if (folder/'input.json').exists() else None)
                        save(guide_path,energy_model)
                    guide_binding=binding(root,guide_path);artifacts['guide-'+str(index)]=guide_binding
                    W.require(energy_model['preparation_plan']==item,'The saved per-slot energy guide belongs to another plan.')
                    if energy_model['status']==guide.AVAILABLE:
                        W.require(energy_model['identity']['position_time_point']==point,'The saved available guide changed its original position/time point.')
                    if energy_model['input_binding'] is not None:
                        input_doc=W.read(bound(root,energy_model['input_binding']));artifacts['input-'+str(index)]=energy_model['input_binding']
                        if input_doc['arrays'] is not None:
                            bound(root,input_doc['arrays']);artifacts['input-arrays-'+str(index)]=input_doc['arrays']
                        completed['native_energy_inputs']+=1;times['input_seconds']+=input_doc['elapsed_seconds']
                    completed['energy_guide_models_fitted']+=int(energy_model['numerical_model_constructed']);times['energy_guide_seconds']+=energy_model['elapsed_seconds']
                    before={'kind':KIND+'_joint_rng_before','plan':item,'sample_index':index,'seed':seed,
                            'rng_kind':'PCG64','numpy_version':np.__version__,'state':deepcopy(rng.bit_generator.state)}
                    save(folder/'rng-before.json',before);draw_path=folder/'draw.json'
                    if draw_path.exists():draw_doc=W.read(draw_path);draw=draw_doc['draw']
                    else:
                        progress('joint_atom_energy_draw',index);began=time.perf_counter();draw=guide.draw(energy_model,rng,sample_index=index,seed=seed)
                        counts['joint_energy_draws']+=1
                        draw_doc={'kind':KIND+'_saved_joint_draw','plan':item,'guide':guide_binding,'draw':draw,
                                  'elapsed_seconds':time.perf_counter()-began};save(draw_path,draw_doc)
                    W.require(draw_doc['plan']==item and draw_doc['guide']==guide_binding and draw['sample_index']==index and
                              draw['seed']==seed and draw['model_sha256']==W.digest(energy_model) and
                              draw['raw_draw']['rng_before']==before['state'] and draw['raw_draw']['numpy_version']==np.__version__,
                              'Resume the exact declared per-index three uniforms/model/RNG state without drawing again or moving the stream.')
                    rng.bit_generator.state=deepcopy(draw['raw_draw']['rng_after'])
                    completed['joint_energy_draws']+=1;times['draw_seconds']+=draw_doc['elapsed_seconds']
                    draw_binding=binding(root,draw_path);artifacts['draw-'+str(index)]=draw_binding
                    log7=density['logq_position_time'];loge=draw['logq_joint_atom_energy'];joint=log7+loge if _finite(log7) and _finite(loge) else None
                    if not _finite(joint):joint=None
                    sample={'kind':KIND+'_proposal_draw','sample_index':index,'sample_id':f'{KIND}:{item["sha256"]}:{index}',
                        'seed':seed,'joint_energy_seed':seed,'original_position_time_seed':prepared['proposal_seed'],
                        'position_time_point':point,'free_vector':deepcopy(draw['free_vector']),
                        'selected_atom_identity':deepcopy(draw['selected_atom_identity']),'selected_atom_index':draw['selected_atom_index'],
                        'selected_physical_atom_mass':draw.get('original_physical_atom_mass'),
                        'logq_position_time':log7,'logq_atom_energy':loge,'logq_joint':joint,
                        'guide_binding':guide_binding,'joint_draw':draw_binding,'joint_uniforms':deepcopy(draw['raw_draw']['uniforms']),
                        'source_continuous_record':deepcopy(prepared['records'][index]['record']),
                        'roster_binding':deepcopy(prepared['records'][index]['atom_proposal']),
                        'source_position_time_provenance':{'source_packet':plan['source_continuous_packet'],'source_sample_index':index,
                            'source_sample_id':old['sample_id'],'source_seed':old['seed'],'source_free_vector8':deepcopy(free),
                            'old_second_deposit_not_used':free[6] if type(free) is list and len(free)==8 else None,
                            'old_q8_diagnostic_not_used':old['logq_continuous']},
                        'status':'sampled_native_joint_energy' if draw['status']=='sampled_normalized_joint_atom_energy' and joint is not None else
                                 'unknown_native_joint_energy_sample'}
                    samples.append(sample);progress('joint_slot_saved',index);boundary()
        packet={'kind':KIND+'_samples','plan':item,'model':position_model_binding,'seed':seed,'joint_energy_seed':seed,
            'original_position_time_seed':prepared['proposal_seed'],'declared_samples':plan['original_stratum_denominator'],
            'retained_samples':len(samples),'source_position_time_packet':plan['source_continuous_packet'],
            'position_time_samples':mapped_binding,'samples':samples,'rng_kind':'PCG64','numpy_version':np.__version__,
            'rng_after':deepcopy(rng.bit_generator.state),'new_position_time_draws':0}
        save(output/'proposal-samples.json',packet);packet_binding=binding(root,output/'proposal-samples.json');artifacts['samples']=packet_binding
        context_bundle=None;request=W.read(bound(root,cfg['native_request']))
        for sample,source in zip(samples,source_records,strict=True):
            boundary();index=sample['sample_index'];path=output/'records'/('sample-'+str(index).zfill(8)+'.json')
            if path.exists():record=W.read(path)
            else:
                if sample['status']=='sampled_native_joint_energy' and context_bundle is None:
                    try:
                        context,_,summary=physical._context(root,cfg,model,{});error=None
                        summary['reference_atom_identity_validation']=summary.pop('atom_identity_validation')
                        summary['scope']='Physical-input context only. The old model atom is reference provenance; each newly drawn original identity has its own true target record.'
                    except (OSError,ValueError,KeyError,StopIteration,W.ControlError) as failure:
                        context=None;error={'status':'unavailable_declared_physical_context','error_type':type(failure).__name__,'reason':str(failure)};summary=error
                    save(output/'physical-context.json',summary);context_bundle=(context,error)
                progress('true_atom_target',index);began=time.perf_counter()
                record=_target(source,sample,plan,item,packet_binding,*(context_bundle or (None,None)),request)
                record['elapsed_seconds']=time.perf_counter()-began;counts['target_evaluations']+=int(record['target_evaluation_attempted']);save(path,record)
            W.require(record['plan']==item and record['proposal_samples']==packet_binding and record['proposal_draw']==sample and record['kind']==KIND+'_sample',
                      'Reuse only the exact new joint proposal/history record, not an old selected atom or terminal energy.')
            value=binding(root,path);artifacts['sample-'+str(index)]=value
            completed['target_evaluations']+=int(record['target_evaluation_attempted']);times['target_seconds']+=record['elapsed_seconds']
            records.append({'sample_index':index,'seed':seed,'record':value,'target_status':record['importance']['target_status'],
                'weight_status':record['importance']['weight_status'],'native_status':record['native_status']})
            progress('target_slot_saved',index);boundary()
        if (output/'physical-context.json').exists():artifacts['physical-context']=binding(root,output/'physical-context.json')
        result={'kind':KIND,'status':AVAILABLE_STATUS if samples else UNAVAILABLE_STATUS,'plan':item,'declaration':plan['declaration'],
            'model':position_model_binding,'model_status':position_model['status'],'model_reason':position_model.get('reason'),
            'source_model':decl['source_model'],'source_preparation':decl['source_preparation'],'site_basis_complete':decl['site_basis_complete'],
            'full_context_prepared':decl['full_context_prepared'],'position_time_samples':mapped_binding,
            'proposal_samples':packet_binding,'fit_complete':None,'saved_case_complete':None,
            'proposal_source_kind':'saved_position_time_marginal_with_native_joint_atom_energy',
            'stratum':deepcopy(prepared['target_family']),'target_family':deepcopy(prepared['target_family']),
            'original_trigger_id':decl['original_trigger_id'],'onset_prior':deepcopy(decl['onset_prior']),
            'seed':seed,'joint_energy_seed':seed,'original_position_time_seed':prepared['proposal_seed'],
            'original_stratum_denominator':plan['original_stratum_denominator'],'declared_draw_count':plan['original_stratum_denominator'],
            'retained_sample_count':len(records),'records':records,'position_time_source_packet':plan['source_continuous_packet'],
            'random_stream_exclusion':plan['random_stream_exclusion'],
            'measure_contract':{'position_time_measure':'d3r_first d3r_second dt in mm^6 ns',
                'conditional_energy_measure':'Original complete empirical atom counting times dE_second in keV',
                'joint_proposal_rule':'q7(position,time)*q(original_atom,E_second|position,time), normalized factors; old q8 is not used',
                'physical_target_rule':'Original rho_j times the explicitly retained 1/onset_width, with physical p_j exactly once',
                'importance_weight_units':'dimensionless','self_normalized':False,'old_selection_denominator_applied':False},
            'execution_counts_this_activation':counts,'completed_scientific_steps':completed,'saved_phase_elapsed_seconds':times,
            'input_bindings':plan['input_bindings'],'source_sha256':plan['source_sha256'],
            'artifacts':artifacts,'new_native':0,'new_adc_scores':0,'new_noise':0,'new_position_time_draws':0,
            'source_posterior_computed':False,'scope':SCOPE}
        save(output/'result.json',result);result_binding=binding(root,output/'result.json')
        return _complete(root,output,item,result)
    except _Stopped:return {'kind':KIND,'status':'stopped_after_saved_scientific_step','plan':item,'saved_draws':len(samples),'saved_records':len(records)}
    except BaseException as error:
        with (output/'failures.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps({'plan':item,**active,'error_type':type(error).__name__,'error':str(error)},allow_nan=False)+'\n')
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=('prepare','run','stop'))
    parser.add_argument('--root',type=Path,default=W.ROOT);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--declaration',type=Path);parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    if args.stage=='prepare':
        W.require(args.declaration is not None,'Bind the explicit new native-energy scientific operation.')
        result=prepare(args.root,args.declaration,args.output)
    elif args.stage=='stop':result=request_stop(args.root,args.output)
    else:
        stop=threading.Event();previous=signal.signal(signal.SIGINT,lambda *_:stop.set())
        try:result=run(args.root,args.output,resume=args.resume,stop=stop.is_set)
        finally:signal.signal(signal.SIGINT,previous)
    print(json.dumps({key:result[key] for key in ('kind','status','plan','result') if key in result},allow_nan=False))


if __name__=='__main__':main()
