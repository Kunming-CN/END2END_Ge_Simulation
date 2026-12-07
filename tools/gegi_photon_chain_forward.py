"""Finite-chain native forward map with analytic energy/flight composition.

The callback site_response(position_mm, cell, onset_ns) supplies all34 sampled
voltages per keV under the caller's fixed native/calibration/ADC clock. It owns
workers and caching and raises the existing NativePointUnavailable unchanged.
Positions are in the declared physical interaction order. cells are indexed by
the caller's original site slots; interaction_order maps each chain vertex to
one such slot. No order, cell, source or atom is chosen from observation truth.

Only native shape versus xyz and same-pulse onset are centrally differenced.
Energy response is exactly linear as in the existing per-keV solver. Raw
5N-column derivatives multiply the analytic chain embedding, retaining energy
and every later flight dependence on each continuous free coordinate. No ADC
bin likelihood, residual fit, prior, density, worker or CLI is implemented.
"""
from __future__ import annotations

from copy import deepcopy
import math

import numpy as np

import gegi_photon_chain_embedding as embedding

KIND = 'gegi_ordered_photon_chain_native_forward_v1'


def _point(free_vector, cells, interaction_order, *, vertex_count, branch,
           source_mm, incident_keV, atom_identity, electron_rest_keV):
    point, jacobian, description = embedding.exact_embedding(free_vector,
        vertex_count=vertex_count, branch=branch, source_mm=source_mm, incident_keV=incident_keV,
        atom_identity=atom_identity, electron_rest_keV=electron_rest_keV)
    order = np.asarray(interaction_order)
    if (len(cells) != vertex_count or order.shape != (vertex_count,) or order.dtype.kind not in 'iu' or
        sorted(order.tolist()) != list(range(vertex_count))):
        raise ValueError('Declare all original site cells and an explicit permutation mapping physical chain order to those slots')
    ordered_cells = [cells[index] for index in order.tolist()]
    return point, jacobian, description, ordered_cells, order.tolist()


def _response(site_response, position, cell, onset, shape):
    # Own the returned array before another callback invocation; callbacks may
    # use their own reusable output buffers without altering earlier stencils.
    value = np.array(site_response(np.asarray(position, dtype=float).copy(), cell, float(onset)), dtype=float, copy=True)
    if (value.ndim != 2 or value.shape[0] != 34 or value.shape[1] < 1 or not np.isfinite(value).all() or
        (shape is not None and value.shape != shape)):
        raise ValueError('site_response must return finite full34-by-T V/keV on one exact shared sample clock; unavailable native input must raise NativePointUnavailable')
    return value


def _metadata(description, cells, order, shape, *, mode, position_step_mm=None, onset_step_ns=None,
              zero_energy_vertex_indices=()):
    return {'kind': KIND, 'status': mode, 'embedding': description,
        'interaction_order': order, 'cells_in_original_slot_order': deepcopy(list(cells)),
        'cells_rule': 'Free-vector vertices and raw5N columns are in physical chain order; cell at that vertex is cells[interaction_order[vertex_index]].',
        'prediction_shape': list(shape), 'prediction_units': 'V', 'site_response_units': 'V/keV',
        'raw_jacobian_shape': [int(np.prod(shape)), 5*description['vertex_count']],
        'mapped_jacobian_shape': [int(np.prod(shape)), len(description['free_parameter_names'])],
        'voltage_flattening': 'C order: contact-major then original sample order; all34 channels remain.',
        'raw_parameter_names': deepcopy(description['output_parameter_names']),
        'raw_parameter_units': deepcopy(description['output_parameter_units']),
        'mapped_parameter_names': deepcopy(description['free_parameter_names']),
        'mapped_parameter_units': deepcopy(description['free_parameter_units']),
        'jacobian_unit_rule': 'V divided by the unit of the corresponding raw or free parameter.',
        'position_difference_step_mm': position_step_mm, 'onset_difference_step_ns': onset_step_ns,
        'zero_energy_vertex_indices': list(zero_energy_vertex_indices),
        'zero_energy_rule': 'Prediction skips exact zero deposited energy while retaining vertex identities. Linearization still requests its central per-keV energy sensitivity reference; xyz/time columns are exactly zero and request no stencils. That reference is not a zero-energy physical drift.',
        'clock_rule': 'Pass each embedded vertex time directly to the callback. It already equals first onset plus cumulative internal L/c; add neither another flight nor source-to-first travel.',
        'energy_linearity_assumption': 'The caller supplies the same native per-keV linear response/calibration used by the existing solver; no independent per-event gain is fitted.',
        'callback_ownership': 'The caller owns exact native/model/channel/clock bindings, workers, caches and failure evidence. Callback requests are not measured counts of new native work.',
        'scope': 'Forward voltage and local derivative map only at one fixed source/line/atom/N/order/cell assignment. No observed ADCs, exact-bin score, prior/density, selector normalization, fitbox, convergence, scientific precision or measured speedup is supplied.'}


def predict(free_vector, cells, site_response, *, vertex_count, interaction_order, branch,
            source_mm, incident_keV, atom_identity, electron_rest_keV):
    """Return prediction_V, point5N, embedding_jacobian and layout metadata.

    Each callback receives exactly its embedded arrival time. Native callback
    errors, including NativePointUnavailable, propagate without substitution.
    """
    if not callable(site_response):
        raise ValueError('Supply the existing per-keV native site-response callback')
    point, jacobian, description, ordered_cells, order = _point(free_vector, cells, interaction_order,
        vertex_count=vertex_count, branch=branch, source_mm=source_mm, incident_keV=incident_keV,
        atom_identity=atom_identity, electron_rest_keV=electron_rest_keV)
    prediction = None; shape = None; zero_vertices = []
    for site, (values, cell) in enumerate(zip(point.reshape(vertex_count, 5), ordered_cells, strict=True)):
        if values[3] == 0.:
            zero_vertices.append(site)
            continue
        response = _response(site_response, values[:3], cell, values[4], shape)
        if prediction is None:
            shape = response.shape; prediction = np.zeros(shape)
        prediction += values[3]*response
    if prediction is None:
        raise ValueError('Unsupported all-zero-deposit prediction without an explicitly declared sampling domain; no native callback or zero waveform is fabricated')
    if not np.isfinite(prediction).all():
        raise ValueError('The complete finite-chain prediction is nonfinite')
    return {'prediction_V': prediction, 'point5N': point, 'embedding_jacobian': jacobian,
        'metadata': _metadata(description, cells, order, shape, mode='computed_chain_prediction',
            zero_energy_vertex_indices=zero_vertices)}


def linearize(free_vector, cells, site_response, *, vertex_count, interaction_order, branch,
              source_mm, incident_keV, atom_identity, electron_rest_keV,
              position_step_mm, onset_step_ns):
    """Return complete voltage and raw/mapped Jacobians, without a fit step.

    Declare the existing numerical stencil choices explicitly (the established
    solver uses .02 mm and .1 ns). At fixed site energy/time, xyz columns are
    E*central_difference(site_response); the energy column is the central
    per-keV response, and the time column is E*central_difference(onset).
    Only then apply the analytic energy/flight Jacobian. No native differences
    are used for energy kinematics or internal path-clock geometry.
    """
    if not callable(site_response) or any(type(value) not in (int, float) or
        not math.isfinite(value) or value <= 0. for value in (position_step_mm, onset_step_ns)):
        raise ValueError('Supply the native callback and explicit finite positive position/time stencil steps')
    point, embedding_jacobian, description, ordered_cells, order = _point(free_vector, cells, interaction_order,
        vertex_count=vertex_count, branch=branch, source_mm=source_mm, incident_keV=incident_keV,
        atom_identity=atom_identity, electron_rest_keV=electron_rest_keV)
    prediction = raw = None; shape = None; zero_vertices = []
    for site, (values, cell) in enumerate(zip(point.reshape(vertex_count, 5), ordered_cells, strict=True)):
        xyz, energy, onset = values[:3], values[3], values[4]
        center = _response(site_response, xyz, cell, onset, shape)
        if prediction is None:
            shape = center.shape; prediction = np.zeros(shape); raw = np.empty((int(np.prod(shape)), 5*vertex_count))
        prediction += energy*center
        raw[:, 5*site+3] = center.ravel()
        if energy == 0.:
            zero_vertices.append(site)
            raw[:, 5*site:5*site+3] = 0.
            raw[:, 5*site+4] = 0.
            continue
        for axis in range(3):
            plus, minus = xyz.copy(), xyz.copy()
            plus[axis] += position_step_mm; minus[axis] -= position_step_mm
            positive = _response(site_response, plus, cell, onset, shape)
            negative = _response(site_response, minus, cell, onset, shape)
            raw[:, 5*site+axis] = (energy*(positive-negative)/(2.*position_step_mm)).ravel()
        positive = _response(site_response, xyz, cell, onset+onset_step_ns, shape)
        negative = _response(site_response, xyz, cell, onset-onset_step_ns, shape)
        raw[:, 5*site+4] = (energy*(positive-negative)/(2.*onset_step_ns)).ravel()
    mapped = raw@embedding_jacobian
    if not np.isfinite(prediction).all() or not np.isfinite(raw).all() or not np.isfinite(mapped).all():
        raise ValueError('The complete chain prediction/raw or mapped Jacobian is nonfinite')
    return {'prediction_V': prediction, 'point5N': point, 'embedding_jacobian': embedding_jacobian,
        'raw_jacobian_V': raw, 'jacobian_free_V': mapped,
        'metadata': _metadata(description, cells, order, shape, mode='computed_chain_local_linearization',
            position_step_mm=float(position_step_mm), onset_step_ns=float(onset_step_ns),
            zero_energy_vertex_indices=zero_vertices)}
