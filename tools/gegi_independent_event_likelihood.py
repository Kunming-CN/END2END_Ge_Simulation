"""A declared product model for saved isolated single-photon event factors.

This model is chosen explicitly; sample spacing and Monte Carlo seeds do not
establish physical independence. Full original-ID and ADC-variable accounting
remains separate from the modeled subset. No scientific producer is executed.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import itertools
import json
import math
from pathlib import Path

import gegi_mixed_source_likelihood as mixture

W = mixture.W
KIND = 'gegi_independent_isolated_event_likelihood_v1'
DECLARATION_KIND = 'gegi_independent_isolated_event_likelihood_declaration_v1'
MODEL_KIND = 'conditionally_independent_isolated_single_photon_events_v1'
PARTITION_KIND = 'gegi_event_observation_partition_v1'
MODEL_DEFINITION = {
    'factorization': 'Product_i p(Ypost_i | Ypre_i, A_i, theta), using every declared original ID exactly once.',
    'photon_units': 'One isolated single-photon history per event; histories and component labels are independent given the same declared source parameters and emitted-photon weights.',
    'electronic_states': 'The event-local flat measures on both homogeneous pole amplitudes factorize across events; their posteriors are conditioned on each event\'s own original pre-signal codes.',
    'noise': 'Independent pre-ADC noise for distinct original (acquisition, contact, absolute sample index) variables. Repeated ADC variables, including conditioning variables, are not multiplied twice.',
    'input_current': 'Within each full context only that event\'s declared photon response and homogeneous inherited pole states are modeled. Ongoing other input currents, background, cascade correlations and photon overlap are excluded.',
    'selection': 'Condition on the fixed original IDs/count and each event\'s fixed-anchor candidate event. No acquisition count/rate, global retention, exclusion between triggers or trigger-alignment law is added.',
    'memory': 'Electronics memory is represented by the two conditioned homogeneous pole states, never reset because of a time gap. Conditional independence of those states is a model assumption, not a consequence of nonoverlapping windows.',
}
SCOPE = ('Conditional model only under the explicitly selected isolated independent-photon product model. '
    'Physical-event independence and isolation are not established by disjoint ADC windows, different seeds '
    'or this calculation. Unknown parent/background metadata are retained as unknown, not evidence of '
    'absence. Known isolation conflicts and reused ADC/noise variables block the product. The modeled '
    'subset is not the full selected-population likelihood. No rate model, source posterior, calibrated '
    'probability, coverage, cascade, overlapping-photon or background likelihood is supplied.')


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _factor_identity(factor, observation, partition, read):
    """Match each saved factor to authenticated original ADC/clock variables."""
    issues = []
    if observation['observation_status'] != 'available_original_full_context':
        return ['Original full ADC observation is unavailable.']
    if observation['conditioning_status'] != 'available_pre_sample_partition':
        issues.append('Original pre-signal conditioning partition is unavailable.')
    first, stop = observation['first_sample_index'], observation['stop_sample_index']
    times = [index * observation['sample_period_ns'] + observation['adc_phase_ns'] - observation['trigger_time_ns']
             for index in range(first, stop)]
    pre = list(range(observation['conditioning_sample_interval'][0] - first,
                     observation['conditioning_sample_interval'][1] - first))
    for component in factor['components']:
        diagnostic = read(component['diagnostic'])
        target = component['complete_component_target']
        W.require(diagnostic['common_target'] == target and diagnostic['common_target_sha256'] ==
            component['complete_component_target_sha256'], 'A factor\'s original saved target changed.')
        original = target['fit_observation_identity']['source_adc_identity']
        archive = original['input_binding']['candidate_archive']
        read(archive, json_document=False)
        metadata = diagnostic['observed_selection']['metadata']
        expected = {
            'archive': archive['sha256'] == partition['archive']['sha256'],
            'original_id': target['original_trigger_id'] == observation['original_trigger_id'],
            'full_adc_hash': target['observed_codes_sha256'] == original['archive_adc_sha256'] == observation['adc_sha256'],
            'original_record_hash': target['observation']['bindings']['original_archive_record_sha256'] == observation['record_sha256'],
            'trigger_clock': target['observation']['bindings']['trigger_time_ns'] == observation['trigger_time_ns'],
            'full_clock': target['full_sample_time_from_trigger_ns'] == times,
            'full_shape': target['measurement_contract']['full_shape'] == observation['full_shape'],
            'onset_support': target['onset_support_ns'] == partition['onset_support_ns'],
            'conditioning_codes': target['conditional_state_measure']['pre_signal_indices'] == pre == target['measurement_contract']['pre_signal_indices'],
            'all_contacts': [row['id'] for row in target['native_channels']] == observation['channel_ids'],
            'first_sample_index': metadata['first_sample_index'] == first,
            'stop_sample_index': metadata['stop_sample_index'] == stop,
            'sample_period_ns': metadata['sample_period_ns'] == observation['sample_period_ns'],
            'adc_phase_ns': metadata['adc_phase_ns'] == observation['adc_phase_ns'],
            'fixed_anchor': diagnostic['observed_selection']['observed_passes_actual_selector'] is True and
                diagnostic['observed_selection']['selection_event']['kind'] == 'fixed_original_trigger_anchor' and
                diagnostic['observed_selection']['selection_event']['anchor_index'] * observation['sample_period_ns'] +
                    observation['adc_phase_ns'] == observation['trigger_time_ns'],
        }
        for key, value in observation['context_identity'].items():
            if key != 'kind':
                expected['readout.' + key] = key in metadata and metadata[key] == value
        issues.extend(component['id'] + ':' + key for key, valid in expected.items() if not valid)
    return issues


def _applicability(ids, observations, pairs, identity_issues):
    missing = [original_id for original_id in ids if original_id not in observations]
    issues = [{'original_trigger_id': original_id, 'issues': identity_issues.get(original_id, [])}
              for original_id in ids if identity_issues.get(original_id)]
    conflicts = [{'original_trigger_id': original_id, 'conflicts': observations[original_id]['known_isolation_conflicts']}
                 for original_id in ids if original_id in observations and observations[original_id]['known_isolation_conflicts']]
    duplicates, unavailable = [], []
    for left, right in itertools.combinations(ids, 2):
        pair = pairs.get(frozenset((left, right)))
        if pair is None or pair['comparison_status'] != 'compared_original_sample_variables':
            unavailable.append({'left_original_trigger_id': left, 'right_original_trigger_id': right,
                                'reason': 'Original shared-sample comparison is unavailable.'})
            continue
        a, b = observations[left], observations[right]
        expected = max(0, min(a['stop_sample_index'], b['stop_sample_index']) -
                       max(a['first_sample_index'], b['first_sample_index']))
        W.require(pair['shared_sample_count'] == expected and pair['shared_adc_code_count'] == 34 * expected,
                  'The saved absolute ADC-variable intersection changed.')
        if expected:
            duplicates.append(deepcopy(pair))
    permitted = bool(ids) and not (missing or issues or conflicts or duplicates or unavailable)
    return {'status': 'conditional_model_only' if permitted else 'unavailable_model_applicability',
        'model_kind': MODEL_KIND, 'missing_observation_original_ids': missing,
        'factor_identity_issues': issues, 'known_isolation_conflicts': conflicts,
        'repeated_adc_pairs': duplicates, 'unavailable_pair_comparisons': unavailable,
        'physical_event_independence_status': 'assumed_by_declared_model_not_established_by_data',
        'parent_background_metadata': [{'original_trigger_id': original_id,
            'physical_parent_assignment_status': observations[original_id]['physical_parent_assignment_status'],
            'background_status': observations[original_id]['background_status']}
            for original_id in ids if original_id in observations],
        'memory_rule': MODEL_DEFINITION['memory']}


def _numerical_error(factors, read):
    """Delta covariance from exact reused estimators and direct stream records."""
    unavailable = {'status': 'unavailable', 'first_order_log_product_mcse': None,
        'scope': 'Numerical error conditional on saved observations and the declared model; not evidence of physical independence or calibrated confidence.'}
    groups = {}
    for factor in factors:
        original_id = factor['original_trigger_id']
        for component in factor['components']:
            diagnostic = read(component['diagnostic'])
            for lane, sign in (('numerator', 1.), ('selection', -1.)):
                evidence = mixture._lane_evidence(diagnostic, lane, read)
                fingerprint = evidence['fingerprint']
                total = factor[lane]['log_known_weighted_sum']
                value = evidence['summary']['log_known_mc_numerator']
                relative = evidence['summary']['known_mc_relative_standard_error']
                if total is None or not _finite(relative) or relative < 0.:
                    return {**unavailable, 'reason': 'A directly bound estimator has unavailable known-part variance or positive total.'}
                sensitivity = 0. if value is None else sign * math.exp(math.log(component['photon_weight']) + value - total)
                if fingerprint not in groups:
                    groups[fingerprint] = {**evidence, 'sensitivities': [], 'uses': []}
                groups[fingerprint]['sensitivities'].append(sensitivity)
                groups[fingerprint]['uses'].append({'original_trigger_id': original_id,
                    'component_id': component['id'], 'lane': lane})
    streams, variances, reused = set(), [], []
    for fingerprint, group in groups.items():
        if group['stream_status'] != 'confirmed_disjoint':
            return {**unavailable, 'reason': 'A saved estimator lacks valid disjoint internal stream declarations.'}
        overlap = streams.intersection(group['streams'])
        if overlap:
            return {**unavailable, 'reason': 'Partially shared cross-event/lane streams have no saved cross-moment covariance; their errors are not added as independent.',
                    'shared_stream_count': len(overlap)}
        streams.update(group['streams'])
        sensitivity = math.fsum(group['sensitivities'])
        variances.append((sensitivity * group['summary']['known_mc_relative_standard_error']) ** 2)
        if len(group['uses']) > 1:
            reused.append({'fingerprint': fingerprint, 'uses': group['uses'],
                'combined_signed_relative_sensitivity': sensitivity,
                'handling': 'The exact complete estimator is one random quantity; combine its signed sensitivities before applying variance.'})
    return {**unavailable, 'status': 'available_first_order',
        'first_order_log_product_mcse': math.sqrt(math.fsum(variances)),
        'complete_estimator_groups': len(groups), 'distinct_direct_stream_count': len(streams),
        'reused_complete_estimators': reused,
        'method': 'Delta variance of the log product. Full covariance for exact reused estimators via combined signed sensitivities; remaining directly declared streams must be disjoint.'}


def _product(ids, factors, applicability, read, *, full):
    missing = [original_id for original_id in ids if original_id not in factors]
    key = 'log_joint_known_part' if full else 'log_subset_known_part'
    result = {'status': 'unavailable_missing_event_factors' if missing else applicability['status'],
        'original_trigger_ids': ids, key: None, 'missing_factor_original_ids': missing,
        'log_finite_mc_unknown_envelope_lower': None, 'log_finite_mc_unknown_envelope_upper': None,
        'numerical_error': {'status': 'unavailable', 'first_order_log_product_mcse': None,
                            'reason': 'All required event factors and declared-model applicability are necessary.'},
        'applicability': applicability}
    if missing or applicability['status'] != 'conditional_model_only':
        return result
    rows = [factors[original_id] for original_id in ids]
    result[key] = math.fsum(row['log_mixture_known_part'] for row in rows)
    for suffix in ('lower', 'upper'):
        values = [row['log_finite_mc_unknown_envelope_' + suffix] for row in rows]
        if all(_finite(value) for value in values):
            result['log_finite_mc_unknown_envelope_' + suffix] = math.fsum(values)
    result['unknown_contributions_present'] = any(row['unknown_contributions_present'] for row in rows)
    try:
        result['numerical_error'] = _numerical_error(rows, read)
    except (OSError, ValueError, KeyError, TypeError, W.ControlError) as error:
        result['numerical_error'] = {'status': 'unavailable', 'first_order_log_product_mcse': None,
            'reason': 'Direct saved numerical-stream/covariance evidence is unavailable: ' + str(error),
            'evidence_error_type': type(error).__name__}
    result['finite_mc_envelope_scope'] = 'Products of saved known/unknown-upper finite-MC estimates under this declared factorization. These are not global physical bounds or confidence intervals.'
    return result


def summarize(root, declaration):
    """Use saved per-event factors under one explicitly selected fixed model."""
    root = Path(root).resolve()
    W.require(declaration.get('kind') == DECLARATION_KIND and declaration.get('model_kind') == MODEL_KIND,
              'Explicitly choose the defined isolated independent single-photon event model.')
    read, dependencies = mixture._reader(root)
    saved = read(declaration['per_event_mixture'])
    partition = read(declaration['observation_partition'])
    W.require(saved['kind'] == mixture.KIND and partition['kind'] == PARTITION_KIND and
        saved['selected_original_trigger_ids'] == partition['selected_original_trigger_ids'],
        'Mixture and original-observation partition must retain the exact same complete selected-ID group.')
    read(partition['archive'], json_document=False)
    ids = saved['selected_original_trigger_ids']
    W.require(ids and len(ids) == len(set(ids)), 'Use each original event ID exactly once.')
    rows = {row['original_trigger_id']: row for row in saved['events']}
    observations = {row['original_trigger_id']: row for row in partition['events']}
    W.require(len(rows) == len(saved['events']) and set(rows) == set(ids) and
        len(observations) == len(partition['events']) and set(observations) == set(ids),
        'Preserve every original event/factor/observation slot, including unavailable cases.')
    pairs = {frozenset((row['left_original_trigger_id'], row['right_original_trigger_id'])): row for row in partition['pairs']}
    W.require(len(pairs) == len(partition['pairs']), 'Each original event pair needs one saved sample intersection.')
    factors = {original_id: row for original_id, row in rows.items()
        if row['status'] == 'computed_known_part_numerical_diagnostic' and _finite(row['log_mixture_known_part'])}
    issues = {original_id: _factor_identity(row, observations[original_id], partition, read)
              for original_id, row in factors.items()}
    full_applicability = _applicability(ids, observations, pairs, issues)
    modeled_ids = [original_id for original_id in ids if original_id in factors]
    subset_applicability = _applicability(modeled_ids, observations, pairs, issues)
    full = _product(ids, factors, full_applicability, read, full=True)
    subset = _product(modeled_ids, factors, subset_applicability, read, full=False)
    subset['excluded_original_trigger_ids'] = [original_id for original_id in ids if original_id not in factors]
    subset['scope'] = 'Only the explicitly listed modeled subset under the declared factorization; this is not the complete selected-population likelihood.'
    return {'kind': KIND, 'status': full['status'], 'model_kind': MODEL_KIND,
        'model_definition': deepcopy(MODEL_DEFINITION),
        'per_event_mixture': declaration['per_event_mixture'], 'observation_partition': declaration['observation_partition'],
        'selected_original_trigger_ids': ids, 'unavailable_factor_original_ids': subset['excluded_original_trigger_ids'],
        'event_factor_statuses': [{'original_trigger_id': original_id, 'status': rows[original_id]['status'],
            'log_mixture_known_part': rows[original_id]['log_mixture_known_part'],
            'factor_identity_issues': issues.get(original_id, []),
            'observation_status': observations[original_id]['observation_status'],
            'known_isolation_conflicts': observations[original_id]['known_isolation_conflicts']}
            for original_id in ids],
        'full_joint': full, 'modeled_subset': subset, 'input_bindings': list(dependencies.values()),
        'source_sha256': {'tools/' + Path(__file__).name: W.sha(__file__),
            'tools/gegi_mixed_source_likelihood.py': W.sha(Path(mixture.__file__))},
        'new_physical_histories': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'new_normalizations': 0,
        'scope': SCOPE}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    declaration_path, output = args.declaration.resolve(), args.output.resolve()
    W.require(declaration_path.is_relative_to(root) and output.is_relative_to(root / '.local'),
              'Use a project-local declaration and new local conditional-model result.')
    result = summarize(root, W.read(declaration_path))
    result['declaration'] = {'ref': declaration_path.relative_to(root).as_posix(), 'sha256': W.sha(declaration_path)}
    if output.exists():
        W.require(W.read(output) == result, 'Preserve a different existing independent-event result.')
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open('xb') as stream:
            stream.write(W.encoded(result) + b'\n')
    print(json.dumps({'status': result['status'], 'full_joint': result['full_joint']['status'],
        'modeled_subset': result['modeled_subset']['status'],
        'unavailable_factor_original_ids': result['unavailable_factor_original_ids']}, allow_nan=False))


if __name__ == '__main__':
    main()
