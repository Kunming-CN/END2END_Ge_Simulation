"""Derive bounded numerical means from sealed complete-mode ordered shapes.

Only the nine-dimensional proposal center is changed. The original covariance,
mode/order census, M1 outcomes and full-support Student-t distributions remain
unchanged. This does not refit M1, relinearize native responses, evaluate an ADC
likelihood, sample histories or establish convergence of source inference.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

import numpy as np

import gegi_bounded_gauss_newton as bounded
import gegi_multimode_full_context as shapes

context = shapes.context
base = shapes.multimode.base
W = context.W
KIND = 'gegi_multimode_bounded_numerical_means_v1'
METHOD = 'bounded_mean_only'
CERTIFICATE_POLICY = 'existing_box_solver_with_coordinate_reconstruction_diagnostic_v1'
POST_CENTER_FAILURE = 'The returned physical-coordinate center does not satisfy the existing roundoff KKT tolerance.'
CERTIFICATE_SCOPE = ('The existing full-rank box solver and its original KKT tolerance certify its '
    'scaled displacement solution. Reconstructing physical coordinates changes the floating '
    'expression: J(x-mu)-(Az+r)=J(x-x0-diag(s)z)+(Jdiag(s)-A)z+[J(x0-mu)-r]. '
    'The separately recomputed physical-coordinate gradient is retained as a diagnostic; its '
    'roundoff reconstruction error is not an independent failed QP. Original box feasibility '
    'and the unshortened radial step remain required. No physical or fit tolerance is changed.')


def bounded_mean(mean, covariance, bounds, original_fit_mean, scales):
    """Return one closed-box Mahalanobis center using the existing box-LS helper.

    For C=L L.T, J=solve(L,I) gives J.T J=C^-1. With the original M1 point
    theta0 and r=J(theta0-mu), the existing bounded displacement solver minimizes
    ||r+J delta||^2. Its radial limit covers the entire feasible displacement
    box. One-ULP outward call bounds cancel the helper's inward-nextafter open-
    bound representation, so its effective endpoints are the exact original
    closed bounds. Neither the target nor the proposal support is truncated.

    Numerical failures return unavailable guidance, never a clipped center.
    Calling this function executes a numerical QP; importing the module does not.
    """
    result = {'kind': KIND, 'status': 'unavailable_bounded_numerical_mean',
        'numerical_guidance_method': METHOD,
        'objective': '(theta-mu).T C^-1 (theta-mu)',
        'method': 'Cholesky-whitened box least squares through gegi_bounded_gauss_newton.bounded_step',
        'unbounded_mean': deepcopy(mean), 'bounds': deepcopy(bounds),
        'bounds_convention': 'original closed box: lower <= theta <= upper',
        'original_fit_mean': deepcopy(original_fit_mean), 'parameter_scales': deepcopy(scales),
        'numerical_mean': None, 'native_convergence_claim': False}
    try:
        mu, point, scale = (np.asarray(value, dtype=float) for value in
                            (mean, original_fit_mean, scales))
        box = np.asarray(bounds, dtype=float)
        covariance = base._positive_matrix(covariance, 9)
        if (mu.shape != (9,) or point.shape != (9,) or scale.shape != (9,)
                or box.shape != (2, 9) or not np.isfinite(mu).all()
                or not np.isfinite(point).all() or not np.isfinite(scale).all()
                or not np.isfinite(box).all() or np.any(scale <= 0.)
                or np.any(box[0] >= box[1]) or covariance is None):
            raise ValueError('Use a finite full9 mean, positive-definite covariance, original bounds and positive scales.')
        lower, upper = box
        if np.any(point < lower) or np.any(point > upper):
            raise ValueError('The original M1 point must lie in its exact original closed box.')
        result.update(unbounded_shift_from_original_fit=(mu-point).tolist(),
            unbounded_outside_bound_indices=np.flatnonzero((mu < lower) | (mu > upper)).tolist())
        call_lower = np.nextafter(lower, -np.inf)
        call_upper = np.nextafter(upper, np.inf)
        effective_lower, effective_upper = bounded.interior_bounds(call_lower, call_upper)
        if not (np.array_equal(effective_lower, lower) and np.array_equal(effective_upper, upper)):
            raise ArithmeticError('The helper must retain the exact original closed-box endpoints.')
        cholesky = np.linalg.cholesky(covariance)
        jacobian = np.linalg.solve(cholesky, np.eye(9))
        residual = jacobian@(point-mu)
        # Every feasible displacement is bounded componentwise by the entire
        # box width. This cap cannot change the original box-LS optimum.
        radius = float(np.nextafter(np.linalg.norm((upper-lower)/scale), np.inf))
        if not np.isfinite(radius) or radius <= 0.:
            raise ValueError('The complete feasible displacement box needs a finite positive norm bound.')
        result.update(cholesky_factor=cholesky.tolist(),
            whitened_jacobian=jacobian.tolist(), initial_whitened_residual=residual.tolist(),
            initial_objective=float(residual@residual),
            helper_bound_adapter={'rule': 'one ULP outward; helper inward nextafter restores original closed endpoints',
                'call_lower': call_lower.tolist(), 'call_upper': call_upper.tolist(),
                'effective_lower': effective_lower.tolist(), 'effective_upper': effective_upper.tolist(),
                'original_bounds_unchanged': True},
            radial_bound={'max_scaled_norm': radius,
                'rule': 'nextafter(norm((original_upper-original_lower)/parameter_scales), +inf)',
                'covers_entire_feasible_displacement_box': True})
        solver = bounded.bounded_step(jacobian, residual, point, call_lower, call_upper,
                                      scale, max_scaled_norm=radius)
        result['solver'] = solver
        center = np.asarray(solver['trial_parameters'], dtype=float)
        if (solver['status'] != 'bounded_linear_kkt_satisfied' or solver['local_rank'] != 9
                or solver['box_solution_kkt_inf'] > solver['linear_roundoff_kkt_tolerance']
                or solver['radial_limit_fraction'] != 1.):
            result['reason'] = 'The existing solver did not establish the full-rank, unshortened box optimum.'
            return result
        if center.shape != (9,) or not np.isfinite(center).all() or np.any(center < lower) or np.any(center > upper):
            result['reason'] = 'The returned center is not inside the exact original closed box.'
            return result
        final_residual = jacobian@(center-mu)
        gradient_scaled = (jacobian*scale).T@final_residual
        kkt = bounded.projected_gradient(center, gradient_scaled, call_lower, call_upper, scale)
        result.update(final_whitened_residual=final_residual.tolist(),
            objective=float(final_residual@final_residual), final_projected_gradient=kkt,
            final_center_in_original_bounds=True, certificate_policy=CERTIFICATE_POLICY,
            post_center_kkt_role='coordinate_reconstruction_diagnostic_only',
            certificate_scope=CERTIFICATE_SCOPE)
        result.update(status='available', numerical_mean=center.tolist(),
            shift_from_unbounded_mean=(center-mu).tolist(),
            shift_from_original_fit=(center-point).tolist())
    except (ValueError, ArithmeticError, np.linalg.LinAlgError) as error:
        result['reason'] = str(error)
        result['error_type'] = type(error).__name__
    return result


def recertify(root, bounded_binding):
    """Reuse a sealed bounded derivative, changing only false post-center failures.

    Already-available order records are copied exactly. Only an unavailable
    record with the original duplicate post-center rejection can reuse its
    saved full-rank, KKT-satisfied, unshortened, feasible solver center. Neither
    bounded_mean nor bounded_step, Cholesky, a fit or a scientific evaluator is
    called. Original failures remain in the bound parent artifact and in each
    corrected record's previous certificate state.
    """
    root = Path(root).resolve()
    W.require(root == W.ROOT and set(bounded_binding) == {'ref', 'sha256'},
              'Bind the exact existing project-local bounded derivative and SHA256.')
    inputs = context.Inputs(root)
    parent = inputs.read(W.safe_path(root, bounded_binding['ref']), bounded_binding['sha256'])
    W.require(parent.get('kind') == shapes.KIND and parent.get('derivation_kind') == KIND
        and parent.get('numerical_guidance_method') == METHOD
        and parent['full_parameter_order'] == base.PARAMETERS,
        'Reuse a sealed full9 bounded-mean derivative; do not solve its QPs again.')
    result = deepcopy(parent)
    reused, changed = 0, 0
    for row in result['modes']:
        for order in row['order_shapes']:
            numerical = order['bounded_mean_derivation']
            if order['status'] == numerical['status'] == 'available':
                reused += 1
                continue
            if numerical.get('reason') != POST_CENTER_FAILURE:
                continue
            solver = numerical['solver']
            center = np.asarray(solver['trial_parameters'], dtype=float)
            box = np.asarray(numerical['bounds'], dtype=float)
            # Retain every substantive condition of the original solve. This
            # entrance does not recompute or weaken the solver's KKT tolerance.
            if (solver['status'] != 'bounded_linear_kkt_satisfied' or solver['local_rank'] != 9
                    or solver['box_solution_kkt_inf'] > solver['linear_roundoff_kkt_tolerance']
                    or solver['radial_limit_fraction'] != 1. or center.shape != (9,)
                    or box.shape != (2, 9) or not np.isfinite(center).all()
                    or not np.isfinite(box).all() or np.any(center < box[0]) or np.any(center > box[1])):
                continue
            numerical['previous_certificate_state'] = {
                'status': numerical['status'], 'reason': numerical.pop('reason'),
                'numerical_mean': deepcopy(numerical['numerical_mean'])}
            numerical.update(status='available', numerical_mean=center.tolist(),
                shift_from_unbounded_mean=(center-np.asarray(numerical['unbounded_mean'])).tolist(),
                shift_from_original_fit=(center-np.asarray(numerical['original_fit_mean'])).tolist(),
                certificate_policy=CERTIFICATE_POLICY,
                post_center_kkt_role='coordinate_reconstruction_diagnostic_only',
                certificate_scope=CERTIFICATE_SCOPE, saved_solver_solution_reused=True,
                qp_solved=False)
            order['status'] = 'available'
            order['proposal_mean'] = deepcopy(numerical['numerical_mean'])
            order.pop('reason', None)
            changed += 1
        available = row['parent_shape_status'] == 'available' and all(
            order['status'] == 'available' for order in row['order_shapes'])
        row['status'] = 'available' if available else 'unavailable_bounded_numerical_mean'
        row['numerical_shape'] = ({'order_shapes': [
            {'site_permutation': order['site_permutation'], 'mean': order['proposal_mean'],
             'joint_metric': order['proposal_metric_matrix']} for order in row['order_shapes']]}
            if available else None)
    result.update(certificate_parent_bundle=deepcopy(bounded_binding),
        certificate_parent_producer_sha256=deepcopy(parent['producer_sha256']),
        certificate_policy=CERTIFICATE_POLICY, certificate_scope=CERTIFICATE_SCOPE,
        exactly_reused_available_order_records=reused, recertified_saved_solver_order_records=changed,
        status='available' if parent['parent_shape_status'] == 'available' and bool(result['modes'])
            and all(row['status'] == 'available' for row in result['modes']) else 'unavailable_complete_mode_shapes',
        mode_status_counts=dict(Counter(row['status'] for row in result['modes'])),
        order_status_counts=dict(Counter(order['status'] for row in result['modes'] for order in row['order_shapes'])),
        input_bindings=deepcopy(parent['input_bindings'])+inputs.unchanged(),
        producer_sha256={'tools/'+Path(module.__file__).name: W.sha(module.__file__)
            for module in (shapes, context, base, W)} | {'tools/'+Path(__file__).name: W.sha(__file__)},
        qp_solved=False, certificates_only=True,
        scope=parent['scope']+' Certificate-only derivative reuses every already-available order '
            'record exactly and only restores saved centers rejected by the duplicate physical-coordinate '
            'post-KKT gate. Original failures and diagnostics remain bound; no QP, covariance '
            'factorization, native, fit, noise, score or sample is recomputed.')
    return result


def build(root, shapes_binding):
    """Return a new consumer-compatible bundle; read only its bound parent JSON.

    The parent and all its raw-input/source-code bindings are retained. Raw
    native nodes, fit arrays and ADCs are not reopened or recomputed. A failure
    leaves the affected order and the complete guidance unavailable; no subset
    of modes/orders is selected or renormalized.
    """
    root = Path(root).resolve()
    W.require(root == W.ROOT, 'Use the existing project root and sealed shape bundle.')
    W.require(set(shapes_binding) == {'ref', 'sha256'}, 'Bind the exact parent shape ref and SHA256.')
    inputs = context.Inputs(root)
    parent_path = W.safe_path(root, shapes_binding['ref'])
    parent = inputs.read(parent_path, shapes_binding['sha256'])
    W.require(parent.get('kind') == shapes.KIND and parent.get('numerical_guidance_method') is None
        and parent['full_parameter_order'] == base.PARAMETERS
        and parent['original_fit_onset_reference'] == 'common_site_onset'
        and parent['proposal_onset_reference'] == 'first_interaction',
        'Derive once from the original full9 ordered full-context shape bundle.')
    rows = parent['modes']
    mode_ids = [row['mode_id'] for row in rows]
    W.require(mode_ids == parent['mode_ids'] and len(mode_ids) == parent['mode_count']
        and len(mode_ids) == len(set(mode_ids)) and parent['order_record_count'] == 2*len(rows),
        'Retain every parent mode exactly once in its original ledger order.')
    cases = {case['case_id']: case for case in parent['candidate_mode_ledger']['plan_cases']}
    W.require(len(cases) == len(parent['candidate_mode_ledger']['plan_cases']),
              'Original M1 case IDs must identify their exact bounds uniquely.')
    result = deepcopy(parent)
    for row in result['modes']:
        mode_id = row['mode_id']
        W.require(mode_id in cases and cases[mode_id]['parameter_order'] == parent['full_parameter_order']
            and cases[mode_id]['cells'] == row['cells']
            and row['parameter_order'] == parent['full_parameter_order']
            and [item['site_permutation'] for item in row['order_shapes']] == [[0, 1], [1, 0]],
            'Use the exact original mode/cell bounds and retain both photon orders.')
        row['parent_shape_status'] = row['status']
        row['numerical_guidance_method'] = METHOD
        for order in row['order_shapes']:
            original_status = order['status']
            order['parent_shape_status'] = original_status
            order['numerical_guidance_method'] = METHOD
            if original_status == 'available' and row['parent_shape_status'] == 'available':
                numerical = bounded_mean(order['proposal_mean'], order['proposal_metric_matrix'],
                    cases[mode_id]['bounds'], row['original_fit_mean'],
                    order['full_context_diagnostics']['metric']['parameter_scales'])
            else:
                numerical = {'kind': KIND, 'status': 'unavailable_parent_guidance',
                    'numerical_guidance_method': METHOD, 'numerical_mean': None,
                    'unbounded_mean': deepcopy(order.get('proposal_mean')),
                    'bounds': deepcopy(cases[mode_id]['bounds']),
                    'reason': 'The original mode/order guidance remains unavailable.'}
            order['bounded_mean_derivation'] = numerical
            order['proposal_mean'] = deepcopy(numerical['numerical_mean'])
            if numerical['status'] != 'available':
                order['status'] = 'unavailable_bounded_numerical_mean'
                order['reason'] = numerical['reason']
        available = row['parent_shape_status'] == 'available' and all(
            item['status'] == 'available' for item in row['order_shapes'])
        row['status'] = 'available' if available else 'unavailable_bounded_numerical_mean'
        row['numerical_shape'] = ({'order_shapes': [
            {'site_permutation': item['site_permutation'], 'mean': item['proposal_mean'],
             'joint_metric': item['proposal_metric_matrix']} for item in row['order_shapes']]}
            if available else None)
    result.update(parent_shape_status=parent['status'], parent_bundle=deepcopy(shapes_binding),
        numerical_guidance_method=METHOD, derivation_kind=KIND,
        parent_producer_sha256=deepcopy(parent['producer_sha256']),
        status='available' if parent['status'] == 'available' and bool(rows) and all(
            row['status'] == 'available' for row in result['modes']) else 'unavailable_complete_mode_shapes',
        mode_status_counts=dict(Counter(row['status'] for row in result['modes'])),
        order_status_counts=dict(Counter(order['status'] for row in result['modes'] for order in row['order_shapes'])),
        input_bindings=deepcopy(parent['input_bindings'])+inputs.unchanged(),
        producer_sha256={'tools/'+Path(module.__file__).name: W.sha(module.__file__)
            for module in (bounded, shapes, context, shapes.multimode, base, W)}
            | {'tools/'+Path(__file__).name: W.sha(__file__)},
        native_started=False, noise_drawn=False, likelihood_recomputed=False,
        samples_drawn=False, fit_updated=False,
        scope='Bounded numerical proposal centers only, derived from the exact sealed full-context '
            'means/covariances and each exact original M1 mode/cell box. Covariances, original fits, '
            'stopping/unknown states, all modes/orders and all mixture/floor masses are unchanged. '
            'The original closed box constrains only the new center; physical targets and full-support '
            'Student-t proposals are not truncated and need no density renormalization. Failed QPs '
            'remain unavailable without dropping modes or orders. No M1 refit, native relinearization, '
            'new waveform/noise/ADC likelihood, joint mode/order/atom coverage repair, converged '
            'source inference or calibrated uncertainty is supplied.')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--shapes-ref', help='Original ordered shape bundle ref; executes new declared QPs.')
    source.add_argument('--bounded-ref', help='Existing bounded derivative ref; certificate-only, no QP.')
    parser.add_argument('--shapes-sha256', help='Predeclared SHA256 of the original shape bundle.')
    parser.add_argument('--bounded-sha256', help='Predeclared SHA256 of the existing bounded derivative.')
    parser.add_argument('--output', type=Path, required=True, help='New project-local .local JSON artifact.')
    args = parser.parse_args()
    output = args.output.resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and not output.exists(),
              'Preserve original scientific outputs; choose a new project-local derived shape artifact.')
    W.require((args.shapes_ref is not None and args.shapes_sha256 is not None and args.bounded_sha256 is None)
        or (args.bounded_ref is not None and args.bounded_sha256 is not None and args.shapes_sha256 is None),
        'Supply the matching SHA256 for exactly one original-shapes or certificate-only input.')
    result = (build(W.ROOT, {'ref': args.shapes_ref, 'sha256': args.shapes_sha256})
        if args.shapes_ref is not None else
        recertify(W.ROOT, {'ref': args.bounded_ref, 'sha256': args.bounded_sha256}))
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as stream:
        stream.write(W.encoded(result)+b'\n')
    print(json.dumps({'output': output.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(output),
        'status': result['status'], 'mode_count': result['mode_count'],
        'order_record_count': result['order_record_count'], 'numerical_guidance_method': METHOD,
        'certificates_only': result.get('certificates_only', False),
        'qp_solved': not result.get('certificates_only', False),
        'native_started': False, 'likelihood_recomputed': False, 'fit_updated': False}))


if __name__ == '__main__':
    main()
