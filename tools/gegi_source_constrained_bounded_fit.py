"""Opt-in bounded source-native refinement through existing response callbacks.

This small acceptance loop starts no worker and replaces no existing producer.
Qualified difference-node availability comes from the supplied response, not
the optimization cell box. Only actual projected native chi2 decrease accepts a
trial; local box-QP stationarity is never reported as native convergence.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np

import gegi_source_constrained_saved_step as saved_step

solver = saved_step.solver
bounded = saved_step.bounded
native = saved_step.native
context = solver.context
forward = solver.forward
KIND = 'gegi_source_constrained_bounded_native_local_fit_v1'
ALGORITHM_IDENTITY = 'bounded_latent8_actual_native_backtracking_v1'
checked_config = solver.checked_config
DEFAULT_CONFIG = solver.DEFAULT_CONFIG
SCOPE = (solver.SCOPE+' Opt-in bounded latent8 directions with actual native backtracking. '
    'The fit box constrains accepted/trial parameters, not qualified difference-node queries. '
    'Native projected-gradient convergence requires the exact first-energy constraint to be '
    'inactive; an active nonlinear-energy constraint remains unresolved unless the raw gradient '
    'already meets tolerance. Local QP KKT, small steps and no decrease are not native convergence.')


def _initial_saved_local(binding, case, plan, observed, times, identity):
    """Read one exactly bound saved local solution; do not linearize or solve it."""
    if set(binding) != {'result', 'case_id'}:
        raise ValueError('Bind one saved-step result and its exact case_id.')
    document = native.W.read(native._bound(binding['result']))
    old_plan = native.W.read(native._bound(document['plan']))
    old_case = next(row for row in old_plan['cases'] if row['case_id'] == binding['case_id'])
    row = next(row for row in document['cases'] if row['case_id'] == binding['case_id'])
    digest = sha256(np.asarray(observed, dtype='<f8', order='C').tobytes()).hexdigest()
    first_energy = 4*case['interaction_order'][0]+3
    free = [index for index in range(9) if index != first_energy]
    if (document.get('kind') != saved_step.KIND or document['new_native'] != 0
            or document['accepted_native_steps'] != 0 or row['status'] not in
                ('computed', 'computed_bounded_linear_unresolved')
            or old_plan['source_position_mm'] != plan['source_position_mm']
            or old_plan['electron_rest_keV'] != plan['electron_rest_keV']
            or old_plan['observed_volts_sha256'] != digest or old_plan['sample_times_ns'] != times.tolist()
            or old_plan['source_adc_identity'] != identity.get('source_adc_identity')
            or old_plan['native_response_identity'] != identity.get('native_response_identity')
            or any(old_case[key] != case[key] for key in
                ('start_latent8', 'cells', 'bounds', 'latent_bounds',
                 'incident_keV', 'atom', 'interaction_order'))
            or row['linearization_latent8'] != case['start_latent8']
            or not np.array_equal(np.asarray(row['linearization_full9'])[free], np.asarray(case['start_full9'])[free])
            or not np.array_equal(np.asarray(old_case['start_full9'])[free], np.asarray(case['start_full9'])[free])):
        raise ValueError('Saved matrices/direction must retain the exact start, ADC/clock, native identity, source, line, atom, order and bounds.')
    names = ('prediction_volts', 'residual', 'jacobian_full9', 'jacobian_latent8',
             'embedding', 'raw_jacobian_full9_volts')
    with np.load(native._bound(document['arrays']), allow_pickle=False) as archive:
        arrays = {name: archive[binding['case_id']+'__'+name].copy() for name in names}
    if (arrays['prediction_volts'].shape != observed.shape
            or arrays['residual'].shape != (observed.size,)
            or arrays['jacobian_full9'].shape != (observed.size, 9)
            or arrays['jacobian_latent8'].shape != (observed.size, 8)
            or arrays['embedding'].shape != (9, 8)
            or not all(np.isfinite(value).all() for value in arrays.values())):
        raise ValueError('Retain finite saved full34 local arrays in their original full9/latent8 order.')
    keys = ('local_rank', 'scaled_jacobian_singular_values', 'bounded_linear_step')
    diagnostic = {key: deepcopy(row[key]) for key in keys}
    receipt = {'result': deepcopy(binding['result']), 'case_id': binding['case_id'],
        'plan': deepcopy(document['plan']), 'arrays': deepcopy(document['arrays']),
        'saved_linearization_full9': deepcopy(row['linearization_full9']),
        'current_derived_start_full9': deepcopy(case['start_full9']),
        'first_energy_recomputation': deepcopy(row.get('first_energy_recomputation')),
        'derived_first_energy_bit_equality_required': False,
        'linearization_recomputed': False, 'bounded_qp_recomputed': False,
        'scope': 'Initial local matrices/direction only, with exact original primitives and free coordinates. '
            'First energy is derived floating arithmetic, not an identity bit gate; this initial local '
            'evaluation retains its saved full9 value. Not a native RUN_COMPLETE or an accepted step.'}
    return diagnostic, arrays, receipt


def _native_gradient(point, full9, arrays, latent_bounds, full_bounds, order):
    gradient = (arrays['jacobian_latent8']*solver.LATENT_SCALES).T@arrays['residual']
    projected = bounded.projected_gradient(point, gradient, *latent_bounds, solver.LATENT_SCALES)
    # Exactly reuse the existing helper's scaled floating-bound activity rule.
    scales9 = np.asarray(solver.metric.PARAMETER_SCALES)
    lower, upper = full_bounds
    _, at_lower, at_upper = bounded._project(full9/scales9, np.zeros(9), lower/scales9, upper/scales9)
    first = 4*order[0]+3
    energy = {'full9_parameter_index': first, 'value_keV': float(full9[first]),
        'lower_keV': float(lower[first]), 'upper_keV': float(upper[first]),
        'parameter_scale_keV': float(scales9[first]),
        'lower_active': bool(at_lower[first]), 'upper_active': bool(at_upper[first]),
        'inactive': not bool(at_lower[first] or at_upper[first]),
        'activity_rule': 'Existing bounded._project applied to full9/scales and original bounds/scales.'}
    return {'raw_scaled_gradient': gradient.tolist(), 'raw_scaled_gradient_inf': float(np.max(np.abs(gradient))),
        'native_latent_box_projected_gradient': projected, 'exact_first_energy_bound_activity': energy,
        'scope': 'Gradient of the actual current native residual, not the local QP solution. '
            'The latent-box projection is a full current constraint KKT residual only when exact first energy is inactive.'}


def solve_case(start_latent8, cells, observed_volts, sample_times_ns,
               source_position_mm, incident_keV, atom, interaction_order,
               bounds, site_response, config=None, checkpoint=lambda state: None,
               *, electron_rest_keV, identity=None, resume=None, initial_saved_step=None):
    """Return (JSON-compatible result, local arrays) without owning any worker.

    Arguments and result/array fields match the existing solve_case/finish_case
    route. The caller owns qualified per-keV responses, persistent node storage
    and checkpoint writes. The complete config, including max_steps, stays
    identical on resume. ``initial_saved_step={result:{ref,sha256},case_id:...}``
    can reuse a sealed initial linearization and direction; identity must then
    contain its exact source_adc_identity and native_response_identity.
    """
    config = solver.checked_config(config)
    start, observed, times, source = (np.asarray(value, dtype=float) for value in
        (start_latent8, observed_volts, sample_times_ns, source_position_mm))
    lower, upper = (np.asarray(value, dtype=float) for value in bounds)
    order, physical_cells = np.asarray(interaction_order), np.asarray(cells)
    if (start.shape != (8,) or not np.isfinite(start).all() or times.ndim != 1 or len(times) < 3
            or not np.isfinite(times).all() or np.any(np.diff(times) <= 0.)
            or observed.shape != (34, len(times)) or not np.isfinite(observed).all()
            or source.shape != (3,) or not np.isfinite(source).all()
            or lower.shape != (9,) or upper.shape != (9,) or not np.isfinite(lower).all()
            or not np.isfinite(upper).all() or np.any(lower >= upper)
            or physical_cells.shape != (2, 2) or physical_cells.dtype.kind not in 'iu'
            or order.shape != (2,) or order.dtype.kind not in 'iu' or order.tolist() not in ([0, 1], [1, 0])
            or not math.isfinite(incident_keV) or incident_keV <= 0.
            or not math.isfinite(electron_rest_keV) or electron_rest_keV <= 0.):
        raise ValueError('Use finite original full34 ADC/times, two cells, Cartesian8, full9 bounds and positive energies.')
    if (not isinstance(atom, dict) or any(key not in atom for key in
            ('incident_keV', 'angular_bin_index', 'residual_index', 'residual_value'))
            or atom['incident_keV'] != incident_keV or any(type(atom[key]) not in (int, np.int32, np.int64)
                or atom[key] < 0 for key in ('angular_bin_index', 'residual_index'))):
        raise ValueError('Retain the original line/angular-bin/residual-index/value atom identity.')
    atom = solver._json(atom); cells = physical_cells.tolist(); order = order.tolist()
    identity = {} if identity is None else solver._json(identity)
    indices = [4*site+axis for site in order for axis in range(3)]+[4*order[1]+3, 8]
    latent_bounds = [lower[indices].tolist(), upper[indices].tolist()]
    case = {'start_latent8': start.tolist(), 'cells': cells, 'bounds': [lower.tolist(), upper.tolist()],
        'latent_bounds': latent_bounds, 'incident_keV': float(incident_keV), 'atom': atom, 'interaction_order': order}
    start9, _ = solver.exact_embedding(start, order, atom, source, incident_keV, electron_rest_keV)
    case['start_full9'] = start9.tolist()
    plan = {'source_position_mm': source.tolist(), 'electron_rest_keV': float(electron_rest_keV)}
    producers = {Path(module.__file__).name: sha256(Path(module.__file__).read_bytes()).hexdigest()
        for module in (solver, saved_step, bounded, context)}
    producers[Path(__file__).name] = sha256(Path(__file__).read_bytes()).hexdigest()
    binding = {'source_position_mm': source.tolist(), 'incident_keV': float(incident_keV),
        'electron_rest_keV': float(electron_rest_keV), 'original_atom': atom,
        'interaction_order': order, 'cells': cells, 'physical_bounds': case['bounds'],
        'initial_latent8': start.tolist(), 'identity': identity, 'config': config,
        'algorithm_identity': ALGORITHM_IDENTITY,
        'initial_saved_step': deepcopy(initial_saved_step), 'producer_sha256': producers,
        'observed_volts_sha256': sha256(np.asarray(observed, dtype='<f8', order='C').tobytes()).hexdigest(),
        'sample_times_ns_sha256': sha256(np.asarray(times, dtype='<f8').tobytes()).hexdigest()}
    binding_sha = sha256(json.dumps(binding, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    point = start.copy(); history = []; next_step = 0; reuse_receipt = None
    if resume is not None:
        if resume.get('kind') != KIND or resume.get('input_binding_sha256') != binding_sha or resume['config'] != config:
            raise ValueError('Resume must retain the exact scientific inputs, producer identity and full declared config.')
        point = np.asarray(resume['accepted_latent8'], dtype=float)
        history = deepcopy(resume['iterations']); next_step = resume['next_step_index']
        reuse_receipt = deepcopy(resume.get('initial_saved_step_reuse'))
        if type(next_step) is not int or not 0 <= next_step <= config['max_steps']:
            raise ValueError('The checkpoint step index must lie inside the unchanged declared max_steps.')
    full9, embedding = solver.exact_embedding(point, order, atom, source, incident_keV, electron_rest_keV)
    if solver._outside(full9, lower, upper):
        raise ValueError('The exact initial/accepted full9 point must remain inside its original open bounds.')

    def response(position, cell, onset):
        value = np.asarray(site_response(position, cell, onset), dtype=float)
        if value.shape != observed.shape or not np.isfinite(value).all():
            raise ValueError('A qualified response must contain finite all34 per-keV values on the original clock.')
        return value
    response.order = order
    arrays = {}; native_failure = None; gradient_info = None
    status, reason = 'stopped_max_steps', 'configured_max_steps_exhausted'

    def state(pending=False):
        return solver._json({'kind': KIND, 'input_binding_sha256': binding_sha, 'input_binding': binding,
            'algorithm_identity': ALGORITHM_IDENTITY,
            'config': config, 'accepted_latent8': point, 'accepted_full9': full9,
            'next_step_index': next_step, 'iterations': history, 'linearization_pending': pending,
            'optimization_status': status, 'stop_reason': reason, 'native_failure': native_failure,
            'initial_saved_step_reuse': reuse_receipt})

    while True:
        gradient_info = None
        try:
            if initial_saved_step is not None and next_step == 0 and not history and np.array_equal(point, start):
                diagnostic, arrays, reuse_receipt = _initial_saved_local(
                    initial_saved_step, case, plan, observed, times, identity)
                full9 = np.asarray(reuse_receipt['saved_linearization_full9'], dtype=float)
                embedding = arrays['embedding']
                if solver._outside(full9, lower, upper):
                    raise ValueError('The reused local full9 evaluation must remain in the exact original bounds.')
            else:
                # Preserve the accepted prediction if a later difference query
                # is unavailable. No fit-box stencil early exit is applied.
                prediction = context.predict(full9, cells, response, interaction_order=order)
                arrays = {'prediction_volts': prediction, 'residual': solver._residual(prediction, observed, times),
                    'jacobian_full9': None, 'jacobian_latent8': None, 'embedding': embedding,
                    'raw_jacobian_full9_volts': None}
                diagnostic, arrays = saved_step.linearize_and_step(point, case, plan, observed, times, response)
        except forward.NativePointUnavailable as error:
            native_failure = {'phase': 'accepted_point_linearization', 'full9': full9.tolist(), 'record': solver._json(error.record)}
            status, reason = 'unknown_native_response', 'native_response_unavailable'
            break
        residual = arrays['residual']; cost = float(residual@residual)
        gradient_info = _native_gradient(point, full9, arrays, latent_bounds, (lower, upper), order)
        raw = gradient_info['raw_scaled_gradient_inf']
        projected = gradient_info['native_latent_box_projected_gradient']['inf_norm']
        energy_inactive = gradient_info['exact_first_energy_bound_activity']['inactive']
        pending = history[-1] if history and history[-1].get('gradient_pending') else None
        if pending is not None:
            pending.pop('gradient_pending')
            pending.update(native_chi2_after=cost, scaled_gradient_inf_after=raw,
                native_projected_gradient_inf_after=projected,
                native_weighted_residual_rms=float(np.sqrt(np.mean(residual**2))))
        if raw <= config['scaled_gradient_inf_tol']:
            status, reason = 'numerical_converged', 'native_raw_scaled_gradient_tolerance_met'
            break
        if projected <= config['scaled_gradient_inf_tol']:
            status, reason = (('numerical_converged', 'native_latent_box_projected_gradient_tolerance_met')
                if energy_inactive else ('stopped_nonlinear_energy_kkt_unresolved',
                    'latent_box_projection_does_not_resolve_active_exact_first_energy_constraint'))
            break
        if pending is not None and (pending['relative_chi2_decrease'] <= config['relative_chi2_tol']
                and pending['scaled_step_l2'] <= config['scaled_step_tol']):
            status, reason = 'stopped_small_step', 'small_relative_decrease_and_step_without_native_gradient_convergence'
            break
        if next_step == config['max_steps']:
            break
        row = {'step_index': next_step, 'latent8_before': point.tolist(), 'full9_before': full9.tolist(),
            'native_chi2_before': cost, 'scaled_gradient_inf_before': raw,
            'native_gradient_before': gradient_info, 'local_rank': diagnostic['local_rank'],
            'scaled_jacobian_singular_values': diagnostic['scaled_jacobian_singular_values'],
            'bounded_linear_step': deepcopy(diagnostic['bounded_linear_step']), 'accepted': False, 'trials': []}
        next_step += 1
        if row['local_rank'] < 8:
            status, reason = 'stopped_rank_deficient', 'source_tangent_native_local_rank_deficient'
            row['stop_reason'] = reason; history.append(row)
            break
        local_qp = diagnostic['bounded_linear_step']
        if local_qp['status'] != 'bounded_linear_kkt_satisfied':
            status, reason = 'stopped_bounded_linear_unresolved', 'local_bounded_linear_subproblem_unresolved'
            row['stop_reason'] = reason; history.append(row)
            break
        before = point.copy(); direction = np.asarray(local_qp['step'])
        for fraction in solver.BACKTRACK_FRACTIONS:
            trial = point+fraction*direction
            try:
                trial9, trial_embedding = solver.exact_embedding(trial, order, atom, source, incident_keV, electron_rest_keV)
            except ValueError as error:
                row['trials'].append({'fraction': fraction, 'status': 'undefined_source_geometry', 'reason': str(error)})
                continue
            outside = solver._outside(trial9, lower, upper)
            if outside:
                row['trials'].append({'fraction': fraction, 'status': 'outside_declared_support',
                    'full9': trial9.tolist(), 'outside_full9_indices': outside})
                continue
            try:
                prediction = context.predict(trial9, cells, response, interaction_order=order)
                trial_r = solver._residual(prediction, observed, times)
            except forward.NativePointUnavailable as error:
                native_failure = {'phase': 'backtracking_trial', 'full9': trial9.tolist(), 'record': solver._json(error.record)}
                row['trials'].append({'fraction': fraction, 'status': 'unknown_native_response', 'native_failure': native_failure})
                status, reason = 'unknown_native_response', 'native_response_unavailable'
                break
            trial_cost = float(trial_r@trial_r)
            row['trials'].append({'fraction': fraction, 'status': 'evaluated', 'full9': trial9.tolist(),
                'native_objective_chi2': trial_cost})
            if trial_cost < cost:
                point, full9, embedding = trial, trial9, trial_embedding
                row.update(accepted=True, latent8_after=point.tolist(), full9_after=full9.tolist(),
                    native_chi2_after=trial_cost, gradient_pending=True,
                    relative_chi2_decrease=(cost-trial_cost)/max(1., cost),
                    scaled_step_l2=float(np.linalg.norm((point-before)/solver.LATENT_SCALES)))
                arrays = {'prediction_volts': prediction, 'residual': trial_r, 'jacobian_full9': None,
                    'jacobian_latent8': None, 'embedding': embedding, 'raw_jacobian_full9_volts': None}
                break
        history.append(row)
        if not row['accepted']:
            if status != 'unknown_native_response':
                only_bounds = all(trial['status'] == 'outside_declared_support' for trial in row['trials'])
                status, reason = (('stopped_boundary', 'backtracking_outside_declared_support') if only_bounds
                    else ('stopped_no_decrease', 'backtracking_did_not_reduce_native_chi2'))
            row.update(latent8_after=point.tolist(), full9_after=full9.tolist(), native_chi2_after=cost,
                scaled_gradient_inf_after=raw, native_projected_gradient_inf_after=projected, stop_reason=reason)
            break
        checkpoint(state(pending=True))

    if history and history[-1]['accepted'] and not history[-1].get('gradient_pending'):
        history[-1].setdefault('stop_reason', reason)
    result = state(pending=bool(history and history[-1].get('gradient_pending')))
    result.update(response_status='unknown' if native_failure is not None else 'available',
        attempted_steps=next_step, accepted_steps=sum(row['accepted'] for row in history),
        parameters=full9.tolist(), latent8=point.tolist(), original_atom=atom,
        interaction_order=order, source_position_mm=source.tolist(), incident_keV=float(incident_keV),
        identity=identity, sigma_V=forward.SIGMA_V, parameter_scales=solver.LATENT_SCALES.tolist(),
        parameter_order=solver.LATENT_ORDER, parameter_scale_units=['mm']*6+['keV', 'ns'],
        boundary_full9_indices=solver._stencil_boundary(full9, lower, upper),
        stencil_box_used_as_query_guard=False, final_native_gradient=gradient_info,
        local_metrics=solver._metrics(arrays, observed, times), scope=SCOPE)
    if arrays.get('residual') is not None:
        result.update(native_objective_chi2=float(arrays['residual']@arrays['residual']),
            native_weighted_residual_rms=float(np.sqrt(np.mean(arrays['residual']**2))))
    if arrays.get('jacobian_latent8') is not None:
        result['final_scaled_gradient_inf'] = gradient_info['raw_scaled_gradient_inf']
        result['final_native_projected_gradient_inf'] = gradient_info['native_latent_box_projected_gradient']['inf_norm']
    checkpoint(solver._json(result))
    return solver._json(result), arrays or None
