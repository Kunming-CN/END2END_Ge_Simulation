"""Fixed-order finite single-photon chains: empirical first scatter, then KN.

For N>=2 vertices, first empirical atom j supplies E1 and a1*p_j in sr^-1
times counting measure. Leg k carries E_k with exp(-mu_tot(E_k)*L_k)/L_k^2.
Internal vertex k=2..N-1 contributes mu_C(E_{k-1})*KN_per_sr(E_{k-1},c_k),
with E_k fixed by canonical Compton geometry. The terminal factor is the old
photoelectric rate, or its KN-energy-density/azimuth-survival escape factor.
The measures are product_k d3r_k times atom counting measure (mm^(-3N)),
and additionally dE_N for escape (keV^-1). No independent intermediate-energy
measure/Jacobian, order multiplicity, 1/N!, chain-length prior or N mixture is
invented. N=2 delegates to the unchanged ordered two-vertex density.

This is an empirical-first plus canonical unpolarized KN point-deposit
single-photon submeasure in the existing homogeneous convex active Ge model.
It is not complete decay/cascade/angular-correlation/passive-scatter physics,
transport validation, candidate30 recovery or validated source inference.
Density coordinates are canonical transport world mm. Native conversion must
use the existing actual GDML/model/transport coordinate evidence, never a
default identity transform. Import/evaluation starts no native worker.
"""
from __future__ import annotations

from copy import deepcopy
import math

import numpy as np

import gegi_photon_vertex_density as vertex
import gegi_physical_history_native as bridge

KIND = 'gegi_empirical_first_kn_photon_chain_density_v1'
HISTORY_KIND = KIND+'_history'
NATIVE_KIND = KIND+'_native_adapter'
SCOPE = ('A fixed finite N and fixed ordered single-photon point-deposit chain. First-scatter '
    'angular density and local conditional empirical atom counting measure are unchanged; '
    'later internal Compton energies/directions follow normalized canonical KN. No extra '
    'N/order weights, complete-N normalization, decay/cascade/angular correlation, passive '
    'scatter, measured site classification, candidate recovery or scientific accuracy is supplied.')


def _clock(source, points):
    lengths = [math.dist(a, b) for a, b in zip(points, points[1:])]
    offsets = [0.]; distance = 0.
    for length in lengths:
        distance = math.fsum((distance, length)); offsets.append(distance/bridge.C_MM_PER_NS)
    first_flight = math.dist(source, points[0])/bridge.C_MM_PER_NS
    if not all(math.isfinite(value) for value in [*lengths, *offsets, first_flight]):
        raise ValueError('The complete chain flight distances and times must be finite in mm/ns')
    return {'clock': 'first_interaction_relative_ns', 'interaction_offsets_ns': offsets,
        'leg_lengths_mm': lengths, 'source_to_first_flight_ns': first_flight,
        'interaction_times_from_source_emission_ns': [first_flight+offset for offset in offsets],
        'speed_of_light_mm_per_ns': bridge.C_MM_PER_NS,
        'onset_rule': 'Native step offsets start at the first interaction. An externally declared first-interaction onset is applied once; source-to-first flight is separate and must not be added again to that onset.'}


def _ledger(points, deposits, clock, incident, outgoing, branch):
    if deposits is None:
        return None
    return {'branch': branch, 'coordinate_frame': 'canonical_transport_world_mm',
        'vertices': [{'vertex_index': i, 'position_mm': point.tolist(), 'deposited_energy_keV': float(energy),
            'time_from_first_interaction_ns': clock['interaction_offsets_ns'][i],
            'time_from_source_emission_ns': clock['interaction_times_from_source_emission_ns'][i]}
            for i, (point, energy) in enumerate(zip(points, deposits, strict=True))],
        'incident_keV': float(incident), 'escaped_photon_keV': float(outgoing),
        'total_deposited_keV': math.fsum(deposits),
        'energy_balance_residual_keV': math.fsum([*deposits, outgoing, -incident]),
        'energy_rule': 'E0-E1 at first, E_in-E_out at internal vertices, final absorption E_in or requested final Compton deposit. No energy is rescaled to force closure.'}


def evaluate(*, crystal, source_mm, vertices_mm, incident_keV, kernel, atom_index,
             rate_at, outgoing_total, coefficient_support_keV, last_deposit_keV=None,
             source_model=None, azimuth_samples=256, angular_model=None):
    """Evaluate one declared N/order/first-atom chain, with no maximum N.

    last_deposit_keV requests terminal Compton escape; absorption is always
    reported. Support gaps are unknown, not clamped/extrapolated coefficients.
    Logs preserve positive densities through raw underflow. The only finite
    unknown bound is the old unattenuated last-escape bound when its exit rate
    is missing. No ADC, onset prior, proposal or native response is evaluated.
    """
    source = np.asarray(source_mm, dtype=float); points = np.asarray(vertices_mm, dtype=float)
    support = np.asarray(coefficient_support_keV, dtype=float)
    if (source.shape != (3,) or points.ndim != 2 or points.shape[1] != 3 or len(points) < 2 or
        not np.isfinite(source).all() or not np.isfinite(points).all() or
        type(atom_index) is not int or atom_index < 0 or not math.isfinite(incident_keV) or incident_keV <= 0 or
        support.shape != (2,) or not np.isfinite(support).all() or not 0 < support[0] <= support[1] or
        type(azimuth_samples) is not int or azimuth_samples < 1 or
        (last_deposit_keV is not None and (not math.isfinite(last_deposit_keV) or last_deposit_keV < 0))):
        raise ValueError('Supply finite N>=2 ordered XYZ vertices, a positive line/support and nonnegative requested final deposit')
    n = len(points); clock = _clock(source, points)
    base = {'kind': KIND, 'vertex_count': n, 'source_mm': source.tolist(), 'vertices_mm': points.tolist(),
        'incident_keV': float(incident_keV), 'atom_index': atom_index,
        'coordinate_frame': 'canonical_transport_world_mm', 'clock': clock, 'scope': SCOPE,
        'absorption_measure': f'product d3r_k times first-atom counting measure; mm^-{3*n}; terminal deposit fixed',
        'escape_measure': f'product d3r_k dE_last times first-atom counting measure; mm^-{3*n} keV^-1',
        'absorption_ledger': None, 'escape_ledger': None}
    if n == 2:
        result = vertex.evaluate(crystal=crystal, source_mm=source, first_mm=points[0], second_mm=points[1],
            incident_keV=incident_keV, kernel=kernel, atom_index=atom_index, rate_at=rate_at,
            outgoing_total=outgoing_total, coefficient_support_keV=coefficient_support_keV,
            second_deposit_keV=last_deposit_keV, source_model=source_model,
            azimuth_samples=azimuth_samples, angular_model=angular_model)
        delegated_kind = result.get('kind')
        result = {**base, **result, 'kind': KIND, 'delegated_density_kind': delegated_kind}
        if 'first_deposit_keV' in result:
            energy = result['intermediate_keV']
            result['absorption_ledger'] = _ledger(points, [result['first_deposit_keV'], energy], clock, incident_keV, 0., 'absorption')
            if last_deposit_keV is not None:
                result['escape_ledger'] = _ledger(points, [result['first_deposit_keV'], last_deposit_keV], clock,
                    incident_keV, energy-last_deposit_keV, 'escape')
        result['two_vertex_reduction'] = 'Unchanged gegi_photon_vertex_density.evaluate; original branch objects and measure strings retained.'
        return result
    result = {**base, 'status': 'not_evaluated', 'absorption': vertex._branch('not_evaluated'),
        'escape': vertex._branch('not_requested')}

    def both(status, *, zero=False):
        result['status'] = status
        result['absorption'] = vertex._branch(status, zero=zero, unbounded_unknown=not zero)
        if last_deposit_keV is not None:
            result['escape'] = vertex._branch(status, zero=zero, unbounded_unknown=not zero)
        return result

    path = vertex.arrival.incoming_ge_path(crystal, source, points[0])
    if path['source_region'] != 'outside_ge':
        raise ValueError('This chain density requires the existing fixed exterior source domain')
    if path['geometry_status'] != 'ge_path_computed':
        return both(path['geometry_status'], zero=True)
    normals, offsets = crystal
    if any(float(np.min(offsets-normals@point)) < -1e-9 for point in points[1:]):
        return both('chain_vertex_outside_ge', zero=True)
    if source_model is not None and not source_model.admissible(source):
        return both('source_outside_canonical_domain', zero=True)
    if any(length <= 0 for length in clock['leg_lengths_mm']):
        return both('unknown_degenerate_adjacent_vertices')
    first_state = vertex.first_compton_state(source, points[0], points[1], incident_keV)
    atoms = vertex.conditional_atoms(kernel, incident_keV, first_state['first_scatter_cosine'], model=angular_model)
    result.update(first_scatter_cosine=first_state['first_scatter_cosine'],
        angular_density_per_sr=atoms['angular_density_per_sr'], empirical_status=atoms['status'])
    if atoms['angular_density_per_sr'] == 0.:
        return both('zero_empirical_angular_density', zero=True)
    if not atoms['atoms']:
        return both(atoms['status'])
    if atom_index >= len(atoms['atoms']):
        raise ValueError('atom_index is outside the unchanged local conditional atom roster')
    atom = atoms['atoms'][atom_index]
    result.update(atom, conditional_atom_count=len(atoms['atoms']), conditional_mass=atoms['conditional_mass'])
    if atom['conditional_atom_mass'] == 0.:
        return both('zero_conditional_atom_mass', zero=True)
    lo, hi = support
    if not lo <= incident_keV <= hi:
        return both('unknown_incident_coefficients')
    first_rates = rate_at(incident_keV)
    if first_rates is None:
        return both('unknown_incident_coefficients')
    arrival = vertex.arrival.first_compton_arrival(crystal, source, points[0], first_rates,
        source_model=source_model, incident_keV=incident_keV)
    result['first_arrival'] = arrival; log_arrival = arrival['log_first_compton_per_emitted_photon_mm3']
    if log_arrival is None or log_arrival == -math.inf:
        return both('zero_first_compton_or_passive_transmission', zero=True)
    if not math.isfinite(log_arrival):
        raise ValueError('The original arrival model returned a nonfinite density')
    log_path = log_arrival+math.log(atoms['angular_density_per_sr'])+math.log(atom['conditional_atom_mass'])
    current = atom['intermediate_keV']; deposits = [atom['first_deposit_keV']]
    result['legs'] = []; result['internal_compton_vertices'] = []
    last_rates = None
    for leg, length in enumerate(clock['leg_lengths_mm']):
        if not lo <= current <= hi:
            return both('unknown_chain_energy_coefficients')
        rates = rate_at(current)
        if rates is None:
            return both('unknown_chain_energy_coefficients')
        log_path += -rates.total_per_mm*length-2*math.log(length)
        result['legs'].append({'leg_index': leg, 'from_vertex_index': leg, 'to_vertex_index': leg+1,
            'photon_keV': current, 'length_mm': length, 'flight_ns': length/bridge.C_MM_PER_NS,
            'total_rate_per_mm': rates.total_per_mm})
        last_rates = rates
        k = leg+1
        if k < n-1:
            state = vertex.first_compton_state(points[k-1], points[k], points[k+1], current)
            cosine = state['first_scatter_cosine']; outgoing = state['intermediate_keV']
            angular = vertex.photon.solid_angle_density_per_sr(current, cosine)
            deposit = current-outgoing
            if deposit < 0. or not math.isfinite(deposit):
                return both('unknown_invalid_internal_deposited_energy')
            result['internal_compton_vertices'].append({'vertex_index': k, 'incoming_keV': current,
                'outgoing_keV': outgoing, 'deposited_keV': deposit, 'scatter_cosine': cosine,
                'compton_rate_per_mm': rates.compton_per_mm, 'normalized_kn_per_sr': angular})
            if rates.compton_per_mm == 0. or angular == 0.:
                return both('zero_internal_compton_factor', zero=True)
            log_path += math.log(rates.compton_per_mm)+math.log(angular)
            deposits.append(deposit); current = outgoing
    result.update(status='evaluated', terminal_incoming_keV=current, azimuth_samples=azimuth_samples,
        absorption_ledger=_ledger(points, deposits+[current], clock, incident_keV, 0., 'absorption'))
    result['absorption'] = (vertex._branch('computed', log_density=log_path+math.log(last_rates.photoelectric_per_mm))
        if last_rates.photoelectric_per_mm else vertex._branch('zero_photoelectric_rate', zero=True))
    if last_deposit_keV is None:
        return result
    outgoing = current-last_deposit_keV
    minimum = current/(1+2*current/vertex.photon.ELECTRON_REST_KEV)
    result.update(escape_last_deposit_keV=float(last_deposit_keV), escape_outgoing_keV=float(outgoing),
        escape_outgoing_support_keV=[minimum, current],
        escape_ledger=_ledger(points, deposits+[last_deposit_keV], clock, incident_keV, outgoing, 'escape'))
    if not minimum <= outgoing <= current:
        result['escape'] = vertex._branch('zero_terminal_compton_kinematic_support', zero=True); return result
    if not last_rates.compton_per_mm:
        result['escape'] = vertex._branch('zero_terminal_compton_rate', zero=True); return result
    energy_density = vertex.photon.outgoing_density_per_keV(current, outgoing)
    cosine = vertex.photon._outgoing_cosine(current, outgoing)
    unattenuated = log_path+math.log(last_rates.compton_per_mm)+math.log(energy_density)
    result.update(terminal_scatter_cosine=cosine,
        terminal_angle_energy_jacobian_per_keV=vertex.photon.ELECTRON_REST_KEV/outgoing**2,
        normalized_terminal_kn_energy_density_per_keV=energy_density)
    if not lo <= outgoing <= hi:
        result['escape'] = vertex._branch('unknown_exit_rate', unknown_log_bound=unattenuated); return result
    exit_rate = outgoing_total(outgoing)
    if exit_rate is None:
        result['escape'] = vertex._branch('unknown_exit_rate', unknown_log_bound=unattenuated); return result
    survival, log_survival = vertex.photon.azimuth_survival(crystal, points[-1],
        (points[-1]-points[-2])/clock['leg_lengths_mm'][-1], cosine, exit_rate,
        samples=azimuth_samples, include_log=True)
    result.update(exit_total_rate_per_mm=float(exit_rate), azimuth_survival=survival)
    result['escape'] = vertex._branch('computed', log_density=unattenuated+log_survival)
    return result


def canonical_history(evaluation, *, branch, history_id, source_id):
    """Retain every vertex, including zero deposits, and expose native steps."""
    if (evaluation.get('kind') != KIND or branch not in ('absorption', 'escape') or
        type(history_id) is not str or not history_id or type(source_id) is not str or not source_id):
        raise ValueError('Use a declared chain evaluation, branch and original history/source IDs')
    factor = deepcopy(evaluation[branch]); ledger = deepcopy(evaluation[branch+'_ledger'])
    if factor['status'] == 'not_requested':
        raise ValueError('Request the terminal escape deposit before exporting that branch history')
    known = factor['log_density_per_emitted_photon'] is not None
    zero = not known and factor['density_per_emitted_photon'] == 0.
    steps, zero_vertices = [], []
    valid = ledger is not None
    if valid:
        for row in ledger['vertices']:
            energy = row['deposited_energy_keV']
            if not math.isfinite(energy) or energy < 0.:
                valid = False; break
            if energy == 0.:
                zero_vertices.append(row['vertex_index'])
            else:
                steps.append({'raw_row_index': row['vertex_index'], 'position_mm': deepcopy(row['position_mm']),
                    'time_ns': row['time_from_first_interaction_ns'], 'energy_keV': energy})
    return {'kind': HISTORY_KIND, 'history_id': history_id, 'source_id': source_id,
        'branch': branch, 'vertex_count': evaluation['vertex_count'], 'incident_keV': evaluation['incident_keV'],
        'source_mm': deepcopy(evaluation['source_mm']), 'coordinate_frame': 'canonical_transport_world_mm',
        'status': 'unknown_invalid_energy_ledger' if ledger is not None and not valid else
            'physical_zero_branch' if zero else 'known_chain_density' if known else 'unknown_chain_density',
        'physical_branch_density': factor, 'ledger': ledger, 'clock': deepcopy(evaluation['clock']),
        'native_requestable': valid and bool(steps) and not zero,
        'native_steps_transport_world_mm': steps if valid else [], 'zero_deposit_vertex_indices': zero_vertices,
        'native_input_status': 'invalid_or_unavailable_energy_ledger' if not valid else
            'zero_deposit_history_no_native_request' if not steps else 'physical_zero_branch_no_native_request' if zero else 'positive_deposit_steps_available',
        'zero_deposit_rule': 'Zero-energy vertices retain their original IDs/positions/times in the complete ledger but need no native drift step. No photon, branch mass or denominator is deleted, and no zero waveform is fabricated.',
        'scope': SCOPE}


def native_group(history, *, event_id, horizon_ns, geometry_binding, native_request, group_id=0):
    """Adapt to the existing generic worker only after actual coordinate proof.

    geometry_binding is the actual canonical GDML ref/SHA256; native_request
    is the original model/cache request metadata consumed by the existing
    bridge.coordinate_evidence. Only its proven canonical identity transform
    is supported. No guessed transform, native process or response is started.
    The returned ``group`` is passed directly to worker.process_group when
    native_requestable=True. Otherwise it is None, never an empty fake event.
    """
    if history.get('kind') != HISTORY_KIND or history.get('coordinate_frame') != 'canonical_transport_world_mm':
        raise ValueError('Unsupported chain history or transport coordinate frame')
    if (type(event_id) is not int or event_id < 0 or type(group_id) is not int or group_id < 0 or
        type(horizon_ns) not in (int, float) or not math.isfinite(horizon_ns) or horizon_ns <= 0):
        raise ValueError('Declare original nonnegative native event/group IDs and positive finite horizon')
    if history['clock']['interaction_offsets_ns'][-1] > horizon_ns:
        raise ValueError('The explicit native horizon omits a chain vertex; extend the caller configuration instead of truncating the cumulative flight clock')
    evidence = bridge.coordinate_evidence({'bindings': {'geometry': geometry_binding}}, native_request)
    receipt = {'kind': NATIVE_KIND, 'history_id': history['history_id'], 'native_requestable': history['native_requestable'],
        'status': history['native_input_status'], 'coordinate_evidence': evidence,
        'zero_deposit_vertex_indices': deepcopy(history['zero_deposit_vertex_indices']), 'group': None}
    if not history['native_requestable']:
        return receipt
    receipt['group'] = {'event_id': event_id, 'group_id': group_id, 'primary_time_ns': 0.,
        'group_origin_time_ns': 0., 'horizon_ns': float(horizon_ns),
        'history_id': history['history_id'], 'source_id': history['source_id'], 'branch': history['branch'],
        'physical_history_sha256': bridge.storage.sha(bridge.storage.encoded(history)),
        'steps': deepcopy(history['native_steps_transport_world_mm'])}
    receipt['status'] = 'native_group_ready_proven_canonical_identity_frame'
    return receipt
