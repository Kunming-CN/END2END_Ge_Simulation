"""Conditional Gaussian-noise components using distinct saved draw indices.

Given each unchanged complete population, disjoint ADC-column components are
independent under P, though the saved global-label mixture q does not factor.
Use its exact marginal q_g and assign distinct original iid draw indices to
components. A log-domain subset DP averages over (M)_K ordered assignments,
retaining only nonnegative outside-observed-cell terms. Add saved exact L(Y)
once, then integrate over the original independent complete populations.
No population/event independence assumption, draw, selector or ADC rescore.

Distinct-index U-statistic reference: Hoeffding (1948),
doi:10.1214/aoms/1177730196; 1992 reprint abstract:
https://link.springer.com/chapter/10.1007/978-1-4612-0919-5_20 . Here unbiasedness
follows directly because, conditional on the complete population, each distinct
draw tuple supplies independent variables with the corresponding q_g marginals.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import numpy as np

import gegi_population_observed_cell as observed

activity = observed.activity
refinement = observed.refinement
integral = observed.integral
joint = observed.joint
W = observed.W
KIND = 'gegi_saved_population_noise_factorization_v1'
DECLARATION_KIND = KIND+'_declaration'
ESTIMATOR = 'distinct_original_noise_rows_component_marginals_with_observed_cell'
SCOPE = ('Conditional independence of original Gaussian ADC noise on disjoint window-connected '
    'components, given one complete physical population and fixed original selector covariates. '
    'Physical events/populations are never factored. The original whole-vector q has a shared '
    'mixture label; only its component marginal densities are used with distinct original draw '
    'indices. Recombined assignments are dependent arithmetic terms, not new noise samples. '
    'Original complete populations remain the independent outer covariance units. All original '
    'IDs, zero parents, native unknowns, denominators, clocks and physical targets remain. '
    'No clamp, self-normalization, sufficient sampling, source accuracy, posterior or coverage claim.')


def _components(observation):
    windows = observation['windows']
    columns = [set(int(value) for value in window['union_columns']) for window in windows]
    pending = set(range(len(windows))); components = []
    while pending:
        members = {min(pending)}; pending.difference_update(members)
        used = set(columns[min(members)])
        while True:
            adjacent = {index for index in pending if used.intersection(columns[index])}
            if not adjacent:
                break
            members.update(adjacent); pending.difference_update(adjacent)
            for index in adjacent:
                used.update(columns[index])
        ordered = sorted(members)
        components.append({'id': 'component-'+str(len(components)), 'window_indices': ordered,
            'original_trigger_ids': [windows[index]['event']['original_trigger_id'] for index in ordered],
            'anchor_indices': [windows[index]['event']['anchor_index'] for index in ordered],
            'context_metadata_sha256': [windows[index]['event']['context_metadata_sha256'] for index in ordered],
            'union_columns': sorted(used), 'adc_scalar_count': int(observation['codes'].shape[0])*len(used)})
    flattened = [value for component in components for value in component['union_columns']]
    valid = (bool(components) and all(columns) and len(flattened) == len(set(flattened)) and
        sorted(flattened) == list(range(observation['codes'].shape[1])))
    return components, valid


def _proposal_issues(source, factors, observation):
    issues = []
    noise_ref = 'tools/gegi_population_selection_importance.py'
    noise_hash = W.sha(Path(joint.__file__).with_name('gegi_population_selection_importance.py'))
    if joint.digital._PROFILE['optional_noise_method'] != 'Independent Gaussian pre-ADC sample noise with a per-contact seeded PCG64 stream.':
        issues.append('The original target does not declare independent Gaussian pre-ADC sample noise.')
    for row, numerator, selection in factors:
        proposal = selection['proposal']; sigma = numerator['common_target']['noise_sigma_V']
        if not (selection['algorithm_source_sha256'] == {noise_ref: noise_hash} and
            proposal.get('kind') == 'gaussian_floor_observed_union_shift_v1' and
            proposal.get('mixture_label_scope') == 'One global label for the complete deduplicated union vector.' and
            proposal.get('guide_scale') == selection['guide_scale'] == source['guide_scale'] == 1. and
            proposal.get('noise_sigma_V') == sigma == joint.kernel.SIGMA_V and sigma > 0. and
            proposal.get('floor_mass') == selection['floor_mass'] == source['floor_mass'] and
            0. < proposal['floor_mass'] < 1. and proposal.get('full_shape') == list(observation['codes'].shape) and
            proposal.get('dimension') == int(observation['codes'].size) and
            proposal.get('guide_center_rule') == 'Original observed signed union codes times the original LSB; finite centers also at ADC rails, with no bin truncation.' and
            proposal.get('density_rule') == 'q(v)=alpha*N(v;physical_mean,sigma^2 I)+(1-alpha)*N(v;observed_codes*LSB,sigma^2 I)'):
            issues.append('Unsupported original normalized Gaussian-mixture/noise law for population '+row['id'])
    return issues


def _distinct_dp(draws, component_count, original_count):
    """Each original draw is skipped or assigned to one unused component."""
    states = {(0, False, False): (0., 1)}
    for draw in draws:
        updated = dict(states)
        for (mask, outside, unknown), (log_value, count) in states.items():
            for group, term in enumerate(draw):
                if mask & (1 << group) or term['selected'] is False:
                    continue
                key = (mask | (1 << group), outside or not term['same_cell'],
                    unknown or term['selected'] is None)
                candidate = log_value+term['log_weight']
                previous, previous_count = updated.get(key, (None, 0))
                updated[key] = (integral._logsum([previous, candidate]), previous_count+count)
        states = updated
    complete = (1 << component_count)-1
    denominator = math.prod(range(original_count-component_count+1, original_count+1))
    known, known_count = states.get((complete, True, False), (None, 0))
    upper, unknown_count = states.get((complete, True, True), (None, 0))
    return {'log_known_outside_estimate': None if known is None else known-math.log(denominator),
        'log_unknown_outside_upper': None if upper is None else upper-math.log(denominator),
        'ordered_distinct_index_denominator': denominator, 'known_positive_assignment_count': known_count,
        'unknown_upper_assignment_count': unknown_count,
        'all_cell_assignment_count_excluded': sum(states.get((complete, False, unknown), (None, 0))[1]
            for unknown in (False, True)),
        'algorithm': 'Log-domain bitmask/outside-cell/unknown DP; each original draw is assigned at most once. No tuple list or difference of nearly equal products.'}


def _row(row, numerator, selection, observation, components, bound, m):
    result = deepcopy(row)
    if numerator['status'] == 'unknown_complete_joint_factor':
        W.require(selection['status'] == 'unknown_complete_joint_factor' and not selection['rows'] and
            row['log_weighted_selection'] is None and row['log_unknown_selection_upper'] == row['log_importance_weight'],
            'Retain the original unknown complete native-response selection bound without component substitutions.')
        result['noise_factorization'] = {'status': 'unknown_complete_native_response',
            'original_selection_bounds_preserved': True, 'component_draws': [],
            'saved_component_density_calculations': 0}
        return result
    proposal = selection['proposal']; sigma = proposal['noise_sigma_V']; alpha = proposal['floor_mass']
    with np.load(bound(row['mean']), allow_pickle=False) as archive:
        W.require('mean_V' in archive and np.array_equal(archive['absolute_sample_times_ns'],
            observation['absolute_sample_times_ns']), 'Retain the saved complete native mean and original union clock.')
        mean = np.asarray(archive['mean_V'], dtype=float)
    guide = np.asarray(observation['codes'], dtype=float)*numerator['common_target']['adc_lsb_V']
    W.require(mean.shape == guide.shape and np.isfinite(mean).all() and
        joint.known._array_sha(mean) == proposal['physical_mean_V_sha256'] and
        joint.known._array_sha(guide) == proposal['guide_mean_V_sha256'],
        'Marginal densities require the exact saved full population mean and original observed-code guide.')
    draws, evidence = [], []
    for ordinal, draw in enumerate(selection['rows']):
        W.require(draw['draw_ordinal'] == ordinal, 'Keep original independent draw indices in their declared order.')
        with np.load(bound(draw['draw']), allow_pickle=False) as archive:
            analog = np.asarray(archive['analog_volts'], dtype=float); codes = archive['codes']
            metadata = json.loads(archive['metadata_utf8'].tobytes())
            W.require(analog.shape == codes.shape == mean.shape and np.isfinite(analog).all() and
                joint._codes_sha(codes) == draw['union_adc_codes_sha256'] and
                metadata['row'] == {key: value for key, value in draw.items() if key != 'draw'} and
                metadata['plan'] == selection['plan'], 'Preserve each original analog/code vector, flag and proposal draw binding.')
            event_map = {event['original_trigger_id']: event for event in draw['events']}
            W.require(list(event_map) == observation['identity']['selected_original_trigger_ids'] and
                len(event_map) == len(draw['events']), 'Keep every original anchor decision without reselection.')
            terms, marginals = [], []
            for component in components:
                cols = component['union_columns']
                flags = [event_map[tid]['selected_at_original_anchor'] for tid in component['original_trigger_ids']]
                W.require(all(flag is True or flag is False or flag is None for flag in flags),
                    'Preserve explicit component selector unknowns.')
                flag = False if any(value is False for value in flags) else None if any(value is None for value in flags) else True
                same = bool(np.array_equal(codes[:, cols], observation['codes'][:, cols]))
                W.require(not same or flag is True,
                    'A component identical to the admitted observed codes disagrees with its saved fixed selectors.')
                z = (analog[:, cols]-mean[:, cols])/sigma
                zg = (analog[:, cols]-guide[:, cols])/sigma
                delta = (guide[:, cols]-mean[:, cols])/sigma
                normalizer = int(z.size)*math.log(sigma*math.sqrt(2.*math.pi))
                logp = -.5*float(np.sum(z*z))-normalizer
                logg = -.5*float(np.sum(zg*zg))-normalizer
                logq = float(np.logaddexp(math.log(alpha)+logp, math.log1p(-alpha)+logg))
                logg_over_p = float(np.sum(delta*z))-.5*float(np.sum(delta*delta))
                logweight = -float(np.logaddexp(math.log(alpha), math.log1p(-alpha)+logg_over_p))
                W.require(all(math.isfinite(value) for value in (logp, logg, logq, logweight)) and
                    logweight <= -math.log(alpha), 'Resolve the original component marginal density without clipping.')
                terms.append({'selected': flag, 'same_cell': same, 'log_weight': logweight})
                marginals.append({'component_id': component['id'], 'selected_at_all_component_anchors': flag,
                    'same_observed_component_codes': same, 'log_target_noise_density': logp,
                    'log_guide_noise_density': logg, 'log_proposal_marginal_density': logq,
                    'log_guide_over_target_density': logg_over_p, 'log_marginal_importance_weight': logweight})
        draws.append(terms)
        evidence.append({'draw_ordinal': ordinal, 'draw': deepcopy(draw['draw']),
            'union_adc_codes_sha256': draw['union_adc_codes_sha256'],
            'saved_global_proposal_component': draw['proposal_component'], 'component_marginals': marginals})
    missing = m-len(draws)
    for _ in range(missing):
        draws.append([{'selected': None, 'same_cell': False, 'log_weight': -math.log(alpha)} for _ in components])
    outside = _distinct_dp(draws, len(components), m)
    logw = row['log_importance_weight']; remainder = outside['log_known_outside_estimate']
    weighted_remainder = None if remainder is None else logw+remainder
    result['log_weighted_selection'] = integral._logsum([row['log_weighted_numerator'], weighted_remainder])
    result['log_unknown_selection_upper'] = (None if outside['log_unknown_outside_upper'] is None
        else logw+outside['log_unknown_outside_upper'])
    result['weighted_noise_numerical_error'] = {'status': 'not_estimated_from_dependent_recombined_assignments',
        'log_known_mean_variance': None, 'log_known_mean_mcse': None,
        'scope': 'The (M)_K assignments share original noise draws. They are not iid replicas; use only the original complete-population paired covariance below.'}
    result['noise_factorization'] = {'status': 'computed_saved_marginal_distinct_index_outside_cell',
        'saved_log_cell_probability': numerator['log_probability'],
        'saved_log_weighted_cell_probability': row['log_weighted_numerator'],
        'log_weighted_outside_known_estimate': weighted_remainder, 'outside_cell_u_statistic': outside,
        'component_draws': evidence, 'original_noise_denominator': m,
        'retained_original_noise_draws': len(evidence), 'unattempted_original_noise_slots': missing,
        'unknown_component_slot_count': sum(term['selected'] is None for draw in draws for term in draw),
        'original_joint_draw_counts_scope': 'Retained selected_draws/unknown_draws describe the old joint selector only; component unknowns and new upper assignments are recorded here.',
        'unattempted_upper_rule': 'Each missing original slot contributes no known term; component p_g/q_g<=1/alpha bounds only unknown completion assignments. No draw is fabricated.',
        'saved_component_density_calculations': len(evidence)*len(components),
        'log_weight_method': 'Stable Gaussian log(G_g/P_g)=sum(delta*z)-sum(delta^2)/2; marginal q_g retains the original alpha and sigma.'}
    return result


def summarize(root, declaration):
    """New saved marginal-density/DP arithmetic; never redo observed admission."""
    root = Path(root).resolve(); read, bound, bindings = refinement._reader(root)
    W.require(declaration.get('kind') == DECLARATION_KIND and declaration.get('estimator') == ESTIMATOR,
        'Declare the original-noise distinct-index component estimator explicitly.')
    saved = read(declaration['observed_cell'])
    W.require(saved['kind'] == observed.KIND and
        saved['status'] == 'numerically_unresolved_observed_cell_selection' and
        saved['observed_cell_admission']['status'] == 'supported_observed_cell_subset' and
        saved['observed_cell_admission']['observed_union_selected_at_all_original_anchors'] is True,
        'Require the saved successful observed-code-cell admission; do not rerun or replace it.')
    for key in ('source_refinement', 'target_population', 'observation',
                'electronic_initial_state', 'selected_original_trigger_ids'):
        W.require(declaration[key] == saved[key], 'Retain the exact source/observation binding: '+key)
    source, observation, _, factors, runtime = observed._inputs(root, read(saved['declaration']), read, bound)
    W.require(source['numerator'] == saved['numerator'] and
        saved['observed_cell_admission']['union_adc_codes_sha256'] == observation['identity']['union_adc_codes_sha256'] and
        saved['observed_cell_admission']['source_sha256'] == runtime,
        'Reuse the exact saved ADC numerator and fixed-selector admission without reevaluation.')
    components, valid = _components(observation); m = source['noise_draws_per_population']; k = len(components)
    issues = _proposal_issues(source, factors, observation)
    if not valid:
        issues.append('Window-connected components do not form a disjoint complete partition of original union columns.')
    if m < k:
        issues.append('Original noise count M is smaller than component count K; (M)_K cannot be replaced by M^K or new draws.')
    base = {'kind': KIND, **{key: deepcopy(source[key]) for key in observed.INHERITED},
        'observed_cell': deepcopy(declaration['observed_cell']),
        'source_refinement': deepcopy(declaration['source_refinement']),
        'observed_cell_admission': deepcopy(saved['observed_cell_admission']),
        'numerator': deepcopy(source['numerator']), 'components': components,
        'noise_factorization': {'status': 'unsupported' if issues else 'supported_conditional_noise_components',
            'issues': issues, 'component_count': k, 'original_noise_count_per_population': m,
            'noise_law': 'Given the original complete population mean, independent N(0,sigma^2) noise on every unique ADC contact/sample; fixed original per-window baseline/live covariates.',
            'proposal_marginal_law': 'q_g=alpha*N(mean_g,sigma^2 I)+(1-alpha)*N(observed_codes_g*LSB,sigma^2 I). The saved shared label prevents factorizing joint q.',
            'estimator': ESTIMATOR,
            'selection_rule': 'Add original exact L(Y) once and nonnegative outside-C distinct-index products; each full tuple assigns different old draw indices to every component.',
            'independence_scope': 'Noise components conditional on the same complete population only; original populations/events are not treated as independent physical factors.'},
        'source_sha256': {'tools/'+Path(__file__).name: W.sha(__file__),
            'tools/gegi_population_observed_cell.py': W.sha(observed.__file__),
            'tools/gegi_population_activity_profile.py': W.sha(activity.__file__),
            'tools/gegi_population_selection_refinement.py': W.sha(refinement.__file__),
            'tools/gegi_population_importance_integral.py': W.sha(integral.__file__),
            'tools/gegi_population_selection_importance.py': W.sha(Path(joint.__file__).with_name('gegi_population_selection_importance.py')),
            **runtime},
        'new_anchor_evaluations': 0, 'new_population_draws': 0, 'new_transport': 0, 'new_native': 0,
        'new_noise': 0, 'new_numerator_scores': 0, 'old_normalizations_recomputed': False,
        'observed_cell_result_recomputed': False, 'scope': SCOPE}
    if issues:
        return {**base, 'status': 'unsupported_conditional_noise_factorization',
            'formal_target_status': 'unsupported_noise_factorization_conditions',
            'rows': deepcopy(source['rows']), 'selection': None, 'conditional_diagnostic': None,
            'numerical_error': None, 'input_bindings': list(bindings.values())}
    rows = [_row(row, numerator, selection, observation, components, bound, m)
        for row, numerator, selection in factors]
    unknown_ids = [row['id'] for row in rows if row['log_unknown_selection_upper'] is not None]
    selection = integral._mean([row['log_weighted_selection'] for row in rows],
        [row['log_unknown_selection_upper'] for row in rows], source['population_count'], unknown_ids)
    numerator = base['numerator']; unknown = bool(numerator['unknown_population_ids'] or unknown_ids)
    error = refinement._paired(rows, numerator['log_known_estimate'], selection['log_known_estimate'], unknown)
    error['scope'] = ('Paired covariance across the original independent complete populations only. '
        'Distinct-index component products share old noise draws; assignments do not increase outer '
        'N or constitute iid noise replicas. Their numerical variation is already inside each '
        'population estimate. Zero empirical error/cancellation does not establish precision or sufficient sampling.')
    return {**base, 'status': 'numerically_unresolved_conditional_noise_factorization',
        'formal_target_status': 'unavailable_unknown_contributions' if unknown else 'numerically_unresolved',
        'rows': rows, 'selection': selection, 'conditional_diagnostic': activity._ratio(numerator, selection),
        'numerical_error': error, 'concentration': {
            'numerator': activity._concentration([row['log_weighted_numerator'] for row in rows],
                source['population_count'], numerator['unknown_population_ids']),
            'selection': activity._concentration([row['log_weighted_selection'] for row in rows],
                source['population_count'], unknown_ids)},
        'saved_component_density_calculations': sum(row['noise_factorization']['saved_component_density_calculations'] for row in rows),
        'input_bindings': list(bindings.values()),
        'estimator': 'Original mean_N[w*(L(Y)+(1/(M)_K)*sum_distinct product_g(p_g/q_g)*1(all A_g and at least one component code differs from Y))]. Unknown assignments retain separate upper contributions.'}


def write_result(root, declaration_path, output):
    root, declaration_path, output = (Path(path).resolve() for path in (root, declaration_path, output))
    W.require(declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local'),
        'Keep the explicit declaration and independent saved result inside this project.')
    item = refinement.binding(root, declaration_path)
    result = summarize(root, W.read(declaration_path)); result['declaration'] = item
    W.require(refinement.binding(root, declaration_path) == item, 'The noise-factorization declaration changed during execution.')
    refinement._save(output, result)
    return {'kind': KIND, 'status': result['status'], 'result': refinement.binding(root, output),
        'component_count': len(result['components']), 'new_anchor_evaluations': 0,
        'new_population_draws': 0, 'new_native': 0, 'new_noise': 0, 'new_numerator_scores': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('factorize',))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(write_result(args.root, args.declaration, args.output), allow_nan=False))


if __name__ == '__main__':
    main()
