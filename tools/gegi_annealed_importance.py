"""Fixed-schedule AIS over one complete normalized source-stratum q(z,a).

Reference: Neal, Annealed Importance Sampling, physics/9803008v2, section 2,
https://arxiv.org/abs/physics/9803008 . Each beta increment is weighted at the
OLD state before applying the new-beta invariant transition (equations 10/16).

Callbacks own the scientific target and durable exact-evaluation cache. This
module owns only declared PCG64 path streams, AIS/MH arithmetic and checkpoints;
it never starts native work, samples readout noise or changes a physical model.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np

KIND = 'gegi_fixed_schedule_annealed_importance_path_v1'
CONFIG_KIND = 'gegi_fixed_schedule_annealed_importance_configuration_v1'
SCOPE = ('Numerical AIS normalization estimate from independent declared paths, '
    'not independent chain states. ESS/MCSE describe numerical path weights only; '
    'they do not establish convergence, physical-event independence, source '
    'accuracy or calibrated uncertainty. Unknown paths keep the formal estimate unavailable.')


def _json(value):
    if isinstance(value, np.ndarray):
        return _json(value.tolist())
    if isinstance(value, np.generic):
        return _json(value.item())
    if isinstance(value, dict):
        return {key: _json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json(item) for item in value]
    return value


def _encoded(value):
    return json.dumps(_json(value), sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def checked_config(config):
    """Freeze strictly increasing betas and state-independent Gaussian kernels.

    Required: betas, moves_per_temperature (integer or K integers), and
    q_refresh_probability in (0,1). Supply exactly one fixed d-by-d
    random_walk_covariance or K random_walk_covariances for K positive betas.
    There is no adaptation from a current path, target value or acceptance rate.
    """
    canonical = deepcopy(config) if config.get('kind') == CONFIG_KIND else None
    if canonical is not None:
        config = {key: canonical[key] for key in ('betas', 'moves_per_temperature',
                  'q_refresh_probability', 'random_walk_covariances')}
    required = {'betas', 'moves_per_temperature', 'q_refresh_probability'}
    cov_keys = set(config) & {'random_walk_covariance', 'random_walk_covariances'}
    if set(config)-required-cov_keys or not required <= set(config) or len(cov_keys) != 1:
        raise ValueError('Declare only the fixed beta/move mixture and exactly one covariance schedule.')
    betas = np.asarray(config['betas'], dtype=float)
    if (betas.ndim != 1 or len(betas) < 2 or not np.isfinite(betas).all()
            or betas[0] != 0. or betas[-1] != 1. or np.any(np.diff(betas) <= 0.)):
        raise ValueError('Predeclare a finite strict 0=beta0<...<betaK=1 schedule.')
    count = len(betas)-1
    moves = config['moves_per_temperature']
    moves = [moves]*count if type(moves) is int else moves
    if not isinstance(moves, (tuple, list)) or len(moves) != count or any(type(n) is not int or n < 0 for n in moves):
        raise ValueError('Declare a nonnegative fixed MH move count for each positive temperature.')
    probability = config['q_refresh_probability']
    if type(probability) not in (int, float) or not math.isfinite(probability) or not 0. < probability < 1.:
        raise ValueError('Declare strictly positive state-independent probabilities for both move types.')
    values = (config['random_walk_covariances'] if 'random_walk_covariances' in config
              else [config['random_walk_covariance']]*count)
    if len(values) != count:
        raise ValueError('Keep one fixed covariance per positive temperature.')
    matrices = []; dimension = None
    for value in values:
        matrix = np.asarray(value, dtype=float)
        if (matrix.ndim != 2 or not len(matrix) or matrix.shape[0] != matrix.shape[1]
                or not np.isfinite(matrix).all() or not np.array_equal(matrix, matrix.T)):
            raise ValueError('Declare a finite symmetric fixed continuous random-walk covariance.')
        np.linalg.cholesky(matrix)
        if dimension is not None and matrix.shape[0] != dimension:
            raise ValueError('Keep the same continuous coordinates through the fixed covariance schedule.')
        dimension = matrix.shape[0]; matrices.append(matrix.tolist())
    result = {'kind': CONFIG_KIND, 'betas': betas.tolist(), 'moves_per_temperature': list(moves),
        'q_refresh_probability': float(probability), 'random_walk_covariances': matrices,
        'continuous_dimension': dimension,
        'weight_update_order': 'old-state beta increment, then new-beta invariant MH',
        'proposal_scope': 'Complete normalized joint q; state-independent refresh/RW mixture; no adaptation.'}
    if canonical is not None and canonical != result:
        raise ValueError('A saved canonical AIS configuration changed its fixed kernel declaration.')
    return result


def _state(value, dimension, stratum_id):
    result = _json(deepcopy(value))
    continuous = np.asarray(result.get('continuous'), dtype=float)
    if (continuous.shape != (dimension,) or not np.isfinite(continuous).all()
            or 'atomic_identity' not in result or result.get('stratum_id') != stratum_id):
        raise ValueError('Keep finite declared continuous coordinates, fixed stratum and explicit local atomic identity.')
    _encoded(result)
    result['continuous'] = continuous.tolist()
    return result


def _evaluation(value):
    """None is never silently interpreted as zero or negative infinity."""
    result = _json(deepcopy(value))
    status = result.get('status')
    if status not in ('known', 'physical_zero', 'unknown'):
        raise ValueError('Exact evaluation must explicitly distinguish known, physical_zero and unknown.')
    for name in ('logF', 'logq'):
        number = result.get(name)
        zero = result.get(name+'_is_negative_infinity', False)
        if type(zero) is not bool or (number is not None and
                (type(number) not in (int, float) or not math.isfinite(number) or zero)):
            raise ValueError('Use finite log values or an explicit negative-infinity flag, never JSON infinity.')
        if number is None and not zero and status != 'unknown':
            raise ValueError('A missing known log value is not an implicit physical zero.')
    if status == 'known' and result.get('logF') is None:
        raise ValueError('A positive known F must retain its finite log value.')
    if status == 'physical_zero' and not result.get('logF_is_negative_infinity', False):
        raise ValueError('A physical zero requires an explicit logF=-infinity marker.')
    _encoded(result)
    return result


def run_path(config, draw_q, evaluate, *, path_id, seed, identity,
             checkpoint=lambda state: None, resume=None):
    """Execute/resume one independently seeded AIS path.

    draw_q(rng) returns {continuous,atomic_identity,stratum_id,...} from the
    complete normalized joint q. evaluate(state,evaluation_id) returns explicit
    known/physical_zero/unknown status with logF/logq and negative-infinity flags.
    Its stable evaluation_id must reopen a durable result if a callback was
    interrupted after saving its exact evaluation. Checkpoints precede callbacks
    and persist their completed results before any acceptance decision. Saved
    evaluations are never called again; an unknown is terminal, never a rejection.

    Covariances are fixed or predeclared per beta. The symmetric RW replaces
    only continuous coordinates, preserving the local atomic counting index;
    the evaluator reconstructs that index's current physical atom. It does not
    freeze a global photon energy across different geometries.
    """
    checked = checked_config(config)
    identity = _json(identity)
    if (not isinstance(path_id, str) or not path_id or type(seed) is not int or seed < 0
            or not isinstance(identity, dict) or not isinstance(identity.get('stratum_id'), str)):
        raise ValueError('Declare an exact path ID, nonnegative independent seed and bound stratum identity.')
    binding = {'configuration': checked, 'path_id': path_id, 'seed': seed, 'identity': identity,
        'producer_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
        'numpy_version': np.__version__, 'rng': 'PCG64'}
    binding_sha = sha256(_encoded(binding)).hexdigest()
    rng = np.random.Generator(np.random.PCG64(seed))
    if resume is None:
        state = {'kind': KIND, 'status': 'running', 'phase': 'initial_draw',
            'input_binding': binding, 'input_binding_sha256': binding_sha,
            'path_id': path_id, 'seed': seed, 'stratum_id': identity['stratum_id'],
            'initial_rng_state': _json(rng.bit_generator.state), 'rng_state': _json(rng.bit_generator.state),
            'initial': None, 'current': None, 'levels': [], 'level_index': 1, 'move_index': 0,
            'log_weight': 0., 'weight_status': 'pending', 'scope': SCOPE}
    else:
        state = deepcopy(resume)
        if state.get('kind') != KIND or state.get('input_binding_sha256') != binding_sha:
            raise ValueError('Resume must retain the exact path, seed, schedule, covariance/move configuration and target/proposal identity.')
        rng.bit_generator.state = deepcopy(state['rng_state'])
        if state['status'] != 'running':
            return state
    factors = [np.linalg.cholesky(np.asarray(cov)) for cov in checked['random_walk_covariances']]

    def save():
        state['rng_state'] = _json(rng.bit_generator.state)
        checkpoint(_json(deepcopy(state)))

    def unavailable(reason):
        state['partial_log_weight_before_unavailable'] = state['log_weight']
        state.update(status='unavailable_path', phase='terminal', weight_status='unknown',
                     log_weight=None, stop_reason=reason)
        save()
        return _json(state)

    while state['status'] == 'running':
        phase = state['phase']
        if phase == 'initial_draw':
            before = _json(rng.bit_generator.state)
            point = _state(draw_q(rng), checked['continuous_dimension'], identity['stratum_id'])
            state['initial'] = {'state': point, 'evaluation_id': path_id+':initial',
                'rng_before': before, 'rng_after': _json(rng.bit_generator.state)}
            state['phase'] = 'initial_evaluation_pending'
            save()
        elif phase == 'initial_evaluation_pending':
            row = state['initial']
            row['evaluation'] = _evaluation(evaluate(deepcopy(row['state']), row['evaluation_id']))
            state['phase'] = 'initial_evaluated'
            save()
        elif phase == 'initial_evaluated':
            row = state['initial']; evaluated = row['evaluation']
            if evaluated['status'] == 'unknown':
                return unavailable('unknown_initial_exact_evaluation')
            if evaluated.get('logq') is None:
                return unavailable('initial_draw_not_on_positive_normalized_q_support')
            state['current'] = {'state': deepcopy(row['state']), 'evaluation': deepcopy(evaluated),
                                'evaluation_id': row['evaluation_id']}
            if evaluated['status'] == 'physical_zero':
                state.update(status='completed_physical_zero', phase='terminal', weight_status='known_zero',
                    log_weight=None, zero_weight_first_positive_beta=checked['betas'][1],
                    stop_reason='exact_initial_F_zero_makes_first_positive_beta_weight_exactly_zero')
                save()
                return _json(state)
            state.update(weight_status='finite_positive', phase='level_weight')
            save()
        elif phase == 'level_weight':
            index = state['level_index']
            if index == len(checked['betas']):
                state.update(status='completed', phase='terminal', stop_reason='fixed_schedule_completed')
                save()
                return _json(state)
            old = checked['betas'][index-1]; beta = checked['betas'][index]
            evaluated = state['current']['evaluation']
            increment = (beta-old)*math.fsum([evaluated['logF'], -evaluated['logq']])
            updated = math.fsum([state['log_weight'], increment])
            if not math.isfinite(increment) or not math.isfinite(updated):
                return unavailable('nonfinite_log_weight_arithmetic_not_a_physical_zero')
            state['levels'].append({'level_index': index, 'beta_from': old, 'beta': beta,
                'weighted_evaluation_id': state['current']['evaluation_id'],
                'pre_move_state': deepcopy(state['current']['state']),
                'log_weight_before': state['log_weight'], 'log_weight_increment': increment,
                'log_weight_after': updated, 'weight_applied_before_moves': True, 'moves': []})
            state.update(log_weight=updated, move_index=0, phase='move_prepare')
            save()
        elif phase == 'move_prepare':
            index, move_index = state['level_index'], state['move_index']
            if move_index == checked['moves_per_temperature'][index-1]:
                state.update(level_index=index+1, phase='level_weight')
                save()
                continue
            before = _json(rng.bit_generator.state)
            mixture_uniform = float(rng.random())
            refresh = mixture_uniform < checked['q_refresh_probability']
            current = state['current']['state']
            row = {'move_index': move_index, 'kind': 'q_refresh' if refresh else 'symmetric_continuous_rw',
                'mixture_uniform': mixture_uniform, 'rng_before': before,
                'current_evaluation_id': state['current']['evaluation_id'],
                'evaluation_id': f'{path_id}:level-{index}:move-{move_index}', 'accepted': None}
            if refresh:
                candidate = draw_q(rng)
            else:
                candidate = deepcopy(current)
                normal = rng.standard_normal(checked['continuous_dimension'])
                displacement = factors[index-1]@normal
                candidate['continuous'] = (np.asarray(current['continuous'])+displacement).tolist()
                row.update(standard_normal=normal.tolist(), displacement=displacement.tolist(),
                           atomic_identity_unchanged=True, covariance_index=index-1)
            row['candidate'] = _state(candidate, checked['continuous_dimension'], identity['stratum_id'])
            row['acceptance_uniform'] = float(rng.random())
            row['rng_after'] = _json(rng.bit_generator.state)
            state['levels'][-1]['moves'].append(row)
            state['phase'] = 'move_evaluation_pending'
            save()
        elif phase == 'move_evaluation_pending':
            row = state['levels'][-1]['moves'][-1]
            row['evaluation'] = _evaluation(evaluate(deepcopy(row['candidate']), row['evaluation_id']))
            state['phase'] = 'move_evaluated'
            save()
        elif phase == 'move_evaluated':
            row = state['levels'][-1]['moves'][-1]; new = row['evaluation']
            if new['status'] == 'unknown':
                row['disposition'] = 'unknown_terminates_path_without_MH_rejection'
                return unavailable('unknown_proposed_exact_evaluation')
            if new['status'] == 'known' and new.get('logq') is None:
                row['disposition'] = 'positive_target_outside_complete_q_support'
                return unavailable('positive_target_requires_finite_full_support_logq')
            if row['kind'] == 'q_refresh' and new.get('logq') is None:
                row['disposition'] = 'invalid_complete_q_draw'
                return unavailable('refresh_draw_not_on_positive_normalized_q_support')
            if new['status'] == 'physical_zero':
                row.update(accepted=False, disposition='known_zero_gamma_at_positive_beta',
                    acceptance_probability=0., log_acceptance_ratio=None,
                    log_acceptance_ratio_is_negative_infinity=True)
            else:
                old = state['current']['evaluation']; beta = checked['betas'][state['level_index']]
                # Algebraic complete-gamma ratios, evaluated without subtracting
                # two large common log-gamma constants. Refresh includes its
                # reverse/forward q correction; the fixed RW is symmetric.
                delta_f = math.fsum([new['logF'], -old['logF']])
                delta_q = math.fsum([new['logq'], -old['logq']])
                correction = -delta_q if row['kind'] == 'q_refresh' else 0.
                ratio = (beta*math.fsum([delta_f, -delta_q]) if row['kind'] == 'q_refresh'
                         else math.fsum([(1.-beta)*delta_q, beta*delta_f]))
                if not math.isfinite(ratio):
                    return unavailable('nonfinite_log_acceptance_arithmetic_not_a_physical_zero')
                uniform = row['acceptance_uniform']
                accepted = uniform == 0. or math.log(uniform) < min(0., ratio)
                row.update(accepted=accepted, disposition='accepted' if accepted else 'MH_rejected',
                    beta=beta, logF_difference=delta_f, logq_difference=delta_q,
                    log_reverse_forward_proposal_ratio=correction,
                    log_acceptance_ratio=ratio, log_acceptance_ratio_is_negative_infinity=False,
                    log_acceptance_threshold=min(0., ratio))
                if accepted:
                    state['current'] = {'state': deepcopy(row['candidate']), 'evaluation': deepcopy(new),
                                        'evaluation_id': row['evaluation_id']}
            state.update(move_index=state['move_index']+1, phase='move_prepare')
            save()
        else:
            raise ValueError('Unknown AIS checkpoint phase; preserve the existing record rather than restart a path.')
    return _json(state)


def _linear(log_value, *, exact_zero=False):
    if exact_zero:
        return {'value': 0., 'log_value': None, 'representation': 'exact_zero'}
    if log_value is None:
        return None
    try:
        value = math.exp(log_value)
    except OverflowError:
        return {'value': None, 'log_value': log_value, 'representation': 'linear_overflow_log_retained'}
    return {'value': value, 'log_value': log_value,
            'representation': 'linear_underflow_log_retained' if value == 0. else 'finite'}


def summarize_paths(paths, declared_paths, *, stratum_id):
    """One original /N over declared independent paths, including true zeros.

    declared_paths is the predeclared [{path_id,seed},...] list. Missing and
    unavailable records retain their denominator and make estimate/MCSE None.
    Chain moves are not extra independent draws or an enlarged denominator.
    """
    names = [row['path_id'] for row in declared_paths]; seeds = [row['seed'] for row in declared_paths]
    if (not names or len(set(names)) != len(names) or len(set(seeds)) != len(seeds)
            or any(type(seed) is not int or seed < 0 for seed in seeds)):
        raise ValueError('Keep a nonempty exact path census with distinct independently declared seeds.')
    records = {row['path_id']: row for row in paths}
    if len(records) != len(paths) or set(records)-set(names):
        raise ValueError('Retain each original declared path exactly once, without extra paths.')
    counts = Counter(); logs = []; available = True; signatures = []
    for declaration in declared_paths:
        record = records.get(declaration['path_id'])
        if record is None:
            counts['missing'] += 1; available = False
            continue
        if (record['kind'] != KIND or record['seed'] != declaration['seed'] or record['stratum_id'] != stratum_id):
            raise ValueError('A path differs from its declared seed or original physical stratum.')
        signatures.append({key: record['input_binding'][key] for key in
            ('configuration', 'identity', 'producer_sha256', 'numpy_version', 'rng')})
        if record['status'] == 'completed' and record['weight_status'] == 'finite_positive':
            value = record['log_weight']
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError('A finite completed AIS weight must keep its finite log, including linear underflow.')
            counts['known_positive'] += 1; logs.append(float(value))
        elif record['status'] == 'completed_physical_zero' and record['weight_status'] == 'known_zero':
            counts['known_physical_zero'] += 1
        else:
            counts['unavailable' if record['status'] == 'unavailable_path' else 'pending'] += 1
            available = False
    if signatures and any(value != signatures[0] for value in signatures[1:]):
        raise ValueError('Pool only independent paths with the same fixed target/q, schedule and kernels.')
    count = len(names)
    result = {'kind': KIND+'_summary', 'stratum_id': stratum_id, 'declared_paths': deepcopy(declared_paths),
        'declared_path_count': count, 'path_status_counts': dict(counts),
        'status': 'available_numerical_estimate' if available else 'unavailable_incomplete_or_unknown_paths',
        'estimate': None, 'mc_standard_error': None, 'relative_mc_standard_error': None,
        'effective_sample_size': None, 'largest_weight_fraction': None,
        'mean_rule': 'sum exp(log_path_weight) / original declared independent-path N; true zeros retained.',
        'scope': SCOPE}
    if not available:
        return result
    if not logs:
        result.update(estimate=_linear(None, exact_zero=True),
            mc_standard_error=_linear(None, exact_zero=True) if count > 1 else None,
            variance_status='all_sampled_path_weights_exact_zero' if count > 1 else 'unestimable_single_path')
        return result
    anchor = max(logs); scaled = [math.exp(value-anchor) for value in logs]
    total = math.fsum(scaled); square = math.fsum(value*value for value in scaled)
    mean = total/count
    result.update(estimate=_linear(anchor+math.log(total)-math.log(count)),
        effective_sample_size=total*total/square, largest_weight_fraction=max(scaled)/total,
        positive_path_count=len(logs))
    if count > 1:
        variance = math.fsum([(value-mean)**2 for value in scaled]+[(count-len(logs))*mean*mean])/(count*(count-1))
        error = math.sqrt(variance)
        result.update(mc_standard_error=_linear(anchor+math.log(error)) if error > 0. else _linear(None, exact_zero=True),
            relative_mc_standard_error=error/mean,
            variance_status='independent_path_sample_variance_over_N' if error > 0. else 'zero_sampled_path_variance_not_convergence')
    else:
        result['variance_status'] = 'unestimable_single_path'
    return result


def summarize_strata(strata, paths):
    """Retain every declared line/branch and its own independent-path denominator.

    strata is [{stratum_id,paths:[{path_id,seed},...],...}]. F already contains
    its declared line mass/onset factors; no line or /N factor is added again.
    The final sum adds stratum means and independent-path variance estimates;
    it never pools line/branch weights as one IID population or reapplies mass.
    The caller's declaration must bind a common source/target and independent
    path domains. No selection denominator or conditional source ratio is added.
    """
    ids = [row['stratum_id'] for row in strata]
    declarations = [path for row in strata for path in row['paths']]
    if (not ids or len(set(ids)) != len(ids)
            or len({row['path_id'] for row in declarations}) != len(declarations)
            or len({row['seed'] for row in declarations}) != len(declarations)):
        raise ValueError('Preserve distinct declared physical strata and independent path/seed domains.')
    allowed = {row['path_id'] for row in declarations}
    if any(row['path_id'] not in allowed for row in paths):
        raise ValueError('Do not add undeclared paths when summarizing original stratum denominators.')
    summaries = []
    for row in strata:
        selected = [path for path in paths if path['path_id'] in {entry['path_id'] for entry in row['paths']}]
        summaries.append({'declaration': deepcopy(row), 'summary': summarize_paths(
            selected, row['paths'], stratum_id=row['stratum_id'])})
    available = all(row['summary']['status'] == 'available_numerical_estimate' for row in summaries)
    result = {'kind': KIND+'_strata_summary', 'strata': summaries,
        'status': 'available_numerical_estimates' if available else 'unavailable_incomplete_or_unknown_strata',
        'estimate': None, 'mc_standard_error': None, 'relative_mc_standard_error': None,
        'combination_rule': 'Sum stratum means and independent-path variance estimates, each with its original /N; '
            'F already includes declared line/onset/branch factors. No extra mass or pooled-IID denominator.',
        'scope': SCOPE}
    if not available:
        return result
    def logsum(values):
        anchor = max(values)
        return anchor+math.log(math.fsum(math.exp(value-anchor) for value in values))
    positive = [row['summary']['estimate']['log_value'] for row in summaries
                if row['summary']['estimate']['representation'] != 'exact_zero']
    log_mean = logsum(positive) if positive else None
    result['estimate'] = _linear(log_mean, exact_zero=not positive)
    if any(row['summary']['mc_standard_error'] is None for row in summaries):
        result['variance_status'] = 'unestimable_single_path_stratum_variance'
        return result
    variances = [2.*row['summary']['mc_standard_error']['log_value'] for row in summaries
                 if row['summary']['mc_standard_error']['representation'] != 'exact_zero']
    if variances:
        log_error = .5*logsum(variances)
        result.update(mc_standard_error=_linear(log_error),
            relative_mc_standard_error=math.exp(log_error-log_mean),
            variance_status='sum_independent_stratum_path_sample_variances')
    else:
        result.update(mc_standard_error=_linear(None, exact_zero=True),
            relative_mc_standard_error=0. if positive else None,
            variance_status='zero_sampled_path_variance_not_convergence')
    return result
