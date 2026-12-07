"""Explicit saved-basis execution of the complete first-atom finite sum.

prepare seals the original ADC and every per-atom noise seed. Only run evaluates
new original-identity targets, composes saved independent site responses and
calls the existing conditional ADC/noise/anchor operators. Atoms are summed
inside their original continuous slot; no q_atom or extra physical mass enters.
No native worker, new continuous draw or atom-uniform draw is provided here.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import errno
import json
import math
import os
from pathlib import Path
import secrets
import signal
import threading
import time

import numpy as np

import gegi_photon_chain_integral_runner as shared

W=shared.W
KIND='gegi_photon_chain_atom_marginal_execution_v1'
DECLARATION_KIND=KIND+'_declaration'
RECORD_KIND=KIND+'_atom_record'
binding=shared.binding
bound=shared.bound
save=shared.save
save_npz=shared.save_npz
SCOPE=('The complete original first-atom finite sum at every saved continuous proposal slot. '
    'Each true rho_j uses only the declared uniform-onset factor and q_cont; original physical p_j is '
    'already in rho_j and no q_atom/atom-count division is applied. Saved independent 500keV site '
    'bases supply the analog mean under the same linear native model. Fresh independently declared '
    'per-atom conditional noise estimates fixed-original-anchor selection. Only complete slot sums '
    'are outer observations; no source/N/order mixture, old-selection reuse, source posterior, '
    'recovered event, numerical convergence or calibrated precision is established.')


def _write_progress(path,value):
    """Atomic, rebuildable progress; scientific checkpoint writers are unchanged."""
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(
        path.name+'.pending-'+str(os.getpid())+'-'+secrets.token_hex(12))
    with temporary.open('xb') as stream:
        stream.write(W.encoded(value)+b'\n')
        stream.flush()
    delays=(.01,.02,.04,.08,.16,.32)
    for attempt in range(len(delays)+1):
        try:
            os.replace(temporary,path)
            return
        except PermissionError as error:
            windows_sharing=(os.name=='nt' and
                getattr(error,'winerror',None) in (5,32,33))
            wsl_permission=(os.name=='posix' and
                'microsoft' in os.uname().release.lower() and
                error.errno==errno.EACCES)
            if not (windows_sharing or wsl_permission) or attempt==len(delays):
                raise
            time.sleep(delays[attempt])


def _sources(root,prepared):
    values=shared.sources(root)
    for name in ('gegi_photon_chain_atom_marginal_runner.py','gegi_photon_chain_atom_marginal.py',
                 'gegi_photon_chain_basis_response.py','gegi_photon_chain_proposal_prepare.py',
                 'gegi_photon_chain_density.py','gegi_photon_chain_target.py','gegi_candidate_latent_prepare.py'):
        values['tools/'+name]=W.sha(root/'tools'/name)
    summary=W.read(bound(root,prepared['artifacts']['physical-context']))
    for ref in summary.get('source_sha256',{}):values[ref]=W.sha(W.safe_path(root,ref))
    return values


def _slots(root,prepared,records):
    values=[]
    for index,(spec,record) in enumerate(zip(prepared['records'],records,strict=True)):
        atom=W.read(bound(root,spec['atom_proposal']));roster=atom['result'];rows=roster.get('full_roster')
        if rows is not None:
            W.require(type(rows) is list and [row['atom_index'] for row in rows]==list(range(len(rows))),
                      'Keep all saved original roster identities in their original order, including zero masses.')
        values.append({'sample_index':index,'source_record':deepcopy(spec['record']),
            'roster_binding':deepcopy(spec['atom_proposal']),'original_atom_count':len(rows or []),
            'roster_complete':roster['roster_complete'],'roster_status':roster['status'],'atoms':[]})
    return values


def prepare(root,declaration_path,output):
    import gegi_photon_chain_adc as adc
    root,declaration_path,output=(Path(path).resolve() for path in (root,declaration_path,output))
    W.require(root==W.ROOT and declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local') and
              output!=root/'.local' and (not output.exists() or not any(output.iterdir())),
              'Declare a new complete-atom marginal execution and preserve completed science.')
    item=binding(root,declaration_path);decl=W.read(declaration_path)
    W.require(decl['kind']==DECLARATION_KIND and decl['atom_noise_policy']=='independent_per_atom',
              'Explicitly declare independent per-atom conditional-noise streams for this complete finite sum.')
    prepared,records=shared._preparation(root,decl['preparation_result'])
    W.require(prepared['kind']==shared.ATOM_PREPARATION_KIND and prepared['original_trigger_id']==decl['original_trigger_id'],
              'Bind the real original complete-atom preparation and its unchanged original ADC ID.')
    basis=W.read(bound(root,decl['site_basis_complete']));basis_plan=W.read(bound(root,basis['plan']))
    W.require(basis['kind']=='gegi_photon_chain_site_basis_v1' and basis['status']=='completed_site_basis_collection' and
              basis['preparation_result']==basis_plan['preparation_result']==decl['preparation_result'] and
              basis['target_family']==prepared['target_family'] and
              basis['original_stratum_denominator']==prepared['original_stratum_denominator'] and
              basis['slots']==basis_plan['slots'],
              'Use the actual completed independent site bases for every original continuous slot, never aggregate chain signals.')
    files={item['ref']:item,decl['preparation_result']['ref']:deepcopy(decl['preparation_result']),
        decl['site_basis_complete']['ref']:deepcopy(decl['site_basis_complete']),basis['plan']['ref']:deepcopy(basis['plan'])}
    for entry in basis['artifacts'].values():bound(root,entry);files[entry['ref']]=deepcopy(entry)
    base=decl['noise_seed_base'];m=decl['noise_draws_per_atom'];batch=decl['noise_batch_size']
    orders=decl['quadrature_orders'];tol=decl['quadrature_log_tolerance']
    W.require(type(base) is int and 0<=base<2**64 and type(m) is int and m>0 and type(batch) is int and batch>0 and
              type(orders) is list and len(orders)>=2 and all(type(value) is int and value>0 for value in orders) and
              all(b>a for a,b in zip(orders,orders[1:])) and type(tol) in (int,float) and math.isfinite(tol) and tol>0.,
              'Fix a uint64 noise-seed base, full M/batch and increasing quadrature orders with positive tolerance before running.')
    observation,metadata,codes,times=adc._observation(root,decl,files)
    W.require(basis['native_response_identity']==observation['native_response_identity'] and
              basis['native_channels']==observation['native_channels'],
              'The basis and original full ADC must share the actual model/fields/arithmetic and all34 channels.')
    slots=_slots(root,prepared,records);ordinal=0;reserved={prepared['seed'],prepared['atom_seed']}
    for slot in slots:
        for j in range(slot['original_atom_count']):
            seed=base+ordinal
            W.require(seed<2**64 and seed not in reserved,'Every declared atom-noise stream must be uint64 and distinct from original proposal/atom streams.')
            slot['atoms'].append({'atom_index':j,'noise_seed':seed,'noise_seed_ordinal':ordinal});ordinal+=1
    pre=observation['pre_indices'];digital=shared.digital
    contract={'observed_codes_sha256':shared.storage.sha(np.asarray(codes,dtype='<i2',order='C')),
        'sample_times_ns_sha256':shared._array_sha(times),'trigger_time_ns':observation['trigger_time_ns'],
        'onset_support_ns':deepcopy(decl['onset_support_ns']),'pre_signal_indices':pre,
        'pre_mean_coordinate_indices':pre[:2],'pre_mean_coordinate_times_ns':times[pre[:2]].tolist(),
        'pole_taus_ns':[float(digital._TAU),float(digital._BANDWIDTH_TAU)],
        'noise_sigma_V':digital._PROFILE['optional_noise_rms_V'],'lsb_V':digital._LSB_V,
        'conditioned_codes':34*len(pre),'predicted_codes':int(codes.size-34*len(pre))}
    design={'original_trigger_id':decl['original_trigger_id'],'anchor_index':observation['anchor_index'],
        'draw_count_per_history':m,'atom_noise_policy':'independent_per_atom','original_adc_contract':contract,
        'native_response_identity':observation['native_response_identity'],'native_channels':observation['native_channels']}
    output.mkdir(parents=True,exist_ok=True)
    save_npz(output/'observation.npz',{'observation_identity':observation},codes=codes,times_ns=times,
        context_metadata_utf8=np.frombuffer(W.encoded(metadata),dtype=np.uint8))
    plan={'kind':KIND+'_plan','status':'prepared_not_executed','declaration':item,'configuration':deepcopy(decl),
        'preparation_result':deepcopy(decl['preparation_result']),'site_basis_complete':deepcopy(decl['site_basis_complete']),
        'original_stratum_denominator':prepared['original_stratum_denominator'],'retained_continuous_slots':len(slots),
        'target_family':deepcopy(prepared['target_family']),'observation_identity':observation,
        'observation':binding(root,output/'observation.npz'),'selection_design':design,'slots':slots,
        'declared_atom_records':ordinal,'noise_seed_rule':'noise_seed_base + lexicographic original (slot,atom_index) ordinal; every roster entry reserves a stream before target evaluation.',
        'input_bindings':list(files.values()),'source_sha256':_sources(root,prepared),'scope':SCOPE}
    W.require(binding(root,declaration_path)==item,'The marginal execution declaration changed during preparation.')
    save(output/'plan.json',plan)
    return {'kind':KIND,'status':plan['status'],'plan':binding(root,output/'plan.json'),
        'original_stratum_denominator':plan['original_stratum_denominator'],'declared_atom_records':ordinal,'new_science':0}


def checked(root,output):
    root,output=Path(root).resolve(),Path(output).resolve()
    W.require(root==W.ROOT and output.is_relative_to(root/'.local') and output!=root/'.local','Use this declared project-local marginal execution.')
    plan=W.read(output/'plan.json');W.require(plan['kind']==KIND+'_plan','Use the saved complete-atom marginal execution plan.')
    for item in plan['input_bindings']:bound(root,item)
    for ref,digest in plan['source_sha256'].items():bound(root,{'ref':ref,'sha256':digest})
    bound(root,plan['observation'])
    return plan,binding(root,output/'plan.json')


def request_stop(root,output):
    root,output=Path(root).resolve(),Path(output).resolve();_,item=checked(root,output)
    save(output/'STOP.json',{'kind':KIND+'_stop','plan':item})
    return {'kind':KIND,'status':'stop_requested','plan':item}


class _Stopped(Exception):pass


def _record(source,atom,plan,item,context,context_error,request):
    """One genuine new original-identity rho/history; no sampler/native group."""
    from gegi_photon_chain_proposal_prepare import target
    family=source['target_family'];branch=family['branch'];n=family['vertex_count']
    sample_id=f'{KIND}:{item["sha256"]}:slot-{source["sample_index"]}:atom-{atom["atom_index"]}'
    record={'kind':RECORD_KIND,'plan':item,'sample_index':source['sample_index'],'sample_id':sample_id,'seed':source['seed'],
        'source_continuous_record':plan['slots'][source['sample_index']]['source_record'],
        'source_roster':plan['slots'][source['sample_index']]['roster_binding'],'atom_index':atom['atom_index'],
        'original_atom_identity':deepcopy(atom['identity']),'original_physical_atom_mass':atom['conditional_atom_mass'],
        'original_trigger_id':source['original_trigger_id'],'source_id':source['source_id'],
        'stratum':{**deepcopy(family),'atom_identity':deepcopy(atom['identity'])},'target_family':deepcopy(family),
        'proposal_draw':deepcopy(source['proposal_draw']),'logq_continuous':source['logq_continuous'],
        'clock_contract':deepcopy(source['clock_contract']),'onset_prior':deepcopy(source['onset_prior']),
        'onset_relative_ns':source['onset_relative_ns'],'first_interaction_onset_absolute_ns':source.get('first_interaction_onset_absolute_ns'),
        'native_request':deepcopy(source['native_request']),'geometry':deepcopy(source['geometry']),
        'native_model':{'ref':request['model_ref'],'sha256':request['model_sha256']},
        'evaluation':None,'history':None,'physical_branch_density':None,'target_flags':None,
        'native_status':'unknown_physical_target','physical_context_error':deepcopy(context_error),
        'target_evaluation_attempted':False,'q_atom_applied':False,'physical_atom_mass_multiplied_again':False,
        'old_selected_target_or_score_reused':False,'new_native':0,'new_noise':0,'new_adc_scores':0}
    if context is None:return record
    free=source['proposal_draw']['free_vector'];points=np.asarray(free[:3*n]).reshape(n,3).tolist()
    record['target_evaluation_attempted']=True
    try:
        evaluation=target.evaluate(crystal=context['crystal'],source_mm=family['source_mm'],vertices_mm=points,
            incident_keV=family['incident_keV'],kernel=context['kernel'],atom_identity=atom['identity'],
            rate_at=context['rate_at'],outgoing_total=context['outgoing_total'],coefficient_support_keV=context['coefficient_support_keV'],
            last_deposit_keV=free[3*n] if branch=='escape' else None,source_model=context['source_model'],
            azimuth_samples=plan['physical_configuration']['azimuth_samples'],angular_model=context['angular_models'][family['incident_keV']])
        history=target.canonical_history(evaluation,branch=branch,history_id=sample_id,source_id=source['source_id'])
        record.update(evaluation=evaluation,history=history,physical_branch_density=evaluation[branch],
            target_flags=evaluation['target_flags'][branch],native_status='site_basis_response_not_yet_composed')
    except (ValueError,FloatingPointError,OverflowError,W.ControlError) as error:
        record['physical_evaluation_error']={'error_type':type(error).__name__,'reason':str(error)}
    return record


def _response(root,folder,basis,reader,plan,metadata):
    path=folder/'response.json';mean_path=folder/'mean.npz'
    if path.exists():
        value=W.read(path);W.require(value['bindings']==basis,'Keep the saved same-atom response binding.')
        mean=None
        if value['arrays'] is not None:
            with np.load(bound(root,value['arrays']),allow_pickle=False) as arrays:
                checkpoint=json.loads(arrays['metadata_utf8'].tobytes());mean=arrays['mean_V'].copy()
            W.require(checkpoint['bindings']==basis and checkpoint['response']==value['response'] and
                      value['response']['identity']['mean_V_sha256']==shared._array_sha(mean),
                      'The saved complete mean and response receipt must retain this exact atom/plan and array hash.')
        return value['response'],mean,binding(root,path),False
    if mean_path.exists():
        with np.load(mean_path,allow_pickle=False) as arrays:
            value=json.loads(arrays['metadata_utf8'].tobytes());mean=arrays['mean_V'].copy()
        W.require(value['bindings']==basis and value['response']['identity']['mean_V_sha256']==shared._array_sha(mean),
                  'Recover the exact already composed mean without composing or scoring it again.')
        receipt=value['response'];composed=False;elapsed=value['elapsed_seconds']
    else:
        began=time.perf_counter()
        receipt,mean=reader.sample(basis['sample_index'],basis['source_record'],plan['configuration']['full_context_prepared'],metadata)
        elapsed=time.perf_counter()-began;composed=True
        if mean is not None:save_npz(mean_path,{'bindings':basis,'response':receipt,'elapsed_seconds':elapsed},mean_V=mean)
    save(path,{'kind':KIND+'_response','bindings':basis,'response':receipt,
               'arrays':None if mean is None else binding(root,mean_path),'elapsed_seconds':elapsed})
    return receipt,mean,binding(root,path),composed


def _selection(root,folder,basis,conditional,get_context,mean,plan,selector,anchor_event,boundary):
    path=folder/'selection.json';decl=plan['configuration'];m=decl['noise_draws_per_atom'];seed=basis['noise_seed']
    if path.exists():
        selection=W.read(path)
        W.require(selection['bindings']==basis and selection['conditioning']==conditional['conditioning'],
                  'Keep the saved atom selection under the same conditional/pre target.')
        if selection['noise'] is not None:bound(root,selection['noise'])
        for row in selection['rows']:bound(root,row['decision'])
        return selection,binding(root,path),0,0
    anchor=plan['selection_design']['anchor_index'];new_noise=new_calls=0;decisions=[];noise_binding=None
    if mean is not None:
        noise_path=folder/'noise.npz'
        if noise_path.exists():
            with np.load(noise_path,allow_pickle=False) as arrays:
                metadata=json.loads(arrays['metadata_utf8'].tobytes());noise_codes=arrays['codes'].copy()
        else:
            began=time.perf_counter();drawn=get_context().draw(count=m,seed=seed,batch_size=decl['noise_batch_size'])
            elapsed=time.perf_counter()-began
            values={key:drawn[key] for key in ('codes','analog_V','pre_means_V') if drawn.get(key) is not None}
            W.require('codes' in values,'An available atom response must save actual conditional noise, not fabricated zero codes.')
            metadata={'bindings':basis,'draw':{key:value for key,value in drawn.items() if key not in ('codes','analog_V','pre_means_V')},
                      'elapsed_seconds':elapsed}
            save_npz(noise_path,metadata,**values);noise_codes=values['codes'];new_noise=m
        draw=metadata['draw'];noise_binding=binding(root,noise_path)
        W.require(metadata['bindings']==basis and draw['conditioning']==conditional['conditioning'] and
                  draw['seed']==seed and draw['count']==m and noise_codes.shape==(m,*mean.shape),
                  'Keep every predeclared same-atom conditional-noise draw and original M.')
        for ordinal,trial in enumerate(noise_codes):
            boundary();decision_path=folder/'decisions'/('draw-'+str(ordinal)+'.json')
            if decision_path.exists():decision=W.read(decision_path)
            else:
                began=time.perf_counter();raw=selector.evaluate(trial);elapsed=time.perf_counter()-began;new_calls+=1
                decision={'kind':KIND+'_anchor_decision','bindings':basis,'noise':noise_binding,'draw_ordinal':ordinal,
                    'original_trigger_id':decl['original_trigger_id'],'anchor_index':anchor,
                    'selected_at_original_anchor':anchor_event(raw,anchor),'selection':raw,'elapsed_seconds':elapsed}
                save(decision_path,decision)
            W.require(decision['bindings']==basis and decision['noise']==noise_binding and decision['draw_ordinal']==ordinal,
                      'Do not repeat or substitute saved original-anchor decisions.')
            decisions.append({'draw_ordinal':ordinal,'selected_at_original_anchor':decision['selected_at_original_anchor'],
                              'decision':binding(root,decision_path),'elapsed_seconds':decision['elapsed_seconds']})
    selection={'kind':KIND+'_selection','bindings':basis,'conditioning':conditional['conditioning'],
        'original_trigger_id':decl['original_trigger_id'],'anchor_index':anchor,'declared_draws':m,
        'evaluated_draws':len(decisions),'selected_count':sum(row['selected_at_original_anchor'] is True for row in decisions),
        'unknown_count':sum(row['selected_at_original_anchor'] is None for row in decisions)+m-len(decisions),
        'noise_seed':seed,'noise':noise_binding,'rows':decisions,
        'noise_draw_elapsed_seconds':metadata['elapsed_seconds'] if mean is not None else 0.,
        'selector_elapsed_seconds':sum(row['elapsed_seconds'] for row in decisions),
        'elapsed_seconds':(metadata['elapsed_seconds'] if mean is not None else 0.)+sum(row['elapsed_seconds'] for row in decisions),
        'status':'completed_independent_per_atom_noise' if mean is not None else 'unknown_native_no_noise_draws',
        'scope':'Direct independent same-atom pre-conditioned noise at the fixed original anchor. K=0/M is not a physical zero proof.'}
    save(path,selection);return selection,binding(root,path),new_noise,new_calls


def run(root,output,*,resume=False,stop=None):
    import gegi_photon_chain_atom_marginal as marginal
    import gegi_photon_chain_basis_response as response
    import gegi_photon_chain_proposal_prepare as physical
    from gegi_conditional_adc_selector import ConditionalSelector
    from gegi_full_context_selection_mass import anchor_event
    root,output=Path(root).resolve(),Path(output).resolve();plan,item=checked(root,output)
    marker=output/'STOP.json'
    if marker.exists():
        W.require(W.read(marker)['plan']==item,'The stop marker belongs to another atom marginal execution.')
        if resume:marker.unlink()
    if (output/'COMPLETE.json').exists():
        complete=W.read(output/'COMPLETE.json');W.require(complete['plan']==item,'Completed marginal execution changed its plan.')
        for entry in complete['artifacts'].values():bound(root,entry)
        return complete
    def boundary():
        if marker.exists() or (stop is not None and stop()):raise _Stopped()
    prepared,source_records=shared._preparation(root,plan['preparation_result']);original_plan=W.read(bound(root,prepared['plan']))
    physical_configuration=original_plan['configuration'];plan={**plan,'physical_configuration':physical_configuration}
    numerical_model=W.read(bound(root,prepared['model']));request=W.read(bound(root,physical_configuration['native_request']))
    with np.load(bound(root,plan['observation']),allow_pickle=False) as arrays:
        codes=arrays['codes'].copy();metadata=json.loads(arrays['context_metadata_utf8'].tobytes())
    selector=ConditionalSelector(metadata,plan['selection_design']['native_channels']);anchor=plan['selection_design']['anchor_index']
    W.require(selector.clock.sample_time_ns(anchor)==plan['observation_identity']['trigger_time_ns'],
              'Use the exact original trigger anchor, never an at-least-one-activity substitute.')
    slots=[];artifacts={};counts={'target_evaluations':0,'basis_compositions':0,'conditional_factor_calls':0,'noise_draws':0,'selector_evaluations':0}
    context_bundle=None;finished_atoms=0
    saved_counts={'target_evaluations':0,'basis_compositions':0,'conditional_factor_calls':0,'noise_draws':0,'selector_evaluations':0}
    elapsed_totals={'target_seconds':0.,'response_seconds':0.,'conditional_adc_seconds':0.,'selection_seconds':0.}
    active={'phase':'starting','sample_index':None,'atom_index':None}
    def progress(phase,index,j):
        active.update(phase=phase,sample_index=index,atom_index=j)
        _write_progress(output/'progress.json',{'kind':KIND+'_progress','plan':item,'completed_atom_records':finished_atoms,
            'declared_atom_records':plan['declared_atom_records'],'current_phase':deepcopy(active),
            'completed_scientific_steps':saved_counts,'saved_phase_elapsed_seconds':elapsed_totals,
            'timing_scope':'Original saved per-step wall times for completed atoms; restored steps retain their original values. Selection includes noise/selector time, not additional outer samples.'})
    try:
        boundary()
        with response.BasisResponseReader(root,plan['site_basis_complete'],plan['selection_design']['native_response_identity'],
                                         plan['selection_design']['native_channels']) as reader:
            for spec,source,slot_plan in zip(prepared['records'],source_records,plan['slots'],strict=True):
                wrapper=W.read(bound(root,spec['atom_proposal']));roster=wrapper['result']
                slot={'record':source,'source_record':spec['record'],'roster':roster,'roster_binding':spec['atom_proposal'],'atoms':[]}
                all_zero=(roster['status']=='known_zero_cemetery' and roster.get('known_zero_support') is True and
                          roster.get('zero_target_cemetery') is True)
                usable=(not all_zero and roster['roster_complete'] is True and roster.get('full_roster') and
                        type(source['logq_continuous']) in (int,float) and math.isfinite(source['logq_continuous']))
                if usable:
                    W.require(len(slot_plan['atoms'])==len(roster['full_roster']),'The complete original atom/noise plan changed.')
                    for atom,noise in zip(roster['full_roster'],slot_plan['atoms'],strict=True):
                        boundary();index=source['sample_index'];j=atom['atom_index'];folder=output/'slots'/str(index)/'atoms'/str(j)
                        record_path=folder/'record.json'
                        if record_path.exists():record=W.read(record_path)
                        else:
                            progress('target',index,j)
                            if context_bundle is None:
                                try:
                                    context,_,summary=physical._context(root,physical_configuration,numerical_model,{})
                                    context_error=None
                                except (OSError,ValueError,KeyError,StopIteration,W.ControlError) as error:
                                    context=None;context_error={'status':'unavailable_declared_physical_context','error_type':type(error).__name__,'reason':str(error)}
                                    summary=context_error
                                save(output/'physical-context.json',summary);context_bundle=(context,context_error)
                            began=time.perf_counter();record=_record(source,atom,plan,item,*context_bundle,request)
                            record['elapsed_seconds']=time.perf_counter()-began
                            counts['target_evaluations']+=int(record['target_evaluation_attempted']);save(record_path,record)
                        record_binding=binding(root,record_path)
                        W.require(record['kind']==RECORD_KIND and record['plan']==item and record['sample_index']==index and
                                  record['atom_index']==j and record['original_atom_identity']==atom['identity'] and
                                  record['source_continuous_record']==spec['record'] and record['source_roster']==spec['atom_proposal'],
                                  'Keep the actual new target record for every original identity, never a previous selected atom or score.')
                        artifacts[f'record-{index}-{j}']=record_binding;boundary()
                        basis={'plan':item,'source_record':record_binding,'sample_index':index,'sample_id':record['sample_id'],
                               'seed':source['seed'],'atom_index':j,'noise_seed':noise['noise_seed']}
                        evaluation_path=folder/'evaluation.json'
                        if evaluation_path.exists():
                            evaluation=W.read(evaluation_path)
                            W.require(all(evaluation[key]==value for key,value in basis.items()),'Saved atom evaluation belongs to another source or stream.')
                            for key in ('response_binding','conditional_response_binding','selection_binding'):
                                if evaluation.get(key) is not None:bound(root,evaluation[key])
                            if evaluation['conditional_response_binding'] is not None:
                                document=W.read(W.safe_path(root,evaluation['conditional_response_binding']['ref']))
                                W.require(document['bindings']==basis and document['response']==evaluation['conditional_response'],
                                          'The saved conditional evidence changed its same-atom source.')
                            if evaluation['selection_binding'] is not None:
                                document=W.read(W.safe_path(root,evaluation['selection_binding']['ref']))
                                W.require(document==evaluation['selection'],'Saved selection differs from its exact evidence binding.')
                                _selection(root,folder,basis,evaluation['conditional_response'],None,None,plan,selector,anchor_event,boundary)
                        else:
                            conditional=selection=None;response_binding=conditional_binding=selection_binding=None;native_status='not_required_zero_or_unknown_target'
                            flags=record['target_flags'];factor=record['physical_branch_density']
                            positive=(flags is not None and flags['is_known'] and not flags['is_physical_zero'] and factor is not None and
                                      type(factor.get('log_density_per_emitted_photon')) in (int,float) and math.isfinite(factor['log_density_per_emitted_photon']))
                            if positive:
                                progress('response',index,j)
                                receipt,mean,response_binding,composed=_response(root,folder,basis,reader,plan,metadata)
                                counts['basis_compositions']+=int(composed);native_status=receipt['status'];boundary()
                                context=None
                                def get_context():
                                    nonlocal context
                                    if context is None:
                                        context=response.BasisChainHistoryContext(receipt,mean,metadata,onset_support_ns=plan['configuration']['onset_support_ns'],
                                            quadrature_orders=tuple(plan['configuration']['quadrature_orders']),
                                            quadrature_log_tolerance=plan['configuration']['quadrature_log_tolerance'])
                                    return context
                                conditional_path=folder/'conditional.json'
                                if conditional_path.exists():
                                    document=W.read(conditional_path);W.require(document['bindings']==basis,'Saved conditional source changed.')
                                    conditional=document['response']
                                else:
                                    progress('conditional_adc',index,j)
                                    began=time.perf_counter();conditional=get_context().log_likelihood();elapsed=time.perf_counter()-began
                                    counts['conditional_factor_calls']+=1
                                    save(conditional_path,{'kind':KIND+'_conditional','bindings':basis,'response':conditional,'elapsed_seconds':elapsed})
                                conditional_binding=binding(root,conditional_path)
                                W.require(conditional['conditioning']['chain_response_identity']==receipt['identity'],
                                          'Bind numerator/pre evidence and selection to this exact same original-identity composed mean.')
                                boundary();progress('selection',index,j)
                                selection,selection_binding,draws,calls=_selection(root,folder,basis,conditional,get_context,mean,plan,selector,anchor_event,boundary)
                                counts['noise_draws']+=draws;counts['selector_evaluations']+=calls
                            evaluation={'kind':KIND+'_evaluation',**basis,'native_status':native_status,'conditional_response':conditional,
                                'selection':selection,'response_binding':response_binding,'conditional_response_binding':conditional_binding,
                                'selection_binding':selection_binding}
                            save(evaluation_path,evaluation)
                        evaluation_binding=binding(root,evaluation_path);artifacts[f'evaluation-{index}-{j}']=evaluation_binding
                        evaluation['evaluation_binding']=evaluation_binding
                        slot['atoms'].append({'atom_index':j,'record':record,'record_binding':record_binding,
                            'evaluation':evaluation,'declared_noise_seed':noise['noise_seed']})
                        saved_counts['target_evaluations']+=int(record['target_evaluation_attempted']);elapsed_totals['target_seconds']+=record['elapsed_seconds']
                        if evaluation['response_binding'] is not None:
                            document=W.read(W.safe_path(root,evaluation['response_binding']['ref']))
                            saved_counts['basis_compositions']+=1;elapsed_totals['response_seconds']+=document['elapsed_seconds']
                        if evaluation['conditional_response_binding'] is not None:
                            document=W.read(W.safe_path(root,evaluation['conditional_response_binding']['ref']))
                            saved_counts['conditional_factor_calls']+=1;elapsed_totals['conditional_adc_seconds']+=document['elapsed_seconds']
                        if evaluation['selection'] is not None:
                            selected=evaluation['selection'];saved_counts['noise_draws']+=selected['evaluated_draws']
                            saved_counts['selector_evaluations']+=selected['evaluated_draws'];elapsed_totals['selection_seconds']+=selected['elapsed_seconds']
                        finished_atoms+=1;progress('atom_complete',index,j)
                        boundary()
                slots.append(slot)
        result=marginal.summarize(prepared,slots,selection_design=plan['selection_design'])
        result.update(execution_plan=item,preparation_result=plan['preparation_result'],site_basis_complete=plan['site_basis_complete'],
                      source_sha256=plan['source_sha256'],execution_counts_this_activation=counts,
                      completed_scientific_steps=saved_counts,saved_phase_elapsed_seconds=elapsed_totals)
        save(output/'integral-result.json',result);result_binding=binding(root,output/'integral-result.json')
        artifacts.update(result=result_binding,plan=item,observation=plan['observation'])
        complete={'kind':KIND+'_completion','status':'completed_numerically_unresolved_complete_atom_marginal_execution','plan':item,
            'preparation_result':plan['preparation_result'],'site_basis_complete':plan['site_basis_complete'],'result':result_binding,
            'original_trigger_id':plan['configuration']['original_trigger_id'],'original_stratum_denominator':plan['original_stratum_denominator'],
            'completed_atom_records':finished_atoms,'atom_noise_policy':'independent_per_atom','execution_counts_this_activation':counts,
            'completed_scientific_steps':saved_counts,'saved_phase_elapsed_seconds':elapsed_totals,
            'new_native':0,'new_transport':0,'source_posterior_computed':False,'artifacts':artifacts,'scope':SCOPE}
        save(output/'COMPLETE.json',complete);return complete
    except _Stopped:
        return {'kind':KIND,'status':'stopped_after_saved_atom_step','plan':item,'completed_atom_records':finished_atoms}
    except BaseException as error:
        with (output/'failures.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps({'plan':item,**active,'error_type':type(error).__name__,'error':str(error)},allow_nan=False)+'\n')
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=('prepare','run','stop'))
    parser.add_argument('--root',type=Path,default=W.ROOT);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--declaration',type=Path);parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    if args.stage=='prepare':
        W.require(args.declaration is not None,'Bind the independently fixed complete-atom/noise declaration.')
        result=prepare(args.root,args.declaration,args.output)
    elif args.stage=='stop':result=request_stop(args.root,args.output)
    else:
        stop=threading.Event();previous=signal.signal(signal.SIGINT,lambda *_:stop.set())
        try:result=run(args.root,args.output,resume=args.resume,stop=stop.is_set)
        finally:signal.signal(signal.SIGINT,previous)
    print(json.dumps({key:result[key] for key in ('kind','status','plan','result','completed_atom_records') if key in result},allow_nan=False))


if __name__=='__main__':main()
