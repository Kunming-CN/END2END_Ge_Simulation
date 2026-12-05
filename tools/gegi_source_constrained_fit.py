"""Residual-checked native proposal refinement on one fixed empirical atom.

This module only calls the supplied per-keV site response. It starts no worker,
draws no history/noise and evaluates no exact-bin ADC likelihood. Ordered
Cartesian8 coordinates are [rfirstxyz, rsecondxyz, Esecond, onset]; first energy
is always the original atom's exact source/geometry-dependent energy. The
physical kernel, atom masses, history weights and original free fit are unchanged.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math

import numpy as np

import gegi_affine_energy_proposal as affine
import gegi_conditional_proposal_metric as metric
import gegi_empirical_atom_anchors as anchors
import gegi_full_context_proposal as context
import gegi_native_forward_refinement as forward

KIND = 'gegi_source_constrained_native_local_fit_v1'
DEFAULT_CONFIG = {'max_steps': 3, 'scaled_gradient_inf_tol': 1.e-3,
                  'relative_chi2_tol': 1.e-6, 'scaled_step_tol': 1.e-3}
LATENT_SCALES = np.asarray([.25]*6+[10., 2.])
LATENT_ORDER = ['first_x_mm', 'first_y_mm', 'first_z_mm',
                'second_x_mm', 'second_y_mm', 'second_z_mm', 'second_energy_keV', 'onset_ns']
BACKTRACK_FRACTIONS = (1., .5, .25, .125)
SCOPE = ('Native, two-pole-projected Gaussian residual refinement for a numerical '
         'proposal only. No exact-bin ADC likelihood, physical posterior, calibrated '
         'probability, source-position accuracy or interval coverage is supplied.')


def _json(value):
    if isinstance(value, np.ndarray):
        return _json(value.tolist())
    if isinstance(value, np.generic):
        return _json(value.item())
    if isinstance(value, dict):
        return {key: _json(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json(item) for item in value]
    return value


def checked_config(config=None):
    result = {**DEFAULT_CONFIG, **({} if config is None else config)}
    if (set(result) != set(DEFAULT_CONFIG) or type(result['max_steps']) is not int or
            result['max_steps'] < 0 or any(type(result[key]) not in (int, float) or
            not math.isfinite(result[key]) or result[key] <= 0.
            for key in DEFAULT_CONFIG if key != 'max_steps')):
        raise ValueError('Use a nonnegative max_steps and finite positive existing numerical tolerances.')
    return result


def exact_embedding(latent8, interaction_order, atom, source_position_mm,
                    incident_keV, electron_rest_keV):
    """Return the exact physical full9 point and its analytic 9-by-8 derivative."""
    latent = np.asarray(latent8, dtype=float)
    if latent.shape != (8,) or not np.isfinite(latent).all():
        raise ValueError('Use finite ordered Cartesian8 positions, second energy and first onset.')
    first_energy, gradient = anchors.empirical_atom_first_energy_and_gradient(
        atom['residual_value'], incident_keV, electron_rest_keV, source_position_mm, latent[:6])
    embedding, offset = affine.energy_embedding(interaction_order, latent, first_energy, gradient)
    point = embedding@latent+offset
    # Retain the exact helper value independently of affine roundoff cancellation.
    point[4*int(interaction_order[0])+3] = first_energy
    return point, embedding


def _outside(point, lower, upper):
    return np.flatnonzero((point <= lower) | (point >= upper)).tolist()


def _stencil_boundary(point, lower, upper):
    indices = [0, 1, 2, 4, 5, 6, 8]
    steps = [context.POSITION_STEP_MM]*6+[context.ONSET_STEP_NS]
    return [index for index, step in zip(indices, steps, strict=True)
            if point[index]-step <= lower[index] or point[index]+step >= upper[index]]


def _residual(prediction, observed, times):
    return context.project_two((prediction-observed)/forward.SIGMA_V, times).ravel()


def _linearize(point, embedding, cells, observed, times, response):
    prediction, raw_jacobian = context.linearize(point, cells, response, interaction_order=response.order)
    residual = _residual(prediction, observed, times)
    jacobian9 = context.project_two(raw_jacobian/forward.SIGMA_V, times)
    return {'prediction_volts': prediction, 'residual': residual,
            'jacobian_full9': jacobian9, 'jacobian_latent8': jacobian9@embedding,
            'embedding': embedding, 'raw_jacobian_full9_volts': raw_jacobian}


def _metrics(arrays, observed, times):
    if arrays.get('jacobian_full9') is None:
        return {'full9': None, 'source_tangent8': None}
    raw_j = arrays['raw_jacobian_full9_volts'].reshape(34, len(times), 9)
    one_j = np.column_stack([
        (context.project_one(raw_j[:, :, index], times)/forward.SIGMA_V).ravel()
        for index in range(9)])
    one_r = (context.project_one(arrays['prediction_volts']-observed, times)/forward.SIGMA_V).ravel()
    full9 = metric.proposal_metric(one_j, one_r, times)
    covariance, diagnostic = metric._covariance(arrays['jacobian_latent8'], LATENT_SCALES)
    tangent = {'status': 'available' if covariance is not None else 'unavailable_rank_deficient',
               **diagnostic, 'covariance': covariance,
               'parameter_order': LATENT_ORDER, 'parameter_scales': LATENT_SCALES,
               'definition': 'Inverse local tangent Gauss-Newton information in ordered Cartesian8; numerical proposal covariance only.'}
    if covariance is not None:
        shift, _, _, _ = np.linalg.lstsq(arrays['jacobian_latent8']*LATENT_SCALES,
                                         -arrays['residual'], rcond=None)
        tangent['linear_gauss_newton_shift'] = shift*LATENT_SCALES
    return _json({'full9': full9, 'source_tangent8': tangent})


def solve_case(start_latent8, cells, observed_volts, sample_times_ns,
               source_position_mm, incident_keV, atom, interaction_order,
               bounds, site_response, config=None, checkpoint=lambda state: None,
               *, electron_rest_keV, identity=None, resume=None):
    """Refine one escape atom/order using the supplied full34 per-keV response.

    ``cells`` and ``bounds=(lo9, hi9)`` retain physical slot order; ``onset``
    denotes the first interaction and the second includes the existing L/c.
    ``site_response(position_mm, cell, onset_ns)`` returns 34-by-N V/keV and
    must raise the existing NativePointUnavailable for a retained native
    failure. Other errors, including cancellation/checkpoint errors, propagate.

    ``checkpoint`` receives a JSON-compatible state after every accepted point
    before its next linearization and on stopping. Resume with the same inputs
    and that state; max_steps may be increased, other tolerances stay bound.
    A response cache owned by the caller retains queried nodes across resume.
    Return ``(result, arrays)``: result is JSON-compatible, arrays retain the
    last accepted point's prediction, two-pole whitened r/J9/J8 and embedding.
    On a failed final linearization the accepted point and any available
    prediction/residual remain, with missing Jacobians explicitly None.
    """
    config = checked_config(config)
    start, observed, times, source = (np.asarray(value, dtype=float) for value in
                                     (start_latent8, observed_volts, sample_times_ns, source_position_mm))
    lower, upper = (np.asarray(value, dtype=float) for value in bounds)
    order = np.asarray(interaction_order)
    physical_cells = np.asarray(cells)
    if (start.shape != (8,) or not np.isfinite(start).all() or times.ndim != 1 or len(times) < 3 or
            not np.isfinite(times).all() or np.any(np.diff(times) <= 0.) or
            observed.shape != (34, len(times)) or not np.isfinite(observed).all() or
            source.shape != (3,) or not np.isfinite(source).all() or lower.shape != (9,) or
            upper.shape != (9,) or not np.isfinite(lower).all() or not np.isfinite(upper).all() or
            np.any(lower >= upper) or physical_cells.shape != (2, 2) or physical_cells.dtype.kind not in 'iu' or
            order.shape != (2,) or order.dtype.kind not in 'iu' or order.tolist() not in ([0, 1], [1, 0]) or
            not math.isfinite(incident_keV) or incident_keV <= 0. or
            not math.isfinite(electron_rest_keV) or electron_rest_keV <= 0.):
        raise ValueError('Use the original finite full34 ADC/times, two physical cells, ordered Cartesian8, full9 bounds and positive energies.')
    if (not isinstance(atom, dict) or any(key not in atom for key in
            ('incident_keV', 'angular_bin_index', 'residual_index', 'residual_value')) or
            atom['incident_keV'] != incident_keV or any(type(atom[key]) not in (int, np.int32, np.int64) or
            atom[key] < 0 for key in ('angular_bin_index', 'residual_index'))):
        raise ValueError('Retain the original line/angular-bin/residual-index/value atom identity.')
    atom = _json(atom); cells = physical_cells.tolist(); order = order.tolist()
    identity = {} if identity is None else _json(identity)
    binding = {'source_position_mm': source.tolist(), 'incident_keV': float(incident_keV),
               'electron_rest_keV': float(electron_rest_keV), 'original_atom': atom,
               'interaction_order': order, 'cells': cells, 'physical_bounds': [lower.tolist(), upper.tolist()],
               'initial_latent8': start.tolist(), 'identity': identity,
               'observed_volts_sha256': sha256(np.asarray(observed, dtype='<f8', order='C').tobytes()).hexdigest(),
               'sample_times_ns_sha256': sha256(np.asarray(times, dtype='<f8').tobytes()).hexdigest(),
               'tolerances': {key: value for key, value in config.items() if key != 'max_steps'}}
    binding_sha = sha256(json.dumps(binding, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    point = start.copy(); history = []; next_step = 0
    if resume is not None:
        if resume.get('kind') != KIND or resume.get('input_binding_sha256') != binding_sha:
            raise ValueError('The accepted checkpoint must retain the same scientific inputs and tolerances.')
        point = np.asarray(resume['accepted_latent8'], dtype=float)
        history = deepcopy(resume['iterations']); next_step = resume['next_step_index']
        if type(next_step) is not int or next_step < 0 or next_step > config['max_steps']:
            raise ValueError('max_steps must include the checkpoint\'s already attempted steps.')
    full9, embedding = exact_embedding(point, order, atom, source, incident_keV, electron_rest_keV)
    if _outside(full9, lower, upper):
        raise ValueError('The exact source-constrained initial/accepted full9 point must be interior to its unchanged bounds.')

    def response(position, cell, onset):
        values = np.asarray(site_response(position, cell, onset), dtype=float)
        if values.shape != observed.shape or not np.isfinite(values).all():
            raise ValueError('A qualified site response must contain finite all34 per-keV values at the original sample times.')
        return values
    response.order = order
    arrays = {}; native_failure = None
    status = 'stopped_max_steps'; reason = 'configured_max_steps_exhausted'

    def state(pending=False):
        return _json({'kind': KIND, 'input_binding_sha256': binding_sha, 'input_binding': binding,
                      'config': config, 'accepted_latent8': point, 'accepted_full9': full9,
                      'next_step_index': next_step, 'iterations': history,
                      'linearization_pending': pending, 'optimization_status': status,
                      'stop_reason': reason, 'native_failure': native_failure})

    while True:
        boundary = _stencil_boundary(full9, lower, upper)
        try:
            if boundary:
                prediction = context.predict(full9, cells, response, interaction_order=order)
                arrays = {'prediction_volts': prediction, 'residual': _residual(prediction, observed, times),
                          'jacobian_full9': None, 'jacobian_latent8': None, 'embedding': embedding,
                          'raw_jacobian_full9_volts': None}
                status = 'stopped_boundary'; reason = 'existing_linearization_stencil_outside_declared_bounds'
                break
            prediction = context.predict(full9, cells, response, interaction_order=order)
            arrays = {'prediction_volts': prediction, 'residual': _residual(prediction, observed, times),
                      'jacobian_full9': None, 'jacobian_latent8': None, 'embedding': embedding,
                      'raw_jacobian_full9_volts': None}
            arrays = _linearize(full9, embedding, cells, observed, times, response)
        except forward.NativePointUnavailable as error:
            native_failure = {'phase': 'accepted_point_linearization', 'full9': full9.tolist(), 'record': _json(error.record)}
            status = 'unknown_native_response'; reason = 'native_response_unavailable'
            break
        residual, jacobian = arrays['residual'], arrays['jacobian_latent8']
        cost = float(residual@residual)
        scaled = jacobian*LATENT_SCALES
        gradient = float(np.max(np.abs(scaled.T@residual)))
        if history and history[-1].get('gradient_pending'):
            row = history[-1]; row.pop('gradient_pending')
            row.update(native_chi2_after=cost, scaled_gradient_inf_after=gradient,
                       native_weighted_residual_rms=float(np.sqrt(np.mean(residual**2))))
            if gradient <= config['scaled_gradient_inf_tol']:
                status = 'numerical_converged'; reason = 'scaled_gradient_tolerance_met'
            elif (row['relative_chi2_decrease'] <= config['relative_chi2_tol'] and
                  row['scaled_step_l2'] <= config['scaled_step_tol']):
                status = 'numerical_converged'; reason = 'relative_chi2_and_scaled_step_tolerances_met'
            if status == 'numerical_converged':
                row['stop_reason'] = reason
                break
        if gradient <= config['scaled_gradient_inf_tol']:
            status = 'numerical_converged'; reason = 'scaled_gradient_tolerance_met'
            break
        if next_step == config['max_steps']:
            break
        before = point.copy()
        direction, _, rank, singular = np.linalg.lstsq(scaled, -residual, rcond=None)
        row = {'step_index': next_step, 'latent8_before': before.tolist(), 'full9_before': full9.tolist(),
               'native_chi2_before': cost, 'scaled_gradient_inf_before': gradient,
               'local_rank': int(rank), 'scaled_jacobian_singular_values': singular.tolist(),
               'accepted': False, 'trials': []}
        next_step += 1
        if rank < 8:
            status = 'stopped_rank_deficient'; reason = 'source_tangent_native_local_rank_deficient'
            row['stop_reason'] = reason; history.append(row)
            break
        direction = direction/max(1., float(np.linalg.norm(direction)))*LATENT_SCALES
        for fraction in BACKTRACK_FRACTIONS:
            trial = point+fraction*direction
            try:
                trial9, trial_embedding = exact_embedding(trial, order, atom, source, incident_keV, electron_rest_keV)
            except ValueError as error:
                row['trials'].append({'fraction': fraction, 'status': 'undefined_source_geometry', 'reason': str(error)})
                continue
            outside = _outside(trial9, lower, upper)
            if outside:
                row['trials'].append({'fraction': fraction, 'status': 'outside_declared_support',
                                      'full9': trial9.tolist(), 'outside_full9_indices': outside})
                continue
            try:
                prediction = context.predict(trial9, cells, response, interaction_order=order)
                trial_r = _residual(prediction, observed, times)
            except forward.NativePointUnavailable as error:
                native_failure = {'phase': 'backtracking_trial', 'full9': trial9.tolist(), 'record': _json(error.record)}
                row['trials'].append({'fraction': fraction, 'status': 'unknown_native_response', 'native_failure': native_failure})
                status = 'unknown_native_response'; reason = 'native_response_unavailable'
                break
            trial_cost = float(trial_r@trial_r)
            row['trials'].append({'fraction': fraction, 'status': 'evaluated', 'full9': trial9.tolist(),
                                  'native_objective_chi2': trial_cost})
            if trial_cost < cost:
                point, full9, embedding = trial, trial9, trial_embedding
                row.update(accepted=True, latent8_after=point.tolist(), full9_after=full9.tolist(),
                           native_chi2_after=trial_cost, gradient_pending=True,
                           relative_chi2_decrease=(cost-trial_cost)/max(1., cost),
                           scaled_step_l2=float(np.linalg.norm((point-before)/LATENT_SCALES)))
                arrays = {'prediction_volts': prediction, 'residual': trial_r, 'jacobian_full9': None,
                          'jacobian_latent8': None, 'embedding': embedding, 'raw_jacobian_full9_volts': None}
                break
        history.append(row)
        if not row['accepted']:
            if status != 'unknown_native_response':
                status = 'stopped_boundary' if all(trial['status'] == 'outside_declared_support' for trial in row['trials']) else 'stopped_no_decrease'
                reason = 'backtracking_outside_declared_support' if status == 'stopped_boundary' else 'backtracking_did_not_reduce_native_chi2'
            row.update(latent8_after=point.tolist(), full9_after=full9.tolist(), native_chi2_after=cost,
                       scaled_gradient_inf_after=gradient, stop_reason=reason)
            break
        checkpoint(state(pending=True))

    result = state(pending=bool(history and history[-1].get('gradient_pending')))
    result.update(response_status='unknown' if native_failure is not None else 'available',
                  attempted_steps=next_step, accepted_steps=sum(row['accepted'] for row in history),
                  parameters=full9.tolist(), latent8=point.tolist(),
                  original_atom=atom, interaction_order=order, source_position_mm=source.tolist(),
                  incident_keV=float(incident_keV), identity=identity, sigma_V=forward.SIGMA_V,
                  parameter_scales=LATENT_SCALES.tolist(), parameter_order=LATENT_ORDER,
                  parameter_scale_units=['mm']*6+['keV', 'ns'],
                  boundary_full9_indices=boundary, local_metrics=_metrics(arrays, observed, times), scope=SCOPE)
    if arrays.get('residual') is not None:
        result.update(native_objective_chi2=float(arrays['residual']@arrays['residual']),
                      native_weighted_residual_rms=float(np.sqrt(np.mean(arrays['residual']**2))))
    if arrays.get('jacobian_latent8') is not None:
        result['final_scaled_gradient_inf'] = float(np.max(np.abs((arrays['jacobian_latent8']*LATENT_SCALES).T@arrays['residual'])))
    checkpoint(_json(result))
    return _json(result), arrays or None
