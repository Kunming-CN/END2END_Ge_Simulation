"""Local Gaussian proposal covariance after removing both electronics poles.

Inputs are the saved, channel-major full-nine-parameter Jacobian and residual
from ``gegi_native_forward_refinement.linearize``: the original feedback pole
has already been projected out and both arrays are already sigma-whitened.
The residual convention is model minus observation.

This is a proposal approximation on the supplied sample times only. It neither
recovers unsaved likelihood samples nor replaces the exact-bin ADC target.
"""
from __future__ import annotations

import math

import numpy as np

import gegi_candidate_adc_window as window
import gegi_digital_readout as digital

KIND = 'gegi_conditional_local_gaussian_proposal_metric_v1'
PARAMETER_SCALES = (.25, .25, .25, 10., .25, .25, .25, 10., 2.)
PARAMETER_ORDER = ('x1_mm', 'y1_mm', 'z1_mm', 'energy1_keV',
                   'x2_mm', 'y2_mm', 'z2_mm', 'energy2_keV', 'onset_ns')


def _covariance(jacobian, scales):
    """The existing scaled-SVD inverse, with no ridge or pseudoinverse."""
    scaled = jacobian*scales
    _, singular, right = np.linalg.svd(scaled, full_matrices=False)
    tolerance = float(singular[0]*max(scaled.shape)*np.finfo(float).eps)
    rank = int(np.count_nonzero(singular > tolerance))
    result = {'rank': rank, 'singular_values': singular.tolist(), 'rank_tolerance': tolerance}
    if rank != len(scales):
        return None, result
    inverse = (right.T/singular**2)@right
    matrix = inverse*scales[:, None]*scales[None, :]
    return (matrix+matrix.T)/2., result


def proposal_metric(jacobian, residual, times_ns, *, parameter_scales=PARAMETER_SCALES):
    """Return a physical-parameter covariance and unconstrained linear GN shift.

    The two-pole nuisance space contains the old single-pole space, so applying
    its orthogonal complement to the saved arrays equals direct projection of
    their unavailable raw predecessors: P2 P1 = P2. Per-channel whitening is
    unchanged. The returned shift solves J2 delta = -r2; it does not update any
    fit or certify a decrease in the nonlinear exact-bin target.
    """
    jacobian, residual, times, scales = (np.asarray(value, dtype=float) for value in
                                       (jacobian, residual, times_ns, parameter_scales))
    if (times.ndim != 1 or len(times) < 3 or not np.isfinite(times).all() or
            np.any(np.diff(times) <= 0.) or jacobian.shape != (34*len(times), 9) or
            residual.shape != (34*len(times),) or not np.isfinite(jacobian).all() or
            not np.isfinite(residual).all() or scales.shape != (9,) or
            not np.isfinite(scales).all() or np.any(scales <= 0.)):
        raise ValueError('Use finite channel-major all34 full9 arrays, increasing sample times and positive parameter scales.')

    poles = np.exp(-times[:, None]/np.asarray(window.POLE_TAUS_NS))
    old_pole = np.exp(-times/float(digital._TAU))
    if not np.isfinite(poles).all() or not np.isfinite(old_pole).all():
        raise ValueError('Homogeneous pole samples must be finite on the supplied times.')
    basis, singular, _ = np.linalg.svd(poles, full_matrices=False)
    pole_tolerance = float(singular[0]*max(poles.shape)*np.finfo(float).eps)
    pole_rank = int(np.count_nonzero(singular > pole_tolerance))
    if pole_rank != 2:
        raise ValueError('The two target homogeneous poles must be numerically independent on these sample times.')
    basis = basis[:, :pole_rank]
    nesting_error = float(np.linalg.norm(old_pole-basis@(basis.T@old_pole))/np.linalg.norm(old_pole))
    nesting_tolerance = max(len(times), 3)*np.finfo(float).eps
    if nesting_error > nesting_tolerance:
        raise ValueError('The original single-pole space is not contained in the target two-pole space.')

    # The scalar sigma used by the saved fit commutes with each projection.
    # Verify the advertised input convention before applying the nested one.
    old_unit = old_pole/np.linalg.norm(old_pole)
    saved_j = jacobian.reshape(34, len(times), 9)
    saved_r = residual.reshape(34, len(times))
    old_j_component = np.einsum('t,ctp->cp', old_unit, saved_j)
    old_r_component = saved_r@old_unit
    input_tolerance = max(jacobian.shape)*np.finfo(float).eps
    if (np.linalg.norm(old_j_component) > input_tolerance*np.linalg.norm(jacobian) or
            np.linalg.norm(old_r_component) > input_tolerance*np.linalg.norm(residual)):
        raise ValueError('Inputs must already have the original single-pole projection and sigma whitening.')

    projected_j = saved_j-np.einsum('tk,ckp->ctp', basis, np.einsum('tk,ctp->ckp', basis, saved_j))
    projected_r = saved_r-(saved_r@basis)@basis.T
    projected_j = projected_j.reshape(jacobian.shape)
    projected_r = projected_r.ravel()
    original_metric, original = _covariance(jacobian, scales)
    metric, target = _covariance(projected_j, scales)
    shift = None
    if metric is not None:
        step, _, _, _ = np.linalg.lstsq(projected_j*scales, -projected_r, rcond=None)
        shift = (step*scales).tolist()

    return {'kind': KIND, 'status': 'available' if metric is not None else 'unavailable_rank_deficient',
            'original_rank': original['rank'], 'new_rank': target['rank'],
            'metric': None if metric is None else metric.tolist(), 'shift': shift,
            'original_metric': None if original_metric is None else original_metric.tolist(),
            'parameter_order': list(PARAMETER_ORDER), 'parameter_scales': scales.tolist(),
            'metric_definition': 'Inverse projected Gauss-Newton information (J2.T J2)^-1 in the original physical parameter coordinates; Gaussian proposal covariance only.',
            'diagnostics': {'channels': 34, 'samples_per_channel': len(times),
                'original_pole_tau_ns': float(digital._TAU), 'target_pole_taus_ns': list(window.POLE_TAUS_NS),
                'target_pole_rank': pole_rank, 'target_pole_singular_values': singular.tolist(),
                'target_pole_rank_tolerance': pole_tolerance,
                'single_pole_span_relative_residual': nesting_error, 'nesting_tolerance': nesting_tolerance,
                'input_single_pole_jacobian_component_norm': float(np.linalg.norm(old_j_component)),
                'input_single_pole_residual_component_norm': float(np.linalg.norm(old_r_component)),
                'original_scaled_jacobian': original, 'two_pole_scaled_jacobian': target,
                'original_residual_chi2': float(residual@residual),
                'two_pole_residual_chi2': float(projected_r@projected_r),
                'saved_whitening_sigma_V': math.sqrt(digital._PROFILE['optional_noise_rms_V']**2+digital._LSB_V**2/12.),
                'whitening_scope': 'The saved Gaussian sigma includes quantization variance. No rewhitening is performed; exact-bin target evaluations keep their original pre-ADC noise and bins.'},
            'scope': 'Local Gaussian proposal diagnostic on the supplied samples only. No missing full-window samples, fit update, native response, noise draw, exact-bin score or calibrated uncertainty is supplied.'}
