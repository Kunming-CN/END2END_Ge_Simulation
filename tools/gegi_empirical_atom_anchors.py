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
import gegi_empirical_compton_joint as joint


def atom_anchors(kernel, incident_keV, source_mm, r1_mm, r2_mm):
    """Return every current-bin atom and its first-energy gradient in keV/mm.

    The six derivative coordinates are r1_x, r1_y, r1_z, r2_x, r2_y, r2_z.
    The source is fixed. Unknown empirical support raises ValueError; known
    zero angular density has no conditional distribution and returns no anchors.
    Positive and zero-mass atoms in a defined conditional roster are retained.
    """
    points = np.asarray([source_mm, r1_mm, r2_mm], dtype=float)
    if (points.shape != (3, 3) or not np.isfinite(points).all() or
            not math.isfinite(incident_keV) or incident_keV <= 0.):
        raise ValueError('Use finite three-dimensional source/vertices and a positive incident energy in keV.')
    source, first, second = points
    incoming, outgoing = first-source, second-first
    radius, length = np.linalg.norm(incoming), np.linalg.norm(outgoing)
    if radius == 0. or length == 0.:
        raise ValueError('Empirical atom anchors require nondegenerate source-to-first and first-to-second geometry.')
    incoming, outgoing = incoming/radius, outgoing/length
    cosine = float(np.clip(incoming@outgoing, -1., 1.))
    first_term = (outgoing-cosine*incoming)/radius
    second_term = (incoming-cosine*outgoing)/length
    cosine_gradient = np.r_[first_term-second_term, second_term]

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
    free_derivative = incident_keV**2/rest_keV/(1.+incident_keV/rest_keV*(1.-cosine))**2
    index = 0
    for angular_index, _ in parent['angular_bin_weights']:
        for residual_index, residual in enumerate(bins[angular_index]['development_residual_atoms']):
            if not math.isfinite(residual) or not -1. <= residual <= 1.:
                raise ValueError('Use the original finite empirical residual fractions within their physical endpoints.')
            gradient = -(1.-abs(residual))*free_derivative*cosine_gradient
            result['anchors'].append({'incident_keV': float(incident_keV),
                'angular_bin_index': int(angular_index), 'residual_index': residual_index,
                'residual_value': float(residual), 'conditional_atom_mass': float(masses[index]),
                'anchor_cosine': cosine, 'first_energy_keV': float(incident_keV-values[index]),
                'first_energy_gradient6_per_mm': gradient.tolist()})
            index += 1
    if index != len(values):
        raise ValueError('Original bin/residual identities must cover the complete conditional atom roster.')
    return result
