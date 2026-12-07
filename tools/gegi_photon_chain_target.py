"""Original-atom-identity wrapper for the unchanged ordered-chain target.

The original incident/bin/residual-index/residual-value identifies the atom;
its ordinal in a conditional angular roster can change as positions move.
Map that exact identity through the existing atom_anchors roster before calling
chain_density.evaluate. No nearest-energy match, replacement atom, trimmed
roster, mass renormalization, new physical factor or discrete prior is used.
Known zero angular/atom support is physical zero. Missing empirical/line/rate
support is unknown. Returned kind remains chain.KIND for canonical_history.
"""
from __future__ import annotations

from copy import deepcopy
import math

import numpy as np

import gegi_empirical_atom_anchors as anchors
import gegi_photon_chain_density as chain

KIND = 'gegi_original_atom_photon_chain_target_v1'
IDENTITY_FIELDS = ('incident_keV', 'angular_bin_index', 'residual_index', 'residual_value')
SCOPE = ('The unchanged chain physical submeasure at one fixed original empirical atom identity. '
    'Only its current conditional ordinal is resolved. Absent known angular-bin/atom support is '
    'zero for this stratum, never renormalization over the others. Missing support stays unknown. '
    'No source/line/atom/order/N selection or prior, density Jacobian, native waveform, complete '
    'N-mixture/decay model, observed-event recovery or scientific inference is supplied.')


def validate_atom_identity(kernel, incident_keV, atom_identity):
    """Metadata-only validation against the original kernel, not a new roster."""
    result = {'status': 'unknown_original_atom_identity_support', 'original_atom_identity': deepcopy(atom_identity),
        'incident_keV': incident_keV, 'kernel_incident_index': None, 'reason': None}
    if (type(atom_identity) is not dict or any(key not in atom_identity for key in IDENTITY_FIELDS) or
        atom_identity.get('incident_keV') != incident_keV or
        type(atom_identity.get('angular_bin_index')) is not int or atom_identity['angular_bin_index'] < 0 or
        type(atom_identity.get('residual_index')) is not int or atom_identity['residual_index'] < 0 or
        type(atom_identity.get('residual_value')) not in (int, float) or
        not math.isfinite(atom_identity['residual_value']) or not -1. <= atom_identity['residual_value'] <= 1.):
        result['reason'] = 'The declared fixed original incident/bin/residual-index/value identity is invalid.'
        return result
    try:
        lines = kernel['incident_energies_keV']
        if incident_keV not in lines:
            result['reason'] = 'The original incident line is not represented by this kernel.'; return result
        line = lines.index(incident_keV); result['kernel_incident_index'] = line
        bins = kernel['incident_groups'][line]['livermore_bins']; index = atom_identity['angular_bin_index']
        if index >= len(bins):
            result['reason'] = 'The original angular-bin identity is absent from this kernel.'; return result
        residuals = bins[index]['development_residual_atoms']; residual = atom_identity['residual_index']
        if residual >= len(residuals) or residuals[residual] != atom_identity['residual_value']:
            result['reason'] = 'The original residual index/value is not an exact atom of this kernel.'; return result
        rest = kernel['native_metadata']['native_electron_rest_keV']
        if not math.isfinite(rest) or rest <= 0.:
            result['reason'] = 'The original empirical electron-rest metadata is unavailable.'; return result
        result.update(status='validated_original_atom_identity', reason=None,
            empirical_kernel_electron_rest_keV=rest, kernel_residual_value=residuals[residual])
    except (KeyError, IndexError, TypeError, ValueError) as error:
        result['reason'] = 'Original kernel identity support is unavailable: '+str(error)
    return result


def _flags(result):
    flags = {}
    for name in ('absorption', 'escape'):
        branch = result[name]
        if branch['status'] == 'not_requested':
            status = 'not_requested'
        elif branch['log_density_per_emitted_photon'] is not None:
            status = 'known'
        elif branch['density_per_emitted_photon'] == 0. and branch['unknown_density_upper_bound'] == 0.:
            status = 'physical_zero'
        else:
            status = 'unknown'
        flags[name] = {'status': status, 'is_known': status == 'known',
            'is_physical_zero': status == 'physical_zero', 'is_unknown': status == 'unknown'}
    return flags


def _attach(result, atom_identity, validation, resolution):
    result.update(target_wrapper_kind=KIND, original_atom_identity=deepcopy(atom_identity),
        atom_identity_validation=deepcopy(validation), current_atom_resolution=deepcopy(resolution))
    result['requested_last_deposit_keV'] = resolution.get('requested_last_deposit_keV')
    result['target_flags'] = _flags(result)
    result['identity_mapping_scope'] = SCOPE
    return result


def _skeleton(source, points, incident, atom_identity, clock, validation, resolution,
              status, *, zero=False, escape_requested=False):
    n = len(points)
    result = {'kind': chain.KIND, 'status': status, 'vertex_count': n,
        'source_mm': source.tolist(), 'vertices_mm': points.tolist(), 'incident_keV': float(incident),
        'atom_index': resolution.get('resolved_atom_index'), 'coordinate_frame': 'canonical_transport_world_mm', 'clock': deepcopy(clock),
        'absorption_measure': f'product d3r_k times first-atom counting measure; mm^-{3*n}; terminal deposit fixed',
        'escape_measure': f'product d3r_k dE_last times first-atom counting measure; mm^-{3*n} keV^-1',
        'absorption': chain.vertex._branch(status, zero=zero, unbounded_unknown=not zero),
        'escape': chain.vertex._branch(status, zero=zero, unbounded_unknown=not zero) if escape_requested
            else chain.vertex._branch('not_requested'),
        'absorption_ledger': None, 'escape_ledger': None, 'scope': chain.SCOPE}
    return _attach(result, atom_identity, validation, resolution)


def canonical_history(evaluation, *, branch, history_id, source_id):
    """Use the original history adapter and retain the fixed-identity evidence."""
    if evaluation.get('target_wrapper_kind') != KIND:
        raise ValueError('Use an original-atom identity-aware chain target evaluation')
    history = chain.canonical_history(evaluation, branch=branch, history_id=history_id, source_id=source_id)
    history.update(target_wrapper_kind=KIND,
        original_atom_identity=deepcopy(evaluation['original_atom_identity']),
        atom_identity_validation=deepcopy(evaluation['atom_identity_validation']),
        current_atom_resolution=deepcopy(evaluation['current_atom_resolution']),
        target_flags=deepcopy(evaluation['target_flags'][branch]))
    return history


def evaluate(*, crystal, source_mm, vertices_mm, incident_keV, kernel, atom_identity,
             rate_at, outgoing_total, coefficient_support_keV, last_deposit_keV=None,
             source_model=None, azimuth_samples=256, angular_model=None):
    """Resolve the same original atom at this geometry, then call authority.

    Pure evaluations return explicit branch known/physical_zero/unknown flags.
    Zero/unknown skeletons retain the complete input geometry/clock/identity but
    have no fabricated energy ledger or native waveform. The standard chain
    density is unchanged and remains the sole positive-density evaluator.
    """
    source = np.asarray(source_mm, dtype=float); points = np.asarray(vertices_mm, dtype=float)
    support = np.asarray(coefficient_support_keV, dtype=float)
    if (source.shape != (3,) or points.ndim != 2 or points.shape[1] != 3 or len(points) < 2 or
        not np.isfinite(source).all() or not np.isfinite(points).all() or
        not math.isfinite(incident_keV) or incident_keV <= 0. or
        support.shape != (2,) or not np.isfinite(support).all() or not 0. < support[0] <= support[1] or
        type(azimuth_samples) is not int or azimuth_samples < 1):
        raise ValueError('Declare complete finite ordered vertices/source/line/coefficient support and terminal deposit')
    validation = validate_atom_identity(kernel, incident_keV, atom_identity)
    resolution = {'status': 'not_resolved', 'resolved_atom_index': None,
        'requested_last_deposit_keV': None if last_deposit_keV is None or not math.isfinite(last_deposit_keV) else float(last_deposit_keV),
        'terminal_deposit_numeric_encoding': None if last_deposit_keV is None or math.isfinite(last_deposit_keV) else repr(float(last_deposit_keV)),
        'coefficient_support_keV': support.tolist(), 'azimuth_samples': azimuth_samples,
        'mapping_rule': 'Exact original incident/bin/residual-index/residual-value; never reuse an old ordinal or match nearest energy.'}
    try:
        clock = chain._clock(source, points)
    except ValueError as error:
        clock = {'clock': 'first_interaction_relative_ns', 'status': 'unknown_unrepresentable_flight_clock',
            'interaction_offsets_ns': None, 'reason': str(error)}
        return _skeleton(source, points, incident_keV, atom_identity, clock, validation, resolution,
            'unknown_chain_flight_geometry', escape_requested=last_deposit_keV is not None)

    def stop(status, *, zero=False):
        return _skeleton(source, points, incident_keV, atom_identity, clock, validation, resolution,
            status, zero=zero, escape_requested=last_deposit_keV is not None)

    if last_deposit_keV is not None and (not math.isfinite(last_deposit_keV) or last_deposit_keV < 0.):
        zero = math.isfinite(last_deposit_keV)
        resolution['status'] = 'zero_negative_terminal_deposit' if zero else 'unknown_nonfinite_terminal_deposit'
        result = stop(resolution['status'], zero=zero)
        result['absorption'] = chain.vertex._branch('not_requested')
        result['target_flags'] = _flags(result)
        return result

    path = chain.vertex.arrival.incoming_ge_path(crystal, source, points[0])
    if path['source_region'] != 'outside_ge':
        return stop('unknown_unsupported_exterior_source_geometry')
    if path['geometry_status'] != 'ge_path_computed':
        return stop(path['geometry_status'], zero=True)
    normals, offsets = crystal
    if any(float(np.min(offsets-normals@point)) < -1e-9 for point in points[1:]):
        return stop('chain_vertex_outside_ge', zero=True)
    if source_model is not None and not source_model.admissible(source):
        return stop('source_outside_canonical_domain', zero=True)
    if any(length <= 0. for length in clock['leg_lengths_mm']):
        return stop('unknown_degenerate_adjacent_vertices')
    if validation['status'] != 'validated_original_atom_identity':
        return stop('unknown_original_atom_identity_support')
    try:
        table = anchors.atom_anchors(kernel, incident_keV, source, points[0], points[1])
    except (ValueError, KeyError, IndexError, TypeError) as error:
        resolution.update(status='unknown_empirical_support', reason=str(error))
        return stop('unknown_empirical_atom_support')
    resolution.update(first_scatter_cosine=table['cosine'], empirical_status=table['status'],
        angular_density_per_sr=table['angular_density_per_sr'], current_atom_count=len(table['anchors']),
        current_roster_sha256=chain.bridge.storage.sha(chain.bridge.storage.encoded(table['anchors'])))
    if table['angular_density_per_sr'] == 0.:
        resolution['status'] = 'zero_empirical_angular_density'
        return stop('zero_empirical_angular_density', zero=True)
    if table['status'] != 'empirical_conditional_nodes' or table['angular_density_per_sr'] is None:
        resolution['status'] = 'unknown_empirical_support'
        return stop('unknown_empirical_atom_support')
    matches = [(index, atom) for index, atom in enumerate(table['anchors']) if
        all(atom[key] == atom_identity[key] for key in IDENTITY_FIELDS)]
    if not matches:
        resolution['status'] = 'zero_original_atom_not_in_current_roster'
        return stop('zero_original_atom_not_in_current_roster', zero=True)
    if len(matches) != 1:
        resolution['status'] = 'unknown_nonunique_original_identity_mapping'
        return stop('unknown_nonunique_original_identity_mapping')
    index, atom = matches[0]
    resolution.update(status='resolved_original_identity', resolved_atom_index=index,
        conditional_atom_mass=atom['conditional_atom_mass'], matched_original_identity={key: atom[key] for key in IDENTITY_FIELDS})
    if atom['conditional_atom_mass'] == 0.:
        resolution['status'] = 'zero_original_atom_conditional_mass'
        return stop('zero_original_atom_conditional_mass', zero=True)
    try:
        result = chain.evaluate(crystal=crystal, source_mm=source, vertices_mm=points, incident_keV=incident_keV,
            kernel=kernel, atom_index=index, rate_at=rate_at, outgoing_total=outgoing_total,
            coefficient_support_keV=coefficient_support_keV, last_deposit_keV=last_deposit_keV,
            source_model=source_model, azimuth_samples=azimuth_samples, angular_model=angular_model)
    except ValueError as error:
        resolution.update(status='resolved_but_chain_support_unavailable', reason=str(error))
        return stop('unknown_chain_density_support')
    return _attach(result, atom_identity, validation, resolution)
