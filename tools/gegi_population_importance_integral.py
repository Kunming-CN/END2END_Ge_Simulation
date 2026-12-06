"""Ordinary, paired-population IS arithmetic over saved Palm joint factors.

This module reads bound metadata only. It does not sample, evaluate responses,
score ADCs or repeat selection. Divide both sums by the declared population
count, never by sum(weights); inner noise draws are not outer populations.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import sys

import scenario_workflow as W

KIND = 'gegi_population_importance_integral_v1'
DECLARATION_KIND = 'gegi_population_importance_integral_declaration_v1'
EXECUTION_KIND = 'gegi_predeclared_population_importance_integral_execution_v1'
PROPOSAL_KIND = 'gegi_inventory_population_palm_proposal_v1'
FACTOR_KIND = 'gegi_given_population_joint_adc_factor_v1'
MEASUREMENT_KIND = 'gegi_quiet_start_population_union_adc_target_v1'
SCOPE = ('Ordinary non-self-normalized importance estimates from the complete declared independent '
    'Palm population rows. Nhat=mean(w*L), Shat=mean(w*K/M); original ADC IDs, source/zero marks, '
    'quiet electronic clock and physical target are retained. The ratio is a finite-sample diagnostic. '
    'Unknown envelopes bound only completions of these saved finite estimates, not Monte Carlo '
    'confidence or physical probability coverage. Paired covariance uses one complete population '
    'as one replicate; a boundary 0/M or M/M does not establish zero conditional noise error. '
    'No source-position accuracy, convergence, posterior or interval coverage is established.')


def _finite(value):
    return type(value) in (int,float) and math.isfinite(value)


def _logsum(values):
    values=[value for value in values if value is not None]
    if not values:return None
    largest=max(values)
    return largest+math.log(math.fsum(math.exp(value-largest) for value in values))


def _mean(known, upper, count, unknown_ids):
    def averaged(values):
        value=_logsum(values)
        return None if value is None else value-math.log(count)
    return {'log_known_estimate':averaged(known),'log_unknown_upper_estimate':averaged(upper),
        'log_known_plus_unknown_upper_estimate':averaged(known+upper),
        'unknown_population_ids':unknown_ids}


def _common(contract, population_target, observation_binding, producer):
    # These four fields describe a realized response, not a different physical
    # target. Keep its detector/clock operator, but never compare its mean/counts
    # or roster hash across independent population realizations.
    remove={'population_response','population_response_identity_sha256',
            'population_response_summary','population_response_available'}
    result={key:deepcopy(value) for key,value in contract.items() if key not in remove}
    summary=contract['population_response_summary']
    result['population_operator']={key:deepcopy(summary[key]) for key in
        ('kind','clock','full_shape','absolute_sample_times_ns_sha256','native_response_identity')}
    result.update(physical_target_population=deepcopy(population_target),
                  observation_binding=deepcopy(observation_binding),factor_source_sha256=deepcopy(producer))
    return result


def _paired(rows, logn, logs, unknown):
    count=len(rows);boundary=[row['id'] for row in rows if row['evaluated_noise_draws'] and
        row['selected_count'] in (0,row['declared_noise_draws'])]
    result={'status':'unavailable','first_order_log_ratio_mcse':None,
        'empirical_first_order_log_ratio_mcse':None,'normalised_paired_sample_covariance':None,
        'population_count':count,'boundary_noise_population_ids':boundary,
        'scope':'Sample covariance of independent paired (wL,wK/M) populations divided by n; inner draws share one population. Observed inner-noise variation is already included, not added twice. Boundary draws cannot establish exact noise precision; finite-n first-order error is not convergence or confidence coverage.'}
    if count<2 or logn is None or logs is None:
        result['reason']='At least two populations and positive known numerator/selection estimates are required.'
        return result
    def ratio(value,total):return 0. if value is None else math.exp(value-total)
    x=[ratio(row['log_weighted_numerator'],logn) for row in rows]
    y=[ratio(row['log_weighted_selection'],logs) for row in rows]
    mx,my=math.fsum(x)/count,math.fsum(y)/count
    xx=math.fsum((value-mx)**2 for value in x)/(count-1)
    yy=math.fsum((value-my)**2 for value in y)/(count-1)
    xy=math.fsum((a-mx)*(b-my) for a,b in zip(x,y))/(count-1)
    d=[a-b for a,b in zip(x,y)];md=math.fsum(d)/count
    variance=math.fsum((value-md)**2 for value in d)/(count*(count-1))
    error=math.sqrt(variance)
    result.update(normalised_paired_sample_covariance=[[xx,xy],[xy,yy]],
        normalised_mean_covariance=[[xx/count,xy/count],[xy/count,yy/count]],
        empirical_first_order_log_ratio_mcse=error,log_ratio_delta_method_variance=variance)
    if unknown:
        result['reason']='The empirical covariance describes the known-part estimates only; full-target unknown contributions remain unresolved.'
    elif error==0.:
        result['reason']='Zero empirical paired variance does not establish exact precision, especially with finite boundary noise counts.'
    else:
        result.update(status='available_paired_first_order_with_boundary_limitation' if boundary else
            'available_paired_first_order',first_order_log_ratio_mcse=error)
    return result


def summarize(root, declaration):
    """Integrate every declared row from exact saved bindings; start no worker.

    declaration={kind,proposal,execution,rows:[{id,population_seed,noise_seed,
    weight,numerator,selection}]}. The bound execution uses EXECUTION_KIND,
    population_count/noise_draws_per_population, electronic_initial_state and
    rows with the same IDs/seeds. Missing rows/files are not a smaller sample.
    Explicit unknown factor/selector statuses retain their full original row.
    """
    root=Path(root).resolve();bindings={};documents={}
    def read(item):
        W.require(type(item) is dict and set(item)=={'ref','sha256'},'Bind every saved integration input by ref/SHA256.')
        ref=item['ref'];previous=bindings.get(ref)
        W.require(previous is None or previous==item,'One integration input has conflicting hashes.')
        if ref not in documents:
            path=W.safe_path(root,ref)
            W.require(path.is_file() and W.sha(path)==item['sha256'],'A required declared integration input is missing/changed: '+ref)
            documents[ref]=W.read(path);bindings[ref]=deepcopy(item)
        return documents[ref]
    W.require(declaration.get('kind')==DECLARATION_KIND,'Use an explicit ordinary population-IS integration declaration.')
    proposal=read(declaration['proposal']);execution=read(declaration['execution'])
    target=read(proposal['target_population']);observation=read(proposal['observation'])
    ids=execution['selected_original_trigger_ids'];quiet=execution['electronic_initial_state']
    specs=execution['rows'];inputs=declaration['rows'];n=execution['population_count'];m=execution['noise_draws_per_population']
    W.require(proposal['kind']==PROPOSAL_KIND and execution['kind']==EXECUTION_KIND and
        execution['proposal']==declaration['proposal'] and execution['target_population']==proposal['target_population'] and
        execution['observation']==proposal['observation'] and execution['archive']==observation['archive'] and
        ids==proposal['selected_original_trigger_ids']==target['selected_original_trigger_ids']==observation['selected_original_trigger_ids'] and
        quiet==observation['electronic_initial_state']==target['electronic_initial_state'] and quiet['kind']=='quiet_zero_at_t0' and
        type(n) is int and n>0 and type(m) is int and m>0 and len(specs)==len(inputs)==n and
        [row['id'] for row in specs]==[row['id'] for row in inputs] and len({row['id'] for row in specs})==n,
        'Keep the one physical population/ADC/quiet-clock target, all selected IDs and every predeclared population row.')
    seeds=[row[key] for row in specs for key in ('population_seed','noise_seed')]
    W.require(all(type(seed) is int and 0<=seed<2**64 for seed in seeds) and len(set(seeds))==2*n,
              'Use distinct predeclared population/noise seeds; noise draws are not independent populations.')
    epsilon=proposal['epsilon'];W.require(_finite(epsilon) and 0<epsilon<1,'Retain the positive prior-mixture floor.')
    maximum=-math.log(epsilon);nt=[];nu=[];st=[];su=[];unknown_n=[];unknown_s=[];rows=[];common=None;rosters=set()
    for spec,entry in zip(specs,inputs):
        identity=spec['id']
        W.require(all(entry[key]==spec[key] for key in ('population_seed','noise_seed')) and
            all(entry[key]['ref']==spec[key+'_ref'] for key in ('weight','numerator','selection')),
            'Every saved row must retain its originally declared paths/seeds.')
        weight,num,sel=(read(entry[key]) for key in ('weight','numerator','selection'))
        logw=weight['log_importance_weight'];roster_binding=weight['population_roster'];roster=read(roster_binding)
        generation=read(roster['importance_sampling']['prior_generation_binding'])
        W.require(weight['kind']=='gegi_marked_population_importance_v1_weight' and
            weight['status']=='completed_unlabelled_palm_mixture_density_ratio' and
            weight['proposal_scheme']=='fixed_anchor_palm_mixture_v1' and
            weight['proposal']==declaration['proposal'] and weight['target_population']==proposal['target_population'] and
            weight['palm_epsilon']==epsilon and weight['log_maximum_importance_weight']==maximum and
            _finite(logw) and logw<=maximum+32*sys.float_info.epsilon*max(1.,abs(maximum)) and
            roster['population_model']==proposal['target_population'] and
            generation==roster['importance_sampling']['prior_generation'] and
            generation['proposal']==declaration['proposal'] and generation['seed']==spec['population_seed'] and
            generation['origin']=='fresh_unselected_prior_draw_after_proposal_freeze' and not generation['external_prior_reuse'] and
            roster_binding['ref'] not in rosters,
            'Use each complete fresh independent Palm population once, with its unchanged target and bounded unlabelled weight.')
        rosters.add(roster_binding['ref'])
        contract=num['common_target'];response=read(contract['population_response']);actual=response['identity']
        W.require(num['kind']==FACTOR_KIND+'_numerator' and sel['kind']==FACTOR_KIND+'_selection' and
            num['measurement_kind']==sel['measurement_kind']==MEASUREMENT_KIND and
            num['selected_original_trigger_ids']==sel['selected_original_trigger_ids']==ids and
            num['common_target']==sel['common_target'] and num['common_target_sha256']==sel['common_target_sha256']==W.digest(contract) and
            contract['observation']==observation and contract['electronic_initial_state']==quiet and
            actual['population_model']==proposal['target_population'] and actual['population_roster']==roster_binding and
            W.digest(actual)==contract['population_response_identity_sha256'] and
            all(contract['population_response_summary'][key]==actual[key] for key in
                ('clock','full_shape','mean_V_sha256','absolute_sample_times_ns_sha256','native_response_identity','counts')) and
            num['source_sha256']==sel['source_sha256'],
            'N/S must use the same complete weighted roster, original ADC union and quiet-clock operator.')
        signature=_common(contract,proposal['target_population'],proposal['observation'],num['source_sha256'])
        W.require(common is None or common==signature,'Independent realizations must share physical/ADC/native operators, not response-specific hashes.')
        common=signature
        W.require(sel['noise_seed']==spec['noise_seed'] and sel['declared_draws']==m and sel['evaluated_draws'] in (0,m) and
            len(sel['rows'])==sel['evaluated_draws'],'Keep the complete predeclared shared-noise denominator/stream.')
        flags=[]
        for ordinal,draw in enumerate(sel['rows']):
            W.require(draw['draw_ordinal']==ordinal and [event['original_trigger_id'] for event in draw['events']]==ids,
                      'Keep every noise ordinal and the complete original-ID conjunction, including unknown IDs.')
            flags.append(draw['selected_at_all_original_anchors'])
        k,u=sel['selected_count'],sel['unknown_count']
        W.require(type(k) is int and type(u) is int and 0<=k<=m and 0<=u<=m-k and
            k==sum(flag is True for flag in flags) and
            u==sum(flag is None for flag in flags)+m-sel['evaluated_draws'],
            'Preserve selected, unknown and unevaluated noise outcomes; never drop unknowns.')
        if num['status']=='completed_given_population_union_probability':
            logl=num['log_probability'];W.require(_finite(logl) and logl<=0.,'A completed joint ADC factor requires its finite log probability <=0.')
            ln=logw+logl;nt.append(ln);un=None
        else:
            W.require(num['status']=='unknown_complete_joint_factor' and num['log_probability'] is None,
                      'Unsupported factor states must remain explicit unknowns.')
            logl=ln=None;un=logw;nu.append(un);unknown_n.append(identity)
        W.require(sel['status'] in ('completed_given_population_joint_selection','completed_with_unknown_selection','unknown_complete_joint_factor'),
                  'Keep explicit joint selector completion/unknown status.')
        ls=logw+math.log(k/m) if k else None
        us=logw+math.log(u/m) if u else None
        if ls is not None:st.append(ls)
        if us is not None:su.append(us);unknown_s.append(identity)
        rows.append({key:deepcopy(entry[key]) for key in ('id','population_seed','noise_seed','weight','numerator','selection')} |
            {'population_roster':deepcopy(roster_binding),'population_response':deepcopy(contract['population_response']),
             'response_specific_common_target_sha256':num['common_target_sha256'],'log_importance_weight':logw,
             'log_given_population_adc_probability':logl,'log_weighted_numerator':ln,'log_unknown_numerator_upper':un,
             'log_weighted_selection':ls,'log_unknown_selection_upper':us,'selected_count':k,'unknown_count':u,
             'declared_noise_draws':m,'evaluated_noise_draws':sel['evaluated_draws']})
    numerator=_mean(nt,nu,n,unknown_n);selection=_mean(st,su,n,unknown_s)
    ln,ls=numerator['log_known_estimate'],selection['log_known_estimate']
    un,us=numerator['log_known_plus_unknown_upper_estimate'],selection['log_known_plus_unknown_upper_estimate']
    unknown=bool(unknown_n or unknown_s)
    ratio={'status':'known_part_ratio_available' if ln is not None and ls is not None else 'unavailable_nonpositive_known_estimate',
        'log_ratio_known_part':ln-ls if ln is not None and ls is not None else None,
        'log_unknown_envelope_lower':ln-us if ln is not None and us is not None else None,
        'log_unknown_envelope_upper':un-ls if un is not None and ls is not None else None,
        'lower_is_zero':ln is None and us is not None,'upper_unbounded':ls is None,
        'upper_is_zero':un is None and ls is not None,
        'unknown_contributions_present':unknown,'scope':'Completion envelope of the saved finite IS estimates using L<=1 and S<=1; not Monte Carlo confidence bounds.'}
    parent_target=read(target['parent_population']);families=[]
    for family_kind,specs in (('new_parent',parent_target['sources']),('initial_inventory',target['inventories'])):
        for spec in specs:
            library=read(spec['library'])
            families.append({'family_kind':family_kind,'family_id':spec['id'],'library':deepcopy(spec['library']),
                'source_id':library['source_contract']['id'],'source_position_global_mm':library['source_position_global_mm'],
                'initial_mark_count':library['initial_parent_count'],'specification':deepcopy(spec)})
    return {'kind':KIND,'status':'numerically_unresolved_finite_importance_diagnostic',
        'proposal':declaration['proposal'],'execution':declaration['execution'],'target_population':proposal['target_population'],
        'observation':proposal['observation'],'archive':observation['archive'],'selected_original_trigger_ids':ids,
        'electronic_initial_state':quiet,'common_measure':common,'common_measure_sha256':W.digest(common),
        'source_families':families,'population_count':n,'noise_draws_per_population':m,
        'evaluated_noise_draws':sum(row['evaluated_noise_draws'] for row in rows),
        'maximum_importance_weight':1./epsilon,'log_maximum_importance_weight':maximum,
        'estimator':'Nhat=mean(w_i L_i); Shat=mean(w_i K_i/M); ordinary IS, never divide by sum(w_i).',
        'numerator':numerator,'selection':selection,'conditional_diagnostic':ratio,
        'numerical_error':_paired(rows,ln,ls,unknown),'rows':rows,'input_bindings':list(bindings.values()),
        'source_sha256':{'tools/'+Path(__file__).name:W.sha(__file__)},
        'new_population_draws':0,'new_transport':0,'new_native':0,'new_noise':0,'new_scores':0,'scope':SCOPE}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();root=args.root.resolve();output=args.output.resolve()
    W.require(output.is_relative_to(root/'.local') and not output.exists(),'Save a new derived integral; preserve original science.')
    result=summarize(root,W.read(args.declaration));output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('xb') as target:target.write(W.encoded(result)+b'\n')
    print(json.dumps({'kind':KIND,'status':result['status'],'population_count':result['population_count'],
        'conditional_diagnostic':result['conditional_diagnostic'],'numerical_error':result['numerical_error']},allow_nan=False))


if __name__=='__main__':main()
