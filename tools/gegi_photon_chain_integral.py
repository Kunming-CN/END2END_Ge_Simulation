"""Pure fixed-stratum joint ADC/selection aggregation from retained evidence.

Each original draw contributes w*D_scaled*I to the joint numerator and
w*D_scaled*(K/M) to selection, with the SAME conditional chain target and pre
evidence. Average each lane over the original N before taking a ratio. The
conditional noise is drawn directly from that pre-conditioned target, so no
inner importance correction is inserted. Zero sampled K is a finite-estimator
zero, not zero physical probability. Unknown D has no invented <=1 bound.
No I/O, sampling, native response, ADC score, selection or old normalization runs.
"""
from __future__ import annotations

from copy import deepcopy
import math

import gegi_paired_log_moments as paired
import scenario_workflow as W

KIND = 'gegi_fixed_stratum_photon_chain_joint_integral_v1'
PREPARED_KIND = 'gegi_fixed_stratum_photon_chain_proposal_preparation_v1'
ATOM_PREPARED_KIND = 'gegi_complete_atom_photon_chain_proposal_preparation_v1'
ATOM_KIND = 'gegi_complete_atom_photon_chain_joint_integral_v1'
NATIVE_ENERGY_PREPARED_KIND = 'gegi_native_energy_joint_photon_chain_preparation_v1'
NATIVE_ENERGY_KIND = 'gegi_native_energy_joint_photon_chain_integral_v1'
MEASUREMENT_KIND = 'gegi_all_pre_codes_declared_photon_chain_adc_target_v1'
ADC_CONTRACT_FIELDS = ('observed_codes_sha256', 'sample_times_ns_sha256', 'trigger_time_ns',
    'onset_support_ns', 'pre_signal_indices', 'pre_mean_coordinate_indices', 'pre_mean_coordinate_times_ns',
    'pole_taus_ns', 'noise_sigma_V', 'lsb_V', 'conditioned_codes', 'predicted_codes')
SCOPE = ('One fixed source/line/original atom/N/branch/order/cell stratum, retaining all original '
    'continuous proposal indices and independent conditional-noise streams. Joint numerator and '
    'selection both include the same raw target/q and D_scaled before separate original-N means. '
    'No mean of per-draw ratios, self-normalization, old selection reuse or extra inner p/q. '
    'Completion envelopes bound only these finite estimators, not physical probabilities or '
    'confidence/coverage. Unknown target/native/pre/quadrature/selector evidence remains explicit. '
    'A fixed-stratum diagnostic is not a full source likelihood/posterior, N mixture, original-ID '
    'recovery, source precision or convergence; no ESS/MCSE threshold declares success.')
ATOM_SCOPE = ('One declared source/line/N/order/branch family with the complete current original empirical '
    'first-atom counting measure and declared uniform onset prior. Each original index contains its '
    'continuous draw and independently seeded current-roster atom. Joint q=q_cont*q_atom; rho retains '
    'its original physical atom mass. Numerator and selection both multiply the same raw target/q '
    'and D_scaled before original-N means. All zero/unknown slots and independent conditional-noise '
    'streams remain. No old fixed-atom target/selection, source or N/order mixture, full-source '
    'likelihood/posterior, event recovery, uncertainty coverage or scientific convergence is supplied.')
NATIVE_ENERGY_SCOPE = ('One declared source/line/N2/order/escape family with the complete original '
    'empirical-atom counting measure. The proposal factors as the exact numerical seven-dimensional '
    'position/time marginal times a native-energy-guided joint atom/terminal-energy density; '
    'the latter is counting times keV^-1, not a categorical atom probability. Physical rho_j '
    'contains p_j once. Both joint lanes use rho_j/onset_width/q_joint times the same D_scaled, '
    'followed by conditional ADC or the declared independent-noise K/M, before original-N means. '
    'All original zero/unknown slots and input bindings remain. No changed target, hidden prior, '
    'self-normalization, old selection reuse, full-source posterior or scientific convergence is supplied.')


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _logsum(values):
    values = [value for value in values if value is not None]
    if not values:
        return None
    high = max(values)
    return high+math.log(math.fsum(math.exp(value-high) for value in values))


def _linear(value):
    if value is None:
        return {'estimate': 0., 'linear_underflow': False, 'linear_overflow': False, 'empty_known_sum': True}
    try:
        raw = math.exp(value)
    except OverflowError:
        return {'estimate': None, 'linear_underflow': False, 'linear_overflow': True, 'empty_known_sum': False}
    return {'estimate': None if raw == 0. else raw, 'linear_underflow': raw == 0.,
        'linear_overflow': False, 'empty_known_sum': False}


def _design(prepared, design, count):
    required = {'original_trigger_id', 'anchor_index', 'draw_count_per_history', 'noise_seeds',
        'original_adc_contract', 'native_response_identity', 'native_channels'}
    W.require(type(design) is dict and required <= set(design) and
        design['original_trigger_id'] == prepared['original_trigger_id'] and
        type(design['anchor_index']) is int and type(design['draw_count_per_history']) is int and
        design['draw_count_per_history'] > 0 and len(design['noise_seeds']) == count and
        all(type(seed) is int and 0 <= seed < 2**64 for seed in design['noise_seeds']) and
        len(set(design['noise_seeds'])) == count and prepared['seed'] not in design['noise_seeds'] and
        (prepared['kind']!=ATOM_PREPARED_KIND or prepared['atom_seed'] not in design['noise_seeds']) and
        (prepared['kind']!=NATIVE_ENERGY_PREPARED_KIND or prepared['original_position_time_seed'] not in design['noise_seeds']) and
        set(ADC_CONTRACT_FIELDS) <= set(design['original_adc_contract']) and
        [row['id'] for row in design['native_channels']] == list(range(1, 35)),
        'Declare the original ADC/anchor/calibration/partition and one distinct independent uint64 noise stream for every original proposal index.')


def _conditioning(record, response, selection, design):
    if response is None:
        W.require(selection is None, 'Selection evidence needs the same declared chain conditional/pre target.')
        return None
    contract = response['conditioning']; known = contract['chain_response_identity']
    W.require(contract['kind'] == MEASUREMENT_KIND and
        all(contract[key] == design['original_adc_contract'][key] for key in ADC_CONTRACT_FIELDS) and
        known['native_response_identity'] == design['native_response_identity'] and
        known['channels'] == design['native_channels'] and
        known['trigger_time_ns'] == record['clock_contract']['trigger_time_ns'] == contract['trigger_time_ns'] and
        known['first_interaction_onset_absolute_ns'] == record['first_interaction_onset_absolute_ns'] and
        known['chain']['history_id'] == record['sample_id'] and known['chain']['source_id'] == record['source_id'] and
        all(known['chain'][key] == record['stratum'][key] for key in ('branch', 'vertex_count', 'incident_keV', 'source_mm')),
        'Each row must retain its own chain target and the common original full34 ADC/clock/calibration/partition; never copy another draw target.')
    if record['kind'] in (ATOM_PREPARED_KIND+'_sample', NATIVE_ENERGY_PREPARED_KIND+'_sample'):
        W.require(known['chain']['original_atom_identity']==record['selected_atom_identity'],
                  'The conditional chain response must retain this draw\'s actual current-roster original atom, never its reference-model atom.')
    if selection is not None:
        W.require(selection['conditioning'] == contract and selection['original_trigger_id'] == design['original_trigger_id'] and
            selection['anchor_index'] == design['anchor_index'],
            'Use fresh fixed-original-anchor selection under exactly this same conditional chain target.')
    return contract


def _noise(selection, design, index):
    m = design['draw_count_per_history']; seed = design['noise_seeds'][index]
    if selection is None:
        return {'declared_draws': m, 'evaluated_draws': 0, 'selected_count': None, 'unknown_count': m,
            'noise_seed': seed, 'evidence_available': False, 'known_count_for_sum': 0}
    e, k, u = (selection[key] for key in ('evaluated_draws', 'selected_count', 'unknown_count'))
    W.require(selection['declared_draws'] == m and selection['noise_seed'] == seed and
        all(type(value) is int for value in (e, k, u)) and 0 <= e <= m and 0 <= k <= e and
        m-e <= u <= m-k and e-k-(u-(m-e)) >= 0,
        'Keep original M, independent per-index seed and all selected/unknown/unattempted noise slots; unknown_count includes unattempted slots.')
    return {'declared_draws': m, 'evaluated_draws': e, 'selected_count': k, 'unknown_count': u,
        'noise_seed': seed, 'evidence_available': True, 'known_count_for_sum': k}


def _row(record, item, evaluation, design):
    index = record['sample_index']; importance = record['importance']
    response, selection = evaluation.get('conditional_response'), evaluation.get('selection')
    row = {'sample_index': index, 'sample_id': record['sample_id'], 'seed': record['seed'],
        'source_record': deepcopy(item['record']), 'original_trigger_id': record['original_trigger_id'],
        'stratum': deepcopy(record['stratum']), 'source_id': record['source_id'],
        'clock_contract': deepcopy(record['clock_contract']), 'onset_prior': deepcopy(record['onset_prior']),
        'onset_relative_ns': record['onset_relative_ns'],
        'first_interaction_onset_absolute_ns': record.get('first_interaction_onset_absolute_ns'),
        'target_status': importance['target_status'], 'raw_weight_status': importance['weight_status'],
        'prepared_native_status': record['native_status'], 'native_status': evaluation['native_status'],
        'evaluation_binding': deepcopy(evaluation.get('evaluation_binding')),
        'conditional_response_binding': deepcopy(evaluation.get('conditional_response_binding')),
        'selection_binding': deepcopy(evaluation.get('selection_binding')),
        'log_raw_target_over_q': importance['log_importance_weight'],
        'log_scaled_pre_evidence': None, 'log_conditional_adc_probability': None,
        'log_joint_numerator_term': None, 'log_joint_selection_term': None,
        'log_unknown_numerator_upper_term': None, 'log_unknown_selection_upper_term': None,
        'numerator_unknown': False, 'selection_unknown': False,
        'numerator_unknown_bound_unavailable': False, 'selection_unknown_bound_unavailable': False,
        'unknown_reasons': [], 'conditioning_sha256': None}
    if record['kind']==ATOM_PREPARED_KIND+'_sample':
        row.update(**{key:deepcopy(record[key]) for key in ('target_family', 'atom_measure', 'atom_seed',
            'atom_uniform', 'atom_uniforms', 'atom_proposal_binding', 'atom_proposal_status',
            'selected_atom_identity', 'selected_atom_index', 'selected_physical_atom_mass',
            'q_atom', 'logq_atom', 'logq_joint', 'atom_normalization', 'reference_target_model', 'guidance_reference')},
            logq_continuous=record['logq_continuous'])
    if record['kind']==NATIVE_ENERGY_PREPARED_KIND+'_sample':
        row.update(**{key:deepcopy(record[key]) for key in ('target_family', 'original_position_time_seed',
            'source_continuous_record', 'position_time_source_packet', 'roster_binding', 'guide_binding',
            'joint_energy_seed', 'joint_uniforms', 'joint_draw', 'selected_atom_identity',
            'selected_atom_index', 'selected_physical_atom_mass', 'logq_position_time',
            'logq_atom_energy', 'logq_joint')},
            proposal_density_measure='q_position_time in mm^-6 ns^-1 times q_atom_energy in keV^-1 with original-atom counting; q_atom_energy is not a categorical probability.',
            physical_mass_rule='Original p_j occurs in rho_j once; no extra atom mass or q_atom cancellation is applied.')
    if importance['weight_status'] == 'known_zero':
        W.require(importance['weight_is_negative_infinity'] is True and importance['log_importance_weight'] is None,
            'Only the original explicit zero weight may give exact zero joint terms without response work.')
        row.update(status='known_zero_raw_weight', conditional_noise={'declared_draws': design['draw_count_per_history'],
            'evaluated_draws': 0, 'selected_count': None, 'unknown_count': 0,
            'noise_seed': design['noise_seeds'][index], 'status': 'not_required_zero_weight'},
            physical_zero_weight_preserved=True)
        return row
    contract = _conditioning(record, response, selection, design)
    noise = _noise(selection, design, index); row['conditional_noise'] = noise
    if contract is not None:
        row['conditioning_sha256'] = W.digest(contract)
    if importance['weight_status'] != 'known_positive':
        row.update(status='unknown_raw_importance_weight', numerator_unknown=True, selection_unknown=True,
            numerator_unknown_bound_unavailable=True, selection_unknown_bound_unavailable=True)
        row['unknown_reasons'].append('The original preparation has unknown raw target/q and no complete finite importance upper; no new bound is invented.')
        return row
    logw = importance['log_importance_weight']
    W.require(_finite(logw) and importance['weight_is_negative_infinity'] is False,
        'Known positive raw weights require their finite original log, including raw linear underflow.')
    pre = None if response is None else response.get('pre_evidence')
    d_known = pre is not None and pre['status'] == 'available_saved_pre_evidence'
    if not d_known:
        row.update(status='unknown_native_or_pre_evidence', numerator_unknown=True, selection_unknown=True,
            numerator_unknown_bound_unavailable=True, selection_unknown_bound_unavailable=True)
        row['unknown_reasons'].append('D_scaled is unavailable. It is not a probability bounded by one; raw weight alone is not a valid joint upper.')
        return row
    logd = pre['log_scaled_evidence']; W.require(_finite(logd), 'Keep finite original D_scaled logs without imposing a <=1 bound.')
    row['log_scaled_pre_evidence'] = logd
    base = logw+logd
    if not _finite(base):
        row.update(status='unknown_unrepresentable_joint_weight', numerator_unknown=True, selection_unknown=True,
            numerator_unknown_bound_unavailable=True, selection_unknown_bound_unavailable=True)
        row['unknown_reasons'].append('The positive joint w*D_scaled is outside log-space machine representation; the original index is retained, not assigned zero.')
        return row
    if response['status'] == 'completed':
        logp = response['log_probability']; W.require(_finite(logp) and logp <= 0., 'Use the same-target completed conditional exact ADC probability in (0,1].')
        term = base+logp
        row['log_conditional_adc_probability'] = logp
        if _finite(term):
            row['log_joint_numerator_term'] = term
        else:
            row.update(numerator_unknown=True, log_unknown_numerator_upper_term=base)
            row['unknown_reasons'].append('The positive numerator log is not representable; use only its w*D_scaled completion upper, never a physical zero.')
    else:
        row.update(numerator_unknown=True, log_unknown_numerator_upper_term=base)
        row['unknown_reasons'].append('Conditional ADC factor remains unresolved; its [0,1] completion upper multiplies the same known w*D_scaled.')
    m, k, u = noise['declared_draws'], noise['known_count_for_sum'], noise['unknown_count']
    if k:
        term = base+math.log(k)-math.log(m)
        if _finite(term):
            row['log_joint_selection_term'] = term
        else:
            row.update(selection_unknown=True, log_unknown_selection_upper_term=base)
            row['unknown_reasons'].append('The positive sampled selection log is not representable; only its w*D_scaled completion upper is retained.')
    if u:
        row.update(selection_unknown=True, log_unknown_selection_upper_term=base if
            row['log_unknown_selection_upper_term'] is not None else base+math.log(u)-math.log(m))
        row['unknown_reasons'].append('Unknown/unattempted conditional-noise indicators retain their original u/M completion envelope.')
    row['status'] = 'known_parts_with_unknown' if row['numerator_unknown'] or row['selection_unknown'] else 'computed_joint_terms'
    row['selection_zero_count_scope'] = 'K=0 is an empty finite sampled selection sum, not physical zero or a proof of P(selection)=0; M and every index remain.'
    return row


def _lane(rows, known_key, unknown_key, flag_key, unbounded_key, count, terms):
    known = terms([row[known_key] for row in rows if row[known_key] is not None], count)
    upper = terms([row[unknown_key] for row in rows if row[unknown_key] is not None], count)
    unbounded = [row['sample_index'] for row in rows if row[unbounded_key]]
    unknown = [row['sample_index'] for row in rows if row[flag_key]]
    return {'known': {**known, **_linear(known['log_estimate'])}, 'finite_unknown_upper': upper,
        'unknown_sample_indices': unknown, 'unbounded_unknown_sample_indices': unbounded,
        'log_known_plus_unknown_upper_estimate': None if unbounded else _logsum([known['log_estimate'], upper['log_estimate']]),
        'completion_upper_available': not unbounded,
        'scope': 'Original-N finite ordinary-Monte-Carlo known-part and completion accounting only. Empty known selection is not a true probability-zero claim; unbounded unknowns have no fabricated upper.'}


def summarize(prepared_result, prepared_records, evaluations, *, selection_design):
    """Aggregate already hash-admitted documents supplied by the resident runner.

    The caller authenticates record/evaluation file bindings before supplying
    documents. Every original sample slot is supplied exactly once. Each
    evaluation carries sample_index/sample_id/seed/source_record/native_status,
    conditional_response (including its saved pre_evidence) or None, and fresh
    same-conditioning fixed-anchor selection evidence or None. No evaluation
    function or callback is accepted by this pure arithmetic boundary.
    """
    prepared = prepared_result; count = prepared['original_stratum_denominator']
    complete_atoms = prepared['kind']==ATOM_PREPARED_KIND
    native_energy = prepared['kind']==NATIVE_ENERGY_PREPARED_KIND
    W.require(prepared['kind'] in (PREPARED_KIND,ATOM_PREPARED_KIND,NATIVE_ENERGY_PREPARED_KIND) and type(count) is int and count > 0 and
        count == prepared['declared_draw_count'], 'Keep the original prepared fixed-stratum denominator.')
    base = {'kind': NATIVE_ENERGY_KIND if native_energy else ATOM_KIND if complete_atoms else KIND,
        'scientific_status': 'numerically_unresolved',
        **{key: deepcopy(prepared[key]) for key in ('plan', 'declaration', 'fit_complete', 'model', 'proposal_samples',
            'stratum', 'original_trigger_id', 'onset_prior', 'measure_contract', 'seed')},
        'proposal_source_kind': deepcopy(prepared.get('proposal_source_kind')),
        'saved_case_complete': deepcopy(prepared.get('saved_case_complete')),
        'original_stratum_denominator': count, 'selection_design': deepcopy(selection_design),
        'new_native': 0, 'new_noise': 0, 'new_adc_scores': 0, 'source_posterior_computed': False,
        'scope': NATIVE_ENERGY_SCOPE if native_energy else ATOM_SCOPE if complete_atoms else SCOPE}
    if complete_atoms:
        base.update(**{key:deepcopy(prepared[key]) for key in ('target_family', 'atom_measure', 'proposal_seed',
            'atom_seed', 'atom_uniforms', 'continuous_proposal_samples', 'saved_continuous_samples',
            'continuous_proposal_model_semantic_sha256', 'continuous_sampling_mode', 'reference_target_model',
            'guidance_reference', 'mixture_model')})
    if native_energy:
        base.update(**{key:deepcopy(prepared[key]) for key in ('target_family', 'original_position_time_seed',
            'source_model', 'source_preparation', 'site_basis_complete', 'full_context_prepared', 'position_time_samples')},
            joint_energy_seed=prepared['seed'],
            proposal_density_measure='Seven-dimensional positions/time density times joint original-atom counting/terminal-energy density; physical p_j remains only in rho_j.')
    expected_status=('prepared_native_joint_energy_samples' if native_energy else
        'prepared_complete_atom_samples' if complete_atoms else 'prepared_fixed_stratum_samples')
    if prepared['status'] != expected_status:
        W.require(not prepared_records and not evaluations and not prepared['records'], 'Do not create fake samples for an unavailable proposal.')
        return {**base, 'status': 'unavailable_prepared_proposal', 'rows': [], 'retained_sample_count': 0,
            'model_status': prepared.get('model_status') if native_energy else prepared['model_status'],
            'model_reason': prepared.get('model_reason'),
            'numerator': None, 'selection': None, 'conditional_diagnostic': None, 'numerical_error': None,
            'reason': 'No actual proposal draws exist; the declared N is preserved without fake zero contributions or noise slots.'}
    _design(prepared, selection_design, count)
    W.require(prepared['retained_sample_count'] == len(prepared['records']) == len(prepared_records) == len(evaluations) == count,
        'Retain every original prepared draw/evaluation slot; never normalize an available subset.')
    rows = []
    for index, (item, record, evaluation) in enumerate(zip(prepared['records'], prepared_records, evaluations, strict=True)):
        W.require(item['sample_index'] == record['sample_index'] == evaluation['sample_index'] == index and
            record['kind'] == prepared['kind']+'_sample' and record['plan'] == prepared['plan'] and
            record['proposal_samples'] == prepared['proposal_samples'] and
            item['seed'] == record['seed'] == evaluation['seed'] == prepared['seed'] and
            evaluation['source_record'] == item['record'] and evaluation['sample_id'] == record['sample_id'] and
            record['proposal_draw']['sample_id'] == record['sample_id'] and record['proposal_draw']['sample_index'] == index and
            record['stratum'] == prepared['stratum'] and record['original_trigger_id'] == prepared['original_trigger_id'] and
            record['importance']['target_status'] == item['target_status'] and record['importance']['weight_status'] == item['weight_status'] and
            record['native_status'] == item['native_status'],
            'Preserve exact sample index/seed/original ID/source/line/atom/N/order/cells and original prepared bindings.')
        if complete_atoms:
            W.require(record['target_family']==prepared['target_family'] and record['atom_seed']==prepared['atom_seed'] and
                      record['atom_uniforms']==prepared['atom_uniforms'],
                      'Preserve the complete atom-family measure and the independently declared atom stream for every original index.')
        if native_energy:
            W.require(record['target_family']==prepared['target_family'] and
                record['original_position_time_seed']==prepared['original_position_time_seed'] and
                record['joint_energy_seed']==record['seed']==prepared['seed'] and
                len(record['joint_uniforms'])==3 and all(_finite(value) and 0. < value < 1. for value in record['joint_uniforms']),
                'Keep the real seven-dimensional source stream and every original three-uniform joint atom/energy draw, including numerical unknowns.')
            log_position, log_energy = record['logq_position_time'], record['logq_atom_energy']
            log_joint = log_position+log_energy if _finite(log_position) and _finite(log_energy) else None
            W.require(record['logq_joint']==(log_joint if _finite(log_joint) else None),
                'Use q_joint=q_position_time*q_atom_energy with its true counting-times-keV measure; never substitute a categorical atom probability.')
        rows.append(_row(record, item, evaluation, selection_design))
    from gegi_candidate_latent_integral import summarize_terms
    numerator = _lane(rows, 'log_joint_numerator_term', 'log_unknown_numerator_upper_term',
        'numerator_unknown', 'numerator_unknown_bound_unavailable', count, summarize_terms)
    selection = _lane(rows, 'log_joint_selection_term', 'log_unknown_selection_upper_term',
        'selection_unknown', 'selection_unknown_bound_unavailable', count, summarize_terms)
    unknown_ids = [row['sample_id'] for row in rows if row['numerator_unknown'] or row['selection_unknown']]
    ln, ls = numerator['known']['log_estimate'], selection['known']['log_estimate']
    logratio = None if ln is None or ls is None else ln-ls
    formal_status = ('unavailable_unknown_contributions' if unknown_ids else
        'unavailable_nonpositive_known_selection_or_numerator' if logratio is None else
        'available_native_energy_joint_finite_estimate' if native_energy else
        'available_complete_atom_family_finite_estimate' if complete_atoms else 'available_fixed_stratum_finite_estimate')
    nu, su = numerator['log_known_plus_unknown_upper_estimate'], selection['log_known_plus_unknown_upper_estimate']
    diagnostic = {'status': formal_status, 'log_ratio': logratio if not unknown_ids else None,
        'log_ratio_known_part_diagnostic': logratio, 'unknown_contributions_present': bool(unknown_ids),
        'unknown_sample_ids': unknown_ids,
        'log_finite_completion_lower': None if ln is None or su is None else ln-su,
        'log_finite_completion_upper': None if nu is None or ls is None else nu-ls,
        'lower_is_zero': ln is None or not selection['completion_upper_available'],
        'upper_unbounded': ls is None or not numerator['completion_upper_available'],
        'scope': 'Ratio of separately averaged joint lanes only. Known-part diagnostics and finite completion envelopes are not confidence intervals, source likelihood/posterior, N mixtures or convergence.'}
    error = paired.paired_log_moments([row['log_joint_numerator_term'] for row in rows],
        [row['log_joint_selection_term'] for row in rows], count=count, unknown_population_ids=unknown_ids)
    error.update(proposal_count=count, independent_unit=('One original position/time slot with its conditional joint atom/terminal-energy draw and declared independent conditional-noise stream.'
        if native_energy else 'One original continuous-coordinate/current-roster-atom proposal history together with its declared independent conditional-noise stream.'
        if complete_atoms else 'One original continuous proposal history together with its declared independent conditional-noise stream.'),
        scope=error['scope']+' These are Monte Carlo history slots, not independently observed physical events or nuclear populations. Inner M variation is already included in each outer selection contribution and is not added twice.')
    return {**base, 'status': 'numerically_unresolved_native_energy_joint_integral' if native_energy else
        'numerically_unresolved_complete_atom_joint_integral' if complete_atoms else 'numerically_unresolved_fixed_stratum_joint_integral', 'rows': rows,
        'numerator': numerator, 'selection': selection, 'conditional_diagnostic': diagnostic, 'numerical_error': error,
        'retained_sample_count': count,
        'noise_draws_evaluated_in_evidence': sum(row['conditional_noise']['evaluated_draws'] for row in rows),
        'arithmetic_helpers': {'fixed_count_mean': 'gegi_candidate_latent_integral.summarize_terms',
            'paired_moments': 'gegi_paired_log_moments.paired_log_moments'},
        'estimator': 'Nhat=mean_original_N(w*D_scaled*I_conditional); Shat=mean_original_N(w*same_D_scaled*K_original_M/M). No per-history ratio averaging, self-normalization or hidden line/branch/atom/N/order prior.'}
