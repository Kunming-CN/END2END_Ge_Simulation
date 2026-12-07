"""Exact observed-code cell plus saved outside-cell selector importance terms.

For fixed selector covariates, admit C={all union ADC codes equal observed Y}
only after the unchanged fixed-anchor selector gives A(Y)=True. Then, for each
original complete population, S=L(Y)+E_q[(p_noise/q_noise)1(A and not C)].
The original independent population and noise denominators remain unchanged.
Only the deterministic selector admission is new evaluation; saved noise codes,
decisions, densities, native means and ADC likelihoods are never regenerated.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import numpy as np

import gegi_population_activity_profile as activity
import gegi_population_joint_adc as joint

refinement = activity.refinement
integral = refinement.integral
W = refinement.W
KIND = 'gegi_saved_population_observed_cell_v1'
DECLARATION_KIND = KIND+'_declaration'
ADMISSION = 'evaluate_original_observed_union_at_all_fixed_anchors'
INHERITED = activity.INHERITED + ('plan', 'floor_mass', 'guide_scale',
    'maximum_outer_importance_weight', 'maximum_noise_importance_weight')
SELECTOR_SOURCES = ('gegi_population_joint_adc.py', 'gegi_conditional_adc_selector.py',
    'gegi_candidate_storage.py', 'gegi_digital_readout.py', 'gegi_full_context_selection_mass.py')
SCOPE = ('Exact observed ADC cell decomposition of the unchanged finite original-anchor union '
    'selection event. All original complete populations, zero parents, unknowns, IDs, clocks, '
    'outer weights and inner noise slots remain. Original numerator values are reused verbatim. '
    'No ratio clamp or self-normalization, changed physical target, source/activity selection, '
    'posterior, accuracy, coverage or sufficient outside-cell sampling is claimed. Finite '
    'paired covariance and zero empirical variance remain numerical diagnostics only.')


def _inputs(root, declaration, read, bound):
    W.require(declaration.get('kind') == DECLARATION_KIND and declaration.get('admission') == ADMISSION,
        'Declare the exact original-union fixed-anchor admission before evaluating it.')
    source = read(declaration['source_refinement'])
    W.require(source['kind'] == refinement.KIND and
        source['status'] == 'numerically_unresolved_fixed_population_selection_refinement',
        'Use the sealed complete-population weighted-noise refinement, not a new profile/grid.')
    for key in ('target_population', 'selected_original_trigger_ids', 'observation', 'electronic_initial_state'):
        W.require(declaration[key] == source[key], 'Keep the original complete target and ADC identity: '+key)
    plan = read(source['plan']); original = read(source['old_integral_result'])
    W.require(plan['kind'] == refinement.PLAN_KIND and
        plan['old_integral_result'] == source['old_integral_result'] and
        source['numerator'] == original['numerator'] and
        W.digest(source['common_measure']) == source['common_measure_sha256'] and
        source['common_measure'] == original['common_measure'] and
        source['population_count'] == len(source['rows']) == len(plan['rows']) == original['population_count'] and
        [row['id'] for row in source['rows']] == [row['id'] for row in plan['rows']] ==
            [row['id'] for row in original['rows']] and
        source['noise_draws_per_population'] == plan['noise_draws_per_population'] > 0,
        'Preserve the original numerator, common measure and complete population/noise denominators.')
    for key in ('proposal', 'target_population', 'observation', 'archive',
                'selected_original_trigger_ids', 'electronic_initial_state'):
        W.require(source[key] == plan[key] == original[key], 'The saved target chain changed: '+key)
    source_hashes = source['common_measure']['factor_source_sha256']
    runtime = {}
    for name in SELECTOR_SOURCES:
        ref = 'tools/'+name; digest = W.sha(root/ref)
        W.require(source_hashes[ref] == digest,
            'Unsupported selector version: the actual fixed-anchor evaluator must match the saved target: '+ref)
        runtime[ref] = digest
    observation = joint.load_observations(root, source['archive'], source['selected_original_trigger_ids'],
        electronic_initial_state=source['electronic_initial_state'])
    W.require(observation['identity'] == read(source['observation']) == source['common_measure']['observation'],
        'Keep every exact observed code, original baseline covariate and union sample index.')
    context = observation['identity']['shared_clock_and_adc_operator']
    for name, role in (('gegi_exposure_stream.py', 'exposure_stream'), ('gegi_pulse_stream.py', 'pulse_stream')):
        ref = 'tools/'+name; digest = W.sha(root/ref)
        W.require(context['readout_source_sha256'][role] == digest,
            'Unsupported original selector/readout source version: '+ref)
        runtime[ref] = digest
    channels = None; factors = []
    for row, declared in zip(source['rows'], plan['rows'], strict=True):
        numerator, selection, response = (read(row[key]) for key in ('numerator', 'new_selection', 'response'))
        W.require(all(row[key] == declared[key] for key in ('numerator', 'response', 'weight', 'population_roster')) and
            numerator['kind'] == integral.FACTOR_KIND+'_numerator' and
            numerator['measurement_kind'] == selection['measurement_kind'] == integral.MEASUREMENT_KIND and
            selection['kind'] == 'gegi_population_union_noise_importance_selection_v1' and
            numerator['common_target'] == selection['common_target'] and
            W.digest(numerator['common_target']) == numerator['common_target_sha256'] ==
                selection['common_target_sha256'] == row['response_specific_common_target_sha256'] and
            numerator['source_sha256'] == selection['source_sha256'] == source_hashes and
            integral._common(numerator['common_target'], source['target_population'], source['observation'],
                numerator['source_sha256']) == source['common_measure'] and
            selection['declared_draws'] == source['noise_draws_per_population'] and
            selection['evaluated_draws'] == len(selection['rows']) <= selection['declared_draws'] and
            selection['noise_seed'] == row['new_noise_seed'] and
            selection['floor_mass'] == source['floor_mass'] == plan['floor_mass'] and
            selection['algorithm_source_sha256'] == {'tools/gegi_population_selection_importance.py':
                plan['source_sha256']['tools/gegi_population_selection_importance.py']} and
            numerator['common_target']['population_response'] == row['response'] and
            numerator['common_target']['population_response_identity_sha256'] == W.digest(response['identity']),
            'Every saved ADC numerator and noise row must share the exact response-specific target.')
        current_channels = response['identity']['channels']
        if channels is None:
            channels = current_channels
        W.require(current_channels == channels, 'All fixed selectors must use the identical detector channel geometry.')
        known = numerator['status'] == 'completed_given_population_union_probability'
        W.require((known and integral._finite(numerator['log_probability']) and
            row['log_weighted_numerator'] == row['log_importance_weight']+numerator['log_probability'] and
            row['log_unknown_numerator_upper'] is None) or
            (numerator['status'] == 'unknown_complete_joint_factor' and numerator['log_probability'] is None and
            row['log_weighted_numerator'] is None and row['log_unknown_numerator_upper'] == row['log_importance_weight']),
            'Reuse exact saved ADC factors; unknown native response is never a zero likelihood.')
        factors.append((row, numerator, selection))
    bound(source['archive'])
    return source, observation, channels, factors, runtime


def _admit(observation, channels, runtime):
    events = []
    for window in observation['windows']:
        event = window['event']
        selector = joint.ConditionalSelector(window['metadata'], channels)
        decision = selector.evaluate(observation['codes'][:, window['union_columns']])
        flag = joint.anchor_event(decision, event['anchor_index'])
        events.append({'original_trigger_id': event['original_trigger_id'], 'anchor_index': event['anchor_index'],
            'context_metadata_sha256': event['context_metadata_sha256'],
            'selected_at_original_anchor': flag, 'selection': decision})
    flags = [row['selected_at_original_anchor'] for row in events]
    complete = not observation['identity']['unavailable_original_trigger_ids']
    flag = False if any(value is False for value in flags) else None if not complete or any(
        value is None for value in flags) else True
    return {'kind': KIND+'_admission', 'method': ADMISSION,
        'status': 'supported_observed_cell_subset' if flag is True else 'unsupported_observed_union_not_confirmed_selected',
        'observed_union_selected_at_all_original_anchors': flag, 'events': events,
        'union_adc_codes_sha256': observation['identity']['union_adc_codes_sha256'],
        'source_sha256': runtime, 'new_anchor_evaluations': len(events),
        'covariate_rule': 'Exact archived finite contexts, per-window acquisition baseline/live watermark, original channels and fixed anchors; no external missing-history mask, as in the saved selection target.'}


def _row(row, numerator, selection, observation, bound, m):
    result = deepcopy(row)
    if numerator['status'] == 'unknown_complete_joint_factor':
        W.require(selection['status'] == 'unknown_complete_joint_factor' and not selection['rows'] and
            row['log_weighted_selection'] is None and row['log_unknown_selection_upper'] == row['log_importance_weight'],
            'An unknown complete native response keeps its original unknown [0,1] selection lane.')
        result['observed_cell'] = {'status': 'unknown_complete_native_response',
            'exact_cell_added': False, 'outside_cell_reestimated': False,
            'original_selection_bounds_preserved': True, 'noise_rows': []}
        return result
    known, upper, values, evidence = [], [], [], []
    for ordinal, draw in enumerate(selection['rows']):
        W.require(draw['draw_ordinal'] == ordinal and integral._finite(draw['log_weight']),
            'Keep each original finite weighted noise draw and ordinal.')
        with np.load(bound(draw['draw']), allow_pickle=False) as saved:
            codes = saved['codes']
            metadata = json.loads(saved['metadata_utf8'].tobytes())
            W.require(codes.shape == observation['codes'].shape and
                joint._codes_sha(codes) == draw['union_adc_codes_sha256'] and
                metadata['row'] == {key: value for key, value in draw.items() if key != 'draw'} and
                metadata['plan'] == selection['plan'], 'The original saved union codes/noise decision changed.')
            same = bool(np.array_equal(codes, observation['codes']))
        flag = draw['selected_at_all_original_anchors']
        W.require(flag is True or flag is False or flag is None, 'Preserve known/unknown saved selector flags.')
        W.require(not same or flag is True,
            'A saved identical observed cell disagrees with the admitted unchanged deterministic selector.')
        value = draw['log_weight'] if not same and flag is True else None
        if value is not None:
            known.append(value)
        if not same and flag is None:
            upper.append(draw['log_weight'])
        values.append(value)
        evidence.append({'draw_ordinal': ordinal, 'draw': deepcopy(draw['draw']),
            'union_adc_codes_sha256': draw['union_adc_codes_sha256'], 'same_observed_cell': same,
            'saved_selected_at_all_original_anchors': flag, 'log_noise_importance_weight': draw['log_weight'],
            'log_outside_cell_known_contribution': value,
            'log_outside_cell_unknown_upper': draw['log_weight'] if not same and flag is None else None})
    remaining = m-len(values)
    if remaining:
        upper.append(math.log(remaining)-math.log(selection['floor_mass']))
    outside = integral._mean(known, upper, m, [])
    logw = row['log_importance_weight']
    remainder = outside['log_known_estimate']
    weighted_remainder = None if remainder is None else logw+remainder
    result['log_weighted_selection'] = integral._logsum([row['log_weighted_numerator'], weighted_remainder])
    result['log_unknown_selection_upper'] = (None if outside['log_unknown_upper_estimate'] is None
        else logw+outside['log_unknown_upper_estimate'])
    result['weighted_noise_numerical_error'] = (refinement._moments(values, m) if not remaining else
        {'status': 'unavailable_incomplete_noise_rows', 'log_known_mean_variance': None, 'log_known_mean_mcse': None})
    result['unknown_draws'] = sum(item['log_outside_cell_unknown_upper'] is not None for item in evidence)+remaining
    result['observed_cell'] = {'status': 'exact_cell_plus_saved_outside_noise', 'exact_cell_added': True,
        'saved_log_cell_probability': numerator['log_probability'],
        'saved_log_weighted_cell_probability': row['log_weighted_numerator'],
        'log_weighted_outside_known_estimate': weighted_remainder,
        'outside_cell_weighted_noise': outside, 'noise_rows': evidence,
        'original_noise_denominator': m, 'retained_noise_draw_count': len(values),
        'same_cell_draw_count': sum(item['same_observed_cell'] for item in evidence),
        'outside_selected_draw_count': len(known), 'unattempted_noise_draws': remaining,
        'rule': 'Add exact L once; divide outside-cell p/q contributions by original M, then apply the unchanged outer weight. No saved noise selector is re-evaluated.'}
    return result


def summarize(root, declaration):
    """Perform declared deterministic admission, then new saved-code arithmetic."""
    root = Path(root).resolve()
    read, bound, bindings = refinement._reader(root)
    source, observation, channels, factors, runtime = _inputs(root, declaration, read, bound)
    admission = _admit(observation, channels, runtime)
    base = {'kind': KIND, **{key: deepcopy(source[key]) for key in INHERITED},
        'source_refinement': deepcopy(declaration['source_refinement']),
        'observed_cell_admission': admission, 'numerator': deepcopy(source['numerator']),
        'source_sha256': {'tools/'+Path(__file__).name: W.sha(__file__),
            'tools/gegi_population_activity_profile.py': W.sha(activity.__file__),
            'tools/gegi_population_selection_refinement.py': W.sha(refinement.__file__),
            'tools/gegi_population_importance_integral.py': W.sha(integral.__file__), **runtime},
        'new_anchor_evaluations': admission['new_anchor_evaluations'],
        'new_population_draws': 0, 'new_transport': 0, 'new_native': 0, 'new_noise': 0,
        'new_numerator_scores': 0, 'old_normalizations_recomputed': False, 'scope': SCOPE}
    if admission['observed_union_selected_at_all_original_anchors'] is not True:
        return {**base, 'status': 'unsupported_observed_union_not_confirmed_selected',
            'formal_target_status': 'unsupported_observed_cell_subset', 'rows': deepcopy(source['rows']),
            'selection': None, 'conditional_diagnostic': None, 'numerical_error': None,
            'input_bindings': list(bindings.values())}
    rows = [_row(row, num, sel, observation, bound, source['noise_draws_per_population'])
        for row, num, sel in factors]
    unknown_ids = [row['id'] for row in rows if row['log_unknown_selection_upper'] is not None]
    selection = integral._mean([row['log_weighted_selection'] for row in rows],
        [row['log_unknown_selection_upper'] for row in rows], source['population_count'], unknown_ids)
    numerator = base['numerator']
    unknown = bool(numerator['unknown_population_ids'] or unknown_ids)
    error = refinement._paired(rows, numerator['log_known_estimate'], selection['log_known_estimate'], unknown)
    error['scope'] = ('Paired covariance across original independent complete populations; the observed '
        'cell is exact conditional on each population and saved outside-cell weighted-noise variation '
        'is already included. No inner-M term is added again. Zero empirical error/cancellation does '
        'not establish sufficient outside-cell sampling or exact conditional precision.')
    return {**base, 'status': 'numerically_unresolved_observed_cell_selection',
        'formal_target_status': 'unavailable_unknown_contributions' if unknown else 'numerically_unresolved',
        'rows': rows, 'selection': selection, 'conditional_diagnostic': activity._ratio(numerator, selection),
        'numerical_error': error, 'concentration': {
            'numerator': activity._concentration([row['log_weighted_numerator'] for row in rows],
                source['population_count'], numerator['unknown_population_ids']),
            'selection': activity._concentration([row['log_weighted_selection'] for row in rows],
                source['population_count'], unknown_ids)},
        'input_bindings': list(bindings.values()),
        'estimator': 'Nhat=original mean(w*L(Y)); Shat=mean[w*(L(Y)+mean_original_M(p_noise/q_noise*1(A and codes!=Y)))]. Original N/M and all unknowns remain; no clamp/self-normalization.'}


def write_result(root, declaration_path, output):
    root, declaration_path, output = (Path(path).resolve() for path in (root, declaration_path, output))
    W.require(declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local'),
        'Keep the explicit declaration and independent result inside this project.')
    item = refinement.binding(root, declaration_path)
    result = summarize(root, W.read(declaration_path)); result['declaration'] = item
    W.require(refinement.binding(root, declaration_path) == item, 'The observed-cell declaration changed during execution.')
    refinement._save(output, result)
    return {'kind': KIND, 'status': result['status'], 'result': refinement.binding(root, output),
        'new_anchor_evaluations': result['new_anchor_evaluations'],
        'new_population_draws': 0, 'new_native': 0, 'new_noise': 0, 'new_numerator_scores': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('evaluate',))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(write_result(args.root, args.declaration, args.output), allow_nan=False))


if __name__ == '__main__':
    main()
