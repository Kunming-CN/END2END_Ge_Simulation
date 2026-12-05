"""Local Cartesian proposal shapes on an exact first-energy constraint."""

from __future__ import annotations

import math

import numpy as np

from gegi_affine_energy_proposal import affine_gaussian_shape, energy_embedding


def nonlinear_energy_gaussian_shape(
    mean9, cov9, order, anchor8, energy_and_gradient, *, max_steps=12,
    gradient_tolerance=1.e-5, step_tolerance=1.e-9, energy_hessian=None,
):
    """Minimize the exact full9 quadratic from the ordered Cartesian8 anchor.

    The callback takes six ordered positions in mm and returns first deposited
    energy in keV and its analytic gradient in keV/mm. A trial with undefined
    geometry may raise ValueError. The exact half-quadratic determines every
    accepted step. Both tolerances are in the local whitened tangent metric,
    which combines the position, energy, and onset coordinates without units.
    When supplied, ``energy_hessian`` returns the analytic six-position
    Hessian in keV/mm². Use Newton steps where the exact half-quadratic Hessian
    is positive definite and Gauss-Newton steps elsewhere.

    Return a normalized Gaussian centered at the last accepted point. Its
    covariance is the inverse tangent Gauss-Newton metric there. The numerical
    log weight integrates that centered quadratic with the original full9
    density evaluated at the exact point. It uses Cartesian8 volume, with no
    surface Jacobian or exact-Hessian claim. Retain a finite shape and explicit
    status if the local solve stops without satisfying the gradient tolerance.
    """
    if (type(max_steps) is not int or max_steps < 1 or not math.isfinite(gradient_tolerance)
            or not math.isfinite(step_tolerance) or not 0. < step_tolerance < gradient_tolerance):
        raise ValueError('Use a positive iteration count and 0 < step_tolerance < gradient_tolerance.')
    mean = np.asarray(mean9, dtype=float)
    covariance = np.asarray(cov9, dtype=float)
    point = np.asarray(anchor8, dtype=float)
    if (mean.shape != (9,) or covariance.shape != (9, 9) or not np.isfinite(mean).all()
            or not np.isfinite(covariance).all()
            or not np.allclose(covariance, covariance.T, rtol=1.e-12, atol=1.e-12)):
        raise ValueError('Use a finite full9 mean and finite symmetric full9 covariance.')
    covariance = (covariance+covariance.T)*0.5
    try:
        lower = np.linalg.cholesky(covariance)
    except np.linalg.LinAlgError as exc:
        raise ValueError('Full9 covariance must be positive definite.') from exc

    cartesian, zero9 = energy_embedding(order, point, 0., np.zeros(6))
    energy_index = 4*order[0]+3
    energy_keV, energy_gradient = energy_and_gradient(point[:6])
    centered = mean-cartesian@point
    centered[energy_index] -= energy_keV
    residual = np.linalg.solve(lower, centered)
    initial_quadratic = float(residual@residual)
    initial_affine_error = None
    last_step_error = None
    backtracks = 0
    exact_hessian_steps = 0
    for steps in range(max_steps+1):
        mapping, _ = energy_embedding(order, point, energy_keV, energy_gradient)
        # Solve the tangent affine Gaussian in offsets from the exact point.
        tangent = affine_gaussian_shape(centered, covariance, mapping, zero9)
        direction = np.asarray(tangent['mean'])
        whitened_direction = np.linalg.solve(lower, mapping@direction)
        direction_squared = float(whitened_direction@whitened_direction)
        tangent_gradient_norm = math.sqrt(direction_squared)
        exact_lower = None
        if energy_hessian is not None:
            energy_curvature = np.asarray(energy_hessian(point[:6]), dtype=float)
            if (energy_curvature.shape != (6, 6) or not np.isfinite(energy_curvature).all()
                    or not np.allclose(energy_curvature, energy_curvature.T, rtol=1.e-12, atol=1.e-12)):
                raise ValueError('The first-energy Hessian must be a finite symmetric 6x6 matrix.')
            precision_residual = np.linalg.solve(lower.T, residual)
            whitened_mapping = np.linalg.solve(lower, mapping)
            curvature = whitened_mapping.T@whitened_mapping
            curvature[:6, :6] -= precision_residual[energy_index]*energy_curvature
            try:
                exact_lower = np.linalg.cholesky(curvature)
            except np.linalg.LinAlgError:
                pass
        if tangent_gradient_norm <= gradient_tolerance:
            status = ('stationary_nonpositive_hessian' if energy_hessian is not None and exact_lower is None
                      else 'converged')
            break
        if steps == max_steps:
            status = 'max_steps_reached'
            break

        step_norm = tangent_gradient_norm
        predicted_descent = direction_squared
        if exact_lower is not None:
            if steps == 0:
                affine_trial = point+direction
                try:
                    affine_energy, _ = energy_and_gradient(affine_trial[:6])
                except ValueError:
                    pass
                else:
                    initial_affine_error = float(affine_energy-energy_keV
                                                 -np.dot(energy_gradient, (affine_trial-point)[:6]))
            gradient = -mapping.T@precision_residual
            newton_whitened = np.linalg.solve(exact_lower, -gradient)
            direction = np.linalg.solve(exact_lower.T, newton_whitened)
            step_norm = float(np.linalg.norm(whitened_mapping@direction))
            predicted_descent = float(newton_whitened@newton_whitened)

        fraction = 1.
        accepted = False
        while fraction*step_norm > step_tolerance:
            trial = point+fraction*direction
            if np.array_equal(trial, point):
                break
            try:
                trial_energy, trial_gradient = energy_and_gradient(trial[:6])
            except ValueError:
                fraction *= .5
                backtracks += 1
                continue

            displacement = trial-point
            energy_change = trial_energy-energy_keV
            energy_error = float(energy_change-np.dot(energy_gradient, displacement[:6]))
            if steps == 0 and fraction == 1. and exact_lower is None:
                initial_affine_error = energy_error
            full_change = cartesian@displacement
            full_change[energy_index] = energy_change
            whitened_change = np.linalg.solve(lower, full_change)
            # Difference of the two exact quadratics without subtracting
            # large, nearly equal squared norms near stationarity.
            reduction = float(whitened_change@(2.*residual-whitened_change))
            if reduction >= 2.e-4*fraction*predicted_descent:
                point, energy_keV, energy_gradient = trial, trial_energy, trial_gradient
                centered = mean-cartesian@point
                centered[energy_index] -= energy_keV
                residual = np.linalg.solve(lower, centered)
                last_step_error = energy_error
                exact_hessian_steps += int(exact_lower is not None)
                accepted = True
                break
            fraction *= .5
            backtracks += 1
        if not accepted:
            status = 'line_search_no_progress'
            break

    final_quadratic = float(residual@residual)
    exact_gradient = -mapping.T@np.linalg.solve(lower.T, residual)
    diagnostics = {
        'status': status,
        'steps': steps,
        'backtracks': backtracks,
        'initial_exact_quadratic': initial_quadratic,
        'final_exact_quadratic': final_quadratic,
        'initial_energy_linearization_error_keV': initial_affine_error,
        'last_step_energy_linearization_error_keV': last_step_error,
        'final_first_energy_keV': float(energy_keV),
        'final_half_quadratic_gradient': exact_gradient.tolist(),
        'final_tangent_gradient_norm': tangent_gradient_norm,
    }
    if energy_hessian is not None:
        diagnostics.update(exact_hessian_steps=exact_hessian_steps,
                           gauss_newton_steps=steps-exact_hessian_steps,
                           final_exact_hessian_positive_definite=exact_lower is not None)
    return {
        'mean': point.tolist(),
        'covariance': tangent['covariance'],
        'log_normalizer': tangent['log_normalizer']-.5*(final_quadratic-tangent['minimum_quadratic']),
        'minimum_quadratic': final_quadratic,
        'diagnostics': diagnostics,
    }
