"""Pure complete-first-atom sums inside the original continuous proposal slots.

For each retained continuous x, sum rho_j/(onset_width*q_cont) times
D_scaled*P(ADC|pre,j) or D_scaled*K_j/M over EVERY original roster identity j.
rho_j already contains the original physical atom mass: neither p_j, 1/q_atom
nor 1/atom_count is inserted. Only the resulting paired slot sums are averaged
over original N. Atoms and conditional-noise draws are not new outer samples.

The caller authenticates all supplied saved documents/bindings. This boundary
accepts evidence, not callbacks, and performs no target, roster, native, ADC,
selection, sampling, file I/O or old normalization operation. A missing atom is
an unknown contribution, including when its saved physical p is zero; p alone
does not manufacture a missing physical-target evaluation or a target upper.
An authenticated all-atom physical-zero proof is a separate exact zero lane.
"""
from __future__ import annotations

from copy import deepcopy
import math

import gegi_photon_chain_integral as integral
import gegi_paired_log_moments as paired
import scenario_workflow as W

KIND = 'gegi_complete_atom_marginal_photon_chain_joint_integral_v1'
ATOM_KIND = KIND+'_atom'
SLOT_KIND = KIND+'_slot'
IDENTITY_FIELDS = ('incident_keV', 'angular_bin_index', 'residual_index', 'residual_value')
FAMILY_FIELDS = ('source_mm', 'incident_keV', 'vertex_count', 'branch', 'interaction_order')
SCOPE = ('Deterministic finite first-atom marginalization inside each original continuous '
    'proposal slot, with the original physical rho_j and uniform-onset density divided only '
    'by q_cont. Original atom identities/masses, zero/unknown entries and N remain. '
    'Only paired complete-slot sums enter outer moments; atoms are not independent outer '
    'samples. Within-slot common random numbers are permitted only as explicitly declared; '
    'noise streams remain independent across continuous slots. This removes no continuous '
    'position/energy/onset integration error and establishes no full-N/source/decay mixture, '
    'source posterior, recovered event, calibrated uncertainty or scientific convergence.')


def _base_atom(slot, atom, item):
    return {'kind': ATOM_KIND, 'sample_index': slot['sample_index'],
        'atom_index': atom['atom_index'], 'original_atom_identity': deepcopy(atom['identity']),
        'original_physical_atom_mass': atom['conditional_atom_mass'],
        'first_deposit_keV': atom.get('first_deposit_keV'),
        'source_record': None if item is None else deepcopy(item.get('record_binding')),
        'evaluation_binding': None if item is None or item.get('evaluation') is None else
            deepcopy(item['evaluation'].get('evaluation_binding')),
        'conditional_response_binding': None if item is None or item.get('evaluation') is None else
            deepcopy(item['evaluation'].get('conditional_response_binding')),
        'selection_binding': None if item is None or item.get('evaluation') is None else
            deepcopy(item['evaluation'].get('selection_binding')),
        'log_physical_branch_density': None, 'log_raw_target_over_q_continuous': None,
        'log_scaled_pre_evidence': None, 'log_conditional_adc_probability': None,
        'log_joint_numerator_term': None, 'log_joint_selection_term': None,
        'log_unknown_numerator_upper_term': None, 'log_unknown_selection_upper_term': None,
        'numerator_unknown': False, 'selection_unknown': False,
        'numerator_unknown_bound_unavailable': False, 'selection_unknown_bound_unavailable': False,
        'conditional_noise': None, 'conditioning_sha256': None, 'unknown_reasons': [],
        'atom_sampling_probability_used': False, 'physical_atom_mass_multiplied_again': False}


def _unknown(row, status, reason):
    row.update(status=status, numerator_unknown=True, selection_unknown=True,
        numerator_unknown_bound_unavailable=True, selection_unknown_bound_unavailable=True)
    row['unknown_reasons'].append(reason)
    return row


def _design(prepared, design):
    required = {'original_trigger_id', 'anchor_index', 'draw_count_per_history',
        'original_adc_contract', 'native_response_identity', 'native_channels', 'atom_noise_policy'}
    W.require(type(design) is dict and required <= set(design) and
        design['original_trigger_id'] == prepared['original_trigger_id'] and
        type(design['anchor_index']) is int and type(design['draw_count_per_history']) is int and
        design['draw_count_per_history'] > 0 and
        design['atom_noise_policy'] in ('independent_per_atom', 'common_random_numbers_within_continuous_slot') and
        set(integral.ADC_CONTRACT_FIELDS) <= set(design['original_adc_contract']) and
        [row['id'] for row in design['native_channels']] == list(range(1, 35)),
        'Declare the same original full34 ADC/anchor/partition/native contract, original M and explicit within-slot atom-noise design.')


def _atom(slot, atom, item, design, width):
    row = _base_atom(slot, atom, item)
    if item is None or item.get('record') is None:
        return _unknown(row, 'unknown_missing_original_atom_record',
            'This original roster identity has no saved target record; neither its physical mass nor another selected atom supplies its rho or a finite upper.')
    W.require(item.get('record_binding') is not None, 'A supplied real per-atom record needs its authenticated saved binding.')
    record = item['record']; source = slot['record']; family = source['target_family']
    identity = record.get('selected_atom_identity', record['stratum'].get('atom_identity'))
    W.require(record['sample_index'] == slot['sample_index'] and record['seed'] == source['seed'] and
        record['original_trigger_id'] == source['original_trigger_id'] and identity == atom['identity'] and
        all(record['stratum'][key] == family[key] for key in FAMILY_FIELDS) and
        record['proposal_draw']['free_vector'] == source['proposal_draw']['free_vector'] and
        record['logq_continuous'] == source['logq_continuous'] and
        record['clock_contract'] == source['clock_contract'] and record['onset_prior'] == source['onset_prior'] and
        record['onset_relative_ns'] == source['onset_relative_ns'] and
        record.get('first_interaction_onset_absolute_ns') == source.get('first_interaction_onset_absolute_ns'),
        'Each finite-sum term needs its exact original atom identity at this same continuous x/source/line/order/ADC clock; no selected-atom or old-q substitution.')
    row.update(sample_id=record['sample_id'], source_id=record['source_id'],
        original_record_kind=record['kind'], prepared_native_status=record['native_status'])
    factor, flags = record.get('physical_branch_density'), record.get('target_flags')
    if flags is not None and flags['is_physical_zero']:
        row.update(status='known_zero_original_atom_target', physical_zero_target_preserved=True)
        return row
    if factor is None or flags is None or not flags['is_known'] or not integral._finite(factor.get('log_density_per_emitted_photon')):
        return _unknown(row, 'unknown_original_atom_physical_target',
            'The saved original-identity rho_j is unavailable. No missing-target upper is inferred from p_j, another atom or a numerical categorical proposal.')
    logrho = factor['log_density_per_emitted_photon']; logq = source['logq_continuous']
    logw = logrho-math.log(width)-logq
    row['log_physical_branch_density'] = logrho
    if not integral._finite(logw):
        return _unknown(row, 'unknown_unrepresentable_target_over_continuous_q',
            'The positive log rho_j/onset_width/q_cont is not representable; retain the identity without assigning zero.')
    row['log_raw_target_over_q_continuous'] = logw
    evaluation = item.get('evaluation')
    if evaluation is None:
        response = selection = None
        row['native_status'] = 'unknown_missing_saved_evaluation'
    else:
        W.require(evaluation['sample_index'] == slot['sample_index'] and
            evaluation['sample_id'] == record['sample_id'] and evaluation['seed'] == source['seed'] and
            evaluation['source_record'] == item['record_binding'],
            'Keep the actual per-atom saved evaluation/record binding and original continuous index.')
        response, selection = evaluation.get('conditional_response'), evaluation.get('selection')
        row['native_status'] = evaluation['native_status']
    noise_design = {**design, 'noise_seeds': {slot['sample_index']: item.get('declared_noise_seed')}}
    contract = integral._conditioning(record, response, selection, noise_design)
    if contract is not None:
        W.require(contract['chain_response_identity']['chain']['original_atom_identity'] == atom['identity'],
            'Conditional ADC and pre evidence must belong to this original physical atom, not the guide reference or another roster row.')
        row['conditioning_sha256'] = W.digest(contract)
    if selection is not None:
        W.require(type(item.get('declared_noise_seed')) is int,
            'Saved selection must bind its explicitly declared atom-noise stream.')
    noise = integral._noise(selection, noise_design, slot['sample_index'])
    row['conditional_noise'] = noise
    pre = None if response is None else response.get('pre_evidence')
    if pre is None or pre['status'] != 'available_saved_pre_evidence':
        return _unknown(row, 'unknown_native_or_pre_evidence',
            'D_scaled is unavailable and is not a probability bounded by one; no finite joint upper is invented.')
    logd = pre['log_scaled_evidence']
    W.require(integral._finite(logd), 'Keep the saved finite D_scaled log, including linear underflow.')
    row['log_scaled_pre_evidence'] = logd; base = logw+logd
    if not integral._finite(base):
        return _unknown(row, 'unknown_unrepresentable_joint_atom_weight',
            'Positive rho_j/onset_width/q_cont times D_scaled is not representable in log space.')
    if response['status'] == 'completed':
        logp = response['log_probability']
        W.require(integral._finite(logp) and logp <= 0., 'Use this atom\'s same-target completed conditional ADC probability.')
        row['log_conditional_adc_probability'] = logp; term = base+logp
        if integral._finite(term):row['log_joint_numerator_term'] = term
        else:
            row.update(numerator_unknown=True, log_unknown_numerator_upper_term=base)
            row['unknown_reasons'].append('The positive numerator log is unrepresentable; retain only its known-weight times [0,1] completion upper.')
    else:
        row.update(numerator_unknown=True, log_unknown_numerator_upper_term=base)
        row['unknown_reasons'].append('Unresolved conditional ADC retains its same-atom known-weight times [0,1] completion upper.')
    m, k, u = noise['declared_draws'], noise['known_count_for_sum'], noise['unknown_count']
    if k:
        term = base+math.log(k)-math.log(m)
        if integral._finite(term):row['log_joint_selection_term'] = term
        else:
            row.update(selection_unknown=True, log_unknown_selection_upper_term=base)
            row['unknown_reasons'].append('Positive sampled selection is unrepresentable; retain its known-weight completion upper.')
    if u:
        row.update(selection_unknown=True, log_unknown_selection_upper_term=base if
            row['log_unknown_selection_upper_term'] is not None else base+math.log(u)-math.log(m))
        row['unknown_reasons'].append('Unknown/unattempted same-atom noise slots retain their original u/M completion envelope.')
    row['status'] = 'known_parts_with_unknown' if row['numerator_unknown'] or row['selection_unknown'] else 'computed_atom_terms'
    row['selection_zero_count_scope'] = 'K=0 is a finite sampled empty sum, not physical selection probability zero or convergence.'
    return row


def _slot(item, source_spec, prepared, design, width):
    record, roster = item['record'], item['roster']; index = record['sample_index']
    full_roster = roster.get('full_roster')
    W.require(item['source_record'] == source_spec['record'] and item['roster_binding'] == source_spec['atom_proposal'] and
        record['kind'] == integral.ATOM_PREPARED_KIND+'_sample' and
        record['sample_index'] == source_spec['sample_index'] and record['seed'] == prepared['seed'] == source_spec['seed'] and
        record['plan'] == prepared['plan'] and record['proposal_samples'] == prepared['proposal_samples'] and
        record['original_trigger_id'] == prepared['original_trigger_id'] and
        record['target_family'] == prepared['target_family'] and record['onset_prior'] == prepared['onset_prior'],
        'Retain every original continuous source record, full roster binding, index/seed/target family/onset and original N.')
    row = {'kind': SLOT_KIND, 'sample_index': index, 'sample_id': record['sample_id'], 'seed': record['seed'],
        'original_trigger_id': record['original_trigger_id'], 'source_id': record['source_id'],
        'source_record': deepcopy(item['source_record']),
        'roster_binding': deepcopy(item['roster_binding']), 'roster_sha256': roster.get('roster_sha256'),
        'roster_status': roster['status'], 'roster_complete': roster['roster_complete'],
        'target_family': deepcopy(record['target_family']), 'clock_contract': deepcopy(record['clock_contract']),
        'onset_prior': deepcopy(record['onset_prior']), 'onset_relative_ns': record['onset_relative_ns'],
        'first_interaction_onset_absolute_ns': record.get('first_interaction_onset_absolute_ns'),
        'proposal_draw': deepcopy(record['proposal_draw']), 'logq_continuous': record['logq_continuous'],
        'original_atom_count': len(full_roster or []), 'atom_rows': [], 'unknown_reasons': [],
        'log_joint_numerator_term': None, 'log_joint_selection_term': None,
        'log_unknown_numerator_upper_term': None, 'log_unknown_selection_upper_term': None,
        'numerator_unknown': False, 'selection_unknown': False,
        'numerator_unknown_bound_unavailable': False, 'selection_unknown_bound_unavailable': False,
        'all_atom_zero_evidence': deepcopy(roster.get('support_evidence')) if roster.get('known_zero_support') else None,
        'provided_atom_evidence': [{'atom_index': atom['atom_index'],
            'record_binding': deepcopy(atom.get('record_binding')),
            'evaluation_binding': None if atom.get('evaluation') is None else deepcopy(atom['evaluation'].get('evaluation_binding')),
            'declared_noise_seed': atom.get('declared_noise_seed')} for atom in item['atoms']]}
    if not integral._finite(record['logq_continuous']):
        row['unresolved_original_roster_entries'] = deepcopy(full_roster)
        return _unknown(row, 'unknown_continuous_proposal_density', 'No finite original continuous q is available; do not turn target-zero evidence into a known importance weight.')
    if roster['status'] == 'known_zero_cemetery' and roster.get('known_zero_support') is True and roster.get('zero_target_cemetery') is True:
        W.require(roster.get('support_evidence') is not None,
            'Only a saved authenticated all-atom zero proof, not a selected-atom zero, closes the complete slot.')
        row.update(status='known_zero_complete_atom_support', all_atom_zero_proof_preserved=True,
            atom_rows=[{**_base_atom({**item, 'sample_index': index}, atom, None),
                'status': 'known_zero_by_complete_atom_support_proof',
                'physical_zero_target_preserved': True} for atom in full_roster or []],
            known_zero_atom_count=len(full_roster or []))
        return row
    if roster['roster_complete'] is not True or not full_roster:
        row['unresolved_original_roster_entries'] = deepcopy(full_roster)
        return _unknown(row, 'unknown_incomplete_original_roster', 'No complete original physical roster exists. Preserve the slot and any saved evidence without subset normalization or fabricated atom contributions.')
    atoms = full_roster; identities = set()
    for ordinal, atom in enumerate(atoms):
        identity = atom['identity']; key = tuple(identity[name] for name in IDENTITY_FIELDS)
        W.require(atom['atom_index'] == ordinal and key not in identities and
            identity['incident_keV'] == record['target_family']['incident_keV'] and
            integral._finite(atom['conditional_atom_mass']) and atom['conditional_atom_mass'] >= 0.,
            'Keep the full ordered original atom counting identities, all zero physical masses and unchanged finite physical p_j.')
        identities.add(key)
    evidence = {}
    for atom in item['atoms']:
        ordinal = atom['atom_index']
        W.require(type(ordinal) is int and 0 <= ordinal < len(atoms) and ordinal not in evidence,
            'Per-atom evidence must map once to an existing original roster index; missing entries stay unknown.')
        evidence[ordinal] = atom
    atom_slot = {**item, 'sample_index': index}
    row['atom_rows'] = [_atom(atom_slot, atom, evidence.get(atom['atom_index']), design, width) for atom in atoms]
    for key in ('log_joint_numerator_term', 'log_joint_selection_term',
                'log_unknown_numerator_upper_term', 'log_unknown_selection_upper_term'):
        row[key] = integral._logsum([atom[key] for atom in row['atom_rows']])
    for key in ('numerator_unknown', 'selection_unknown', 'numerator_unknown_bound_unavailable', 'selection_unknown_bound_unavailable'):
        row[key] = any(atom[key] for atom in row['atom_rows'])
    row.update(status='known_parts_with_unknown' if row['numerator_unknown'] or row['selection_unknown'] else 'computed_complete_atom_sum',
        missing_atom_indices=[atom['atom_index'] for atom in atoms if atom['atom_index'] not in evidence or evidence[atom['atom_index']].get('record') is None],
        unknown_atom_indices=[atom['atom_index'] for atom in row['atom_rows'] if atom['numerator_unknown'] or atom['selection_unknown']],
        known_zero_atom_count=sum(atom['status'] == 'known_zero_original_atom_target' for atom in row['atom_rows']),
        original_physical_mass_sum=math.fsum(atom['conditional_atom_mass'] for atom in atoms),
        atom_average_applied=False, atom_proposal_division_applied=False)
    return row


def summarize(prepared_result, continuous_slots, *, selection_design):
    """Sum already admitted per-atom records/evaluations; no callback or I/O.

    prepared_result is the genuine complete-atom preparation whose continuous
    packet/rosters are retained. Each slot is {record, source_record: binding,
    roster: saved wrapper.result, roster_binding: binding, atoms: [...]}. Each
    atoms entry is {atom_index, record: true per-atom prepared doc or None,
    record_binding: binding or None, evaluation: saved evaluation or None,
    declared_noise_seed: uint64 or None}. Missing roster entries are retained
    as unbounded unknowns. Record.importance/q_atom and the old selected j are
    never used. The caller preserves the new result's own source binding.

    selection_design retains the existing common ADC/anchor/native/M keys plus
    atom_noise_policy='independent_per_atom' or
    'common_random_numbers_within_continuous_slot'. Noise seed reuse is allowed
    only within a slot under the latter policy, never across outer slots.
    """
    prepared = prepared_result; count = prepared['original_stratum_denominator']
    W.require(prepared['kind'] == integral.ATOM_PREPARED_KIND and type(count) is int and count > 0 and
        count == prepared['declared_draw_count'], 'Use a genuine complete-atom preparation and its unchanged original continuous N.')
    base = {'kind': KIND, 'scientific_status': 'numerically_unresolved',
        **{key: deepcopy(prepared[key]) for key in ('plan', 'declaration', 'model', 'proposal_samples',
            'original_trigger_id', 'target_family', 'atom_measure', 'onset_prior', 'measure_contract', 'seed')},
        'source_preparation_kind': prepared['kind'], 'selection_design': deepcopy(selection_design),
        'original_stratum_denominator': count, 'new_native': 0, 'new_noise': 0, 'new_adc_scores': 0,
        'scope': SCOPE, 'source_posterior_computed': False,
        'source_provenance': {key: deepcopy(prepared.get(key)) for key in ('fit_complete', 'saved_case_complete',
            'proposal_source_kind', 'reference_target_model', 'guidance_reference', 'mixture_model',
            'continuous_proposal_samples', 'saved_continuous_samples', 'atom_uniforms', 'atom_seed',
            'atom_guidance', 'saved_atom_preparation', 'input_bindings')},
        'old_categorical_draw_role': 'Original atom uniforms/selections/q_j are provenance only; none enters the complete finite sum.'}
    if prepared['status'] != 'prepared_complete_atom_samples':
        W.require(not continuous_slots and not prepared['records'], 'Do not manufacture continuous slots for an unavailable proposal.')
        return {**base, 'status': 'unavailable_prepared_proposal', 'retained_sample_count': 0,
            'rows': [], 'numerator': None, 'selection': None, 'conditional_diagnostic': None,
            'numerical_error': None, 'model_status': prepared.get('model_status')}
    _design(prepared, selection_design)
    W.require(len(continuous_slots) == len(prepared['records']) == prepared['retained_sample_count'] == count,
        'Supply every original continuous slot, including physical zeros and unknowns; never reduce N.')
    lo, hi = prepared['onset_prior']['support_ns']; width = hi-lo
    W.require(prepared['onset_prior']['kind'] == 'uniform_first_interaction_relative_to_original_trigger' and
        integral._finite(lo) and integral._finite(hi) and integral._finite(width) and width > 0.,
        'Use the same explicit finite uniform first-interaction onset density, not an inferred old pre-window prior.')
    rows = []; seed_owners = {}
    for index, (slot, spec) in enumerate(zip(continuous_slots, prepared['records'], strict=True)):
        W.require(slot['record']['sample_index'] == spec['sample_index'] == index, 'Keep the exact original continuous sample ordering.')
        within = set()
        for atom in slot['atoms']:
            seed = atom.get('declared_noise_seed')
            if seed is None:continue
            W.require(type(seed) is int and 0 <= seed < 2**64 and seed != prepared['seed'] and
                (seed not in seed_owners or seed_owners[seed] == index),
                'Declare uint64 conditional-noise streams independent of continuous sampling and other outer slots.')
            W.require(selection_design['atom_noise_policy'] != 'independent_per_atom' or seed not in within,
                'A repeated atom-noise seed within one outer slot requires the explicit common-random-numbers design.')
            seed_owners[seed] = index; within.add(seed)
        rows.append(_slot(slot, spec, prepared, selection_design, width))
    from gegi_candidate_latent_integral import summarize_terms
    numerator = integral._lane(rows, 'log_joint_numerator_term', 'log_unknown_numerator_upper_term',
        'numerator_unknown', 'numerator_unknown_bound_unavailable', count, summarize_terms)
    selection = integral._lane(rows, 'log_joint_selection_term', 'log_unknown_selection_upper_term',
        'selection_unknown', 'selection_unknown_bound_unavailable', count, summarize_terms)
    unknown = [row['sample_id'] for row in rows if row['numerator_unknown'] or row['selection_unknown']]
    ln, ls = numerator['known']['log_estimate'], selection['known']['log_estimate']
    ratio = None if ln is None or ls is None else ln-ls
    nu, su = numerator['log_known_plus_unknown_upper_estimate'], selection['log_known_plus_unknown_upper_estimate']
    diagnostic = {'status': 'unavailable_unknown_contributions' if unknown else
        'unavailable_nonpositive_known_selection_or_numerator' if ratio is None else 'available_finite_atom_marginal_estimate',
        'log_ratio': ratio if not unknown else None, 'log_ratio_known_part_diagnostic': ratio,
        'unknown_sample_ids': unknown, 'unknown_contributions_present': bool(unknown),
        'log_finite_completion_lower': None if ln is None or su is None else ln-su,
        'log_finite_completion_upper': None if nu is None or ls is None else nu-ls,
        'lower_is_zero': ln is None or not selection['completion_upper_available'],
        'upper_unbounded': ls is None or not numerator['completion_upper_available'],
        'scope': 'Ratio of the two original-N means after complete within-slot atom sums. Completion envelopes are finite-estimator accounting, not confidence intervals or source inference.'}
    error = paired.paired_log_moments([row['log_joint_numerator_term'] for row in rows],
        [row['log_joint_selection_term'] for row in rows], count=count, unknown_population_ids=unknown)
    error.update(proposal_count=count, independent_unit='One original continuous proposal slot and its entire declared per-atom conditional-noise design.',
        scope=error['scope']+' Atom terms are summed first. Within-slot atom/noise covariance is retained by the paired slot sum; neither atom count nor inner M increases outer N.')
    return {**base, 'status': 'numerically_unresolved_complete_atom_marginal_integral', 'rows': rows,
        'retained_sample_count': count, 'original_roster_atom_count': sum(row['original_atom_count'] for row in rows),
        'unknown_sample_ids': unknown, 'numerator': numerator, 'selection': selection,
        'conditional_diagnostic': diagnostic, 'numerical_error': error,
        'arithmetic_helpers': {'slot_logsum': 'gegi_photon_chain_integral._logsum',
            'conditioning_and_noise': 'gegi_photon_chain_integral._conditioning/_noise',
            'original_N_mean': 'gegi_candidate_latent_integral.summarize_terms',
            'paired_moments': 'gegi_paired_log_moments.paired_log_moments'},
        'estimator': 'Nhat=mean_original_N(sum_all_original_j[rho_j/onset_width/q_cont * same_j_D_scaled * conditional_ADC_j]); Shat=mean_original_N(sum_all_original_j[rho_j/onset_width/q_cont * same_j_D_scaled * K_j/M]). No q_atom, extra p_j, atom-count division, self-normalization or per-atom ratio averaging.'}
