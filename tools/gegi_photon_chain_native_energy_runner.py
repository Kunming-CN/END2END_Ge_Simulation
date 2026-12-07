"""Resumable ADC/selection scoring of saved native-energy joint proposals.

Only prepare writes metadata. Run consumes every already evaluated target and
raw joint weight; it never constructs a proposal, fits an energy guide, draws
joint coordinates, evaluates physical rho or starts native/transport work.
Genuine independent site bases supply the mean. Numerator and selection share
the same pre evidence before the existing original-N paired arithmetic.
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
import gegi_photon_chain_atom_marginal_runner as phases

W = shared.W
KIND = 'gegi_native_energy_joint_photon_chain_execution_v1'
DECLARATION_KIND = KIND+'_declaration'
PREPARATION_KIND = 'gegi_native_energy_joint_photon_chain_preparation_v1'
PREPARED = 'prepared_native_joint_energy_samples'
UNAVAILABLE_PREPARED = 'unavailable_native_joint_energy_proposal_no_samples'
binding = shared.binding
bound = shared.bound
save = shared.save
save_npz = shared.save_npz
SCOPE = ('Score saved seven-dimensional position/time times joint original-atom/terminal-energy proposals. '
    'The target/history and rho/onset_width/q_joint are already saved and are not recomputed. '
    'Genuine sealed independent site bases, original full34 ADC/pre evidence and fresh declared '
    'fixed-anchor conditional noise enter both original-N lanes. All zero/unknown indices remain. '
    'No new native/transport, proposal/guide fitting, joint draw, target evaluation, old selection '
    'reuse, source posterior, original-ID recovery, numerical convergence or calibrated precision is supplied.')


def _sources(root):
    values = shared.sources(root)
    for name in ('gegi_photon_chain_native_energy_runner.py', 'gegi_photon_chain_atom_marginal_runner.py',
                 'gegi_photon_chain_basis_response.py'):
        values['tools/'+name] = W.sha(root/'tools'/name)
    return values


def _read(root, item, files):
    path = bound(root,item)
    W.require(item['ref'] not in files or files[item['ref']]==item, 'One score input has conflicting exact bindings.')
    files[item['ref']] = deepcopy(item)
    return W.read(path)


def _preparation(root, item, files):
    """Read true new records only; no preparation/guide/target API is called."""
    prepared = _read(root,item,files)
    W.require(prepared['kind']==PREPARATION_KIND and prepared['status'] in (PREPARED,UNAVAILABLE_PREPARED) and
              type(prepared['original_stratum_denominator']) is int and prepared['original_stratum_denominator']>0 and
              prepared['declared_draw_count']==prepared['original_stratum_denominator'] and
              prepared['fit_complete'] is None and prepared['saved_case_complete'] is None,
              'Bind the actual saved joint atom/energy preparation and original denominator, not an old categorical or fixed-atom sample.')
    for value in prepared['input_bindings']:
        bound(root,value);files[value['ref']] = deepcopy(value)
    plan = _read(root,prepared['plan'],files);declared = _read(root,prepared['declaration'],files)
    W.require(plan['kind']==PREPARATION_KIND+'_plan' and plan['declaration']==prepared['declaration'] and
              plan['configuration']==declared, 'Keep the actual completed preparation plan and declaration.')
    for value in prepared['artifacts'].values():
        bound(root,value);files[value['ref']] = deepcopy(value)
    if prepared['status']==UNAVAILABLE_PREPARED:
        W.require(prepared['retained_sample_count']==0 and not prepared['records'],
                  'An unavailable preparation retains N without fabricated score rows.')
        return prepared,[]
    packet = _read(root,prepared['proposal_samples'],files)
    W.require(packet['plan']==prepared['plan'] and packet['seed']==prepared['seed'] and
              len(packet['samples'])==len(prepared['records'])==prepared['retained_sample_count']==prepared['original_stratum_denominator'],
              'Retain the complete saved joint packet and every original zero/unknown slot.')
    records = []
    for index,(spec,sample) in enumerate(zip(prepared['records'],packet['samples'],strict=True)):
        record = _read(root,spec['record'],files)
        W.require(record['kind']==PREPARATION_KIND+'_sample' and record['plan']==prepared['plan'] and
                  record['proposal_samples']==prepared['proposal_samples'] and record['proposal_draw']==sample and
                  spec['sample_index']==record['sample_index']==sample['sample_index']==index and
                  spec['seed']==record['seed']==sample['seed']==prepared['seed']==record['joint_energy_seed'] and
                  record['original_position_time_seed']==prepared['original_position_time_seed'] and
                  record['stratum']==prepared['stratum']==record['target_family']==prepared['target_family'] and
                  record['original_trigger_id']==prepared['original_trigger_id'] and
                  record['sample_id']==sample['sample_id'] and
                  all(spec[key]==record['importance'][key] for key in ('target_status','weight_status')) and
                  spec['native_status']==record['native_status'],
                  'Preserve the exact prepared joint draw, physical target/history/weight and original clock; never rebuild or relabel an old record.')
        if record['importance']['weight_status']=='known_positive':
            value = record['importance']['log_importance_weight']
            W.require(type(value) in (int,float) and math.isfinite(value), 'A positive raw weight needs its actual finite saved logarithm.')
        records.append(record)
    return prepared,records


def prepare(root, declaration_path, output):
    import gegi_photon_chain_adc as adc
    root,declaration_path,output = (Path(value).resolve() for value in (root,declaration_path,output))
    W.require(root==W.ROOT and declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local') and
              output!=root/'.local' and (not output.exists() or not any(output.iterdir())),
              'Declare a separate new local joint-scoring output; preserve previous scientific results.')
    item = binding(root,declaration_path);decl = W.read(declaration_path);files = {item['ref']:item}
    W.require(decl['kind']==DECLARATION_KIND, 'Use the explicit native-energy joint score declaration kind.')
    prepared,records = _preparation(root,decl['preparation_result'],files)
    basis = _read(root,decl['site_basis_complete'],files);basis_plan = _read(root,basis['plan'],files)
    W.require(prepared['site_basis_complete']==decl['site_basis_complete'] and
              prepared['full_context_prepared']==decl['full_context_prepared'] and
              prepared['original_trigger_id']==decl['original_trigger_id'] and
              basis['kind']=='gegi_photon_chain_site_basis_v1' and basis['status']=='completed_site_basis_collection' and
              basis['preparation_result']==basis_plan['preparation_result']==prepared['source_preparation'] and
              basis['target_family']==prepared['target_family'] and basis['slots']==basis_plan['slots'] and
              basis['original_stratum_denominator']==prepared['original_stratum_denominator'],
              'Use the genuine site basis bound to the old position source, not a fabricated completion for the new joint preparation.')
    for value in basis['artifacts'].values():
        bound(root,value);files[value['ref']] = deepcopy(value)
    count = prepared['original_stratum_denominator'];seeds = decl['noise_seeds']
    m,batch = decl['noise_draws_per_history'],decl['noise_batch_size'];orders = decl['quadrature_orders'];tol = decl['quadrature_log_tolerance']
    W.require(type(m) is int and m>0 and type(batch) is int and batch>0 and type(seeds) is list and len(seeds)==count and
              all(type(seed) is int and 0<=seed<2**64 for seed in seeds) and len(set(seeds))==count and
              prepared['seed'] not in seeds and prepared['original_position_time_seed'] not in seeds and
              type(orders) is list and len(orders)>=2 and all(type(order) is int and order>0 for order in orders) and
              all(right>left for left,right in zip(orders,orders[1:])) and
              type(tol) in (int,float) and math.isfinite(tol) and tol>0.,
              'Declare original per-slot independent uint64 noise seeds, full M/batch and increasing quadrature orders without changing proposal streams.')
    observation=metadata=codes=times=adc_contract=None
    if records:
        observation,metadata,codes,times = adc._observation(root,decl,files)
        W.require(observation['native_response_identity']==basis['native_response_identity'] and
                  observation['native_channels']==basis['native_channels'],
                  'The actual full34 ADC and independent site basis must share model, fields, arithmetic and clock identity.')
        for index,record in enumerate(records):
            slot=basis['slots'][index]
            W.require(slot['sample_index']==index and slot['source_record']==record['source_continuous_record'] and
                      slot['roster_binding']==record['roster_binding'] and slot['seed']==record['original_position_time_seed'] and
                      record['clock_contract']['trigger_time_ns']==observation['trigger_time_ns'],
                      'Keep the original continuous-slot/basis/roster and trigger clock; only the prepared new atom and terminal energy differ.')
        pre=observation['pre_indices'];digital=shared.digital
        adc_contract={'observed_codes_sha256':shared.storage.sha(np.asarray(codes,dtype='<i2',order='C')),
            'sample_times_ns_sha256':shared._array_sha(times),'trigger_time_ns':observation['trigger_time_ns'],
            'onset_support_ns':deepcopy(decl['onset_support_ns']),'pre_signal_indices':pre,
            'pre_mean_coordinate_indices':pre[:2],'pre_mean_coordinate_times_ns':times[pre[:2]].tolist(),
            'pole_taus_ns':[float(digital._TAU),float(digital._BANDWIDTH_TAU)],
            'noise_sigma_V':digital._PROFILE['optional_noise_rms_V'],'lsb_V':digital._LSB_V,
            'conditioned_codes':34*len(pre),'predicted_codes':int(codes.size-34*len(pre))}
    design={'original_trigger_id':decl['original_trigger_id'],'anchor_index':None if observation is None else observation['anchor_index'],
        'draw_count_per_history':m,'noise_seeds':deepcopy(seeds),'original_adc_contract':adc_contract,
        'native_response_identity':None if observation is None else observation['native_response_identity'],
        'native_channels':None if observation is None else observation['native_channels']}
    output.mkdir(parents=True,exist_ok=True);observation_binding=None
    if records:
        save_npz(output/'observation.npz',{'observation_identity':observation},codes=codes,times_ns=times,
            context_metadata_utf8=np.frombuffer(W.encoded(metadata),dtype=np.uint8))
        observation_binding=binding(root,output/'observation.npz')
    plan={'kind':KIND+'_plan','status':'prepared_not_executed' if records else 'unavailable_preparation_no_samples',
        'declaration':item,'configuration':deepcopy(decl),'preparation_result':deepcopy(decl['preparation_result']),
        'preparation_kind':PREPARATION_KIND,'source_preparation':deepcopy(prepared['source_preparation']),
        'site_basis_complete':deepcopy(decl['site_basis_complete']),'target_family':deepcopy(prepared['target_family']),
        'original_stratum_denominator':count,'retained_sample_count':len(records),'preparation_status':prepared['status'],
        'original_position_time_seed':prepared['original_position_time_seed'],'joint_energy_seed':prepared['seed'],
        'observation_identity':observation,'observation':observation_binding,'selection_design':design,
        'phase_helpers':{'producer':'tools/gegi_photon_chain_atom_marginal_runner.py',
            'response_schema':phases.KIND+'_response','selection_schema':phases.KIND+'_selection',
            'noise_M_parameter_alias':'The helper noise_draws_per_atom parameter receives this declaration noise_draws_per_history unchanged; one selected joint atom/energy belongs to each original slot.'},
        'input_bindings':list(files.values()),'source_sha256':_sources(root),'scope':SCOPE}
    W.require(binding(root,declaration_path)==item, 'The score declaration changed during metadata preparation.')
    save(output/'plan.json',plan)
    return {'kind':KIND,'status':plan['status'],'plan':binding(root,output/'plan.json'),
        'retained_sample_count':len(records),'original_stratum_denominator':count,'new_science':0}


def checked(root, output):
    root,output=Path(root).resolve(),Path(output).resolve()
    W.require(root==W.ROOT and output.is_relative_to(root/'.local') and output!=root/'.local', 'Use this project local score output.')
    plan=W.read(output/'plan.json');item=binding(root,output/'plan.json')
    W.require(plan['kind']==KIND+'_plan', 'Use the explicit native-energy joint scoring plan.')
    for value in plan['input_bindings']:bound(root,value)
    W.require(W.read(bound(root,plan['declaration']))==plan['configuration'] and plan['source_sha256']==_sources(root),
              'Keep this score declaration and frozen actual phase/ADC/selection producers unchanged.')
    if plan['observation'] is not None:bound(root,plan['observation'])
    return root,output,plan,item


def request_stop(root, output):
    root,output,_,item=checked(root,output);save(output/'STOP.json',{'kind':KIND+'_stop','plan':item})
    return {'kind':KIND,'status':'stop_requested','plan':item}


class _Stopped(Exception):
    pass


def _helper_plan(plan):
    # A real helper parameter-name adaptation, not another declaration or an
    # old-event-kind conversion. Scientific source bindings still use plan SHA.
    return {**plan,'configuration':{**plan['configuration'],
        'noise_draws_per_atom':plan['configuration']['noise_draws_per_history']}}


def _saved_metrics(root, evaluation):
    counts={'basis_compositions':0,'conditional_factor_calls':0,'noise_draws':0,'selector_evaluations':0}
    elapsed={'response_seconds':0.,'conditional_adc_seconds':0.,'selection_seconds':0.}
    for key,count_key,time_key in (('response_binding','basis_compositions','response_seconds'),
                                   ('conditional_response_binding','conditional_factor_calls','conditional_adc_seconds')):
        if evaluation[key] is not None:
            document=W.read(bound(root,evaluation[key]));counts[count_key]=1;elapsed[time_key]=document['elapsed_seconds']
    if evaluation['selection'] is not None:
        selected=evaluation['selection'];counts['noise_draws']=selected['evaluated_draws']
        counts['selector_evaluations']=selected['evaluated_draws'];elapsed['selection_seconds']=selected['elapsed_seconds']
    return counts,elapsed


def run(root, output, *, resume=False, stop=None):
    import gegi_photon_chain_integral as integral
    import gegi_photon_chain_basis_response as response
    from gegi_conditional_adc_selector import ConditionalSelector
    from gegi_full_context_selection_mass import anchor_event
    root,output,plan,item=checked(root,output);marker=output/'STOP.json'
    if marker.exists():
        W.require(W.read(marker)['plan']==item, 'The stop marker belongs to another score plan.')
        if resume:marker.unlink()
        else:return {'kind':KIND,'status':'stopped_before_run','plan':item}
    if (output/'COMPLETE.json').exists():
        complete=W.read(output/'COMPLETE.json');W.require(complete['plan']==item, 'Preserve another completed score result.')
        for value in complete['artifacts'].values():bound(root,value)
        return complete
    prepared,records=_preparation(root,plan['preparation_result'],{})
    W.require(prepared['status']==plan['preparation_status'] and len(records)==plan['retained_sample_count'],
              'The bound joint preparation changed after metadata preparation.')
    helper_plan=_helper_plan(plan);counts={'basis_compositions':0,'conditional_factor_calls':0,'noise_draws':0,'selector_evaluations':0}
    saved_counts={key:0 for key in counts};elapsed_totals={'response_seconds':0.,'conditional_adc_seconds':0.,'selection_seconds':0.}
    evaluations=[];artifacts={};active={'phase':'starting','sample_index':None};reader=None;began=time.perf_counter()
    def boundary():
        if marker.exists():W.require(W.read(marker)['plan']==item, 'The score stop marker changed its plan.')
        if marker.exists() or (stop is not None and stop()):raise _Stopped()
    def progress(phase,index):
        active.update(phase=phase,sample_index=index)
        phases._write_progress(output/'progress.json',{'kind':KIND+'_progress','plan':item,
            'completed_sample_rows':len(evaluations),'original_stratum_denominator':plan['original_stratum_denominator'],
            'current_phase':deepcopy(active),'execution_counts_this_activation':deepcopy(counts),
            'completed_scientific_steps':deepcopy(saved_counts),'saved_phase_elapsed_seconds':deepcopy(elapsed_totals),
            'timing_scope':'Original saved phase times for completed evaluation rows; in-progress committed phases are retained separately and reused on resume.'})
    try:
        boundary();progress('starting',None)
        if records:
            with np.load(bound(root,plan['observation']),allow_pickle=False) as arrays:
                metadata=json.loads(arrays['context_metadata_utf8'].tobytes())
            selector=ConditionalSelector(metadata,plan['selection_design']['native_channels'])
            anchor=plan['selection_design']['anchor_index']
            W.require(selector.clock.sample_time_ns(anchor)==plan['observation_identity']['trigger_time_ns'],
                      'Selection stays at the exact original trigger anchor, not any activity in the window.')
            reader=response.BasisResponseReader(root,plan['site_basis_complete'],
                plan['selection_design']['native_response_identity'],plan['selection_design']['native_channels'])
            reader.__enter__()
            for index,(spec,record) in enumerate(zip(prepared['records'],records,strict=True)):
                boundary();folder=output/'evaluations'/str(index)
                basis={'plan':item,'source_record':spec['record'],'sample_index':index,'sample_id':record['sample_id'],
                    'seed':record['seed'],'noise_seed':plan['selection_design']['noise_seeds'][index]}
                path=folder/'evaluation.json'
                if path.exists():
                    evaluation=W.read(path)
                    W.require(evaluation['kind']==KIND+'_evaluation' and all(evaluation[key]==value for key,value in basis.items()),
                              'Keep each saved evaluation bound to the actual new joint record and independent score-noise stream.')
                    for key in ('response_binding','conditional_response_binding','selection_binding'):
                        if evaluation[key] is not None:bound(root,evaluation[key])
                    if evaluation['conditional_response_binding'] is not None:
                        document=W.read(bound(root,evaluation['conditional_response_binding']))
                        W.require(document['bindings']==basis and document['response']==evaluation['conditional_response'],
                                  'Reopen the exact saved same-mean conditional/pre evidence.')
                    if evaluation['selection_binding'] is not None:
                        document=W.read(bound(root,evaluation['selection_binding']))
                        W.require(document==evaluation['selection'], 'The saved selection differs from its immutable evidence binding.')
                        phases._selection(root,folder,basis,evaluation['conditional_response'],None,None,helper_plan,selector,anchor_event,boundary)
                else:
                    conditional=selected=None;response_binding=conditional_binding=selection_binding=None
                    positive=record['importance']['weight_status']=='known_positive'
                    native_status=('not_requested_known_zero_prepared_weight' if record['importance']['weight_status']=='known_zero'
                                   else 'not_requested_unknown_prepared_weight')
                    if positive:
                        progress('response',index)
                        receipt,mean,response_binding,composed=phases._response(root,folder,basis,reader,helper_plan,metadata)
                        counts['basis_compositions']+=int(composed);native_status=receipt['status'];boundary();context=None
                        def get_context():
                            nonlocal context
                            if context is None:
                                context=response.BasisChainHistoryContext(receipt,mean,metadata,
                                    onset_support_ns=plan['configuration']['onset_support_ns'],
                                    quadrature_orders=tuple(plan['configuration']['quadrature_orders']),
                                    quadrature_log_tolerance=plan['configuration']['quadrature_log_tolerance'])
                            return context
                        conditional_path=folder/'conditional.json'
                        if conditional_path.exists():
                            document=W.read(conditional_path)
                            W.require(document['kind']==KIND+'_conditional' and document['bindings']==basis,
                                      'Preserve the already scored native-energy conditional factor.')
                            conditional=document['response']
                        else:
                            progress('conditional_adc',index);started=time.perf_counter();conditional=get_context().log_likelihood()
                            elapsed=time.perf_counter()-started;counts['conditional_factor_calls']+=1
                            save(conditional_path,{'kind':KIND+'_conditional','bindings':basis,'response':conditional,'elapsed_seconds':elapsed})
                        conditional_binding=binding(root,conditional_path)
                        W.require(conditional['conditioning']['chain_response_identity']==receipt['identity'],
                                  'Both lanes use this actual composed mean and exactly the same conditional/pre target.')
                        boundary();progress('selection',index)
                        selected,selection_binding,draws,calls=phases._selection(root,folder,basis,conditional,get_context,mean,
                            helper_plan,selector,anchor_event,boundary)
                        counts['noise_draws']+=draws;counts['selector_evaluations']+=calls
                    evaluation={'kind':KIND+'_evaluation',**basis,'native_status':native_status,
                        'conditional_response':conditional,'selection':selected,'response_binding':response_binding,
                        'conditional_response_binding':conditional_binding,'selection_binding':selection_binding}
                    save(path,evaluation)
                if evaluation['selection'] is not None:
                    W.require(evaluation['selection']['declared_draws']==plan['selection_design']['draw_count_per_history'] and
                              evaluation['selection']['noise_seed']==basis['noise_seed'], 'Retain the original per-slot M and independent noise seed.')
                evaluated=binding(root,path);evaluation['evaluation_binding']=evaluated;evaluations.append(evaluation)
                artifacts['evaluation-'+str(index)]=evaluated
                if evaluation['response_binding'] is not None:artifacts['response-'+str(index)]=evaluation['response_binding']
                if evaluation['conditional_response_binding'] is not None:artifacts['conditional-'+str(index)]=evaluation['conditional_response_binding']
                if evaluation['selection_binding'] is not None:artifacts['selection-'+str(index)]=evaluation['selection_binding']
                restored,times=_saved_metrics(root,evaluation)
                for key,value in restored.items():saved_counts[key]+=value
                for key,value in times.items():elapsed_totals[key]+=value
                progress('sample_complete',index);boundary()
        result_path=output/'integral-result.json';reused_result=result_path.exists()
        if reused_result:
            result=W.read(result_path)
            W.require(result['execution_plan']==item and result['preparation_result']==plan['preparation_result'] and
                      result['site_basis_complete']==plan['site_basis_complete'] and result['source_sha256']==plan['source_sha256'] and
                      result['original_stratum_denominator']==plan['original_stratum_denominator'] and
                      [row['evaluation_binding'] for row in result['rows']]==[row['evaluation_binding'] for row in evaluations],
                      'Reopen the already saved integral checkpoint without repeating arithmetic or replacing its original timings.')
        else:
            result=integral.summarize(prepared,records,evaluations,selection_design=plan['selection_design'])
            result.update(execution_plan=item,preparation_result=plan['preparation_result'],site_basis_complete=plan['site_basis_complete'],
                source_sha256=plan['source_sha256'],execution_counts_this_activation=counts,
                completed_scientific_steps=saved_counts,saved_phase_elapsed_seconds=elapsed_totals,
                execution_elapsed_seconds_this_activation=time.perf_counter()-began,
                preparation_science_reexecuted=False,phase_helpers=plan['phase_helpers'])
            save(result_path,result)
        result_binding=binding(root,result_path)
        artifacts.update(plan=item,result=result_binding)
        if plan['observation'] is not None:artifacts['observation']=plan['observation']
        complete={'kind':KIND+'_completion','status':'completed_declared_native_energy_joint_execution',
            'scientific_status':result['scientific_status'],'result_status':result['status'],'plan':item,'result':result_binding,
            'preparation_result':plan['preparation_result'],'source_preparation':plan['source_preparation'],
            'site_basis_complete':plan['site_basis_complete'],'original_trigger_id':plan['configuration']['original_trigger_id'],
            'original_stratum_denominator':plan['original_stratum_denominator'],'evaluated_sample_count':len(evaluations),
            'execution_counts_this_activation':result['execution_counts_this_activation'],
            'completed_scientific_steps':result['completed_scientific_steps'],
            'saved_phase_elapsed_seconds':result['saved_phase_elapsed_seconds'],
            'completion_activation_counts':counts,'reused_saved_integral_result':reused_result,
            'execution_count_scope':'Execution counts/times retain the activation that wrote integral-result.json; completion_activation_counts records this activation separately.',
            'new_native':0,'new_transport':0,'new_target_evaluations':0,
            'new_guide_fits':0,'new_joint_draws':0,'preparation_science_reexecuted':False,
            'source_posterior_computed':False,'phase_helpers':plan['phase_helpers'],'artifacts':artifacts,'scope':SCOPE}
        save(output/'COMPLETE.json',complete);progress('completed',None);return complete
    except _Stopped:
        return {'kind':KIND,'status':'stopped_after_saved_scientific_step','plan':item,'completed_sample_rows':len(evaluations)}
    except BaseException as error:
        shared._failure(output,item,'native_energy_joint_scoring',error);raise
    finally:
        if reader is not None:reader.__exit__(None,None,None)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=('prepare','run','stop'))
    parser.add_argument('--root',type=Path,default=W.ROOT);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--declaration',type=Path);parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    if args.stage=='prepare':
        W.require(args.declaration is not None,'Bind the independent native-energy joint scoring declaration.')
        result=prepare(args.root,args.declaration,args.output)
    elif args.stage=='stop':result=request_stop(args.root,args.output)
    else:
        stop=threading.Event();previous=signal.signal(signal.SIGINT,lambda *_:stop.set())
        try:result=run(args.root,args.output,resume=args.resume,stop=stop.is_set)
        finally:signal.signal(signal.SIGINT,previous)
    print(json.dumps({key:result[key] for key in ('kind','status','plan','result','evaluated_sample_count') if key in result},allow_nan=False))


if __name__=='__main__':
    main()
