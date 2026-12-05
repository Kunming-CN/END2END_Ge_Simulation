"""Marginalize a finite declared background library using saved pre evidence.

For prior weights pi_j, the conditional target is
 sum(pi_j D_j I_j) / sum(pi_j D_j S_j), not a mixture of I_j/S_j.
D_j comes only from saved exact-bin pre integrals in the same flat residual
coordinate measure. No background fitting, score, draw or native producer runs.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import gegi_mixed_source_likelihood as spatial
from gegi_source_comparison import physical_target_signature

W = spatial.W
KIND = 'gegi_finite_background_history_mixture_v1'
DECLARATION_KIND = 'gegi_finite_background_history_mixture_declaration_v1'
WEIGHT_MEASURE = 'explicit_relative_background_prior_weights_before_pre_codes'
KNOWN_PAIR = 'known_history_pair'
LEGACY_ZERO = 'legacy_zero_external_current_two_pole'
PAIR_KIND = 'gegi_paired_known_history_evaluation_v1'
KNOWN_MEASUREMENT = 'gegi_all_pre_codes_known_native_history_adc_target_v1'
OLD_MEASUREMENT = 'gegi_all_pre_codes_conditional_adc_target_v1'
OLD_INTEGRAL = 'Full-context exact-bin integral divided by the all-pre-code integral; the common LSB^2 coordinate scale cancels.'
OLD_FLAT = 'Flat Lebesgue measure on both homogeneous pole amplitudes; the same measure in numerator and denominator.'
NEW_FLAT = ('Flat Lebesgue measure on the two residual homogeneous pole coefficients in first-two-pre-time '
            'coordinates; the known history is a fixed offset and is not included again in those coefficients.')
SCOPE = ('One original event under an explicitly declared finite library of fixed external native histories, '
    'with positive prior weights specified before its observed pre codes. The saved pre evidence changes '
    'library weights before both numerator and selection are mixed. This is not a fitted background, a '
    'complete stochastic-background/no-interaction rate, cascade solution, selected-population joint '
    'likelihood, calibrated posterior or coverage statement. Original unknown contributions and all '
    'physical-history denominators remain. Unknown pre evidence never receives zero weight.')


def _binding(path):
    path = Path(path).resolve()
    return {'ref': path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(path)}


def _measure(target, input_kind):
    state = target['conditional_state_measure']
    known_source = 'tools/gegi_known_history_context.py'
    if input_kind == KNOWN_PAIR:
        W.require(target['measurement_contract']['kind'] == KNOWN_MEASUREMENT and
            state['same_declared_background_contract']['residual_state_measure'] == NEW_FLAT,
            'Use the explicit known-history flat residual-coordinate measurement contract.')
        producers = state['same_declared_background_contract']['source_sha256']
        W.require(producers['gegi_known_history_context.py'] == W.sha(Path(__file__).with_name('gegi_known_history_context.py')),
                  'This adapter supports the exact declared known-history implementation, not an assumed equivalent version.')
        backend = producers['gegi_candidate_adc_window.py']
        noise_backend = producers['gegi_adc_measurement_kernel.py']
    else:
        W.require(input_kind == LEGACY_ZERO and target['measurement_contract']['kind'] == OLD_MEASUREMENT and
            target['finite_response_operator']['kind'] == 'same_causal_two_pole_native_window_v1' and
            state['amplitude_measure'] == OLD_FLAT and state['conditional_integral'] == OLD_INTEGRAL and
            target['physical_and_adc_producers']['tools/gegi_conditional_adc_context.py'] ==
                W.sha(Path(__file__).with_name('gegi_conditional_adc_context.py')),
            'Legacy zero-external-current input requires the exact supported all-pre two-pole contract and implementation.')
        backend = target['physical_and_adc_producers']['tools/gegi_candidate_adc_window.py']
        noise_backend = target['physical_and_adc_producers']['tools/gegi_adc_measurement_kernel.py']
    W.require(backend == W.sha(Path(__file__).with_name('gegi_candidate_adc_window.py')) and
        noise_backend == W.sha(Path(__file__).with_name('gegi_adc_measurement_kernel.py')) and
        state['pre_mean_coordinate_indices'] == state['pre_signal_indices'][:2],
        'D comparability requires the exact saved ADC-bin integral backend and first-two-pre-mean coordinates.')
    coordinates = {key: deepcopy(state[key]) for key in ('pre_signal_indices', 'pre_signal_times_ns',
        'pre_mean_coordinate_indices', 'pre_mean_coordinate_times_ns', 'pole_taus_ns', 'noise_sigma_V', 'lsb_V', 'onset_support_ns')}
    coordinates.update(kind='common_flat_residual_first_two_pre_means_v1', contacts=34,
        coordinate_units='V', flat_measure='Product over contacts of da_first_pre_mean da_second_pre_mean.',
        integral_backend_sha256=backend, noise_backend_sha256=noise_backend,
        evidence_scale='D_scaled = D_raw / LSB^(2*34); the same LSB^68 factor cancels from all library weights and the final ratio.')
    common = physical_target_signature(target)
    common.pop('conditional_state_measure')
    common['measurement_contract'].pop('kind')
    common['measurement_contract'].pop('rule')
    common['finite_response_operator'].pop('kind')
    common['finite_response_operator']['sources'].pop(known_source, None)
    common['physical_and_adc_producers'].pop(known_source, None)
    return coordinates, common


def _batch(plan_binding, score_binding, experiment_binding, read):
    plan, score, experiment = read(plan_binding), read(score_binding), read(experiment_binding)
    W.require(plan['experiment'] == experiment_binding and len(score['rows']) == len(plan['histories']) and
        all(row['ordinal'] == ordinal and row['history_id'] == history['history_id']
            for ordinal, (row, history) in enumerate(zip(score['rows'], plan['histories'], strict=True))) and
        [row['seed'] for row in plan['strata']] == experiment['seeds'],
        'Keep original raw contributions, plan/history IDs, seeds and denominators.')
    return {'plan_binding': plan_binding, 'score_binding': score_binding, 'experiment_binding': experiment_binding,
            'plan': plan, 'rows': score['rows'], 'experiment': experiment}


def _load(component, read):
    result = read(component['result'])
    if component['input_kind'] == KNOWN_PAIR:
        W.require(result['kind'] == PAIR_KIND + '_result' and result['measurement_kind'] == KNOWN_MEASUREMENT and
            result['common_target_sha256'] == W.digest(result['common_target']), 'Bind the completed new known-history pair result.')
        declaration = read(result['plan'])
        W.require(declaration['same_declared_background_contract'] == result['same_declared_background_contract'],
                  'The paired result changed its declared background measure.')
        lanes = {}
        for name in ('numerator', 'selection'):
            score = read(result[name])
            W.require(score['kind'] == PAIR_KIND + '_' + name and score['measurement_kind'] == KNOWN_MEASUREMENT and
                score['bindings']['plan'] == result['plan'] and score['same_declared_background_contract'] ==
                    result['same_declared_background_contract'], 'Use new numerator/selection from this exact same b-conditioned target.')
            source = declaration['lanes'][name]
            lanes[name] = {'summary': score['summary'], 'batches': [_batch(source['plan'], result[name], source['experiment'], read)]}
        event = result['selection_event']
        target = result['common_target']
        background = {'kind': KNOWN_PAIR, 'same_declared_background_contract': result['same_declared_background_contract'],
                      'known_history_status': result['known_history_status']}
    else:
        W.require(component['input_kind'] == LEGACY_ZERO and result['kind'] == spatial.NORMALIZATION_KIND and
            result['common_target_sha256'] == W.digest(result['common_target']),
            'Legacy input must be the explicit completed zero-external-current all-pre diagnostic.')
        target = result['common_target']
        lanes = {}
        for name in ('numerator', 'selection'):
            spatial._lane_evidence(result, name, read)
            lane = result['lanes'][name]
            lanes[name] = {'summary': lane['summary'], 'batches': [_batch(row['bindings']['plan'],
                row['bindings']['score'], row['bindings']['experiment'], read) for row in lane['batches']]}
        event = result['observed_selection']['selection_event']
        W.require(result['observed_selection']['observed_passes_actual_selector'] is True,
                  'Legacy codes must retain their verified fixed-anchor event.')
        background = {'kind': LEGACY_ZERO, 'external_current': 'Explicit zero external-current function; residual homogeneous poles are still integrated.',
                      'compatibility_adapter': 'exact_all_pre_two_pole_first_pre_coordinates_v1'}
    W.require(event['kind'] == 'fixed_original_trigger_anchor' and event['original_observed_passes'] is True,
              'Both numerator and selection require the same actual fixed original trigger anchor.')
    measure, source_target = _measure(target, component['input_kind'])
    return {'result': result, 'target': target, 'lanes': lanes, 'measure': measure, 'source_target': source_target,
        'selection_event': {key: event[key] for key in ('kind', 'anchor_index', 'original_observed_passes')}, 'background': background}


def _pre_evidence(saved):
    """Read D only; no quadrature, background fit or selection of a background."""
    reference = None
    complete_vectors = 0
    expected_conditioning = saved['target']['conditional_state_measure']
    for batch in saved['lanes']['numerator']['batches']:
        for row in batch['rows']:
            response = row.get('response')
            if response is None or not response.get('per_contact'):
                continue
            W.require(response['conditioning'] == expected_conditioning,
                      'Pre evidence must use the same original pre codes and residual measure as this conditional factor.')
            contacts = response['per_contact']
            W.require([record['contact_id'] for record in contacts] == list(range(1, 35)),
                      'Preserve all34 original pre-integral contacts exactly once.')
            integrals = [record['pre_signal_integral'] for record in contacts]
            if not all(record['status'] == 'completed' and spatial._finite(record.get('log_probability')) for record in integrals):
                continue
            values = [record['log_probability'] for record in integrals]
            complete_vectors += 1
            if reference is None:
                reference = {'log_scaled_evidence': math.fsum(values), 'contact_log_integrals': values,
                    'contact_integrals': deepcopy(integrals), 'source_score': batch['score_binding'],
                    'source_plan': batch['plan_binding'], 'source_history_id': row['history_id'], 'source_ordinal': row['ordinal']}
            else:
                W.require(values == reference['contact_log_integrals'],
                          'Saved completed pre integrals disagree for the same background/pre target; do not choose a favorable row.')
    if reference is None:
        return {'status': 'unknown_pre_evidence', 'log_scaled_evidence': None,
            'reason': 'No directly saved completed all34 exact-bin pre integral exists; this positive-prior background is not assigned zero weight.'}
    return {'status': 'available_saved_pre_evidence', **reference,
        'completed_consistent_vectors': complete_vectors, 'reference_rule': 'First complete stored ordinal, then every other completed vector is checked for exact consistency; no background or source is selected.',
        'scale': saved['measure']['evidence_scale'],
        'quadrature_scope': 'Saved deterministic independent-order quadrature records are retained. Successive-order changes are not rigorous absolute error bounds and are not Monte Carlo variance.'}


def _weighted_side(components, name):
    summaries = [row['saved']['lanes'][name]['summary'] for row in components]
    known = spatial._logsum([row['log_effective_weight'] + summary['log_known_mc_numerator']
        for row, summary in zip(components, summaries, strict=True) if summary['log_known_mc_numerator'] is not None])
    unknown = spatial._logsum([row['log_effective_weight'] + summary['log_finite_unknown_upper_terms_mc_estimate']
        for row, summary in zip(components, summaries, strict=True) if summary['log_finite_unknown_upper_terms_mc_estimate'] is not None])
    unavailable = sum(summary['unknown_bound_unavailable_rows'] for summary in summaries)
    return {'log_known_weighted_sum': known, 'log_finite_unknown_upper_weighted_sum': unknown,
        'unknown_rows': sum(summary['unknown_rows'] for summary in summaries), 'unknown_bound_unavailable_rows': unavailable,
        'log_known_plus_unknown_upper_weighted_sum': None if unavailable else spatial._logsum([value for value in (known, unknown) if value is not None])}


def _covariance(components, totals):
    """Pair exact original-plan rows, stratified by original fixed allocation.

    Old A/B pooling and a new A-only lane have different coefficients but share
    the same A random rows. Add their signed row contributions before estimating
    within-original-batch covariance; B remains an independent contribution.
    """
    unavailable = {'status': 'unavailable', 'first_order_log_ratio_mcse': None}
    if any(totals[name]['log_known_weighted_sum'] is None for name in ('numerator', 'selection')):
        return {**unavailable, 'reason': 'The combined known numerator and selection totals must be positive.'}
    groups, owners, reconstructions = {}, {}, []
    def own(seed, owner):
        W.require(type(seed) is int and 0 <= seed < 2**64, 'Preserve original uint64 numerical streams.')
        if seed in owners and owners[seed] != owner:
            raise ValueError('partially shared saved histories; cross-background covariance not yet computed for different-plan or cross-row reused streams')
        owners[seed] = owner
    try:
        for component in components:
            for name, sign in (('numerator', 1.), ('selection', -1.)):
                lane = component['saved']['lanes'][name]
                strata = {row['stratum_id']: row for row in lane['summary']['strata']}
                reconstructed = []
                for batch in lane['batches']:
                    plan, experiment = batch['plan'], batch['experiment']
                    plan_id = batch['plan_binding']['sha256']
                    for stratum in plan['strata']:
                        owner = ('physical', plan_id, stratum['stratum_id'])
                        own(stratum['seed'], owner)
                        if stratum.get('energy_seed') is not None:
                            own(stratum['energy_seed'], ('energy', plan_id, stratum['stratum_id']))
                        counts = stratum.get('component_counts', [stratum['proposal_count']])
                        W.require(stratum.get('sampling_design') == 'fixed_component_counts' or len(counts) == 1,
                            'Cross-background variance for random multi-component allocation is not yet computed.')
                    for history, row in zip(plan['histories'], batch['rows'], strict=True):
                        ordinal = row['ordinal']; sid = history['stratum_id']; j = history.get('sampled_component_index', 0)
                        pooled = strata[sid]
                        mass, count = pooled['component_masses'][j], pooled['component_counts'][j]
                        W.require(mass > 0. and count > 0, 'Keep original positive fixed-component masses and pooled counts.')
                        log_allocation = history.get('log_allocation_importance_factor')
                        if log_allocation is None:
                            log_allocation = math.log(history.get('allocation_importance_factor', 1.))
                        term = row['log_known_numerator_term_before_draw_average']
                        log_contribution = None if term is None else term - log_allocation + math.log(mass) - math.log(count)
                        if log_contribution is not None:
                            reconstructed.append(log_contribution)
                        scaled = 0. if log_contribution is None else sign * math.exp(component['log_effective_weight'] +
                            log_contribution - totals[name]['log_known_weighted_sum'])
                        key = (plan_id, sid, j)
                        group = groups.setdefault(key, {'rows': {}, 'uses': set()})
                        group['rows'].setdefault(ordinal, []).append(scaled)
                        group['uses'].add((component['id'], name))
                        if name == 'selection':
                            own(row['noise_seed'], ('noise', plan_id, ordinal))
                rebuilt = spatial._logsum(reconstructed)
                expected = lane['summary']['log_known_mc_numerator']
                if expected is None:
                    W.require(rebuilt is None, 'Saved zero known estimate has positive raw terms.')
                else:
                    tolerance = 64 * max(math.ulp(expected), math.ulp(rebuilt))
                    W.require(rebuilt is not None and abs(rebuilt - expected) <= tolerance,
                              'Saved pooled estimator does not equal its fixed-component raw-row decomposition.')
                reconstructions.append({'component_id': component['id'], 'lane': name,
                    'saved_log_estimate': expected, 'raw_rows_reconstructed_log_estimate': rebuilt})
        variances, paired_groups = [], []
        for (plan_id, sid, j), group in groups.items():
            values = [math.fsum(terms) for _, terms in sorted(group['rows'].items())]
            n = len(values)
            W.require(n >= 2, 'A fixed-component original batch has fewer than two rows; covariance is unestimable.')
            mean = math.fsum(values) / n
            variances.append(n * math.fsum((value - mean) ** 2 for value in values) / (n - 1))
            if len(group['uses']) > 1:
                paired_groups.append({'plan_sha256': plan_id, 'stratum_id': sid, 'sampled_component_index': j,
                    'paired_original_rows': n, 'uses': [{'component_id': c, 'lane': lane} for c, lane in sorted(group['uses'])]})
        return {'status': 'available_paired_first_order', 'first_order_log_ratio_mcse': math.sqrt(math.fsum(variances)),
            'original_batch_stratum_component_groups': len(groups), 'paired_groups': paired_groups,
            'distinct_declared_stream_count': len(owners), 'raw_estimator_reconstruction': reconstructions,
            'method': 'Delta variance after adding signed pi*D-weighted contributions on the exact same original plan/history rows. Estimate n*squared-deviation-sum/(n-1) per original batch/stratum/fixed component; sum independent remaining batches. Different pooled A/B and A-only coefficients retained.',
            'scope': 'Known-part finite Monte Carlo covariance conditional on the original ADC, declared background library and fixed D quadrature values; not physical/model uncertainty, convergence or calibrated coverage.'}
    except (ValueError, KeyError, TypeError, W.ControlError, OverflowError) as error:
        return {**unavailable, 'reason': str(error),
            'scope': 'Partially shared saved histories are retained; any unsupported cross-background covariance is not yet computed, not assumed zero.'}


def summarize(root, declaration):
    root = Path(root).resolve()
    W.require(declaration.get('kind') == DECLARATION_KIND and declaration.get('weight_measure') == WEIGHT_MEASURE,
              'Declare background prior weights before the observed pre codes.')
    ids, specifications = declaration['selected_original_trigger_ids'], declaration['components']
    W.require(ids and len(ids) == len(set(ids)) and all(type(value) is int and value > 0 for value in ids) and
        len(specifications) >= 2 and len({row['id'] for row in specifications}) == len(specifications) and all(
            isinstance(row['id'], str) and row['id'] and spatial._finite(row['prior_weight']) and row['prior_weight'] > 0. and
            row['input_kind'] in (KNOWN_PAIR, LEGACY_ZERO) for row in specifications),
        'Keep distinct original IDs and at least two explicitly named positive-prior background hypotheses.')
    read, dependencies = spatial._reader(root)
    components, public, issues = [], [], []
    for spec in specifications:
        try:
            saved = _load(spec, read)
            evidence = _pre_evidence(saved)
            row = {**spec, 'saved': saved, 'pre_evidence': evidence,
                'log_effective_weight': None if evidence['log_scaled_evidence'] is None else math.log(spec['prior_weight']) + evidence['log_scaled_evidence']}
            components.append(row)
            if evidence['status'] != 'available_saved_pre_evidence':
                issues.append({'component_id': spec['id'], 'reason': evidence['reason']})
            public.append({**deepcopy(spec), 'status': evidence['status'], 'pre_evidence': evidence,
                'complete_component_target': saved['target'], 'background_identity': saved['background'],
                'numerator_summary': saved['lanes']['numerator']['summary'], 'selection_summary': saved['lanes']['selection']['summary'],
                'lane_bindings': {name: [{'plan': batch['plan_binding'], 'score': batch['score_binding'],
                    'experiment': batch['experiment_binding'], 'original_history_ids': [row['history_id'] for row in batch['rows']]}
                    for batch in saved['lanes'][name]['batches']] for name in ('numerator', 'selection')},
                'log_effective_weight': row['log_effective_weight'], 'conditional_library_log_weight_after_pre': None,
                'conditional_library_weight_after_pre': None})
        except (OSError, ValueError, KeyError, TypeError, W.ControlError) as error:
            issues.append({'component_id': spec['id'], 'reason': str(error)})
            public.append({**deepcopy(spec), 'status': 'unavailable_component_evidence', 'reason': str(error),
                'log_effective_weight': None, 'conditional_library_log_weight_after_pre': None,
                'conditional_library_weight_after_pre': None})
    reference = components[0]['saved'] if components else None
    if reference is not None:
        for row in components:
            if row['saved']['measure'] != reference['measure'] or row['saved']['source_target'] != reference['source_target'] or row['saved']['selection_event'] != reference['selection_event']:
                issues.append({'component_id': row['id'], 'reason': 'Background cases have different original ADC/clock/flat coordinate measure/selection/source physical laws.'})
    original_id = reference['target']['original_trigger_id'] if reference else None
    W.require(original_id is None or original_id in ids, 'The background case original ID must remain in the complete selected group.')
    result = {'kind': KIND, 'status': 'unavailable_background_evidence' if issues else 'computed_finite_background_library_known_part',
        'weight_measure': WEIGHT_MEASURE, 'selected_original_trigger_ids': ids, 'original_trigger_id': original_id,
        'uncovered_original_trigger_ids': [value for value in ids if value != original_id], 'components': public,
        'common_measure': None if reference is None else {'state_coordinate_contract': reference['measure'],
            'source_target': reference['source_target'], 'selection_event': reference['selection_event'],
            'original_trigger_id': original_id, 'source_position_mm': reference['target']['source_mm'],
            'archive': reference['target']['fit_observation_identity']['source_adc_identity']['input_binding']['candidate_archive']},
        'unavailable_components_or_identity': issues, 'numerator': None, 'selection': None, 'conditional_diagnostic': None,
        'numerical_error': {'status': 'unavailable', 'first_order_log_ratio_mcse': None,
                            'reason': 'All positive-prior background components and their D evidence must be comparable.'},
        'formula': 'sum_j(pi_j D_j I_j) / sum_j(pi_j D_j S_j); common LSB^68 scaling of D cancels.',
        'new_physical_histories': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'new_normalizations': 0,
        'scope': SCOPE}
    if not issues:
        total = spatial._logsum([row['log_effective_weight'] for row in components])
        for row in public:
            logweight = row['log_effective_weight'] - total
            row['conditional_library_log_weight_after_pre'] = logweight
            row['conditional_library_weight_after_pre'] = math.exp(logweight)
            row['weight_interpretation'] = 'Within the explicitly declared finite library after pre-code conditioning, not an experimentally calibrated background probability.'
        n, s = (_weighted_side(components, name) for name in ('numerator', 'selection'))
        result['numerator'], result['selection'] = n, s
        ln, ls = n['log_known_weighted_sum'], s['log_known_weighted_sum']
        result['conditional_diagnostic'] = {'log_conditional_estimate': ln - ls if ln is not None and ls is not None else None,
            'log_mc_envelope_lower': ln - s['log_known_plus_unknown_upper_weighted_sum'] if ln is not None and s['log_known_plus_unknown_upper_weighted_sum'] is not None else None,
            'log_mc_envelope_upper': n['log_known_plus_unknown_upper_weighted_sum'] - ls if n['log_known_plus_unknown_upper_weighted_sum'] is not None and ls is not None else None,
            'unknown_contributions_present': bool(n['unknown_rows'] or s['unknown_rows']),
            'mc_envelope_scope': 'Algebraic finite-MC known/unknown-upper estimates, not global physical bounds or confidence intervals.'}
        result['numerical_error'] = _covariance(components, {'numerator': n, 'selection': s})
        result['conditional_diagnostic']['first_order_log_ratio_mcse'] = result['numerical_error']['first_order_log_ratio_mcse']
        if ln is None or ls is None:
            result['status'] = 'unavailable_positive_combined_known_estimate'
    result['input_bindings'] = list(dependencies.values())
    result['source_sha256'] = {'tools/' + Path(__file__).name: W.sha(__file__),
        'tools/gegi_mixed_source_likelihood.py': W.sha(Path(spatial.__file__))}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root, source, output = args.root.resolve(), args.declaration.resolve(), args.output.resolve()
    W.require(source.is_relative_to(root) and output.is_relative_to(root / '.local'), 'Keep finite background-library declarations/results project-local.')
    result = summarize(root, W.read(source))
    result['declaration'] = {'ref': source.relative_to(root).as_posix(), 'sha256': W.sha(source)}
    if output.exists():
        W.require(W.read(output) == result, 'Preserve a different existing background-library result.')
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open('xb') as stream:
            stream.write(W.encoded(result) + b'\n')
    print(json.dumps({'kind': KIND, 'status': result['status'], 'original_trigger_id': result['original_trigger_id'],
        'uncovered_original_trigger_ids': result['uncovered_original_trigger_ids'], 'new_scores': 0}, allow_nan=False))


if __name__ == '__main__':
    main()
