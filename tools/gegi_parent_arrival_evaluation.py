"""Finite complete-parent measure with a declared uniform arrival-time prior.

Proposal fitting, onset draws and ADC/noise evaluation are separate explicit
stages. The original conditioning frames never follow the arrival prior. One
complete source parent is conditioned to occur in [lo, hi]; this is not a
Poisson activity, multiple-arrival, acquisition or physical-event product model.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import numpy as np

import gegi_empirical_parent_history as empirical
import gegi_parent_history_evaluation as fixed
import scenario_workflow as W

KIND = 'gegi_finite_parent_arrival_evaluation_v1'
MEASUREMENT_KIND = 'gegi_all_pre_codes_uniform_parent_arrival_adc_target_v1'
SCOPE = ('One complete source parent conditional on a declared finite uniform arrival-time interval, '
    'under an independently declared finite parent library. All correlated internal emissions and '
    'positive parent masses are retained. The original pre-frame partition/flat residual two-pole '
    'coordinates remain fixed while the whole parent enters pre and full means. This is not a '
    'Poisson arrival/activity/pileup or whole-acquisition model, a continuous exact source law, '
    'physical-event independence, source accuracy or coverage. The finite parent roster is the '
    'declared model, not another Monte Carlo precision sample. Onset Monte Carlo, conditional '
    'selection-noise error and deterministic quadrature diagnostics are distinguished.')


def _sources():
    return {**fixed._sources(), 'tools/' + Path(__file__).name: W.sha(__file__),
        'tools/gegi_parent_onset_proposal.py': W.sha(Path(__file__).with_name('gegi_parent_onset_proposal.py'))}


def _new(path, value):
    fixed._new(path, value)


def _read(item):
    return W.read(fixed._bound(item))


def _zero_reuse(reference, reference_binding, result_binding, zero):
    """Prove the saved zero response/factors are independent of arrival time."""
    if result_binding is None:
        return None
    result = _read(result_binding)
    W.require(zero['count'] > 0 and result['kind'] == fixed.KIND + '_result' and
        result['plan'] == reference_binding and result['common_target'] == reference['common_target'] and
        result['library'] == reference['library'] and result['archive'] == reference['archive'] and
        result['original_trigger_id'] == reference['original_trigger_id'] and
        result['selected_original_trigger_ids'] == reference['selected_original_trigger_ids'],
        'Explicit zero reuse requires the exact original library, ADC/clock, native identity, pre coordinates and fixed plan.')
    matches = [row for row in result['rows'] if row['atom_id'] == 'zero_input_aggregate']
    W.require(len(matches) == 1 and matches[0]['parent_ids'] == zero['parent_ids'] and
        matches[0]['prior_count'] == zero['count'], 'Keep every original positive-mass zero parent when reusing its response.')
    row = matches[0]; response = _read(row['response']); numerator = _read(row['numerator']); selected = _read(row['selection'])
    mean = np.asarray(response['mean_V'], dtype=float)
    W.require(response['response']['status'] == 'available_zero_input_response' and
        response['response']['zero_input'] is True and response['response']['native_groups'] == 0 and
        response['response']['identity']['source_library_binding'] == reference['library'] and
        list(mean.shape) == reference['common_target']['observation']['full_shape'] and np.all(mean == 0.) and
        numerator['bindings']['plan'] == selected['bindings']['plan'] == reference_binding and
        numerator['response']['conditioning'] == selected['draw_receipt']['conditioning'],
        'Only an authenticated identically zero whole-parent response with the same complete conditioning target can be reused.')
    fixed._bound(selected['draws'])
    return {'result': result_binding, 'row': deepcopy(row), 'selection_noise_seed': selected['noise_seed'],
        'selection_noise_draws': selected['declared_draws'],
        'proof': 'All original zero-parent IDs and positive mass retained; complete sampled response is identically zero, so every arrival time has exactly these same D/I/S and original noise estimator. No different-onset nonzero factor is reused.'}


def prepare(output, fixed_plan_binding, *, onset_prior_bounds_ns, onset_samples_per_parent,
            onset_seed, draws_per_arrival, noise_seed_base, zero_reuse_result=None,
            batch_size=32, proposal_config=None):
    """Declare only; no proposal fit, time draw, response, score or noise call."""
    output = Path(output).resolve(); reference_path = fixed._bound(fixed_plan_binding)
    W.require(output.is_relative_to(W.ROOT / '.local') and not (output / 'plan.json').exists() and
        output != reference_path.parent, 'Use a fresh arrival target root and preserve every fixed-onset result.')
    _, reference, measure, observed, codes, times, _ = fixed._open(reference_path.parent)
    bounds = list(onset_prior_bounds_ns)
    W.require(len(bounds) == 2 and all(empirical._finite(value) for value in bounds) and bounds[0] < bounds[1] and
        type(onset_samples_per_parent) is int and onset_samples_per_parent > 0 and
        type(draws_per_arrival) is int and draws_per_arrival > 0 and type(batch_size) is int and batch_size > 0 and
        all(type(value) is int and 0 <= value < 2**64 for value in (onset_seed, noise_seed_base)),
        'Declare the finite uniform prior, fixed positive onset/noise sample counts and original uint64 seeds.')
    nonzero = [parent for parent in measure['parents'] if parent['deposition_status'] == 'nonzero_deposit']
    zero = measure['zero_aggregate']; m = onset_samples_per_parent
    reuse = _zero_reuse(reference, fixed_plan_binding, zero_reuse_result, zero)
    W.require(not (zero['count'] and (reference_path.parent / 'result.json').exists() and reuse is None),
        'Bind the saved same-target zero result explicitly; completed fixed-onset zero factors/noise must not be silently recomputed.')
    number = len(nonzero) * m + int(zero['count'] > 0 and reuse is None)
    W.require(onset_seed + max(0, len(nonzero) - 1) < 2**64 and noise_seed_base + max(0, number - 1) < 2**64,
        'Every original parent/arrival row needs its declared valid stream.')
    onset_seeds = [onset_seed + ordinal for ordinal in range(len(nonzero))]
    noise_seeds = [noise_seed_base + ordinal for ordinal in range(number)]
    W.require(not set(onset_seeds).intersection(noise_seeds) and
        (reuse is None or reuse['selection_noise_seed'] not in set(onset_seeds + noise_seeds)),
        'Keep newly declared onset/noise streams distinct from each other and the explicitly reused zero-noise estimator.')
    arrival = {'kind': 'uniform_finite_onset_ns', 'bounds_ns': bounds,
        'log_density': -math.log(bounds[1] - bounds[0]), 'clock': 'relative_to_original_trigger_ns',
        'normalization': 'Conditional on exactly one source parent in this declared finite interval; no activity or Poisson arrival law.'}
    target = deepcopy(reference['common_target']); target['kind'] = MEASUREMENT_KIND
    target['onset_measure'] = arrival
    plan = {'kind': KIND, 'measurement_kind': MEASUREMENT_KIND, 'fixed_plan': fixed_plan_binding,
        'original_trigger_id': reference['original_trigger_id'],
        'selected_original_trigger_ids': reference['selected_original_trigger_ids'],
        'source_mm': reference['source_mm'], 'library': reference['library'], 'archive': reference['archive'],
        'observed': reference['observed'], 'common_target': target, 'common_target_sha256': W.digest(target),
        'native_response_identity': reference['native_response_identity'], 'native_channels': reference['native_channels'],
        'selection_event': reference['selection_event'], 'conditioning_frame_definition':
            deepcopy(reference['common_target']['conditioning_frame_definition']),
        'arrival_prior': arrival, 'initial_parent_count': measure['initial_parent_count'],
        'nonzero_parent_ids': [parent['parent_id'] for parent in nonzero],
        'onset_samples_per_parent': m, 'onset_seed': onset_seed, 'parent_onset_seeds': onset_seeds,
        'proposal_config': deepcopy(proposal_config), 'zero_aggregate': deepcopy(zero), 'zero_reuse': reuse,
        'zero_new_onset_from_trigger_ns': reference['onset_measure']['onset_from_trigger_ns'],
        'noise': {'draws_per_arrival': draws_per_arrival, 'noise_seed_base': noise_seed_base,
            'row_noise_seeds': noise_seeds, 'batch_size': batch_size},
        'input_bindings': [fixed_plan_binding, *reference['input_bindings'], *([zero_reuse_result] if reuse else [])],
        'source_sha256': _sources(), 'new_transport': 0, 'new_native': 0,
        'new_proposal_fits': 0, 'new_onset_draws': 0, 'new_noise': 0, 'new_scores': 0, 'scope': SCOPE}
    output.mkdir(parents=True, exist_ok=True); _new(output / 'plan.json', plan)
    return {'kind': KIND, 'status': 'prepared_uniform_parent_arrival_target', 'plan': fixed._binding(output / 'plan.json'),
        'original_trigger_id': plan['original_trigger_id'], 'selected_original_trigger_ids': plan['selected_original_trigger_ids'],
        'source_mm': plan['source_mm'], 'arrival_prior': arrival, 'nonzero_parents': len(nonzero),
        'declared_onset_rows': len(nonzero) * m, 'zero_reuse': reuse is not None,
        'new_native': 0, 'new_noise': 0, 'new_scores': 0}


def _open(output):
    import gegi_parent_history_response as response
    import gegi_parent_onset_proposal as proposal
    output = Path(output).resolve(); plan = W.read(output / 'plan.json')
    W.require(plan['kind'] == KIND and plan['measurement_kind'] == MEASUREMENT_KIND and
        plan['source_sha256'] == _sources() and W.digest(plan['common_target']) == plan['common_target_sha256'],
        'Retain the frozen new arrival prior, measurement target and producers.')
    for item in plan['input_bindings']:
        fixed._bound(item)
    _, reference, measure, observed, codes, times, _ = fixed._open(fixed._bound(plan['fixed_plan']).parent)
    W.require(plan['conditioning_frame_definition'] == reference['common_target']['conditioning_frame_definition'] and
        plan['library'] == reference['library'], 'Arrival prior bounds must never redefine the original pre frames or parent library.')
    return output, plan, measure, observed, codes, times, response, proposal


def fit_proposals(output):
    """Explicit deterministic q fit stage, then fixed-count saved onset draws."""
    output, plan, measure, observed, codes, times, response, proposal = _open(output)
    if (output / 'draw-plan.json').exists():
        saved_plan = W.read(output / 'draw-plan.json')
        W.require(saved_plan['plan'] == fixed._binding(output / 'plan.json'), 'Saved onset draws belong to another declared target.')
        return saved_plan
    parents = {parent['parent_id']: parent for parent in measure['parents']}
    plan_binding = fixed._binding(output / 'plan.json'); models, draws, rows = [], [], []
    observation = plan['common_target']['observation']; folder = output / 'proposals'; folder.mkdir(exist_ok=True)
    with response.ParentResponseReader(W.ROOT, plan['library'], plan['native_response_identity'], plan['native_channels']) as reader:
        for ordinal, pid in enumerate(plan['nonzero_parent_ids']):
            parent = parents[pid]; model_path = folder / ('parent-' + str(pid) + '.json')
            basis = {'plan': plan_binding, 'parent_id': pid, 'source_library_binding': plan['library']}
            if model_path.exists():
                saved = W.read(model_path); W.require(saved['bindings'] == basis, 'Saved onset q belongs to another complete parent.')
                model = saved['model']
            else:
                checkpoint_path = folder / ('parent-' + str(pid) + '-progress.json')
                model = proposal.fit(reader, parent, codes * fixed.adc_window.digital._LSB_V, times,
                    trigger_time_ns=observed['trigger_time_ns'], onset_prior_bounds_ns=plan['arrival_prior']['bounds_ns'],
                    observation_identity=observation, config=plan['proposal_config'],
                    checkpoint=lambda state: W.write(checkpoint_path, {'bindings': basis, 'state': state}))
                _new(model_path, {'bindings': basis, 'model': model})
            proposal.validate(model)
            W.require(model['prior']['bounds_ns'] == plan['arrival_prior']['bounds_ns'] and
                model['prior']['log_density'] == plan['arrival_prior']['log_density'],
                'Guidance must preserve the originally declared uniform prior and complete finite support.')
            model_binding = fixed._binding(model_path); models.append(model_binding)
            draw_path = folder / ('parent-' + str(pid) + '-draws.json')
            if draw_path.exists():
                saved_draw = W.read(draw_path)
                W.require(saved_draw['bindings'] == basis and saved_draw['proposal'] == model_binding, 'Saved onset draws belong to another frozen q.')
                sample = saved_draw['sample']
            else:
                sample = proposal.sample(model, count=plan['onset_samples_per_parent'], seed=plan['parent_onset_seeds'][ordinal])
                _new(draw_path, {'bindings': basis, 'proposal': model_binding, 'sample': sample})
            W.require(sample['count'] == plan['onset_samples_per_parent'] and sample['seed'] == plan['parent_onset_seeds'][ordinal],
                'Preserve the originally declared onset count/seed; no tail-driven sample enlargement.')
            draws.append(fixed._binding(draw_path))
            for point in sample['draws']:
                t = point['onset_from_trigger_ns']
                W.require(point['log_prior'] == proposal.log_prior(model, t) and point['log_q'] == proposal.log_q(model, t) and
                    empirical._finite(point['log_prior_minus_log_q']) and
                    point['log_prior_minus_log_q'] == point['log_prior'] - point['log_q'],
                    'Keep normalized full-support p/q for every saved onset.')
                rows.append({'row_id': 'parent:' + str(pid) + ':arrival:' + str(point['ordinal']), 'row_ordinal': len(rows),
                    'parent_id': pid, 'atom_id': 'parent:' + str(pid), 'prior_count': 1,
                    'initial_parent_count': plan['initial_parent_count'], 'log_prior_mass': -math.log(plan['initial_parent_count']),
                    'onset_from_trigger_ns': t, 'onset_absolute_ns': observed['trigger_time_ns'] + t,
                    'onset_draw_ordinal': point['ordinal'], 'onset_draw_count': sample['count'],
                    'log_p_minus_log_q': point['log_prior_minus_log_q'], 'proposal': model_binding,
                    'sample': fixed._binding(draw_path), 'noise_seed': plan['noise']['row_noise_seeds'][len(rows)],
                    'zero_time_integral': False})
    if plan['zero_aggregate']['count']:
        zero = plan['zero_aggregate']; t = plan['zero_new_onset_from_trigger_ns']
        rows.append({'row_id': 'zero_input_aggregate', 'row_ordinal': len(rows), 'atom_id': 'zero_input_aggregate',
            'parent_id': None, 'prior_count': zero['count'], 'initial_parent_count': plan['initial_parent_count'],
            'log_prior_mass': zero['log_prior_mass'], 'onset_from_trigger_ns': t,
            'onset_absolute_ns': observed['trigger_time_ns'] + t, 'onset_draw_count': 1,
            'log_p_minus_log_q': 0., 'zero_time_integral': True,
            'noise_seed': plan['zero_reuse']['selection_noise_seed'] if plan['zero_reuse'] else plan['noise']['row_noise_seeds'][len(rows)]})
    value = {'kind': KIND + '_draw_plan', 'plan': plan_binding, 'arrival_prior': plan['arrival_prior'],
        'proposal_models': models, 'onset_draw_bindings': draws, 'rows': rows,
        'new_native': 0, 'scope': 'All normalized per-parent q models frozen before their fixed-seed/count onset samples; no exact ADC score/noise used to select samples.'}
    _new(output / 'draw-plan.json', value)
    return value


def evaluate(output):
    """Evaluate each new onset once; checkpoint shared paired numerator/selection."""
    output, plan, measure, observed, codes, times, module, _ = _open(output)
    draw_binding = fixed._binding(output / 'draw-plan.json'); draw_plan = _read(draw_binding)
    plan_binding = fixed._binding(output / 'plan.json')
    W.require(draw_plan['plan'] == plan_binding, 'Use onset samples from the frozen declared arrival target.')
    if (output / 'evaluation.json').exists():
        return combine(output)
    parents = {parent['parent_id']: parent for parent in measure['parents']}
    selector = fixed.ConditionalSelector(observed['context'], plan['native_channels']); results = []
    with module.ParentResponseReader(W.ROOT, plan['library'], plan['native_response_identity'], plan['native_channels']) as reader:
        for row in draw_plan['rows']:
            if row['zero_time_integral'] and plan['zero_reuse']:
                old = plan['zero_reuse']['row']
                results.append({**deepcopy(row), **{key: old[key] for key in ('response', 'numerator', 'selection')},
                                'exact_saved_zero_reuse': True})
                continue
            atom = deepcopy(plan['zero_aggregate'] if row['zero_time_integral'] else parents[row['parent_id']])
            atom['atom_id'] = row['atom_id']
            directory = output / 'arrivals' / str(row['row_ordinal']); directory.mkdir(parents=True, exist_ok=True)
            basis = {'plan': plan_binding, 'draw_plan': draw_binding, 'row_id': row['row_id'],
                'onset_from_trigger_ns': row['onset_from_trigger_ns'], 'prior_count': row['prior_count'],
                'initial_parent_count': row['initial_parent_count']}
            response_path = directory / 'response.json'
            if response_path.exists():
                saved = W.read(response_path); W.require(saved['bindings'] == basis, 'Saved arrival response belongs to another onset.')
                receipt = saved['response']; mean = None if saved['mean_V'] is None else np.asarray(saved['mean_V'], dtype=float)
            else:
                receipt, mean = reader.sample(atom, times, trigger_time_ns=observed['trigger_time_ns'], parent_onset_absolute_ns=row['onset_absolute_ns'])
                _new(response_path, {'kind': KIND + '_response_checkpoint', 'bindings': basis,
                    'response': receipt, 'mean_V': None if mean is None else np.asarray(mean).tolist()})
            context = module.ParentHistoryContext(receipt, mean, observed['context'],
                onset_support_ns=plan['conditioning_frame_definition']['onset_support_ns'])
            _, n_binding = fixed._numerator(directory, basis, context, module)
            noise = {'draws_per_atom': plan['noise']['draws_per_arrival'], 'batch_size': plan['noise']['batch_size'],
                     'atom_noise_seeds': plan['noise']['row_noise_seeds']}
            _, s_binding = fixed._selector(directory, basis, context, selector, plan['selection_event']['anchor_index'], noise, row['row_ordinal'])
            results.append({**deepcopy(row), 'response': fixed._binding(response_path), 'numerator': n_binding,
                            'selection': s_binding, 'exact_saved_zero_reuse': False})
    _new(output / 'evaluation.json', {'kind': KIND + '_paired_factors', 'plan': plan_binding,
        'draw_plan': draw_binding, 'rows': results})
    return combine(output)


def _logsum(values):
    return fixed._logsum(values)


def _errors(rows, logn, logs):
    base = {'status': 'unavailable', 'first_order_log_ratio_mcse': None,
        'scope': 'Paired onset/selection-noise Monte Carlo conditional on the fixed complete-parent library and saved D/I quadrature values; no parent-library physics precision or coverage.'}
    if logn is None or logs is None:
        return {**base, 'reason': 'Combined positive known numerator and selection masses are required.'}
    groups, seen_noise, noise_terms, zero_noise, boundaries = {}, set(), [], [], []
    noise_available = True
    for row in rows:
        selected = row['selection_value']; m, k = selected['declared_draws'], selected['selected_count']
        seed = selected['noise_seed']
        if seed in seen_noise:
            return {**base, 'reason': 'Repeated selection-noise streams require covariance not supplied by this paired-row estimator.'}
        seen_noise.add(seed)
        logbase = row['log_unaveraged_parent_pre_weight']
        x = (math.exp(row['log_unaveraged_known_numerator'] - logn) if row['log_unaveraged_known_numerator'] is not None else 0.) - (
             math.exp(row['log_unaveraged_known_selection'] - logs) if row['log_unaveraged_known_selection'] is not None else 0.)
        conditional = 0.
        if logbase is not None and selected['evaluated_draws']:
            if m < 2:
                noise_available = False
            elif 0 < k < m:
                conditional = math.exp(2 * (logbase - logs)) * (k / m) * (1 - k / m) / (m - 1)
            else:
                boundaries.append(row['row_id'])
        if row['zero_time_integral']:
            zero_noise.append(conditional)
        else:
            groups.setdefault(row['parent_id'], []).append((x, conditional, row['onset_draw_count']))
    onset_total = []
    for pid, values in groups.items():
        m = values[0][2]
        if m < 2 or len(values) != m or any(value[2] != m for value in values):
            return {**base, 'reason': 'Every nonzero parent needs its complete fixed M>=2 paired onset rows.'}
        mean = math.fsum(value[0] for value in values) / m
        onset_total.append(math.fsum((value[0] - mean) ** 2 for value in values) / (m * (m - 1)))
        noise_terms.append(math.fsum(value[1] for value in values) / (m * m))
    if not noise_available:
        return {**base, 'reason': 'K<2 prevents the conditional-noise variance and any reused zero-noise contribution from being estimated.'}
    paired = math.fsum(onset_total); noise = math.fsum(noise_terms + zero_noise)
    total = paired + math.fsum(zero_noise)
    onset_signed = paired - math.fsum(noise_terms)
    return {**base, 'status': 'available_paired_first_order_known_part', 'first_order_log_ratio_mcse': math.sqrt(total),
        'paired_total_variance_estimate': total, 'conditional_noise_variance_estimate': noise,
        'conditional_noise_mcse': math.sqrt(noise), 'onset_variance_estimate_unclipped': onset_signed,
        'onset_noise_separation_status': 'signed_finite_sample_difference_nonnegative' if onset_signed >= 0 else 'unavailable_negative_signed_finite_sample_difference',
        'zero_aggregate_noise_variance': math.fsum(zero_noise), 'boundary_frequency_rows': boundaries,
        'method': 'For each fixed parent x_r=pi*(p/q)*D*(I/Nhat-Shat/Zhat), estimate samplevar(x)/M on paired onset rows. Conditional noise is sum Var_noise(x_r)/M^2. Add exact-time zero aggregate noise separately. Total-minus-noise is retained signed, never clipped into a claimed physical variance.'}


def combine(output):
    """Saved paired arithmetic only; no proposal, response, score or noise call."""
    output = Path(output).resolve(); plan = W.read(output / 'plan.json'); plan_binding = fixed._binding(output / 'plan.json')
    if (output / 'result.json').exists():
        result = W.read(output / 'result.json'); W.require(result['plan'] == plan_binding, 'Saved arrival result belongs to another plan.')
        return result
    evaluated = W.read(output / 'evaluation.json')
    W.require(evaluated['plan'] == plan_binding and plan['source_sha256'] == _sources(), 'Keep the frozen paired arrival target and arithmetic producer.')
    totals = {name: {'known': [], 'upper': [], 'unknown': [], 'unavailable': 0} for name in ('numerator', 'selection')}
    rows, noise_draws, reused_noise, scores = [], 0, 0, 0
    for row in evaluated['rows']:
        n, s = _read(row['numerator']), _read(row['selection']); evidence = n['pre_evidence']
        d = evidence.get('log_scaled_evidence') if evidence['status'] == 'available_saved_pre_evidence' else None
        i = n['response'].get('log_probability') if n['response']['status'] == 'completed' else None
        k, u, count = s['selected_count'], s['unknown_count'], s['declared_draws']
        logprior = row['log_prior_mass'] + row['log_p_minus_log_q']
        logbase = logprior + d if d is not None else None
        averaging = math.log(row['onset_draw_count']); unknown_prior = math.exp(logprior - averaging)
        for name in ('numerator', 'selection'):
            side = totals[name]
            if d is None:
                side['unknown'].append(unknown_prior); side['unavailable'] += 1
            elif name == 'numerator':
                if i is not None:
                    side['known'].append(logbase + i - averaging)
                else:
                    side['upper'].append(logbase - averaging); side['unknown'].append(unknown_prior)
            else:
                if k:
                    side['known'].append(logbase + math.log(k / count) - averaging)
                if u:
                    side['upper'].append(logbase + math.log(u / count) - averaging); side['unknown'].append(unknown_prior)
        rows.append({**row, 'pre_evidence': evidence, 'log_unaveraged_parent_pre_weight': logbase,
            'log_unaveraged_known_numerator': logbase + i if logbase is not None and i is not None else None,
            'log_unaveraged_known_selection': logbase + math.log(k / count) if logbase is not None and k else None,
            'selection_value': s})
        if row['exact_saved_zero_reuse']:
            reused_noise += s['evaluated_draws']
        else:
            noise_draws += s['evaluated_draws']; scores += i is not None
    summary = {}
    for name, side in totals.items():
        summary[name] = {'log_known_weighted_sum': _logsum(side['known']),
            'log_finite_unknown_upper_weighted_sum': _logsum(side['upper']),
            'log_known_plus_unknown_upper_weighted_sum': None if side['unavailable'] else _logsum(side['known'] + side['upper']),
            'unknown_arrival_row_count': len(side['unknown']), 'unknown_D_unavailable_rows': side['unavailable'],
            'unknown_prior_mass_importance_mc_estimate': math.fsum(side['unknown']),
            'unknown_mass_scope': 'Importance estimate over the declared onset prior; finite estimates may exceed one and are not calibrated probability bounds.'}
    n, s = summary['numerator'], summary['selection']; ln, ls = n['log_known_weighted_sum'], s['log_known_weighted_sum']
    unknown = bool(n['unknown_arrival_row_count'] or s['unknown_arrival_row_count'])
    summary['conditional_diagnostic'] = {'log_conditional_estimate': ln - ls if ln is not None and ls is not None else None,
        'unknown_contributions_present': unknown,
        'formula': 'sum_parent pi/M sum_arrival (p/q) D I / sum_parent pi/M sum_arrival (p/q) D S; zero response has an exact single time integral.'}
    error = _errors(rows, ln, ls)
    public_rows = [{key: value for key, value in row.items() if key != 'selection_value'} for row in rows]
    result = {'kind': KIND + '_result', 'status': 'unavailable_positive_known_mass' if ln is None or ls is None else
        'computed_known_part_with_unknown' if unknown else 'computed_uniform_arrival_parent_target',
        'measurement_kind': MEASUREMENT_KIND, 'plan': plan_binding, 'draw_plan': evaluated['draw_plan'],
        'fixed_plan': plan['fixed_plan'], 'library': plan['library'], 'archive': plan['archive'],
        'original_trigger_id': plan['original_trigger_id'], 'selected_original_trigger_ids': plan['selected_original_trigger_ids'],
        'uncovered_original_trigger_ids': [tid for tid in plan['selected_original_trigger_ids'] if tid != plan['original_trigger_id']],
        'source_mm': plan['source_mm'], 'common_target': plan['common_target'], 'common_target_sha256': plan['common_target_sha256'],
        'arrival_prior': plan['arrival_prior'], 'conditioning_frame_definition': plan['conditioning_frame_definition'],
        'initial_parent_count': plan['initial_parent_count'], 'rows': public_rows, 'summary': summary,
        'numerical_error': error, 'zero_reuse': plan['zero_reuse'],
        'input_bindings': [plan_binding, evaluated['draw_plan'], fixed._binding(output / 'evaluation.json'), *plan['input_bindings']],
        'source_sha256': plan['source_sha256'], 'new_transport': 0, 'new_native': 0,
        'new_noise': noise_draws, 'reused_zero_noise_draws': reused_noise, 'new_scores': scores,
        'new_onset_draws': sum(not row['zero_time_integral'] for row in public_rows), 'scope': SCOPE}
    _new(output / 'result.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'fit-proposals', 'evaluate', 'combine'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--fixed-plan-ref'); parser.add_argument('--fixed-plan-sha256')
    parser.add_argument('--onset-prior-bounds-ns', type=float, nargs=2)
    parser.add_argument('--onset-samples-per-parent', type=int); parser.add_argument('--onset-seed', type=int)
    parser.add_argument('--draws-per-arrival', type=int); parser.add_argument('--noise-seed-base', type=int)
    parser.add_argument('--zero-reuse-result-ref'); parser.add_argument('--zero-reuse-result-sha256')
    parser.add_argument('--batch-size', type=int, default=32)
    args = parser.parse_args()
    if args.stage == 'prepare':
        zero = None if args.zero_reuse_result_ref is None else {'ref': args.zero_reuse_result_ref, 'sha256': args.zero_reuse_result_sha256}
        value = prepare(args.output, {'ref': args.fixed_plan_ref, 'sha256': args.fixed_plan_sha256},
            onset_prior_bounds_ns=args.onset_prior_bounds_ns, onset_samples_per_parent=args.onset_samples_per_parent,
            onset_seed=args.onset_seed, draws_per_arrival=args.draws_per_arrival, noise_seed_base=args.noise_seed_base,
            zero_reuse_result=zero, batch_size=args.batch_size)
    else:
        value = {'fit-proposals': fit_proposals, 'evaluate': evaluate, 'combine': combine}[args.stage](args.output)
    print(json.dumps({key: value[key] for key in ('kind', 'status', 'original_trigger_id', 'source_mm', 'new_native', 'new_noise', 'new_scores') if key in value}, allow_nan=False))


if __name__ == '__main__':
    main()
