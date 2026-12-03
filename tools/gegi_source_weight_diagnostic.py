"""Decompose sealed importance terms without evaluating physics or ADC likelihoods."""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path

import numpy as np

import scenario_workflow as W

KIND = 'gegi_saved_source_weight_factor_diagnostic_v1'
KNOWN = 'log_known_numerator_term_before_draw_average'


def close(actual, expected, label, tolerance=1e-9):
    W.require(math.isfinite(actual) and math.isfinite(expected) and abs(actual-expected) <= tolerance,
              'Saved weight arithmetic differs: '+label)
    return actual-expected


def logsum(values):
    high = max(values)
    return high+math.log(math.fsum(math.exp(value-high) for value in values))


def bound(root, binding):
    path = W.safe_path(root, binding['ref'])
    W.require(W.sha(path) == binding['sha256'], 'Saved diagnostic input changed: '+binding['ref'])
    return path


def student_logpdf(point, mean, scale, df):
    """Independent analytic Student-t arithmetic, never a proposal draw."""
    point, mean, scale = map(lambda x: np.asarray(x, dtype=float), (point, mean, scale))
    lower = np.linalg.cholesky(scale); white = np.linalg.solve(lower, point-mean)
    dimension = len(point); radius2 = float(white@white)
    value = (math.lgamma((df+dimension)/2)-math.lgamma(df/2)-dimension/2*math.log(df*math.pi)
             -float(np.log(np.diag(lower)).sum())-(df+dimension)/2*math.log1p(radius2/df))
    return value, radius2


def continuous_factors(model, history):
    """Split the continuous t density into six positions and conditional tail."""
    point = np.asarray(history['latent_parameters'], dtype=float); df = model['df']; rows = []
    W.require(point.shape == (8 if history['branch'] == 'escape' else 7,), 'Keep the saved ordered latent coordinates.')
    for component in model['components']:
        mean = np.asarray(component['mean']); scale = np.asarray(component['student_t_scale_matrix'])
        full, radius2 = student_logpdf(point, mean, scale, df)
        position, pos_radius2 = student_logpdf(point[:6], mean[:6], scale[:6, :6], df)
        transform = np.linalg.solve(scale[:6, :6], scale[:6, 6:]).T
        tail_mean = mean[6:]+transform@(point[:6]-mean[:6])
        schur = scale[6:, 6:]-transform@scale[:6, 6:]
        conditional_scale = schur*(df+pos_radius2)/(df+6)
        tail, _ = student_logpdf(point[6:], tail_mean, conditional_scale, df+6)
        delta = point[6:]-tail_mean
        tail_radius2 = float(delta@np.linalg.solve(schur, delta))
        close(full, position+tail, 'Student-t position/conditional-tail factorization', 1e-10)
        close(radius2, pos_radius2+tail_radius2, 'Mahalanobis block factorization', max(1e-9, abs(radius2)*1e-12))
        rows.append({'site_permutation': component['site_permutation'], 'log_component_mass': math.log(component['mass']),
            'log_component_pdf': full, 'log_position_marginal_pdf': position, 'log_conditional_tail_pdf': tail,
            'mahalanobis_squared': radius2, 'position_mahalanobis_squared': pos_radius2,
            'conditional_tail_mahalanobis_squared': tail_radius2,
            'conditional_tail_mean': tail_mean.tolist(), 'conditional_tail_delta': delta.tolist(),
            'schur_scale_diagonal_sqrt': np.sqrt(np.diag(schur)).tolist(),
            'conditional_t_scale_diagonal_sqrt': np.sqrt(np.diag(conditional_scale)).tolist(),
            'conditional_t_df': df+6})
    mixture = logsum([row['log_component_mass']+row['log_component_pdf'] for row in rows])
    error = close(mixture, history['logq_continuous'], 'continuous mixture q', 1e-9)
    for row in rows:
        row['log_responsibility'] = row['log_component_mass']+row['log_component_pdf']-mixture
    return {'df': df, 'latent_order': model['latent_order'], 'tail_order': model['latent_order'][6:],
            'logq_reconstruction_error': error, 'components': rows,
            'scale_scope': 'Student-t scales and Mahalanobis radii under the saved local-fit proposal metric; not calibrated physical uncertainty.'}


def physical_factors(history):
    """Read stored factors; infer only the unrecorded final interaction-rate log."""
    evaluated = history['physical_evaluation']; arrival = evaluated['first_arrival']
    length = evaluated['site_separation_mm']
    result = {'passive_transmission': arrival['passive_log_transmission'],
        'isotropic_spreading': arrival['log_isotropic_spreading_per_mm2'],
        'first_compton_rate': math.log(arrival['integrated_compton_rate_per_mm']),
        'incoming_ge_survival': -arrival['ge_optical_depth'],
        'first_angular_density': math.log(evaluated['angular_density_per_sr']),
        'physical_atom_mass': math.log(evaluated['conditional_atom_mass']),
        'between_vertices_survival': -evaluated['second_total_rate_per_mm']*length,
        'between_vertices_inverse_square': -2*math.log(length)}
    close(math.fsum(result[key] for key in ('passive_transmission', 'isotropic_spreading',
        'first_compton_rate', 'incoming_ge_survival')), arrival['log_first_compton_per_emitted_photon_mm3'],
        'stored first arrival')
    if history['branch'] == 'escape':
        result.update(second_kn_energy_density=math.log(evaluated['normalized_second_kn_energy_density_per_keV']),
                      outgoing_survival=math.log(evaluated['azimuth_survival']))
    total = history['physical_branch_density']['log_density_per_emitted_photon']
    result['second_interaction_rate_inferred_residual'] = total-math.fsum(result.values())
    return {'log_factors': result, 'physical_measure': evaluated[history['branch']+'_measure'],
            'rate_residual_scope': 'The final Compton/photoelectric rate was not stored separately. This residual is inferred from the saved physical total and other saved factors, not an independent rate recomputation.'}


def fit_reference(model, history):
    """Compare actual deposited energies with the saved fit in the sampled order."""
    component = model['components'][history['sampled_component_index']]
    order = component['site_permutation']; original = np.asarray(model['fit']['mean'])
    from gegi_latent_history_proposal import numerical_shape_for_order
    shapes = model.get('numerical_shape', model['fit'])
    shape = numerical_shape_for_order(shapes, order)
    mean = np.asarray(shape['mean']); metric = np.asarray(shape['joint_metric'])*model['scale_multiplier']**2
    indices = component['marginal_indices']; point = np.asarray(history['latent_parameters'])
    energy_indices = [4*order[0]+3]+([4*order[1]+3] if history['branch'] == 'absorption' else [])
    xx = metric[np.ix_(indices, indices)]; yx = metric[np.ix_(energy_indices, indices)]
    transform = np.linalg.solve(xx, yx.T).T
    conditional_mean = mean[energy_indices]+transform@(point-mean[indices])
    conditional_metric = metric[np.ix_(energy_indices, energy_indices)]-transform@yx.T
    actual = np.asarray(history['deposited_energies_keV'])
    conditional_actual = actual if history['branch'] == 'absorption' else actual[:1]
    residual = conditional_actual-conditional_mean
    full_point = mean.copy()
    for site, xyz, energy in zip(order, (history['r1_mm'], history['r2_mm']), actual, strict=True):
        full_point[4*site:4*site+3] = xyz; full_point[4*site+3] = energy
    full_point[8] = history['onset_ns']; delta = full_point-mean
    full_radius = float(delta@np.linalg.solve(metric, delta))
    return {'site_permutation': order,
        'ordered_fit_positions_mm': [original[4*site:4*site+3].tolist() for site in order],
        'ordered_fit_deposit_means_keV': [float(original[4*site+3]) for site in order],
        'actual_minus_fit_deposits_keV': (actual-np.asarray([original[4*site+3] for site in order])).tolist(),
        'fit_onset_relative_to_trigger_ns': float(original[8]),
        'proposal_shape_origin': 'explicit_numerical_shape' if 'numerical_shape' in model else 'original_fit_metric',
        'proposal_shape_binding': shapes.get('binding'),
        'ordered_proposal_deposit_means_keV': [float(mean[4*site+3]) for site in order],
        'actual_minus_proposal_deposits_keV': (actual-np.asarray([mean[4*site+3] for site in order])).tolist(),
        'excluded_energy_conditional_mean_keV': conditional_mean.tolist(),
        'excluded_energy_conditional_residual_keV': residual.tolist(),
        'excluded_energy_conditional_metric_sigma_keV': np.sqrt(np.diag(conditional_metric)).tolist(),
        'excluded_energy_conditional_metric_mahalanobis_squared': float(residual@np.linalg.solve(conditional_metric, residual)),
        'full9_proposal_metric_mahalanobis_squared': full_radius,
        'local_gaussian_log_relative_score': -.5*full_radius,
        'scope': 'The explicitly declared numerical proposal metric is used for conditioning when present; the original physical fit mean remains separate. These energy residuals and local quadratic scores are not recomputed ADC scores or calibrated uncertainty.'}


def row_factors(history, row, stratum):
    W.require(history['history_id'] == row['history_id'] and history['ordinal'] == row['ordinal'] and
              history['stratum_id'] == row['stratum_id'], 'Keep the original scored history identity.')
    W.require(row[KNOWN] is not None and row['response']['status'] == 'completed',
              'Factor decomposition needs an already completed positive saved ADC term.')
    response = row['response']; contacts = response['per_contact']
    W.require([item['contact_id'] for item in contacts] == list(range(1, 35)), 'Keep each of the original 34 scored contacts exactly once.')
    close(math.fsum(item['log_probability'] for item in contacts), response['log_probability'], 'all34 ADC log probability')
    close(history['line_mass'], stratum['line_mass'], 'line mass')
    allocation = history.get('log_allocation_importance_factor', 0.)
    if stratum.get('sampling_design') == 'fixed_component_counts':
        index = history['sampled_component_index']
        expected = stratum['proposal_count']*stratum['component_masses'][index]/stratum['component_counts'][index]
        close(allocation, math.log(expected), 'original fixed-component allocation')
    factors = {'physical_target': history['physical_branch_density']['log_density_per_emitted_photon'],
        'line_mass': math.log(history['line_mass']),
        'onset_prior': math.log(history['onset_target_prior_density_per_ns']),
        'inverse_continuous_q': -history['logq_continuous'], 'inverse_atomic_q': -history['logq_atom'],
        'component_allocation': allocation}
    importance = math.fsum(factors.values())
    close(importance, history['log_importance_weight_before_draw_average'], 'physical target/proposal')
    close(importance, row['log_importance_weight_before_draw_average'], 'score target/proposal binding')
    close(importance+response['log_probability'], row[KNOWN], 'saved numerator before original stratum average')
    factors.update(saved_adc_likelihood=response['log_probability'], original_stratum_average=-math.log(stratum['proposal_count']))
    return factors


def atom_energy_factors(history, row, stratum):
    """Expose the continuous geometry's unrepresented atom-energy normalizer.

    This is an algebraic regrouping of saved factors, including the complete
    physical/informed atomic mixture. It never substitutes a Gaussian energy
    score for the ADC likelihood or cancels away the physical atom mass.
    """
    atom = history['atom']; diagnostic = atom['atom_proposal_diagnostics']
    logp = math.log(atom['conditional_atom_mass']); energy = atom['log_energy_proposal_score']
    normalizer = diagnostic['log_weighted_energy_normalizer']; epsilon = diagnostic['physical_mass_fraction']
    log_informed = logp+energy-normalizer
    expected_q = math.log(epsilon)+logp if epsilon == 1. else logsum(
        [math.log(epsilon)+logp, math.log1p(-epsilon)+log_informed])
    close(expected_q, history['logq_atom'], 'complete physical/informed atomic proposal', 1e-8)
    original = row_factors(history, row, stratum)
    result = {key: original[key] for key in ('line_mass', 'onset_prior', 'component_allocation',
                                            'original_stratum_average', 'inverse_continuous_q')}
    result.update(physical_target_without_atom=original['physical_target']-logp,
        atom_energy_normalizer=normalizer, adc_minus_atom_energy_score=original['saved_adc_likelihood']-energy,
        complete_atomic_mixture_correction=logp-history['logq_atom']+energy-normalizer)
    close(math.fsum(result.values()), row[KNOWN]-math.log(stratum['proposal_count']), 'atom-energy regrouping', 1e-8)
    return result


def verify_rows(plan, score, prepared, native):
    histories = plan['histories']; rows = score['rows']; strata = {row['stratum_id']: row for row in plan['strata']}
    W.require(len(histories) == len(rows) == len(prepared['rows']) == len(native['records']), 'Keep all original histories, zeros and unavailable rows.')
    for ordinal, (history, row, response, raw) in enumerate(zip(histories, rows, prepared['rows'], native['records'], strict=True)):
        W.require(all(item['ordinal'] == ordinal and item['history_id'] == history['history_id'] for item in (history, row, response, raw)) and
                  row['stratum_id'] == history['stratum_id'] and row['native_status'] == raw['status'] and
                  response['native_qualified'] == raw['native_qualified'], 'Saved history/ADC/native row identity changed.')
    for key, stratum in strata.items():
        selected = [history for history in histories if history['stratum_id'] == key]
        W.require(len(selected) == stratum['proposal_count'], 'Keep the original stratum denominator, including zeros.')
        if stratum.get('sampling_design') == 'fixed_component_counts':
            W.require([sum(h['sampled_component_index'] == j for h in selected) for j in range(len(stratum['component_counts']))]
                      == stratum['component_counts'], 'Keep every original component draw count.')
    return strata


def decompose(plan, score, prepared, native, focus, comparisons, top_count):
    strata = verify_rows(plan, score, prepared, native)
    contributions = [(row[KNOWN]-math.log(strata[row['stratum_id']]['proposal_count']), row['ordinal'])
                     for row in score['rows'] if row[KNOWN] is not None]
    contributions.sort(reverse=True); log_total = logsum([value for value, _ in contributions])
    close(log_total, score['summary']['log_known_mc_numerator'], 'saved full numerator sum')
    ranks = {ordinal: (index+1, value, math.exp(value-log_total)) for index, (value, ordinal) in enumerate(contributions)}
    selected = sorted({focus, *comparisons, *[ordinal for _, ordinal in contributions[:top_count]]})
    W.require(all(type(ordinal) is int and ordinal in ranks for ordinal in selected), 'Choose already scored positive original ordinals.')
    details = {}
    for ordinal in selected:
        history = plan['histories'][ordinal]; row = score['rows'][ordinal]; atom = history['atom']
        factors = row_factors(history, row, strata[history['stratum_id']])
        continuous = continuous_factors(plan['proposals'][history['branch']], history)
        details[ordinal] = {'ordinal': ordinal, 'history_id': history['history_id'], 'stratum_id': history['stratum_id'],
            'sampled_component_index': history['sampled_component_index'], 'rank': ranks[ordinal][0],
            'fraction_of_saved_numerator': ranks[ordinal][2], 'log_contribution': ranks[ordinal][1],
            'log_factors': factors, 'factor_sum_error': close(math.fsum(factors.values()), ranks[ordinal][1], 'factor sum'),
            'physical_target': physical_factors(history), 'continuous_proposal': continuous,
            'fit_reference': fit_reference(plan['proposals'][history['branch']], history),
            'positions_mm': [history['r1_mm'], history['r2_mm']], 'deposited_energies_keV': history['deposited_energies_keV'],
            'onset_relative_to_trigger_ns': history['onset_ns'],
            'atom': {key: atom.get(key) for key in ('atom_index', 'conditional_atom_mass', 'q_atom_mass',
                'informed_atom_mass', 'first_deposit_keV', 'intermediate_keV')},
            'physical_to_atomic_proposal_mass': atom['conditional_atom_mass']/atom['q_atom_mass']}
    differences = []
    for other in selected:
        if other == focus:
            continue
        first, second = details[focus], details[other]
        delta = {key: first['log_factors'][key]-second['log_factors'][key] for key in first['log_factors']}
        contact_delta = [{'contact_id': a['contact_id'], 'delta_log_probability': a['log_probability']-b['log_probability']}
                         for a, b in zip(score['rows'][focus]['response']['per_contact'], score['rows'][other]['response']['per_contact'], strict=True)]
        close(math.fsum(item['delta_log_probability'] for item in contact_delta), delta['saved_adc_likelihood'], 'ADC contact delta')
        index = plan['histories'][focus]['sampled_component_index']
        a = first['continuous_proposal']['components'][index]; b = second['continuous_proposal']['components'][index]
        differences.append({'focus_ordinal': focus, 'comparison_ordinal': other,
            'delta_log_contribution': first['log_contribution']-second['log_contribution'],
            'log_ratio_factor_contributions': delta,
            'factor_delta_sum_error': close(math.fsum(delta.values()), first['log_contribution']-second['log_contribution'], 'comparison factors'),
            'same_component_q_log_difference': {'component_index': index,
                'position_marginal': a['log_position_marginal_pdf']-b['log_position_marginal_pdf'],
                'conditional_energy_onset': a['log_conditional_tail_pdf']-b['log_conditional_tail_pdf'],
                'scope': 'One identical permutation component. The full mixture comparison is inverse_continuous_q above.'},
            'physical_log_factor_differences': {key: value-second['physical_target']['log_factors'][key]
                for key, value in first['physical_target']['log_factors'].items()
                if key in second['physical_target']['log_factors']},
            'largest_adc_contact_differences': sorted(contact_delta, key=lambda item: -abs(item['delta_log_probability']))[:6]})
    return {'kind': KIND, 'focus_ordinal': focus, 'source_mm': plan['source_mm'], 'original_trigger_id': plan['original_trigger_id'],
        'original_histories': len(plan['histories']), 'strata': [{key: row[key] for key in ('stratum_id', 'proposal_count',
            'component_counts', 'component_masses', 'line_mass')} for row in plan['strata']],
        'saved_status_counts': dict(Counter(row['status'] for row in score['rows'])),
        'log_saved_numerator': log_total, 'saved_relative_mcse': score['summary']['known_mc_relative_standard_error'],
        'rows': [details[key] for key in selected], 'differences': differences,
        'denominator_rule': 'The original fixed stratum N and N*pi_component/n_component allocation appear exactly once. No accepted-row normalization, new samples or source pooling.',
        'likelihood_recomputed': False, 'native_started': False, 'noise_drawn': False,
        'scope': 'Saved-factor arithmetic and analytic proposal-density decomposition only. Target, ADC likelihood, response, atom roster and proposal are unchanged. This diagnoses finite-sample concentration, not a converged source estimate or calibrated uncertainty.'}


def analyze(root, complete_path, focus, comparisons=(), top_count=6):
    root, complete_path = Path(root), Path(complete_path)
    complete = W.read(complete_path)
    diagnostic_binding = complete['bindings']['run-diagnostic.json']
    diagnostic = W.read(bound(root, diagnostic_binding))
    batches = diagnostic['lanes']['numerator']['batches']
    W.require(len(batches) == 1, 'Select one sealed saved numerator batch; this diagnostic does not pool runs.')
    bindings = dict(batches[0]['bindings'])
    paths = {key: bound(root, binding) for key, binding in bindings.items()}
    plan, score, prepared = (W.read(paths[key]) for key in ('plan', 'score', 'prepared'))
    native_path = paths['plan'].parent/'native-complete.json'
    native_ref = native_path.relative_to(root).as_posix()
    native_binding = next(value for value in complete['bindings'].values() if value['ref'] == native_ref)
    native = W.read(bound(root, native_binding)); bindings['native_complete'] = native_binding
    W.require(native['plan_sha256'] == bindings['plan']['sha256'] and
              score['bindings']['prepared_sha256'] == bindings['prepared']['sha256'] and
              prepared['original_histories_sha256'] == W.digest(plan['histories']) and
              prepared['original_strata_sha256'] == W.digest(plan['strata']), 'Saved plan, prepared ADC and completion bindings differ.')
    for item in prepared['input_bindings']:
        bound(root, item)
    for name, digest in prepared['artifacts'].items():
        path = paths['prepared'].parent/name
        bound(root, {'ref': path.relative_to(root).as_posix(), 'sha256': digest})
    result = decompose(plan, score, prepared, native, focus, comparisons, top_count)
    result['inputs'] = {'completion': {'ref': complete_path.relative_to(root).as_posix(), 'sha256': W.sha(complete_path)},
                        'diagnostic': diagnostic_binding, **bindings}
    result['producer_sha256'] = {Path(__file__).name: W.sha(__file__)}
    result['historical_producer_policy'] = 'The saved completion and byte-bound inputs are used directly. Historical source pins are retained as provenance, not compared with later adapter/refactor source files.'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-complete', type=Path, required=True)
    parser.add_argument('--focus-ordinal', type=int, required=True)
    parser.add_argument('--compare-ordinal', type=int, action='append', default=[])
    parser.add_argument('--top-count', type=int, default=6)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    W.require(args.top_count > 0 and args.output.resolve().is_relative_to(W.ROOT/'.local'), 'Use a positive report count and new project-local diagnostic output.')
    result = analyze(W.ROOT, args.run_complete.resolve(), args.focus_ordinal, args.compare_ordinal, args.top_count)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as stream:
        stream.write(W.encoded(result)+b'\n')
    print({'output': args.output.resolve().relative_to(W.ROOT).as_posix(), 'focus_ordinal': args.focus_ordinal,
           'rows': len(result['rows']), 'likelihood_recomputed': False, 'native_started': False})


if __name__ == '__main__':
    main()
