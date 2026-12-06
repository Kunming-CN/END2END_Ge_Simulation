"""Pure NumPy box-constrained Gauss--Newton directions, not native convergence.

Solve min ||r + J diag(scales) q||^2 on the feasible displacement box using
a bounded-variable active set, then retain the existing unit-norm radial cap.
The original native residual/backtracking and stopping tolerances are callers'
responsibility. No waveform, native worker, calibration or physical target is
changed by this linear subproblem.
"""
from __future__ import annotations

import numpy as np

KIND = 'gegi_bounded_gauss_newton_step_v1'
_EPS = np.finfo(float).eps


def interior_bounds(lower, upper):
    """Represent the original strict open box without moving its boundaries."""
    lower, upper = np.asarray(lower, dtype=float), np.asarray(upper, dtype=float)
    if (lower.ndim != 1 or upper.shape != lower.shape or not np.isfinite(lower).all()
            or not np.isfinite(upper).all() or np.any(lower >= upper)):
        raise ValueError('Use finite, strictly ordered original parameter bounds.')
    lo, hi = np.nextafter(lower, upper), np.nextafter(upper, lower)
    if np.any(lo > hi):
        raise ValueError('The open parameter interval has no representable interior.')
    return lo, hi


def _inputs(point, lower, upper, scales):
    point, scales = np.asarray(point, dtype=float), np.asarray(scales, dtype=float)
    lo, hi = interior_bounds(lower, upper)
    if (point.shape != lo.shape or scales.shape != lo.shape or not np.isfinite(point).all()
            or not np.isfinite(scales).all() or np.any(scales <= 0.) or
            np.any(point < lo) or np.any(point > hi)):
        raise ValueError('Use the original feasible interior point and finite positive parameter scales.')
    return point, lo, hi, scales


def _project(point, gradient, lower, upper):
    # These are floating-point activity tolerances, not native convergence
    # tolerances. Only the outward gradient at an active bound is removed.
    low_tol = 8*_EPS*np.maximum(1., np.maximum(np.abs(point), np.abs(lower)))
    high_tol = 8*_EPS*np.maximum(1., np.maximum(np.abs(point), np.abs(upper)))
    at_lo, at_hi = point-lower <= low_tol, upper-point <= high_tol
    projected = gradient.copy()
    projected[(at_lo & (gradient > 0.)) | (at_hi & (gradient < 0.)) | (lower == upper)] = 0.
    return projected, at_lo, at_hi


def projected_gradient(point, gradient_scaled, lower, upper, scales):
    """KKT residual of the native objective in the original scaled box.

    ``gradient_scaled`` is (J diag(scales))^T r for objective chi2/2.
    A raw gradient need not vanish at a constrained stationary boundary.
    """
    point, lo, hi, scales = _inputs(point, lower, upper, scales)
    gradient = np.asarray(gradient_scaled, dtype=float)
    if gradient.shape != point.shape or not np.isfinite(gradient).all():
        raise ValueError('Use the finite native gradient in the same scaled parameter order.')
    value, at_lo, at_hi = _project(point/scales, gradient, lo/scales, hi/scales)
    return {'gradient': value.tolist(), 'inf_norm': float(np.max(np.abs(value))),
        'raw_inf_norm': float(np.max(np.abs(gradient))),
        'lower_active_indices': np.flatnonzero(at_lo).tolist(),
        'upper_active_indices': np.flatnonzero(at_hi).tolist(),
        'definition': 'Scaled KKT residual: retain free/inward gradient, remove only outward gradient at a representably active original bound.'}


def bounded_step(jacobian, residual, point, lower, upper, scales, *, max_scaled_norm=1., max_iterations=None):
    """Return a feasible box-LS direction plus native/current KKT diagnostics.

    The box optimum is solved before radial limiting; clipping an unconstrained
    least-squares direction is not this algorithm. Box-solution KKT and current
    native projected gradient are reported separately, neither establishes that
    a later nonlinear/native backtracking step converged.
    """
    point, lo, hi, scales = _inputs(point, lower, upper, scales)
    jacobian, residual = np.asarray(jacobian, dtype=float), np.asarray(residual, dtype=float)
    if (jacobian.ndim != 2 or residual.ndim != 1 or jacobian.shape != (len(residual), len(point))
            or not len(residual) or not np.isfinite(jacobian).all() or not np.isfinite(residual).all()
            or not np.isfinite(max_scaled_norm) or max_scaled_norm <= 0.):
        raise ValueError('Use finite original J/r, matching scaled parameters and a positive norm limit.')
    n = len(point); limit = 100*(n+1)**2 if max_iterations is None else max_iterations
    if type(limit) is not int or limit <= 0:
        raise ValueError('Use a positive active-set iteration limit.')
    matrix = jacobian*scales
    singular = np.linalg.svd(matrix, compute_uv=False)
    rank = int(np.linalg.matrix_rank(matrix)); norm_a = float(singular[0]) if len(singular) else 0.
    low, high = (lo-point)/scales, (hi-point)/scales
    current = np.zeros(n); active = np.zeros(n, dtype=np.int8)
    active[low == high] = 2; current[low == high] = low[low == high]
    hits, releases = [], []; status = 'bounded_linear_iteration_limit'; kkt = None
    for iteration in range(limit):
        free = active == 0; fixed = ~free; candidate = current.copy()
        if np.any(free):
            rhs = -residual-matrix[:, fixed]@current[fixed]
            candidate[free] = np.linalg.lstsq(matrix[:, free], rhs, rcond=None)[0]
        violates = free & ((candidate < low) | (candidate > high))
        if np.any(violates):
            # Move along a feasible segment to its first bound, fix that
            # variable, and solve the remaining free linear problem again.
            direction = candidate-current; indices = np.flatnonzero(violates)
            fractions = np.asarray([(low[j]-current[j])/direction[j] if candidate[j] < low[j]
                                    else (high[j]-current[j])/direction[j] for j in indices])
            local = int(np.argmin(fractions)); j = int(indices[local]); fraction = float(fractions[local])
            if not -32*_EPS <= fraction <= 1.+32*_EPS:
                raise ArithmeticError('Active-set interpolation left its feasible segment.')
            current += min(1., max(0., fraction))*direction
            # Feasible interpolation can round one ulp outside its box.
            current = np.minimum(high, np.maximum(low, current))
            side = -1 if candidate[j] < low[j] else 1
            current[j] = low[j] if side == -1 else high[j]; active[j] = side
            hits.append({'iteration': iteration, 'parameter_index': j, 'side': 'lower' if side == -1 else 'upper'})
            continue
        current = candidate
        linear_residual = matrix@current+residual; gradient = matrix.T@linear_residual
        projected, _, _ = _project(current, gradient, low, high)
        tolerance = 64*_EPS*max(1., norm_a*(float(np.linalg.norm(residual))+norm_a*float(np.linalg.norm(current))))
        kkt = float(np.max(np.abs(projected)))
        if kkt <= tolerance:
            status = 'bounded_linear_kkt_satisfied'; break
        violations = np.zeros(n)
        violations[active == -1] = np.maximum(-gradient[active == -1], 0.)
        violations[active == 1] = np.maximum(gradient[active == 1], 0.)
        j = int(np.argmax(violations))
        if violations[j] <= tolerance:
            status = 'bounded_linear_numerically_unresolved'; break
        active[j] = 0; releases.append({'iteration': iteration, 'parameter_index': j})
    else:
        linear_residual = matrix@current+residual; gradient = matrix.T@linear_residual
        projected, _, _ = _project(current, gradient, low, high)
        kkt = float(np.max(np.abs(projected)))
        tolerance = 64*_EPS*max(1., norm_a*(float(np.linalg.norm(residual))+norm_a*float(np.linalg.norm(current))))
    raw_gradient = matrix.T@residual
    projected_current = projected_gradient(point, raw_gradient, lower, upper, scales)
    norm = float(np.linalg.norm(current)); fraction = min(1., max_scaled_norm/norm) if norm else 1.
    scaled_step = current*fraction
    trial = point+scales*scaled_step
    # This only contains roundoff in a previously solved feasible displacement;
    # it is not projection/clipping of an unconstrained GN solution.
    trial = np.minimum(hi, np.maximum(lo, trial))
    step = trial-point; scaled_step = step/scales
    roundoff_corrections = 0
    while np.linalg.norm(scaled_step) > max_scaled_norm:
        # Subtracting the physical coordinates can round a unit scaled step
        # just above one. Move inward by machine roundoff, not a new fit tol.
        fraction = np.nextafter(fraction*max_scaled_norm/np.linalg.norm(scaled_step), 0.)*(1.-64*_EPS)
        trial = np.minimum(hi, np.maximum(lo, point+scales*current*fraction))
        step = trial-point; scaled_step = step/scales; roundoff_corrections += 1
    change = matrix@scaled_step
    predicted = -float(2.*(residual@change)+change@change)
    return {'kind': KIND, 'status': status, 'step': step.tolist(), 'trial_parameters': trial.tolist(),
        'scaled_step': scaled_step.tolist(), 'scaled_step_l2': float(np.linalg.norm(scaled_step)),
        'max_scaled_norm': float(max_scaled_norm), 'radial_limit_fraction': fraction,
        'radius_roundoff_corrections': roundoff_corrections,
        'box_step_scaled': current.tolist(), 'box_solution_kkt_inf': kkt,
        'linear_roundoff_kkt_tolerance': tolerance, 'active_set_iterations': iteration+1,
        'bound_hits': hits, 'bound_releases': releases, 'active_set': active.tolist(),
        'local_rank': rank, 'scaled_jacobian_singular_values': singular.tolist(),
        'initial_projected_gradient': projected_current, 'initial_raw_scaled_gradient': raw_gradient.tolist(),
        'predicted_chi2_decrease': predicted, 'native_convergence_claim': False,
        'scope': 'Original open physical bounds represented by inward nextafter endpoints; bounded scaled linear LS then unchanged norm cap. Actual nonlinear/native decrease and convergence require the original caller evaluations.'}
