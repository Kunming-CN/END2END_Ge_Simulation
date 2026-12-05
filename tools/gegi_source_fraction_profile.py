"""Finite-grid two-source emitted-photon fraction profiles from saved evidence.

The first declared component receives f and the second 1-f. Exact endpoints
use zero weight, never epsilon. This module runs no saved scientific producer:
it reads bound I/S estimates and the already declared isolated-event model.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import itertools
import json
import math
from pathlib import Path

import gegi_independent_event_likelihood as independent
import gegi_mixed_source_likelihood as mixture

W = mixture.W
KIND = 'gegi_two_source_photon_fraction_profile_v1'
DECLARATION_KIND = 'gegi_two_source_photon_fraction_profile_declaration_v1'
MODEL_KIND = independent.MODEL_KIND
SCOPE = ('Finite declared-grid known-part conditional likelihood under the explicit isolated independent-single-photon '
         'model, at two fixed source components. Grid maxima are numerical known-estimate maxima only, never '
         'truth selection, a continuous global maximum-likelihood estimate, posterior, confidence interval, '
         'activity or source-position inference. Finite-MC unknown envelopes are not physical bounds or '
         'coverage. Original missing factors and model-applicability limits remain; the modeled subset is '
         'separate from the full selected group. Numerical stream evidence does not establish physical independence.')


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _sum(values):
    return mixture._logsum(values)


def _lane(rows, weights, lane):
    active = [(row, weight) for row, weight in zip(rows, weights, strict=True) if weight > 0.]
    summaries = [(row['diagnostic']['lanes'][lane]['summary'], weight) for row, weight in active]
    known = _sum([math.log(weight)+summary['log_known_mc_numerator'] for summary, weight in summaries
                  if summary['log_known_mc_numerator'] is not None])
    unknown = _sum([math.log(weight)+summary['log_finite_unknown_upper_terms_mc_estimate']
                   for summary, weight in summaries if summary['log_finite_unknown_upper_terms_mc_estimate'] is not None])
    unbounded = sum(summary['unknown_bound_unavailable_rows'] for summary, _ in summaries)
    return {'log_known_weighted_sum': known, 'known_sum_is_zero': known is None,
        'unknown_rows': sum(summary['unknown_rows'] for summary, _ in summaries),
        'unknown_bound_unavailable_rows': unbounded,
        'log_known_plus_finite_unknown_upper': None if unbounded else _sum([x for x in (known, unknown) if x is not None]),
        'known_plus_upper_is_zero': not unbounded and known is None and unknown is None}


def _event(original_id, rows, weights):
    numerator, selection = (_lane(rows, weights, lane) for lane in ('numerator', 'selection'))
    n, s = numerator['log_known_weighted_sum'], selection['log_known_weighted_sum']
    result = {'original_trigger_id': original_id, 'numerator': numerator, 'selection': selection,
        'log_known_part': None, 'known_part_is_zero': False,
        'log_finite_mc_unknown_envelope_lower': None, 'log_finite_mc_unknown_envelope_upper': None,
        'finite_mc_lower_is_zero': False, 'finite_mc_upper_is_zero': False,
        'unknown_contributions_present': bool(numerator['unknown_rows'] or selection['unknown_rows'])}
    if s is None:
        return {**result, 'status': 'unavailable_positive_known_selection'}
    result.update(status='zero_known_numerator' if n is None else 'computed_known_part',
                  log_known_part=None if n is None else n-s, known_part_is_zero=n is None)
    upper_s = selection['log_known_plus_finite_unknown_upper']
    upper_n = numerator['log_known_plus_finite_unknown_upper']
    if upper_s is not None:
        result['log_finite_mc_unknown_envelope_lower'] = None if n is None else n-upper_s
        result['finite_mc_lower_is_zero'] = n is None
    if upper_n is not None:
        result['log_finite_mc_unknown_envelope_upper'] = upper_n-s
    result['finite_mc_upper_is_zero'] = numerator['known_plus_upper_is_zero']
    return result


def _unavailable_error(reason):
    return {'status': 'unavailable', 'first_order_log_profile_mcse': None, 'reason': reason}


def _point(ids, factors, f, applicability, unavailable):
    missing = [original_id for original_id in ids if original_id not in factors]
    result = {'fraction_first_component': f, 'status': 'unavailable_missing_event_factors' if missing else applicability['status'],
        'original_trigger_ids': ids, 'missing_factor_original_ids': missing,
        'log_known_part': None, 'known_part_is_zero': False,
        'log_finite_mc_unknown_envelope_lower': None, 'log_finite_mc_unknown_envelope_upper': None,
        'finite_mc_lower_is_zero': False, 'finite_mc_upper_is_zero': False,
        'unknown_contributions_present': None, 'events': [],
        'numerical_error': _unavailable_error('All event factors and model applicability are required.')}
    if missing or applicability['status'] != 'conditional_model_only':
        result['unavailable_factor_evidence'] = [row for row in unavailable if row['original_trigger_id'] in ids]
        return result
    rows = [_event(original_id, factors[original_id], (f, 1.-f)) for original_id in ids]
    result['events'] = rows
    if any(row['status'] == 'unavailable_positive_known_selection' for row in rows):
        return {**result, 'status': 'unavailable_positive_known_selection'}
    result.update(status='conditional_model_only', known_part_is_zero=any(row['known_part_is_zero'] for row in rows),
                  unknown_contributions_present=any(row['unknown_contributions_present'] for row in rows))
    if not result['known_part_is_zero']:
        result['log_known_part'] = math.fsum(row['log_known_part'] for row in rows)
    for suffix in ('lower', 'upper'):
        key = 'log_finite_mc_unknown_envelope_'+suffix
        zero_key = 'finite_mc_'+suffix+'_is_zero'
        if all(row[key] is not None or row[zero_key] for row in rows):
            result[zero_key] = any(row[zero_key] for row in rows)
            if not result[zero_key]:
                result[key] = math.fsum(row[key] for row in rows)
    return result


def _sensitivities(point, factors):
    if point['log_known_part'] is None:
        return None, set(), 'A finite positive known profile value is required for log delta covariance.'
    f = point['fraction_first_component']; values = {}; active_groups = set()
    for event in point['events']:
        for component, weight in zip(factors[event['original_trigger_id']], (f, 1.-f), strict=True):
            if weight == 0.:
                continue
            for lane, sign in (('numerator', 1.), ('selection', -1.)):
                evidence = component['evidence'][lane]
                if 'unavailable' in evidence:
                    return None, set(), evidence['unavailable']
                fingerprint = evidence['fingerprint']; active_groups.add(fingerprint)
                log_value = evidence['summary']['log_known_mc_numerator']
                relative = evidence['summary']['known_mc_relative_standard_error']
                if not _finite(relative) or relative < 0.:
                    return None, set(), 'An active saved estimator lacks a finite relative numerical variance.'
                total = event[lane]['log_known_weighted_sum']
                sensitivity = 0. if log_value is None else sign*math.exp(math.log(weight)+log_value-total)
                values.setdefault(fingerprint, []).append(sensitivity)
    return {key: math.fsum(value) for key, value in values.items()}, active_groups, None


def _covariance(points, factors):
    vectors=[]; active=set(); groups={}
    for rows in factors.values():
        for row in rows:
            for evidence in row['evidence'].values():
                if 'fingerprint' in evidence:
                    groups[evidence['fingerprint']]=evidence
    for point in points:
        vector, used, reason = _sensitivities(point, factors)
        vectors.append(vector); active.update(used)
        if reason:
            point['numerical_error'] = _unavailable_error(reason)
    streams=set()
    for key in active:
        evidence=groups[key]
        if evidence['stream_status']!='confirmed_disjoint' or streams.intersection(evidence['streams']):
            reason='Partially shared or unavailable estimator streams lack saved cross-moment covariance; grid points are not treated as independent.'
            for point in points:
                point['numerical_error']=_unavailable_error(reason)
            return {'status':'unavailable','reason':reason,'covariance_matrix':None}, None
        streams.update(evidence['streams'])
    matrix=[]
    for left in vectors:
        matrix.append([None if left is None or right is None else math.fsum(
            left.get(key,0.)*right.get(key,0.)*groups[key]['summary']['known_mc_relative_standard_error']**2
            for key in active) for right in vectors])
    for index, point in enumerate(points):
        if matrix[index][index] is not None:
            point['numerical_error']={'status':'available_first_order',
                'first_order_log_profile_mcse':math.sqrt(matrix[index][index])}
    return {'status':'available_first_order' if any(vector is not None for vector in vectors) else 'unavailable',
        'covariance_matrix':matrix,'complete_estimator_groups':len(active),'distinct_direct_stream_count':len(streams),
        'estimator_fingerprints':sorted(active),
        'method':'For each exact complete estimator, sum signed relative sensitivities across events/components/lanes before covariance. All other active direct streams must be disjoint. Cov(f,h)=sum_g a_g(f)a_g(h)r_g^2.',
        'scope':'First-order numerical covariance of known log estimates on this fixed grid; not physical-model uncertainty or confidence.'}, (vectors,groups,active)


def _contrasts(points, covariance):
    result=[]
    for left_index,right_index in itertools.combinations(range(len(points)),2):
        left,right=points[left_index],points[right_index]
        row={'left_grid_index':left_index,'right_grid_index':right_index,
            'left_fraction':left['fraction_first_component'],'right_fraction':right['fraction_first_component'],
            'log_right_minus_left':None,'first_order_log_contrast_mcse':None,
            'numerical_error_status':'unavailable','log_finite_mc_unknown_envelope_lower':None,
            'log_finite_mc_unknown_envelope_upper':None,
            'unknown_contributions_present':left['unknown_contributions_present'] is not False or right['unknown_contributions_present'] is not False,
            'scope':'Difference of the same saved-estimator grid values. Finite-MC unknown envelopes are algebraic estimates, not confidence intervals or significance tests.'}
        if left['log_known_part'] is not None and right['log_known_part'] is not None:
            row['log_right_minus_left']=right['log_known_part']-left['log_known_part']
        if covariance is not None:
            vectors,groups,active=covariance; a,b=vectors[left_index],vectors[right_index]
            if a is not None and b is not None:
                variance=math.fsum(((b.get(key,0.)-a.get(key,0.))*groups[key]['summary']['known_mc_relative_standard_error'])**2 for key in active)
                row.update(numerical_error_status='available_first_order',first_order_log_contrast_mcse=math.sqrt(variance))
        for suffix, right_suffix, left_suffix in (('lower','lower','upper'),('upper','upper','lower')):
            a=right['log_finite_mc_unknown_envelope_'+right_suffix]
            b=left['log_finite_mc_unknown_envelope_'+left_suffix]
            if a is not None and b is not None:
                row['log_finite_mc_unknown_envelope_'+suffix]=a-b
        result.append(row)
    return result


def _maximum(points):
    if any(row['status']!='conditional_model_only' for row in points):
        return {'status':'unavailable_grid_values','maximizing_grid_indices':[], 'maximizing_fractions':[],
            'unknown_contributions_present':any(row['unknown_contributions_present'] is not False for row in points),
            'numerical_error_statuses':[row['numerical_error']['status'] for row in points],
            'scope':'No finite-grid maximum is supplied when a declared grid value is unavailable.'}
    values=[-math.inf if row['known_part_is_zero'] else row['log_known_part'] for row in points]
    high=max(values); indices=[index for index,value in enumerate(values) if value==high]
    fractions=[points[index]['fraction_first_component'] for index in indices]
    return {'status':'computed_finite_grid_known_estimate_maximum','maximizing_grid_indices':indices,
        'maximizing_fractions':fractions,'maximum_log_known_part':None if high==-math.inf else high,
        'maximum_known_part_is_zero':high==-math.inf,'has_endpoint_maximum':any(value in (0.,1.) for value in fractions),
        'all_maximizers_at_endpoints':all(value in (0.,1.) for value in fractions),
        'flat_on_declared_grid':len(points)>1 and len(indices)==len(points),
        'flatness_scope':'Exact equality of computed known estimates on the declared grid only; no tolerance-based or continuous flatness claim.',
        'unknown_contributions_present':any(row['unknown_contributions_present'] for row in points),
        'numerical_error_statuses':[row['numerical_error']['status'] for row in points],
        'scope':'Finite-grid numerical known-part maximum only. No source selection, continuous global MLE, posterior or interval is established.'}


def _profile(ids, factors, grid, applicability, unavailable):
    points=[_point(ids,factors,f,applicability,unavailable) for f in grid]
    error,covariance=_covariance(points,{key:value for key,value in factors.items() if key in ids})
    return {'original_trigger_ids':ids,'applicability':deepcopy(applicability),'curve':points,
        'finite_grid_maximum':_maximum(points),'numerical_error':error,
        'unknown_contributions_present':any(row['unknown_contributions_present'] is not False for row in points),
        'grid_pair_contrasts':_contrasts(points,covariance),
        'finite_mc_envelope_scope':'Algebraic known/unknown-upper finite-MC estimates under the declared model; not calibrated intervals or global physical bounds.'}


def summarize(root, declaration):
    """Read one bound independent-event result and evaluate the explicit grid."""
    root=Path(root).resolve()
    W.require(declaration.get('kind')==DECLARATION_KIND and declaration.get('model_kind')==MODEL_KIND,
              'Declare the fixed isolated independent-single-photon model for the finite fraction grid.')
    grid=declaration['photon_fraction_grid']; component_ids=declaration['component_ids']
    W.require(isinstance(grid,list) and grid and all(_finite(f) and 0.<=f<=1. for f in grid) and
              all(a<b for a,b in zip(grid,grid[1:])) and isinstance(component_ids,list) and len(component_ids)==2
              and all(isinstance(value,str) and value for value in component_ids) and len(set(component_ids))==2,
              'Declare two ordered component IDs and a nonempty strictly increasing fraction grid within [0,1].')
    read,dependencies=mixture._reader(root)
    joint=read(declaration['independent_event_likelihood'])
    W.require(joint['kind']==independent.KIND and joint['model_kind']==MODEL_KIND and
              joint['model_definition']==independent.MODEL_DEFINITION,
              'Bind the existing explicit isolated-event likelihood result without changing its model.')
    original=read(joint['declaration'])
    W.require(original['kind']==independent.DECLARATION_KIND and original['model_kind']==MODEL_KIND and
              all(original[key]==joint[key] for key in ('per_event_mixture','observation_partition')),
              'Keep the independent result\'s original declaration and input bindings.')
    saved=read(joint['per_event_mixture']); partition=read(joint['observation_partition'])
    ids=joint['selected_original_trigger_ids']; modeled=joint['modeled_subset']['original_trigger_ids']
    W.require(saved['kind']==mixture.KIND and partition['kind']==independent.PARTITION_KIND and
              saved['selected_original_trigger_ids']==partition['selected_original_trigger_ids']==ids and
              joint['full_joint']['original_trigger_ids']==ids and len(saved['components'])==2 and
              set(component_ids)=={row['id'] for row in saved['components']},
              'Keep the exact two original source components, full selected group and saved observation partition.')
    row_by_id={row['original_trigger_id']:row for row in saved['events']}
    W.require(len(row_by_id)==len(saved['events']) and set(row_by_id)==set(ids) and
              len(modeled)==len(set(modeled)) and set(modeled)<=set(ids), 'Keep every original factor slot and the fixed declared modeled subset.')
    factors={}; unavailable=[]; evidence_cache={}
    for original_id in ids:
        event=row_by_id[original_id]
        if original_id not in modeled:
            unavailable.append({'original_trigger_id':original_id,'status':event['status'],
                'reason':'No complete factor in the bound independent-event result; endpoints do not change the event subset.'})
            continue
        loaded=[]
        for component_id in component_ids:
            try:
                component=next(row for row in event['components'] if row['id']==component_id)
                diagnostic=read(component['diagnostic'])
                W.require(diagnostic['kind']==mixture.NORMALIZATION_KIND and
                          diagnostic['common_target']==component['complete_component_target'] and
                          W.digest(diagnostic['common_target'])==diagnostic['common_target_sha256']==component['complete_component_target_sha256'] and
                          diagnostic['common_target']['original_trigger_id']==original_id,
                          'An original component target changed.')
                evidence={}
                for lane in ('numerator','selection'):
                    key=(component['diagnostic']['sha256'],lane)
                    if key not in evidence_cache:
                        try:evidence_cache[key]=mixture._lane_evidence(diagnostic,lane,read)
                        except (OSError,ValueError,KeyError,TypeError,W.ControlError) as error:
                            evidence_cache[key]={'unavailable':'Direct saved numerical covariance evidence unavailable: '+str(error)}
                    evidence[lane]=evidence_cache[key]
                loaded.append({'id':component_id,'binding':component['diagnostic'],'diagnostic':diagnostic,'evidence':evidence})
            except (OSError,ValueError,KeyError,TypeError,StopIteration,W.ControlError) as error:
                unavailable.append({'original_trigger_id':original_id,'component_id':component_id,'reason':str(error)})
        if len(loaded)==2:factors[original_id]=loaded
    result={'kind':KIND,'model_kind':MODEL_KIND,'model_definition':deepcopy(joint['model_definition']),
        'independent_event_likelihood':declaration['independent_event_likelihood'],
        'per_event_mixture':joint['per_event_mixture'],'observation_partition':joint['observation_partition'],
        'selected_original_trigger_ids':ids,'component_ids':component_ids,
        'components':[deepcopy(next(row for row in saved['components'] if row['id']==key)) for key in component_ids],
        'photon_fraction_grid':grid,'fraction_definition':{'first_component':component_ids[0],
            'second_component':component_ids[1],'weights':'(f,1-f) in emitted-photon units; not isotope activities.'},
        'unavailable_factor_evidence':unavailable,
        'full_profile':_profile(ids,factors,grid,joint['full_joint']['applicability'],unavailable),
        'modeled_subset_profile':_profile(modeled,factors,grid,joint['modeled_subset']['applicability'],unavailable),
        'input_bindings':list(dependencies.values()),
        'source_sha256':{'tools/'+Path(__file__).name:W.sha(__file__),
            'tools/gegi_mixed_source_likelihood.py':W.sha(Path(mixture.__file__)),
            'tools/gegi_independent_event_likelihood.py':W.sha(Path(independent.__file__))},
        'new_physical_histories':0,'new_native':0,'new_noise':0,'new_scores':0,'new_normalizations':0,'scope':SCOPE}
    result['modeled_subset_profile']['excluded_original_trigger_ids']=[key for key in ids if key not in modeled]
    result['status']='computed_finite_grid_conditional_model' if all(
        row['status']=='conditional_model_only' for row in result['full_profile']['curve']) else 'full_profile_unavailable'
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();root=args.root.resolve();source=args.declaration.resolve();output=args.output.resolve()
    W.require(source.is_relative_to(root) and output.is_relative_to(root/'.local'),'Keep the declaration and new profile inside this project.')
    result=summarize(root,W.read(source));result['declaration']={'ref':source.relative_to(root).as_posix(),'sha256':W.sha(source)}
    body=W.encoded(result)+b'\n'
    if output.exists():W.require(output.read_bytes()==body,'Preserve a different existing fraction profile.')
    else:
        output.parent.mkdir(parents=True,exist_ok=True)
        with output.open('xb') as stream:stream.write(body)
    print(json.dumps({'status':result['status'],'output':str(output),'selected_original_trigger_ids':result['selected_original_trigger_ids']},allow_nan=False))


if __name__=='__main__':
    main()
