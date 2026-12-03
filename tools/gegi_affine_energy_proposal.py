"""Normalized Gaussian slices used only to shape numerical proposals.

The slice is a density in the supplied Cartesian latent coordinates.  It does
not change a physical target or introduce a coordinate-volume Jacobian.
"""

from __future__ import annotations

import math

import numpy as np


def _array(value, shape, name):
    result = np.asarray(value, dtype=float)
    if result.shape != shape or not np.all(np.isfinite(result)):
        raise ValueError(f"{name} must be a finite array with shape {shape}")
    return result


def affine_gaussian_shape(mean, covariance, mapping, offset):
    """Normalize a full9 Gaussian restricted to ``x = mapping @ z + offset``.

    ``mapping`` has shape (9, 8) and must have full column rank.  The returned
    covariance is the inverse of ``mapping.T @ covariance^-1 @ mapping``.
    ``log_normalizer`` is the integral of the original 9D Gaussian density over
    the eight Cartesian ``z`` coordinates, with no surface-volume factor.
    """
    mean = _array(mean, (9,), "mean")
    covariance = _array(covariance, (9, 9), "covariance")
    mapping = _array(mapping, (9, 8), "mapping")
    offset = _array(offset, (9,), "offset")
    if not np.allclose(covariance, covariance.T, rtol=1e-12, atol=1e-12):
        raise ValueError("covariance must be symmetric")

    # Averaging symmetric roundoff is not a regularization: no eigenvalue or
    # diagonal correction is applied, and Cholesky must succeed unchanged.
    covariance = (covariance + covariance.T) * 0.5
    try:
        covariance_cholesky = np.linalg.cholesky(covariance)
    except np.linalg.LinAlgError as exc:
        raise ValueError("covariance must be positive definite") from exc
    whitened_mapping = np.linalg.solve(covariance_cholesky, mapping)
    whitened_offset = np.linalg.solve(covariance_cholesky, mean - offset)
    if np.linalg.matrix_rank(whitened_mapping) != 8:
        raise ValueError("mapping must have full column rank")
    precision = whitened_mapping.T @ whitened_mapping
    try:
        precision_cholesky = np.linalg.cholesky(precision)
    except np.linalg.LinAlgError as exc:
        raise ValueError("mapped precision must be positive definite") from exc

    right_hand_side = whitened_mapping.T @ whitened_offset
    latent_mean = np.linalg.solve(
        precision_cholesky.T,
        np.linalg.solve(precision_cholesky, right_hand_side),
    )
    inverse_factor = np.linalg.solve(precision_cholesky, np.eye(8))
    latent_covariance = inverse_factor.T @ inverse_factor
    residual = whitened_offset - whitened_mapping @ latent_mean
    minimum_quadratic = float(residual @ residual)
    logdet_covariance = 2.0 * float(np.log(np.diag(covariance_cholesky)).sum())
    logdet_precision = 2.0 * float(np.log(np.diag(precision_cholesky)).sum())
    log_normalizer = -0.5 * (
        minimum_quadratic
        + logdet_covariance
        + logdet_precision
        + math.log(2.0 * math.pi)
    )
    return {
        "mean": latent_mean.tolist(),
        "covariance": latent_covariance.tolist(),
        "log_normalizer": log_normalizer,
        "minimum_quadratic": minimum_quadratic,
    }


def energy_embedding(order, anchor_latent8, first_energy_keV, first_energy_gradient6):
    """Embed an affine first energy into the physical full9 parameter order.

    The full parameters are ``[r0xyz, E0, r1xyz, E1, onset]``.  Latent
    coordinates follow ``order`` and are ``[rfirstxyz, rsecondxyz, Esecond,
    onset]``.  The first energy equals ``first_energy_keV`` at the anchor and
    has the supplied gradient with respect to the six ordered positions.
    """
    order_array = np.asarray(order)
    if (
        order_array.shape != (2,)
        or order_array.dtype.kind not in "iu"
        or tuple(order_array) not in ((0, 1), (1, 0))
    ):
        raise ValueError("order must be [0, 1] or [1, 0]")
    anchor = _array(anchor_latent8, (8,), "anchor_latent8")
    gradient = _array(first_energy_gradient6, (6,), "first_energy_gradient6")
    first_energy = float(first_energy_keV)
    if not math.isfinite(first_energy):
        raise ValueError("first_energy_keV must be finite")

    mapping = np.zeros((9, 8), dtype=float)
    offset = np.zeros(9, dtype=float)
    first, second = (int(value) for value in order_array)
    for ordered_site, physical_site in enumerate((first, second)):
        mapping[4 * physical_site : 4 * physical_site + 3,
                3 * ordered_site : 3 * ordered_site + 3] = np.eye(3)
    mapping[4 * first + 3, :6] = gradient
    offset[4 * first + 3] = first_energy - float(gradient @ anchor[:6])
    mapping[4 * second + 3, 6] = 1.0
    mapping[8, 7] = 1.0
    return mapping, offset
