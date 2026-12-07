"""Fixed-atom finite-chain native proposal fit with actual-residual acceptance.

One current accepted point owns its cached prediction/linearization. No worker,
native-node cache, ADC likelihood, physical prior or automatic identity choice
is introduced. Existing bounded GN directions are accepted only after actual
native projected-Gaussian residual decrease. Raw gradient tolerance establishes
local numerical stationarity only; box stationarity cannot certify the chain's
nonlinear energy/support constraints. All other stops remain unresolved.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np

import gegi_bounded_gauss_newton as bounded
import gegi_digital_readout as digital
import gegi_photon_chain_forward as forward

KIND = 'gegi_fixed_atom_ordered_photon_chain_native_fit_v1'
ALGORITHM_IDENTITY = 'finite_chain_bounded_actual_native_backtracking_v1'
DEFAULT_CONFIG = {'max_steps': 3, 'scaled_gradient_inf_tol': 1.e-3, 'relative_chi2_tol': 1.e-6,
    'scaled_step_tol': 1.e-3, 'position_step_mm': .02, 'onset_step_ns': .1, 'max_scaled_step_norm': 1.}
BACKTRACK_FRACTIONS = (1., .5, .25, .125)
SIGMA_V = math.sqrt(digital._PROFILE['optional_noise_rms_V']**2+digital._LSB_V**2/12)
ARRAY_NAMES = ('free_vector', 'point5N', 'embedding', 'prediction_volts', 'residual',
    'projected_jacobian', 'raw_jacobian_V', 'jacobian_free_V')
SCOPE = ('A numerical native-response proposal fit for one fixed source/line/original empirical '
    'atom/N/physical order/cell assignment. The objective is the original full34 measured voltage '
    'residual after two-pole projection divided by the existing nominal Gaussian sigma, not exact '
    'ADC likelihood or a physical posterior. Energy/clock geometry uses the analytic embedding. '
    'Only real native residual decrease accepts a step. Local raw-gradient stationarity, box-QP '
    'KKT, small steps and stopping do not establish scientific convergence, covariance, source '
    'precision or coverage. Unknown native responses remain explicit; no source/order/atom '
    'selection, prior/density change, clipping or automatic count/seed ladder is supplied.')


def _json(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dict):
        return {key: _json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json(item) for item in value]
    return value


def checked_config(config):
    if (type(config) is not dict or set(config) != set(DEFAULT_CONFIG) or
        type(config['max_steps']) is not int or config['max_steps'] < 0 or
        any(type(config[key]) not in (int, float) or not math.isfinite(config[key]) or config[key] <= 0.
            for key in DEFAULT_CONFIG if key != 'max_steps')):
        raise ValueError('Explicitly declare every existing tolerance/stencil/radius and nonnegative max_steps, without a step-count ceiling')
    return deepcopy(config)


def _hash_array(value):
    return sha256(np.asarray(value, dtype='<f8', order='C').tobytes()).hexdigest()


def _array_hashes(arrays):
    return {key: None if arrays[key] is None else _hash_array(arrays[key]) for key in ARRAY_NAMES}


def solve_case(free_vector, cells, observed_volts, sample_times_ns, site_response, *,
               vertex_count, interaction_order, branch, source_mm, incident_keV, atom_identity,
               electron_rest_keV, bounds, parameter_scales, config,
               checkpoint=lambda state, arrays: None, sigma_V, identity=None, resume=None):
    """Return (JSON state/result, current-point arrays), without launching work.

    checkpoint(state, arrays) receives small JSON state and only the current
    accepted point's arrays. A driver may save arrays to NPZ and bind that file.
    Resume is {'state': saved_state, 'arrays': exact_loaded_array_dict}; the
    state hashes each canonical Float64 array. No historical large matrices are
    checkpointed. Completed current linearizations are reused; pending accepted
    predictions are not discarded when a later native stencil is unavailable.
    Finished snapshots return unchanged, without retrying original failures.
    """
    # Reuse the original projection/exception only when a fit is explicitly
    # invoked; module import keeps unrelated heavy solver dependencies lazy.
    import gegi_full_context_proposal as context
    import gegi_native_forward_refinement as native_forward

    config = checked_config(config)
    start, observed, times = (np.asarray(value, dtype=float) for value in
        (free_vector, observed_volts, sample_times_ns))
    lower, upper = (np.asarray(value, dtype=float) for value in bounds)
    scales = np.asarray(parameter_scales, dtype=float)
    layout = forward.embedding.parameter_layout(vertex_count, branch); d = len(layout['free_parameter_names'])
    if (start.shape != (d,) or not np.isfinite(start).all() or lower.shape != (d,) or upper.shape != (d,) or
        scales.shape != (d,) or not np.isfinite(scales).all() or np.any(scales <= 0.) or
        not np.isfinite(lower).all() or not np.isfinite(upper).all() or np.any(lower >= upper) or
        times.ndim != 1 or len(times) < 3 or not np.isfinite(times).all() or np.any(np.diff(times) <= 0.) or
        observed.shape != (34, len(times)) or not np.isfinite(observed).all() or
        not callable(site_response) or type(sigma_V) not in (int, float) or sigma_V != SIGMA_V):
        raise ValueError('Declare original finite full34 ADC volts/times, free-vector bounds/scales and the unchanged nominal Gaussian sigma')
    kwargs = {'vertex_count': vertex_count, 'interaction_order': _json(interaction_order), 'branch': branch,
        'source_mm': _json(source_mm), 'incident_keV': incident_keV, 'atom_identity': _json(atom_identity),
        'electron_rest_keV': electron_rest_keV}
    cells = _json(cells); identity = {} if identity is None else _json(identity)
    producers = {Path(module.__file__).name: sha256(Path(module.__file__).read_bytes()).hexdigest()
        for module in (forward, forward.embedding, forward.embedding.anchors, bounded, context, native_forward, digital)}
    producers[Path(__file__).name] = sha256(Path(__file__).read_bytes()).hexdigest()
    binding = {'initial_free_vector': start.tolist(), **kwargs, 'cells': cells,
        'bounds': [lower.tolist(), upper.tolist()], 'parameter_scales': scales.tolist(), 'config': config,
        'sigma_V': sigma_V, 'identity': identity, 'algorithm_identity': ALGORITHM_IDENTITY,
        'canonical_continuation_electron_rest_keV': forward.embedding.ELECTRON_REST_KEV,
        'speed_of_light_mm_per_ns': forward.embedding.C_MM_PER_NS,
        'observed_volts_sha256': _hash_array(observed), 'sample_times_ns_sha256': _hash_array(times),
        'numpy_version': np.__version__, 'producer_sha256': producers}
    binding = _json(binding)
    binding_sha = sha256(json.dumps(binding, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()

    def physical(point):
        if not np.all((point > lower) & (point < upper)):
            raise ValueError('The free point is outside its unchanged strict original box')
        full, derivative, metadata, _, _ = forward._point(point, cells, kwargs['interaction_order'],
            **{key: value for key, value in kwargs.items() if key != 'interaction_order'})
        if not np.any(full.reshape(vertex_count, 5)[:, 3] > 0.):
            raise ValueError('All-zero chain prediction has no explicitly declared response sampling domain')
        return full, derivative, metadata

    point = start.copy(); full, derivative, description = physical(point)
    arrays = {key: None for key in ARRAY_NAMES}
    arrays.update(free_vector=point.copy(), point5N=full, embedding=derivative)
    history = []; next_step = 0; native_failure = None; gradient_info = None
    status, reason = 'stopped_max_steps_unresolved', 'declared_max_steps_exhausted'
    if resume is not None:
        if type(resume) is not dict or set(resume) != {'state', 'arrays'}:
            raise ValueError('Resume with the small saved state and its exactly bound current arrays')
        old = resume['state']; supplied = resume['arrays']
        if old.get('kind') != KIND or old.get('input_binding_sha256') != binding_sha or old['config'] != config:
            raise ValueError('Resume must retain exact inputs, original identities, producers and full declared config')
        if set(supplied) != set(ARRAY_NAMES):
            raise ValueError('Restore exactly the current-point array fields; absent arrays remain None')
        arrays = {key: None if supplied[key] is None else np.array(supplied[key], dtype=float, copy=True) for key in ARRAY_NAMES}
        if _array_hashes(arrays) != old['current_arrays_sha256']:
            raise ValueError('The saved current-point arrays changed')
        point = np.asarray(old['accepted_free_vector'], dtype=float)
        full, derivative, description = physical(point)
        expected = {'free_vector': (d,), 'point5N': (5*vertex_count,), 'embedding': (5*vertex_count, d),
            'prediction_volts': observed.shape, 'residual': (observed.size,), 'projected_jacobian': (observed.size, d),
            'raw_jacobian_V': (observed.size, 5*vertex_count), 'jacobian_free_V': (observed.size, d)}
        if (any(value is not None and (value.shape != expected[key] or not np.isfinite(value).all()) for key, value in arrays.items()) or
            not np.array_equal(arrays['free_vector'], point) or not np.array_equal(arrays['point5N'], full) or
            not np.array_equal(arrays['embedding'], derivative) or old['accepted_point5N'] != full.tolist()):
            raise ValueError('Restore arrays for the same accepted point and analytic embedding, never another trial')
        history = deepcopy(old['iterations']); next_step = old['next_step_index']; native_failure = deepcopy(old['native_failure'])
        if type(next_step) is not int or not 0 <= next_step <= config['max_steps']:
            raise ValueError('The saved attempted-step index is outside its unchanged declared maximum')
        if old['phase'] == 'finished':
            return deepcopy(old), arrays

    def residual(prediction):
        value = (context.project_two(prediction-observed, times)/sigma_V).ravel()
        if not np.isfinite(value).all():
            raise ValueError('The original two-pole projected full34 residual is nonfinite')
        return value

    def state(phase):
        value = {'kind': KIND, 'algorithm_identity': ALGORITHM_IDENTITY, 'input_binding_sha256': binding_sha,
            'input_binding': binding, 'config': config, 'identity': identity, 'phase': phase,
            'accepted_free_vector': point.tolist(), 'accepted_point5N': arrays['point5N'].tolist(),
            'next_step_index': next_step, 'iterations': history, 'native_failure': native_failure,
            'optimization_status': status if phase == 'finished' else 'running',
            'stop_reason': reason if phase == 'finished' else None,
            'linearization_pending': arrays['projected_jacobian'] is None,
            'current_arrays_sha256': _array_hashes(arrays), 'embedding_metadata': description,
            'accepted_response_status': 'unknown' if arrays['prediction_volts'] is None else 'available',
            'attempted_steps': next_step, 'accepted_steps': sum(row['accepted'] for row in history),
            'final_native_gradient': gradient_info, 'sigma_V': sigma_V,
            'parameter_scales': scales.tolist(), 'parameter_order': layout['free_parameter_names'],
            'parameter_units': layout['free_parameter_units'], 'observation_shape': list(observed.shape), 'scope': SCOPE}
        if arrays['residual'] is not None:
            value.update(native_objective_chi2=float(arrays['residual']@arrays['residual']),
                native_weighted_residual_rms=float(np.sqrt(np.mean(arrays['residual']**2))))
        return _json(value)

    def emit(phase):
        checkpoint(state(phase), arrays)

    def save_prediction(prediction):
        arrays['prediction_volts'] = prediction['prediction_V']
        arrays['residual'] = residual(arrays['prediction_volts'])

    while True:
        if arrays['prediction_volts'] is None:
            try:
                save_prediction(forward.predict(point, cells, site_response, **kwargs))
            except native_forward.NativePointUnavailable as error:
                native_failure = {'phase': 'accepted_point_prediction', 'free_vector': point.tolist(), 'record': _json(error.record)}
                status, reason = 'unknown_native_response', 'accepted_native_prediction_unavailable'; break
            emit('accepted_point_linearization_pending')
        if next_step >= config['max_steps']:
            status, reason = 'stopped_max_steps_unresolved', 'declared_max_steps_exhausted'; break
        if history and history[-1]['accepted'] and history[-1]['relative_chi2_decrease'] <= config['relative_chi2_tol'] and history[-1]['scaled_step_l2'] <= config['scaled_step_tol']:
            status, reason = 'stopped_small_step_unresolved', 'small_decrease_and_step_without_raw_gradient_stationarity'; break
        if arrays['projected_jacobian'] is None:
            try:
                local = forward.linearize(point, cells, site_response, **kwargs,
                    position_step_mm=config['position_step_mm'], onset_step_ns=config['onset_step_ns'])
            except native_forward.NativePointUnavailable as error:
                native_failure = {'phase': 'accepted_point_linearization', 'free_vector': point.tolist(), 'record': _json(error.record)}
                status, reason = 'unknown_native_response', 'accepted_native_stencil_unavailable'; break
            save_prediction(local)
            arrays.update(point5N=local['point5N'], embedding=local['embedding_jacobian'],
                raw_jacobian_V=local['raw_jacobian_V'], jacobian_free_V=local['jacobian_free_V'])
            arrays['projected_jacobian'] = context.project_two(local['jacobian_free_V'], times)/sigma_V
            if not np.isfinite(arrays['projected_jacobian']).all():
                raise ValueError('The two-pole projected native Jacobian is nonfinite')
            emit('accepted_point_linearization_complete')
        r, jacobian = arrays['residual'], arrays['projected_jacobian']; cost = float(r@r)
        raw_gradient = (jacobian*scales).T@r
        box_gradient = bounded.projected_gradient(point, raw_gradient, lower, upper, scales)
        gradient_info = {'raw_scaled_gradient': raw_gradient.tolist(), 'raw_scaled_gradient_inf': float(np.max(np.abs(raw_gradient))),
            'free_box_projected_gradient': box_gradient,
            'constraint_scope': 'Current native gradient. Box projection omits nonlinear chain energy/escape support constraints and cannot certify their KKT stationarity.'}
        if gradient_info['raw_scaled_gradient_inf'] <= config['scaled_gradient_inf_tol']:
            status, reason = 'local_stationarity', 'raw_scaled_native_gradient_tolerance_met_not_scientific_convergence'; break
        if box_gradient['inf_norm'] <= config['scaled_gradient_inf_tol']:
            status, reason = 'stopped_box_stationary_unresolved', 'box_stationarity_does_not_certify_nonlinear_chain_constraints'; break
        direction = bounded.bounded_step(jacobian, r, point, lower, upper, scales,
            max_scaled_norm=config['max_scaled_step_norm'])
        row = {'step_index': next_step, 'free_vector_before': point.tolist(), 'native_chi2_before': cost,
            'native_gradient_before': gradient_info, 'bounded_linear_step': direction, 'accepted': False, 'trials': []}
        next_step += 1
        if direction['status'] != 'bounded_linear_kkt_satisfied':
            status, reason = 'stopped_bounded_linear_unresolved', 'bounded_linear_subproblem_unresolved'; history.append(row); break
        if direction['scaled_step_l2'] <= config['scaled_step_tol']:
            status, reason = 'stopped_small_step_unresolved', 'small_local_step_without_raw_gradient_stationarity'; history.append(row); break
        before = point.copy()
        for fraction in BACKTRACK_FRACTIONS:
            trial = before+fraction*np.asarray(direction['step'])
            try:
                trial_full, trial_embedding, trial_description = physical(trial)
            except ValueError as error:
                row['trials'].append({'fraction': fraction, 'free_vector': trial.tolist(), 'status': 'physical_support_unavailable', 'reason': str(error)})
                continue
            try:
                prediction = forward.predict(trial, cells, site_response, **kwargs)
            except native_forward.NativePointUnavailable as error:
                native_failure = {'phase': 'backtracking_trial', 'free_vector': trial.tolist(), 'record': _json(error.record)}
                row['trials'].append({'fraction': fraction, 'free_vector': trial.tolist(), 'status': 'unknown_native_response', 'native_failure': native_failure})
                status, reason = 'unknown_native_response', 'actual_native_trial_unavailable'; break
            trial_r = residual(prediction['prediction_V']); trial_cost = float(trial_r@trial_r)
            row['trials'].append({'fraction': fraction, 'free_vector': trial.tolist(), 'status': 'evaluated', 'native_chi2': trial_cost})
            if trial_cost < cost:
                point = trial; description = trial_description; gradient_info = None
                arrays = {key: None for key in ARRAY_NAMES}
                arrays.update(free_vector=point.copy(), point5N=trial_full, embedding=trial_embedding,
                    prediction_volts=prediction['prediction_V'], residual=trial_r)
                row.update(accepted=True, free_vector_after=point.tolist(), native_chi2_after=trial_cost,
                    relative_chi2_decrease=(cost-trial_cost)/max(1., cost),
                    scaled_step_l2=float(np.linalg.norm((point-before)/scales)))
                break
        history.append(row)
        if not row['accepted']:
            if native_failure is None:
                status, reason = 'stopped_no_decrease_unresolved', 'no_actual_native_residual_decrease_in_fixed_backtracking_fractions'
            break
        emit('accepted_point_linearization_pending')
    result = state('finished'); checkpoint(result, arrays)
    return result, arrays
