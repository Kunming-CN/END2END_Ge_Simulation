"""Original empirical-residual anchors for a local Cartesian proposal.

The physical kernel, angular mixture and residual atoms are unchanged. An atom
identity is (incident_keV, angular_bin_index, residual_index), not its changing
position in the current angle's conditional roster. Energy derivatives hold
that original residual fixed; they do not differentiate the mixture weights.
"""
from __future__ import annotations

import math

import numpy as np

import gegi_compton_energy_kernel as energy


def _cosine_derivatives(source, first, second, *, hessian=False):
    incoming, outgoing = first-source, second-first
    radius, length = np.linalg.norm(incoming), np.linalg.norm(outgoing)
    if radius == 0. or length == 0.:
        raise ValueError('Empirical atom anchors require nondegenerate source-to-first and first-to-second geometry.')
    incoming, outgoing = incoming/radius, outgoing/length
    cosine = float(np.clip(incoming@outgoing, -1., 1.))
    first_term = (outgoing-cosine*incoming)/radius
    second_term = (incoming-cosine*outgoing)/length
    gradient = np.r_[first_term-second_term, second_term]
    if not hessian:
        return cosine, gradient

    # Differentiate with respect to the two segment vectors, then transfer
    # from (first-source, second-first) to the two ordered vertex positions.
    incoming_projection = np.eye(3)-np.outer(incoming, incoming)
    outgoing_projection = np.eye(3)-np.outer(outgoing, outgoing)
    first_cross = np.outer(incoming, first_term)
    second_cross = np.outer(outgoing, second_term)
    incoming_curvature = -(first_cross+first_cross.T)/radius-cosine*incoming_projection/radius**2
    outgoing_curvature = -(second_cross+second_cross.T)/length-cosine*outgoing_projection/length**2
    mixed = (incoming_projection@outgoing_projection)/(radius*length)
    vertex_mixed = mixed-outgoing_curvature
    curvature = np.block([
        [incoming_curvature-(mixed+mixed.T)+outgoing_curvature, vertex_mixed],
        [vertex_mixed.T, outgoing_curvature],
    ])
    return cosine, gradient, curvature


def _first_energy_cosine_derivative(residual, incident_keV, rest_keV, cosine):
    free_derivative = incident_keV**2/rest_keV/(1.+incident_keV/rest_keV*(1.-cosine))**2
    return -(1.-abs(residual))*free_derivative


def _fixed_atom_cosine(
    residual_value, incident_keV, electron_rest_keV, source_position_mm, ordered_position6,
    *, hessian=False,
):
    source = np.asarray(source_position_mm, dtype=float)
    positions = np.asarray(ordered_position6, dtype=float)
    if (source.shape != (3,) or positions.shape != (6,) or not np.isfinite(source).all() or
            not np.isfinite(positions).all() or not math.isfinite(incident_keV) or incident_keV <= 0. or
            not math.isfinite(electron_rest_keV) or electron_rest_keV <= 0.):
        raise ValueError('Use finite ordered vertices and source, and positive incident and electron rest energies in keV.')
    if not math.isfinite(residual_value) or not -1. <= residual_value <= 1.:
        raise ValueError('Use an original finite empirical residual fraction within its physical endpoints.')
    return _cosine_derivatives(source, positions[:3], positions[3:], hessian=hessian)


def empirical_atom_first_energy_and_gradient(
    residual_value, incident_keV, electron_rest_keV, source_position_mm, ordered_position6,
):
    """Evaluate one fixed original residual at ordered vertices in millimeters.

    Return first deposited energy in keV and the analytic gradient in keV/mm.
    The residual and the source are held fixed, independently of which angular
    bins would contribute at the supplied positions.
    """
    cosine, cosine_gradient = _fixed_atom_cosine(
        residual_value, incident_keV, electron_rest_keV, source_position_mm, ordered_position6,
    )
    free_outgoing = energy.free_outgoing(incident_keV, cosine, electron_rest_keV)
    if residual_value > 0.:
        outgoing = incident_keV-(1.-residual_value)*(incident_keV-free_outgoing)
    else:
        outgoing = free_outgoing*(1.+residual_value)
    gradient = _first_energy_cosine_derivative(residual_value, incident_keV, electron_rest_keV, cosine)*cosine_gradient
    return float(incident_keV-outgoing), gradient


def empirical_atom_first_energy_hessian(
    residual_value, incident_keV, electron_rest_keV, source_position_mm, ordered_position6,
):
    """Return the fixed original atom's analytic vertex Hessian in keV/mm²."""
    cosine, gradient, hessian = _fixed_atom_cosine(
        residual_value, incident_keV, electron_rest_keV, source_position_mm, ordered_position6,
        hessian=True,
    )
    derivative = _first_energy_cosine_derivative(residual_value, incident_keV, electron_rest_keV, cosine)
    free_outgoing = energy.free_outgoing(incident_keV, cosine, electron_rest_keV)
    second_derivative = 2.*derivative*free_outgoing/electron_rest_keV
    return derivative*hessian+second_derivative*np.outer(gradient, gradient)


def atom_anchors(kernel, incident_keV, source_mm, r1_mm, r2_mm):
    """Return every current-bin atom and its first-energy gradient in keV/mm.

    The six derivative coordinates are r1_x, r1_y, r1_z, r2_x, r2_y, r2_z.
    The source is fixed. Unknown empirical support raises ValueError; known
    zero angular density has no conditional distribution and returns no anchors.
    Positive and zero-mass atoms in a defined conditional roster are retained.
    """
    import gegi_empirical_compton_joint as joint

    points = np.asarray([source_mm, r1_mm, r2_mm], dtype=float)
    if (points.shape != (3, 3) or not np.isfinite(points).all() or
            not math.isfinite(incident_keV) or incident_keV <= 0.):
        raise ValueError('Use finite three-dimensional source/vertices and a positive incident energy in keV.')
    cosine, cosine_gradient = _cosine_derivatives(*points)

    parent = energy.conditional_nodes(kernel, incident_keV, cosine)
    if parent['weights'] is None:
        raise ValueError('Empirical atom anchors unavailable: '+parent['status'])
    nodes = joint.joint_nodes(kernel, incident_keV, cosine)
    result = {'status': nodes['status'], 'cosine': cosine,
              'cosine_gradient6_per_mm': cosine_gradient.tolist(),
              'angular_density_per_sr': nodes['angular_density_per_sr'], 'anchors': []}
    if nodes['weights'] is None:
        if nodes['status'] == 'zero_empirical_angular_density':
            return result
        raise ValueError('Empirical atom anchors unavailable: '+nodes['status'])

    values, masses = nodes['outgoing_energies_keV'], nodes['weights']
    if (not np.array_equal(values, parent['outgoing_energies_keV']) or
            not np.isfinite(values).all() or np.any((values <= 0.) | (values > incident_keV)) or
            not np.isfinite(masses).all() or np.any(masses < 0.) or
            not math.isclose(math.fsum(masses), 1., rel_tol=0., abs_tol=8*np.finfo(float).eps)):
        raise ValueError('Require the unchanged physical empirical energy roster and unit conditional atom mass.')
    line = kernel['incident_energies_keV'].index(incident_keV)
    bins = kernel['incident_groups'][line]['livermore_bins']
    rest_keV = kernel['native_metadata']['native_electron_rest_keV']
    index = 0
    for angular_index, _ in parent['angular_bin_weights']:
        for residual_index, residual in enumerate(bins[angular_index]['development_residual_atoms']):
            if not math.isfinite(residual) or not -1. <= residual <= 1.:
                raise ValueError('Use the original finite empirical residual fractions within their physical endpoints.')
            gradient = _first_energy_cosine_derivative(residual, incident_keV, rest_keV, cosine)*cosine_gradient
            result['anchors'].append({'incident_keV': float(incident_keV),
                'angular_bin_index': int(angular_index), 'residual_index': residual_index,
                'residual_value': float(residual), 'conditional_atom_mass': float(masses[index]),
                'anchor_cosine': cosine, 'first_energy_keV': float(incident_keV-values[index]),
                'first_energy_gradient6_per_mm': gradient.tolist()})
            index += 1
    if index != len(values):
        raise ValueError('Original bin/residual identities must cover the complete conditional atom roster.')
    return result
