"""Local Cartesian proposal shapes on an exact first-energy constraint."""

from __future__ import annotations

import math

import numpy as np

from gegi_affine_energy_proposal import affine_gaussian_shape, energy_embedding


def nonlinear_energy_gaussian_shape(
    mean9, cov9, order, anchor8, energy_and_gradient, *, max_steps=12,
    gradient_tolerance=1.e-5, step_tolerance=1.e-9,
):
    """Minimize the exact full9 quadratic from the ordered Cartesian8 anchor.

    The callback takes six ordered positions in mm and returns first deposited
    energy in keV and its analytic gradient in keV/mm. A trial with undefined
    geometry may raise ValueError. The exact half-quadratic determines every
    accepted step. Both tolerances are in the local whitened tangent metric,
    which combines the position, energy, and onset coordinates without units.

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
    for steps in range(max_steps+1):
        mapping, _ = energy_embedding(order, point, energy_keV, energy_gradient)
        # Solve the tangent affine Gaussian in offsets from the exact point.
        tangent = affine_gaussian_shape(centered, covariance, mapping, zero9)
        direction = np.asarray(tangent['mean'])
        whitened_direction = np.linalg.solve(lower, mapping@direction)
        direction_squared = float(whitened_direction@whitened_direction)
        tangent_gradient_norm = math.sqrt(direction_squared)
        if tangent_gradient_norm <= gradient_tolerance:
            status = 'converged'
            break
        if steps == max_steps:
            status = 'max_steps_reached'
            break

        fraction = 1.
        accepted = False
        while fraction*tangent_gradient_norm > step_tolerance:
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
            if steps == 0 and fraction == 1.:
                initial_affine_error = energy_error
            full_change = cartesian@displacement
            full_change[energy_index] = energy_change
            whitened_change = np.linalg.solve(lower, full_change)
            # Difference of the two exact quadratics without subtracting
            # large, nearly equal squared norms near stationarity.
            reduction = float(whitened_change@(2.*residual-whitened_change))
            if reduction >= 2.e-4*fraction*direction_squared:
                point, energy_keV, energy_gradient = trial, trial_energy, trial_gradient
                centered = mean-cartesian@point
                centered[energy_index] -= energy_keV
                residual = np.linalg.solve(lower, centered)
                last_step_error = energy_error
                accepted = True
                break
            fraction *= .5
            backtracks += 1
        if not accepted:
            status = 'line_search_no_progress'
            break

    final_quadratic = float(residual@residual)
    exact_gradient = -mapping.T@np.linalg.solve(lower.T, residual)
    return {
        'mean': point.tolist(),
        'covariance': tangent['covariance'],
        'log_normalizer': tangent['log_normalizer']-.5*(final_quadratic-tangent['minimum_quadratic']),
        'minimum_quadratic': final_quadratic,
        'diagnostics': {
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
        },
    }
