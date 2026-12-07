"""Analytic deterministic energy/flight embedding of a fixed ordered photon chain.

Free coordinates are ordered positions3N, then terminal deposit for escape,
then first_interaction_onset_ns. Output rows repeat [x,y,z,E_deposit,t] per
vertex, t=first_onset+cumulative internal L/c. Source-to-first flight remains
separate metadata. The original empirical atom residual and its native-kernel
electron rest are fixed; later canonical KN uses the existing continuation
electron-rest constant, not a silently unified value.

This local map differentiates neither empirical angular-bin/atom masses nor
identity switches. It adds no density Jacobian, N/order prior, 1/N!, fitter or
convergence claim, and does not certify empirical angular support at a new point.
"""
from __future__ import annotations

from copy import deepcopy
import math

import numpy as np

import gegi_empirical_atom_anchors as anchors
from gegi_imaging import ELECTRON_REST_KEV

KIND = 'gegi_fixed_atom_ordered_photon_chain_embedding_v1'
C_MM_PER_NS = 299.792458  # Exact c in mm/ns, identical to the existing native bridge.


def parameter_layout(vertex_count, branch):
    """Return explicit free and output names/units; no finite-N ceiling."""
    if type(vertex_count) is not int or vertex_count < 2 or branch not in ('absorption', 'escape'):
        raise ValueError('Declare a fixed integer N>=2 and absorption or escape branch')
    names = [f'vertex_{i}_{axis}_mm' for i in range(vertex_count) for axis in ('x', 'y', 'z')]
    units = ['mm']*(3*vertex_count)
    if branch == 'escape':
        names.append('last_deposit_keV'); units.append('keV')
    names.append('first_interaction_onset_ns'); units.append('ns')
    output_names = [f'vertex_{i}_{field}' for i in range(vertex_count) for field in
        ('x_mm', 'y_mm', 'z_mm', 'deposited_energy_keV', 'time_from_external_origin_ns')]
    return {'free_parameter_names': names, 'free_parameter_units': units,
        'output_parameter_names': output_names, 'output_parameter_units': ['mm', 'mm', 'mm', 'keV', 'ns']*vertex_count,
        'jacobian_shape': [5*vertex_count, len(names)],
        'jacobian_unit_rule': 'Row output unit divided by column free-parameter unit.',
        'vertex_index_convention': 'Zero-based fixed physical order, without permutation or multiplicity weights.'}


def exact_embedding(free_vector, *, vertex_count, branch, source_mm, incident_keV,
                    atom_identity, electron_rest_keV):
    """Return (point5N, Jacobian5N_by_d, JSON metadata) for the fixed local map.

    atom_identity contains incident_keV/angular_bin_index/residual_index/
    residual_value from the original empirical kernel. The supplied
    electron_rest_keV is that kernel's rest energy and is passed unchanged to
    the existing first-energy derivative. Internal canonical continuation uses
    ELECTRON_REST_KEV exactly as gegi_photon_chain_density does. Degenerate
    geometry, nonphysical energy or unsupported escape energy raises ValueError;
    nothing is clipped, rescaled or assigned an artificial small distance.
    """
    layout = parameter_layout(vertex_count, branch); n = vertex_count; d = len(layout['free_parameter_names'])
    free = np.asarray(free_vector, dtype=float); source = np.asarray(source_mm, dtype=float)
    if (free.shape != (d,) or not np.isfinite(free).all() or source.shape != (3,) or
        not np.isfinite(source).all() or not math.isfinite(incident_keV) or incident_keV <= 0. or
        not math.isfinite(electron_rest_keV) or electron_rest_keV <= 0. or
        type(atom_identity) is not dict or atom_identity.get('incident_keV') != incident_keV or
        type(atom_identity.get('angular_bin_index')) is not int or atom_identity['angular_bin_index'] < 0 or
        type(atom_identity.get('residual_index')) is not int or atom_identity['residual_index'] < 0 or
        type(atom_identity.get('residual_value')) not in (int, float) or
        not math.isfinite(atom_identity['residual_value']) or not -1. <= atom_identity['residual_value'] <= 1.):
        raise ValueError('Use the complete finite free vector, fixed source/line and exact original empirical atom identity')
    positions = free[:3*n].reshape(n, 3); onset = float(free[-1])
    source_distance = math.dist(source, positions[0])
    lengths = [math.dist(a, b) for a, b in zip(positions, positions[1:])]
    if source_distance <= 0. or not math.isfinite(source_distance) or any(
        length <= 0. or not math.isfinite(length) for length in lengths):
        raise ValueError('The fixed source/first vertex and all adjacent chain vertices must be distinct at finite distance')
    first_deposit, first_gradient6 = anchors.empirical_atom_first_energy_and_gradient(
        atom_identity['residual_value'], incident_keV, electron_rest_keV, source, free[:6])
    current = incident_keV-first_deposit
    if not math.isfinite(first_deposit) or first_deposit < 0. or not math.isfinite(current) or current <= 0.:
        raise ValueError('The fixed first atom must leave a positive photon energy for the remaining chain')
    deposits = [first_deposit]; gradients = []
    gradient = np.zeros(d); gradient[:6] = first_gradient6; gradients.append(gradient)
    current_gradient = -gradient; internal = []
    for k in range(1, n-1):
        cosine, fixed_previous_gradient6 = anchors._cosine_derivatives(positions[k-1], positions[k], positions[k+1])
        cosine_gradient = np.zeros(d)
        cosine_gradient[3*(k-1):3*k] = -(fixed_previous_gradient6[:3]+fixed_previous_gradient6[3:])
        cosine_gradient[3*k:3*(k+1)] = fixed_previous_gradient6[:3]
        cosine_gradient[3*(k+1):3*(k+2)] = fixed_previous_gradient6[3:]
        denominator = 1.+current/ELECTRON_REST_KEV*(1.-cosine)
        outgoing = current/denominator
        outgoing_gradient = ((1./denominator)**2*current_gradient+
            outgoing**2/ELECTRON_REST_KEV*cosine_gradient)
        deposit = current-outgoing; deposit_gradient = current_gradient-outgoing_gradient
        if not math.isfinite(outgoing) or outgoing <= 0. or not math.isfinite(deposit) or deposit < 0.:
            raise ValueError('The canonical internal step has an invalid photon/deposit energy')
        deposits.append(deposit); gradients.append(deposit_gradient)
        internal.append({'vertex_index': k, 'incoming_keV': current, 'outgoing_keV': outgoing,
            'scatter_cosine': cosine, 'cosine_gradient_free': cosine_gradient.tolist(),
            'd_outgoing_d_incoming': (1./denominator)**2,
            'd_outgoing_d_cosine_keV': outgoing**2/ELECTRON_REST_KEV})
        current, current_gradient = outgoing, outgoing_gradient
    if branch == 'absorption':
        deposits.append(current); gradients.append(current_gradient)
        escaped, escaped_gradient = 0., np.zeros(d)
        terminal_support = None
    else:
        last_deposit = float(free[3*n]); escaped = current-last_deposit
        minimum = current/(1.+2.*current/ELECTRON_REST_KEV)
        if last_deposit < 0. or not minimum <= escaped <= current:
            raise ValueError('The explicit terminal deposit lies outside the unchanged canonical KN escape support')
        last_gradient = np.zeros(d); last_gradient[3*n] = 1.
        deposits.append(last_deposit); gradients.append(last_gradient)
        escaped_gradient = current_gradient-last_gradient
        terminal_support = {'incoming_keV': current, 'outgoing_support_keV': [minimum, current],
            'requested_last_deposit_keV': last_deposit, 'escaped_keV': escaped}
    point = np.empty(5*n); jacobian = np.zeros((5*n, d))
    time_gradient = np.zeros(d); time_gradient[-1] = 1.
    offsets = [0.]; cumulative_length = 0.
    for k in range(n):
        if k:
            length = lengths[k-1]; direction = (positions[k]-positions[k-1])/length
            time_gradient[3*(k-1):3*k] -= direction/C_MM_PER_NS
            time_gradient[3*k:3*(k+1)] += direction/C_MM_PER_NS
            cumulative_length = math.fsum((cumulative_length, length)); offsets.append(cumulative_length/C_MM_PER_NS)
        row = 5*k
        point[row:row+3] = positions[k]; point[row+3] = deposits[k]; point[row+4] = onset+offsets[k]
        jacobian[row:row+3, 3*k:3*(k+1)] = np.eye(3)
        jacobian[row+3] = gradients[k]; jacobian[row+4] = time_gradient
    if not np.isfinite(point).all() or not np.isfinite(jacobian).all():
        raise ValueError('The exact embedding or analytic Jacobian is nonfinite; no numerical clipping is applied')
    balance_gradient = [math.fsum([*(gradient[column] for gradient in gradients), escaped_gradient[column]])
        for column in range(d)]
    metadata = {'kind': KIND, 'status': 'computed_fixed_atom_local_chain_embedding', 'branch': branch,
        'vertex_count': n, 'source_mm': source.tolist(), 'incident_keV': float(incident_keV),
        'atom_identity': deepcopy(atom_identity), 'free_vector': free.tolist(), **layout,
        'ordered_vertex_values': point.reshape(n, 5).tolist(),
        'empirical_kernel_electron_rest_keV': float(electron_rest_keV),
        'canonical_continuation_electron_rest_keV': ELECTRON_REST_KEV,
        'internal_compton_vertices': internal, 'terminal_escape_support': terminal_support,
        'interaction_offsets_ns': offsets, 'first_interaction_onset_ns': onset,
        'source_to_first_flight_ns': source_distance/C_MM_PER_NS, 'speed_of_light_mm_per_ns': C_MM_PER_NS,
        'clock_rule': 'Output times use only first_interaction_onset_ns plus cumulative internal L/c. Source-to-first flight is separate metadata, never added again.',
        'energy_balance': {'total_deposited_keV': math.fsum(deposits), 'escaped_keV': escaped,
            'residual_keV': math.fsum([*deposits, escaped, -incident_keV]),
            'residual_gradient_free': balance_gradient,
            'roundoff_rule': 'Record original floating residuals and gradients without forcing closure to zero or rescaling energies.'},
        'scope': 'Deterministic continuous local map at fixed source/line/original residual atom and fixed chain order. No atom/bin mass or identity switching is differentiated; caller must retain original physical-support/weight checks. No density Jacobian, N/order/source prior, 1/N!, N-mixture normalization, native calculation or convergence is supplied.'}
    return point, jacobian, metadata
