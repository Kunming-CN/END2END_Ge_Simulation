"""Explicit resumable samples and physical weights for one fixed chain stratum.

The new declared uniform first-onset model is independent of old ADC pre-frame
support. Every original proposal draw remains, including physical zeros and
numeric/physical unknowns. No native, ADC, noise, fit or selection is run.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path

import numpy as np

import gegi_candidate_latent_prepare as context_loader
import gegi_photon_chain_density as chain
import gegi_photon_chain_proposal as proposal
import gegi_photon_chain_target as target
import scenario_workflow as W

KIND='gegi_fixed_stratum_photon_chain_proposal_preparation_v1'
DECLARATION_KIND=KIND+'_declaration'
ONSET_KIND='uniform_first_interaction_relative_to_original_trigger'
SCOPE=('One fixed source/line/original atom/N/order/cell/terminal-branch physical chain submeasure '
    'with an explicitly new uniform first-interaction onset model relative to its original trigger. '
    'The proposal has full continuous support and is never cut or resampled. Original atom mass '
    'is already in the chain density; no extra atom/N/order/branch/line prior, 1/N!, selection '
    'denominator, self-normalization, source posterior or full-source likelihood is supplied. '
    'Physical zeros and all numerical/support unknowns retain the original draw index and count.')


def binding(root,path):
    return {'ref':path.relative_to(root).as_posix(),'sha256':W.sha(path)}


def bound(root,item,files):
    path=W.safe_path(root,item['ref'])
    W.require(path.is_file() and W.sha(path)==item['sha256'],'A fixed-stratum input is missing or changed: '+item['ref'])
    W.require(item['ref'] not in files or files[item['ref']]==item,'One input path has conflicting hashes.')
    files[item['ref']]=deepcopy(item)
    return path


def save(path,value):
    body=W.encoded(value)+b'\n'
    if path.exists():W.require(path.read_bytes()==body,'Preserve a different existing chain-proposal artifact: '+path.name)
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        W.write(path,value,fresh=True)


def sources(root,provider):
    modules=(context_loader,chain,proposal,target,chain.bridge,W,provider)
    values={Path(module.__file__).resolve().relative_to(root).as_posix():W.sha(module.__file__) for module in modules}
    values[Path(__file__).resolve().relative_to(root).as_posix()]=W.sha(__file__)
    return values


def _proposal_source(decl):
    """Explicit sources only; an unavailable source never selects another."""
    selected=[key for key in ('fit_complete','saved_case_complete','mixture_model') if key in decl]
    W.require(len(selected)==1,
              'Declare exactly one proposal source: fit_complete, saved_case_complete or mixture_model.')
    key=selected[0]
    W.require(type(decl[key]) is dict and set(decl[key])=={'ref','sha256'},
              'Bind the explicitly selected proposal source by its real ref/SHA256.')
    if key=='mixture_model':
        import gegi_photon_chain_proposal_mixture as provider
        return 'declared_continuous_model_mixture','mixture_model',provider
    if 'saved_case_complete' in decl:
        import gegi_photon_chain_saved_proposal as provider
        return 'saved_bounded_native_case','saved_case_complete',provider
    return 'chain_fit_complete','fit_complete',proposal


def _source_provenance(decl,model):
    if 'mixture_model' in decl:
        target_provenance=model['target_provenance']
        return {'proposal_source_kind':model['proposal_source_kind'],
            'fit_complete':deepcopy(target_provenance['fit_complete']),
            'saved_case_complete':deepcopy(target_provenance['saved_case_complete']),
            'mixture_model':deepcopy(decl['mixture_model']),'target_model':deepcopy(model['target_model']),
            'target_provenance':deepcopy(target_provenance),
            'component_model_bindings':[deepcopy(row['model']) for row in model['components']]}
    return {'fit_complete':deepcopy(decl.get('fit_complete')),
        'saved_case_complete':deepcopy(decl.get('saved_case_complete')),
        'proposal_source_kind':'saved_bounded_native_case' if 'saved_case_complete' in decl else 'chain_fit_complete'}


def _source_inputs(root,decl,model,files):
    if 'mixture_model' in decl:
        declared_target=W.read(bound(root,model['target_model'],files))
        W.require(model['stratum']==declared_target['stratum'] and model['identity']==declared_target['identity'] and
                  model['original_trigger_id']==declared_target['original_trigger_id'],
                  'Use the explicitly bound target model identity and stratum; numerical mixture donors never define the target.')
        return deepcopy(model['source_inputs'])
    if 'saved_case_complete' in decl:
        inputs=deepcopy(model['source_inputs'])
        W.require(inputs['source_provenance']['saved_case_complete']==decl['saved_case_complete'],
                  'Keep the actual saved native-metric case provenance; do not fabricate a chain-fit plan.')
        return inputs
    fit_plan=W.read(bound(root,model['fit_plan'],files));fit_decl=fit_plan['configuration']
    return {'kernel':fit_decl['kernel'],'geometry':fit_decl['geometry'],'native_request':fit_decl['native_request'],
        'electron_rest_keV':fit_decl['electron_rest_keV'],'native_response_identity':fit_plan['native_response_identity'],
        'observation_identity':fit_plan['observation_identity'],'original_trigger_id':fit_decl['original_trigger_id'],
        'source_provenance':{'fit_complete':decl['fit_complete'],'fit_plan':model['fit_plan']}}


def _linear(logvalue):
    try:value=math.exp(logvalue)
    except OverflowError:return {'value':None,'underflow':False,'overflow':True}
    return {'value':value,'underflow':value==0.,'overflow':False}


def _zero(reason,logq):
    known_q=type(logq) in (int,float) and math.isfinite(logq)
    return {'status':'known_zero' if known_q else 'unknown_importance_weight','target_status':'known_zero',
        'weight_status':'known_zero' if known_q else 'unknown','reason':reason,'log_target':None,'log_target_is_negative_infinity':True,
        'target_linear':{'value':0.,'underflow':False,'overflow':False},
        'log_importance_weight':None,'weight_is_negative_infinity':known_q,
        'raw_importance_weight':{'value':0.,'underflow':False,'overflow':False} if known_q else None}


def _unknown(reason):
    return {'status':'unknown','target_status':'unknown','weight_status':'unknown','reason':reason,
        'log_target':None,'log_target_is_negative_infinity':False,
        'target_linear':None,'log_importance_weight':None,'weight_is_negative_infinity':False,
        'raw_importance_weight':None}


def _weight(factor,flags,logq,width):
    if flags['is_physical_zero']:return _zero('physical_zero_fixed_original_atom_branch',logq)
    if not flags['is_known']:return _unknown('unknown_original_atom_or_physical_density_support')
    logphysical=factor['log_density_per_emitted_photon']
    if type(logphysical) not in (int,float) or not math.isfinite(logphysical):
        return _unknown('unavailable_log_physical_branch_density')
    logtarget=logphysical-math.log(width)
    if not math.isfinite(logtarget):return _unknown('unrepresentable_log_target_after_declared_time_density')
    result={'status':'known_positive','target_status':'known_positive','weight_status':'known_positive',
        'reason':None,'log_target':logtarget,'log_target_is_negative_infinity':False,
        'target_linear':_linear(logtarget),'log_importance_weight':None,'weight_is_negative_infinity':False,
        'raw_importance_weight':None}
    if type(logq) not in (int,float) or not math.isfinite(logq):
        result.update(status='unknown_importance_weight',weight_status='unknown',reason='continuous_proposal_density_unavailable')
    else:
        logw=logtarget-logq
        if math.isfinite(logw):result.update(log_importance_weight=logw,raw_importance_weight=_linear(logw))
        else:result.update(status='unknown_importance_weight',weight_status='unknown',reason='unrepresentable_log_target_minus_logq')
    return result


def _context(root,decl,model,files):
    source_inputs=_source_inputs(root,decl,model,files)
    experiment=W.read(bound(root,decl['physical_context_experiment'],files))
    W.require(experiment.get('kind')==context_loader.EXPERIMENT_KIND and
              experiment['physical_inputs']['kernel']==source_inputs['kernel'] and
              experiment['physical_inputs']['geometry']==decl['geometry']==source_inputs['geometry'] and
              decl['native_request']==source_inputs['native_request'],
              'Use the declared source kernel, actual geometry and unchanged native request; no substitute inputs or guessed transform.')
    for item in context_loader.flat_bindings(experiment['physical_inputs']):bound(root,item,files)
    request=W.read(bound(root,decl['native_request'],files))
    model_binding={'ref':request['model_ref'],'sha256':request['model_sha256']};bound(root,model_binding,files)
    expected=source_inputs['native_response_identity']
    actual=chain.bridge.admission.native_response_identity(request,field_precision_bits=expected['field_precision_bits'])
    W.require(actual==expected and request['numerics']['field_policy']=='reuse-only',
              'Keep the original native/model/field identity without preparing a field solve.')
    coordinates=chain.bridge.coordinate_evidence({'bindings':{'geometry':decl['geometry']}},request)
    for item in context_loader.flat_bindings(coordinates):bound(root,item,files)
    stratum=model['stratum']
    context=context_loader.load_physical_context({'physical_inputs':deepcopy(experiment['physical_inputs']),
        'source_mm':deepcopy(stratum['source_mm']),'incident_lines_keV':[stratum['incident_keV']]})
    kernel=context['kernel']
    W.require(kernel['native_metadata']['native_electron_rest_keV']==source_inputs['electron_rest_keV'],
              'Keep the original empirical electron-rest value separately from canonical continuation.')
    summary={'kind':KIND+'_physical_context','physical_context_experiment':decl['physical_context_experiment'],
        'physical_inputs':experiment['physical_inputs'],'fit_plan':model.get('fit_plan'),
        **_source_provenance(decl,model),'source_inputs':source_inputs,'native_model':model_binding,
        'native_request':decl['native_request'],'geometry':decl['geometry'],'coordinate_evidence':coordinates,
        'base_rate_basis':context['basis'],'source_response':context['source_description'],
        'coefficient_support_keV':list(context['coefficient_support_keV']),
        'atom_identity_validation':target.validate_atom_identity(kernel,stratum['incident_keV'],stratum['atom_identity']),
        'source_sha256':{Path(path).resolve().relative_to(root).as_posix():W.sha(path) for path in context['producer_paths']}}
    return context,request,summary


def _record(sample,model,decl,context,request,context_error,width):
    stratum=model['stratum'];n=stratum['vertex_count'];branch=stratum['branch']
    record={'kind':KIND+'_sample','sample_index':sample['sample_index'],'sample_id':sample['sample_id'],
        'seed':sample['seed'],'original_trigger_id':model['original_trigger_id'],'stratum':deepcopy(stratum),
        **_source_provenance(decl,model),
        'native_request':deepcopy(decl['native_request']),
        'geometry':deepcopy(decl['geometry']),'horizon_ns':decl['horizon_ns'],
        'native_event_id':sample['sample_index'],'native_group_id':decl['group_id'],
        'source_mm':deepcopy(stratum['source_mm']),'source_id':decl['source_id'],
        'native_model':None if request is None else {'ref':request['model_ref'],'sha256':request['model_sha256']},
        'clock_contract':deepcopy(model['identity']['clock_contract']),'onset_prior':deepcopy(decl['onset_prior']),
        'proposal_draw':deepcopy(sample),'logq_continuous':sample['logq_continuous'],
        'evaluation':None,'history':None,
        'native_input':{'kind':chain.NATIVE_KIND,'status':'not_requested_numerical_unavailable','group':None},
        'onset_relative_ns':None,
        'onset_in_declared_target_support':None,'physical_branch_density':None,'target_flags':None,
        'importance':_unknown('unavailable_numerical_proposal_draw'),
        'native_status':'not_requested_numerical_unavailable','new_native':0,'new_adc_scores':0}
    free=sample['free_vector']
    if free is None:return record
    values=np.asarray(free,dtype=float);d=3*n+(branch=='escape')+1
    if values.shape!=(d,) or not np.isfinite(values).all():return record
    onset=float(values[-1]);lo,hi=decl['onset_prior']['support_ns']
    record.update(vertices_mm=values[:3*n].reshape(n,3).tolist(),onset_relative_ns=onset,
        onset_in_declared_target_support=lo<=onset<=hi,
        last_deposit_keV=float(values[3*n]) if branch=='escape' else None)
    absolute=model['identity']['clock_contract']['trigger_time_ns']+onset
    record['first_interaction_onset_absolute_ns']=absolute if math.isfinite(absolute) else None
    record['absolute_onset_available']=math.isfinite(absolute)
    if not record['onset_in_declared_target_support']:
        record.update(importance=_zero('outside_explicit_new_uniform_onset_target',sample['logq_continuous']),
            physical_evaluation_status='not_evaluated_outside_declared_time_target',
            native_input={'kind':chain.NATIVE_KIND,'status':'not_requested_zero_onset_target','group':None},
            native_status='not_requested_zero_onset_target')
        return record
    if context is None:
        record.update(importance=_unknown('unavailable_declared_physical_context'),physical_context_error=context_error,
            native_input={'kind':chain.NATIVE_KIND,'status':'unavailable_declared_physical_context','group':None},
            native_status='unavailable_declared_physical_context')
        return record
    try:
        evaluation=target.evaluate(crystal=context['crystal'],source_mm=stratum['source_mm'],
            vertices_mm=record['vertices_mm'],incident_keV=stratum['incident_keV'],kernel=context['kernel'],
            atom_identity=stratum['atom_identity'],rate_at=context['rate_at'],outgoing_total=context['outgoing_total'],
            coefficient_support_keV=context['coefficient_support_keV'],last_deposit_keV=record['last_deposit_keV'],
            source_model=context['source_model'],azimuth_samples=decl['azimuth_samples'],
            angular_model=context['angular_models'][stratum['incident_keV']])
        flags=evaluation['target_flags'][branch];factor=evaluation[branch]
        history=target.canonical_history(evaluation,branch=branch,history_id=sample['sample_id'],source_id=decl['source_id'])
        record.update(evaluation=evaluation,history=history,physical_branch_density=factor,target_flags=flags,
            importance=_weight(factor,flags,sample['logq_continuous'],width))
        offsets=history['clock'].get('interaction_offsets_ns')
        covered=(offsets is not None and len(offsets)==n and
            all(type(value) in (int,float) and math.isfinite(value) for value in offsets) and
            offsets[-1]<=decl['horizon_ns'])
        record['declared_horizon_covers_complete_chain']=covered
        if flags['is_known'] and record['importance']['weight_status']=='known_positive' and history['native_requestable'] and covered:
            try:
                native=chain.native_group(history,event_id=sample['sample_index'],group_id=decl['group_id'],
                    horizon_ns=decl['horizon_ns'],geometry_binding=decl['geometry'],native_request=request)
                record.update(native_input=native,native_status=native['status'])
            except (ValueError,W.ControlError) as error:
                record.update(native_input={'kind':chain.NATIVE_KIND,'status':'unavailable_declared_native_input',
                    'group':None,'reason':str(error)},native_status='unavailable_declared_native_input')
        else:
            status=('not_requested_physical_zero' if flags['is_physical_zero'] else
                'unknown_physical_or_numerical_target' if flags['is_unknown'] or record['importance']['weight_status']=='unknown' else
                'unavailable_declared_horizon' if not covered else history['native_input_status'])
            record.update(native_input={'kind':chain.NATIVE_KIND,'status':status,'group':None,
                'native_requestable':False,'original_history_native_requestable':history['native_requestable']},native_status=status)
    except (ValueError,FloatingPointError,OverflowError,W.ControlError) as error:
        record.update(importance=_unknown('numerically_unavailable_fixed_atom_physical_evaluation'),
            physical_evaluation_error={'error_type':type(error).__name__,'reason':str(error)},
            native_input={'kind':chain.NATIVE_KIND,'status':'unknown_fixed_atom_physical_evaluation','group':None},
            native_status='unknown_fixed_atom_physical_evaluation')
    return record


def prepare(root,declaration_path,output):
    root,declaration_path,output=(Path(path).resolve() for path in (root,declaration_path,output))
    W.require(root==W.ROOT and declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local') and
              output!=root/'.local','Use the existing project and independent local proposal-preparation root.')
    declaration_binding=binding(root,declaration_path);decl=W.read(declaration_path)
    prior=decl['onset_prior'];support=prior['support_ns'];count=decl['draw_count'];seed=decl['seed']
    W.require(decl.get('kind')==DECLARATION_KIND and prior['kind']==ONSET_KIND and len(support)==2 and
              all(type(value) in (int,float) and math.isfinite(value) for value in support) and support[0]<support[1] and
              type(count) is int and count>0 and type(seed) is int and 0<=seed<2**64 and
              type(decl['source_id']) is str and decl['source_id'] and
              type(decl['group_id']) is int and decl['group_id']>=0 and
              type(decl['horizon_ns']) in (int,float) and math.isfinite(decl['horizon_ns']) and decl['horizon_ns']>0 and
              type(decl['azimuth_samples']) is int and decl['azimuth_samples']>0,
              'Explicitly declare one normalized time prior, full draw count/seed and complete native-input metadata.')
    width=support[1]-support[0];W.require(math.isfinite(width) and width>0,'The declared ns support width must be finite and positive.')
    source_kind,source_key,provider=_proposal_source(decl)
    files={declaration_binding['ref']:declaration_binding};saved_mixture=None
    if source_key=='mixture_model':
        W.require('df' not in decl and 'scale_multiplier' not in decl,
                  'Use the saved numerical mixture exactly; df/scale overrides would define another proposal model.')
        saved_mixture=W.read(bound(root,decl['mixture_model'],files))
        W.require((saved_mixture['kind']==provider.KIND and
                   saved_mixture['proposal_source_kind']=='declared_continuous_model_mixture') or
                  (saved_mixture['kind']==provider.MIXED_KIND and
                   saved_mixture['proposal_source_kind']==provider.MIXED_SOURCE_KIND),
                  'Bind the existing explicitly targeted continuous mixture model, not a donor or a new model construction.')
    source_versions=sources(root,provider)
    plan={'kind':KIND+'_plan','declaration':declaration_binding,'configuration':deepcopy(decl),'source_sha256':source_versions,
        'proposal_source_kind':source_kind,'proposal_source':deepcopy(decl[source_key]),
        'onset_model_rule':'New independent uniform first-interaction relative-to-original-trigger model. Never inferred from old pre-frame support or applied to old source/selection results.',
        'native_event_id_policy':'event_id equals the original sample_index, including gaps for zero/unknown draws.',
        'scope':SCOPE}
    if saved_mixture is not None:plan.update(_source_provenance(decl,saved_mixture))
    output.mkdir(parents=True,exist_ok=True);save(output/'plan.json',plan)
    plan_binding=binding(root,output/'plan.json');result_path=output/'result.json'
    if result_path.exists():
        result=W.read(result_path);W.require(result['plan']==plan_binding,'Preserve a different completed preparation.')
        for item in result['artifacts'].values():bound(root,item,{})
        return {'kind':KIND,'status':result['status'],'result':binding(root,result_path),'reused_saved_preparation':True}
    model_path=output/'model.json'
    if model_path.exists():model=W.read(model_path)
    else:
        model=deepcopy(saved_mixture) if saved_mixture is not None else provider.proposal_model(
            root,decl[source_key],df=decl['df'],scale_multiplier=decl['scale_multiplier'])
        save(model_path,model)
    if saved_mixture is not None:
        W.require(model==saved_mixture,'Keep the entire bound mixture model, its explicit target and all positive-weight components.')
    else:
        W.require(model['kind']==provider.KIND and model[source_key]==decl[source_key] and model['df']==decl['df'] and
                  model['scale_multiplier']==decl['scale_multiplier'],'Keep the exact saved proposal configuration.')
    for item in model['input_bindings']:bound(root,item,files)
    for ref,digest in model['source_sha256'].items():bound(root,{'ref':ref,'sha256':digest},files)
    model_binding=binding(root,model_path);artifacts={'model':model_binding};records=[];packet_binding=None;context_summary=None
    available=(model['status']=='available_numerical_student_t_proposal' if saved_mixture is None or model['kind']==provider.KIND else
               model['kind']==provider.MIXED_KIND and model['status']==provider.MIXED_AVAILABLE)
    if available:
        packet_path=output/'proposal-samples.json'
        if packet_path.exists():packet=W.read(packet_path)
        else:
            packet=provider.sample(model,count,seed);save(packet_path,packet)
        W.require(packet['proposal_sha256']==W.digest(model) and packet['declared_samples']==count and packet['seed']==seed and
                  len(packet['samples'])==count and [row['sample_index'] for row in packet['samples']]==list(range(count)),
                  'Retain the original unfiltered draw count, seed, sample indices and full-support proposal.')
        packet_binding=binding(root,packet_path);artifacts['samples']=packet_binding
        context=request=None;context_error=None
        try:
            context,request,context_summary=_context(root,decl,model,files)
        except (OSError,ValueError,W.ControlError,KeyError,StopIteration) as error:
            context_error={'status':'unavailable_declared_physical_context','error_type':type(error).__name__,'reason':str(error)}
        save(output/'physical-context.json',context_summary if context_summary is not None else context_error)
        artifacts['physical-context']=binding(root,output/'physical-context.json')
        for sample in packet['samples']:
            path=output/'records'/('sample-'+str(sample['sample_index']).zfill(8)+'.json')
            if path.exists():record=W.read(path)
            else:
                record=_record(sample,model,decl,context,request,context_error,width)
                record['plan']=plan_binding;record['proposal_samples']=packet_binding;save(path,record)
            W.require(record['plan']==plan_binding and record['proposal_samples']==packet_binding and record['proposal_draw']==sample,
                      'Keep the exact saved sample and its deterministic physical/native-input preparation.')
            item=binding(root,path);records.append({'sample_index':sample['sample_index'],'seed':seed,'record':item,
                'target_status':record['importance']['target_status'],'weight_status':record['importance']['weight_status'],
                'native_status':record['native_status']})
            artifacts['sample-'+str(sample['sample_index'])]=item
    model_branch=model['stratum']['branch'] if type(model.get('stratum')) is dict else None
    measure={'position_measure':'Product d3r_k in mm^(3N) for all fixed ordered vertices',
        'terminal_energy_measure':'dE_last in keV' if model_branch=='escape' else
            'none; terminal absorption energy is fixed by the chain' if model_branch=='absorption' else
            'unavailable source stratum; no terminal measure is inferred',
        'onset_measure':'dt in ns relative to the original trigger; explicit normalized new uniform density 1/(hi-lo)',
        'atom_measure':'Counting measure at the fixed original atom. Its physical conditional mass is already in chain_density; q atom mass is one within this stratum.',
        'importance_weight_units':'dimensionless; identical continuous position/optional-energy/onset measures',
        'extra_discrete_priors_applied':False,'self_normalized':False,'old_selection_denominator_applied':False}
    result={'kind':KIND,'status':'prepared_fixed_stratum_samples' if packet_binding is not None else 'unavailable_proposal_no_samples',
        'plan':plan_binding,'declaration':declaration_binding,**_source_provenance(decl,model),'model':model_binding,
        'model_status':model['status'],'model_reason':model.get('reason'),'proposal_samples':packet_binding,
        'stratum':model.get('stratum'),'original_trigger_id':model.get('original_trigger_id'),
        'onset_prior':deepcopy(prior),'target_log_onset_density_per_ns':-math.log(width),
        'measure_contract':measure,'declared_draw_count':count,'seed':seed,'retained_sample_count':len(records),
        'original_stratum_denominator':count,'records':records,
        'target_status_counts':dict(Counter(row['target_status'] for row in records)),
        'weight_status_counts':dict(Counter(row['weight_status'] for row in records)),
        'native_status_counts':dict(Counter(row['native_status'] for row in records)),
        'input_bindings':list(files.values()),'source_sha256':source_versions,'artifacts':artifacts,
        'new_native':0,'new_transport':0,'new_adc_scores':0,'new_noise':0,'source_posterior_computed':False,'scope':SCOPE}
    W.require(binding(root,declaration_path)==declaration_binding,'The proposal-preparation declaration changed during execution.')
    save(result_path,result)
    return {'kind':KIND,'status':result['status'],'result':binding(root,result_path),
        'model_status':model['status'],'declared_draw_count':count,'retained_sample_count':len(records),
        'new_native':0,'new_transport':0,'new_adc_scores':0,'new_noise':0}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('prepare',))
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();print(json.dumps(prepare(args.root,args.declaration,args.output),allow_nan=False))


if __name__=='__main__':main()
