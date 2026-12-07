"""Nominal one-passive-Compton then ordered active-Ge absorption measure.

For vertices r_0 (Al/air) and r_1,...,r_N (Ge), N>=1, each incoming
leg contributes exp(-sum_m mu_tot(m,E)*ell_m)/L**2. Multiply by 1/(4*pi),
mu_C*normalized unpolarized free-electron KN at every nonterminal vertex,
and mu_photo at the terminal Ge vertex. Energies follow the existing
canonical Compton relation. The measure is product_{k=0}^N d^3 r_k,
with density mm**[-3*(N+1)] per emitted photon. There is no empirical
Ge atom, energy Jacobian, chain-length/order prior or multiplicity factor.

Initialized material total rates include competing processes; combining them
with free-electron KN final states is an explicit nominal approximation, not
Livermore bound-electron final-state equivalence or charged-secondary
transport. Only one passive scatter and terminal absorption are supported.
No function starts transport, native drift, readout, sampling or a worker.
"""
from __future__ import annotations

from copy import deepcopy
import math

import numpy as np

import gegi_photon_continuation as photon
import gegi_photon_vertex_density as vertex
import gegi_point_source_response as kinematics
import gegi_physical_history_native as bridge


KIND = 'gegi_nominal_passive_compton_active_absorption_chain_v1'
HISTORY_KIND = KIND + '_history'
NATIVE_KIND = KIND + '_native_adapter'
MATERIALS = ('G4_Ge', 'G4_Al', 'G4_AIR', 'vacuum')
SCOPE = ('One isotropically emitted photon, one Al/air Compton point and N>=1 '
    'ordered active-Ge points ending in photoelectric absorption. Initialized '
    'material total rates and normalized unpolarized free-electron KN angles '
    'form a nominal submeasure, not Livermore bound-electron final states, '
    'charged-secondary transport, arbitrary passive multiplicity, escape, '
    'decay/cascade physics, event classification or validated source inference.')
REFERENCES = {
    'canonical_kn_and_free_electron_kinematics':
        'https://geant4.web.cern.ch/documentation/dev/prm_html/PhysicsReferenceManual/electromagnetic/gamma_incident/compton/compton.html',
    'livermore_scattering_function_distinction':
        'https://geant4.web.cern.ch/documentation/dev/prm_html/PhysicsReferenceManual/electromagnetic/gamma_incident/compton/livermore_compton.html'}


def _clock(lengths):
    """Separate source-emission flight from the active-only native clock."""
    first_active = math.fsum(lengths[:2]) / bridge.C_MM_PER_NS
    offsets = [math.fsum(lengths[2:i+2]) / bridge.C_MM_PER_NS
               for i in range(len(lengths)-1)]
    return {'clock': 'first_active_interaction_relative_ns',
        'interaction_offsets_ns': offsets,
        'all_interaction_offsets_ns': [-lengths[1] / bridge.C_MM_PER_NS, *offsets],
        'interaction_times_from_source_emission_ns':
            [lengths[0] / bridge.C_MM_PER_NS,
             *[first_active + offset for offset in offsets]],
        'source_to_passive_flight_ns': lengths[0] / bridge.C_MM_PER_NS,
        'source_to_first_active_flight_ns': first_active,
        'source_to_first_flight_ns': first_active,
        'all_leg_lengths_mm': list(lengths), 'leg_lengths_mm': list(lengths[2:]),
        'speed_of_light_mm_per_ns': bridge.C_MM_PER_NS,
        'onset_rule': 'The externally declared onset is the first ACTIVE interaction. '
            'Apply it once to active interaction_offsets_ns; source-to-passive and '
            'source-to-first-active flight remain separate source-emission bookkeeping. '
            'The passive negative offset is never a native Ge deposit.'}


def _set_branch(result, status, *, log_density=None, zero=False):
    result['status'] = status
    result['absorption'] = vertex._branch(status, log_density=log_density,
        zero=zero, unbounded_unknown=log_density is None and not zero)
    known = log_density is not None
    raw = result['absorption']['density_per_emitted_photon']
    result['target_flags'] = {'absorption': {'status': 'known' if known else
        'physical_zero' if zero else 'unknown', 'is_known': known,
        'is_physical_zero': bool(zero), 'is_unknown': not known and not zero,
        'raw_density_underflow': known and raw == 0.,
        'raw_density_overflow': known and raw is None}}
    return result


def evaluate(*, geometry, source_mm, passive_mm, active_vertices_mm,
             incident_keV, rate_at, rate_identity):
    """Evaluate the declared absorption density without sampling or native work.

    geometry exposes identity, source_admissible, material_at and segment.
    rate_at(material, energy_keV) returns existing PhotonRates or None. All
    kinematics and leg decompositions precede coefficient lookup, so every
    required exact material/energy pair is retained even when rates are absent.
    Vacuum attenuation is explicitly zero and needs no rate-table entry.
    """
    source, passive = np.asarray(source_mm, float), np.asarray(passive_mm, float)
    active = np.asarray(active_vertices_mm, float)
    if (source.shape != (3,) or passive.shape != (3,) or active.ndim != 2 or
        active.shape[1:] != (3,) or len(active) < 1 or
        not all(np.isfinite(item).all() for item in (source, passive, active)) or
        type(incident_keV) not in (int, float) or not math.isfinite(incident_keV) or
        incident_keV <= 0 or not callable(rate_at) or type(rate_identity) is not dict):
        raise ValueError('Declare finite source/passive/active xyz, N>=1, positive photon energy and exact material rates')
    if (type(geometry.identity) is not dict or
        geometry.identity.get('geometry') != rate_identity.get('geometry') or
        geometry.identity.get('geometry') is None):
        raise ValueError('Geometry paths and initialized rates must bind the same actual GDML')
    points = np.vstack((passive, active))
    count = len(points)
    result = {'kind': KIND, 'branch': 'absorption',
        'source_mm': source.tolist(), 'passive_mm': passive.tolist(),
        'active_vertices_mm': active.tolist(), 'vertices_mm': points.tolist(),
        'incident_keV': float(incident_keV), 'vertex_count': count,
        'total_vertex_count': count, 'passive_vertex_count': 1,
        'active_vertex_count': len(active),
        'coordinate_frame': 'canonical_transport_world_mm',
        'geometry_identity': deepcopy(geometry.identity), 'rate_identity': deepcopy(rate_identity),
        'canonical_electron_rest_keV': photon.ELECTRON_REST_KEV,
        'measure': {'coordinates': 'product d3(passive) product_i d3(active_i)',
            'density_unit': 'mm^(-' + str(3*count) + ')',
            'normalization': 'per emitted photon, isotropic source 1/(4*pi)',
            'energy_measure': 'deterministic canonical Compton energies; terminal absorption',
            'extra_atom_energy_order_or_N_factors': False},
        'declared_vertices': [{'vertex_index': i, 'active_vertex_index': None if i == 0 else i-1,
            'role': 'passive' if i == 0 else 'active', 'position_mm': point.tolist()}
            for i, point in enumerate(points)],
        'clock': None, 'absorption_ledger': None, 'legs': [], 'compton_vertices': [],
        'terminal_photoelectric': None, 'required_material_energies': [],
        'missing_material_energies': [], 'material_energy_requirements_complete': False,
        'scope': SCOPE, 'references': deepcopy(REFERENCES)}
    if not geometry.source_admissible(source):
        return _set_branch(result, 'zero_source_outside_declared_source_domain', zero=True)
    materials = [geometry.material_at(point) for point in points]
    result['vertex_materials'] = materials
    if materials[0] is not None and materials[0] not in ('G4_Al', 'G4_AIR'):
        return _set_branch(result, 'zero_passive_vertex_not_Al_or_air', zero=True)
    if any(material is not None and material != 'G4_Ge' for material in materials[1:]):
        return _set_branch(result, 'zero_active_vertex_not_Ge', zero=True)
    previous_points = np.vstack((source, points[:-1]))
    lengths = [math.dist(a, b) for a, b in zip(previous_points, points, strict=True)]
    if any(not math.isfinite(length) or length <= 0 for length in lengths):
        return _set_branch(result, 'unknown_degenerate_or_nonfinite_leg')
    clock = _clock(lengths)
    if not all(math.isfinite(value) for value in
               [*clock['interaction_times_from_source_emission_ns'],
                *clock['all_interaction_offsets_ns']]):
        return _set_branch(result, 'unknown_nonfinite_flight_clock')
    result['clock'] = clock

    incoming, outgoing, deposits = [], [], []
    energy = float(incident_keV)
    for i in range(count):
        incoming.append(energy)
        if i == count-1:
            outgoing.append(0.); deposits.append(energy)
            break
        state = kinematics.first_compton_state(previous_points[i], points[i], points[i+1], energy)
        next_energy = float(state['intermediate_keV'])
        deposit = float(state['expected_first_deposit_keV'])
        if not (math.isfinite(next_energy) and 0 < next_energy <= energy and
                math.isfinite(deposit) and 0 <= deposit <= energy):
            return _set_branch(result, 'unknown_nonfinite_or_invalid_canonical_kinematics')
        result['compton_vertices'].append({'vertex_index': i, 'material': materials[i],
            'incoming_keV': energy, 'outgoing_keV': next_energy,
            'deposited_energy_keV': deposit, 'scatter_cosine': state['first_scatter_cosine'],
            'compton_rate_per_mm': None, 'normalized_kn_per_sr': None})
        outgoing.append(next_energy); deposits.append(deposit); energy = next_energy
    ledger = {'branch': 'absorption', 'coordinate_frame': 'canonical_transport_world_mm',
        'vertices': [{**deepcopy(result['declared_vertices'][i]), 'material': materials[i],
            'incoming_photon_keV': incoming[i], 'outgoing_photon_keV': outgoing[i],
            'deposited_energy_keV': deposits[i],
            'time_from_first_active_interaction_ns': clock['all_interaction_offsets_ns'][i],
            'time_from_first_interaction_ns': clock['all_interaction_offsets_ns'][i],
            'time_from_source_emission_ns': clock['interaction_times_from_source_emission_ns'][i]}
            for i in range(count)],
        'incident_keV': float(incident_keV), 'escaped_photon_keV': 0.,
        'passive_deposited_keV': deposits[0], 'active_deposited_keV': math.fsum(deposits[1:]),
        'total_deposited_keV': math.fsum(deposits),
        'energy_balance_residual_keV': math.fsum([*deposits, -incident_keV]),
        'energy_rule': 'Canonical recoil at every scatter, all incoming energy at terminal absorption. '
            'Passive recoil is retained here and never transferred into native Ge steps; no closure rescaling.'}
    result['absorption_ledger'] = ledger

    # Gather all path and interaction requirements before looking up any rate.
    requirements = {}

    def require(material, energy_keV, usage):
        key = (material, energy_keV)
        if key not in requirements:
            requirements[key] = {'material': material, 'energy_keV': energy_keV, 'uses': []}
        requirements[key]['uses'].append(usage)

    geometry_known = all(material is not None for material in materials)
    for i, (start, end) in enumerate(zip(previous_points, points, strict=True)):
        segment = geometry.segment(start, end)
        leg = {'leg_index': i, 'start_vertex_index': None if i == 0 else i-1,
            'end_vertex_index': i, 'start_mm': start.tolist(), 'end_mm': end.tolist(),
            'energy_keV': incoming[i], 'segment': deepcopy(segment),
            'optical_depth': None, 'log_survival': None, 'log_inverse_square_per_mm2': None,
            'material_attenuation': []}
        result['legs'].append(leg)
        if segment.get('status') != 'known':
            geometry_known = False
            continue
        paths = segment['paths_mm']
        if (set(paths) != set(MATERIALS) or
            any(not math.isfinite(value) or value < 0 for value in paths.values()) or
            not math.isfinite(segment['length_mm']) or segment['length_mm'] <= 0):
            raise ValueError('Known geometry segments must expose finite nonnegative exact material paths')
        for material in MATERIALS[:-1]:
            if paths[material] > 0:
                require(material, incoming[i], {'kind': 'leg_survival', 'leg_index': i})
    for row in result['compton_vertices']:
        if row['material'] is not None:
            require(row['material'], row['incoming_keV'],
                    {'kind': 'compton_vertex', 'vertex_index': row['vertex_index']})
    if materials[-1] is not None:
        require(materials[-1], incoming[-1], {'kind': 'terminal_photoelectric', 'vertex_index': count-1})
    result['required_material_energies'] = list(requirements.values())
    result['material_energy_requirements_complete'] = geometry_known
    rates = {}
    for key, item in requirements.items():
        rate = rate_at(*key)
        if rate is None:
            result['missing_material_energies'].append(deepcopy(item))
        elif not isinstance(rate, photon.PhotonRates):
            raise ValueError('Material coefficients must be existing PhotonRates or explicit None')
        else:
            rates[key] = rate
    if not geometry_known:
        return _set_branch(result, 'unknown_material_or_segment_geometry')
    if result['missing_material_energies']:
        return _set_branch(result, 'unknown_missing_exact_material_rates')

    factors = [-math.log(4*math.pi)]
    for leg in result['legs']:
        segment, energy = leg['segment'], leg['energy_keV']
        terms = []
        for material in MATERIALS:
            length = segment['paths_mm'][material]
            total = 0. if material == 'vacuum' or length == 0. else rates[(material, energy)].total_per_mm
            depth = total*length
            terms.append(depth)
            leg['material_attenuation'].append({'material': material, 'length_mm': length,
                'total_rate_per_mm': total if length > 0 or material == 'vacuum' else None,
                'optical_depth': depth, 'vacuum_requires_no_rate': material == 'vacuum'})
        depth = math.fsum(terms)
        inverse_square = -2*math.log(segment['length_mm'])
        if not math.isfinite(depth) or not math.isfinite(inverse_square):
            return _set_branch(result, 'unknown_nonfinite_leg_density')
        leg.update(optical_depth=depth, log_survival=-depth,
                   log_inverse_square_per_mm2=inverse_square)
        factors.extend((-depth, inverse_square))
    zero_factors = []
    for row in result['compton_vertices']:
        rate = rates[(row['material'], row['incoming_keV'])].compton_per_mm
        angular = photon.solid_angle_density_per_sr(row['incoming_keV'], row['scatter_cosine'])
        row.update(compton_rate_per_mm=rate, normalized_kn_per_sr=angular)
        if not math.isfinite(angular) or angular < 0:
            return _set_branch(result, 'unknown_invalid_normalized_kn')
        if rate == 0. or angular == 0.:
            zero_factors.append({'kind': 'compton', 'vertex_index': row['vertex_index']})
        else:
            factors.extend((math.log(rate), math.log(angular)))
    terminal_rate = rates[(materials[-1], incoming[-1])].photoelectric_per_mm
    result['terminal_photoelectric'] = {'vertex_index': count-1, 'material': materials[-1],
        'incoming_keV': incoming[-1], 'photoelectric_rate_per_mm': terminal_rate}
    if terminal_rate == 0.:
        zero_factors.append({'kind': 'photoelectric', 'vertex_index': count-1})
    else:
        factors.append(math.log(terminal_rate))
    result['zero_interaction_factors'] = zero_factors
    if zero_factors:
        return _set_branch(result, 'zero_initialized_interaction_factor', zero=True)
    log_density = math.fsum(factors)
    if not math.isfinite(log_density):
        return _set_branch(result, 'unknown_nonfinite_log_density')
    return _set_branch(result, 'computed', log_density=log_density)


def canonical_history(evaluation, *, history_id, source_id):
    """Retain the full physical ledger; export only positive active Ge steps."""
    if (evaluation.get('kind') != KIND or evaluation.get('branch') != 'absorption' or
        type(history_id) is not str or not history_id or type(source_id) is not str or not source_id):
        raise ValueError('Use this nominal absorption evaluation and declared history/source identities')
    ledger = deepcopy(evaluation['absorption_ledger'])
    flags = evaluation['target_flags']['absorption']
    known, zero = flags['is_known'], flags['is_physical_zero']
    steps, zero_vertices = [], []
    valid = ledger is not None
    if valid:
        for row in ledger['vertices']:
            energy = row['deposited_energy_keV']
            if not math.isfinite(energy) or energy < 0:
                valid = False
                break
            if energy == 0:
                zero_vertices.append(row['vertex_index'])
            elif row['role'] == 'active':
                steps.append({'raw_row_index': row['vertex_index'],
                    'position_mm': deepcopy(row['position_mm']),
                    'time_ns': row['time_from_first_active_interaction_ns'], 'energy_keV': energy})
    requestable = bool(known and valid and steps)
    return {'kind': HISTORY_KIND, 'history_id': history_id, 'source_id': source_id,
        'branch': 'absorption', 'vertex_count': evaluation['vertex_count'],
        'total_vertex_count': evaluation['total_vertex_count'],
        'active_vertex_count': evaluation['active_vertex_count'], 'passive_vertex_count': 1,
        'incident_keV': evaluation['incident_keV'], 'source_mm': deepcopy(evaluation['source_mm']),
        'coordinate_frame': 'canonical_transport_world_mm',
        'geometry_identity': deepcopy(evaluation['geometry_identity']),
        'rate_identity': deepcopy(evaluation['rate_identity']),
        'status': 'known_chain_density' if known and valid else
            'physical_zero_branch' if zero else 'unknown_chain_density',
        'physical_branch_density': deepcopy(evaluation['absorption']),
        'target_flags': deepcopy(evaluation['target_flags']),
        'declared_vertices': deepcopy(evaluation['declared_vertices']),
        'ledger': ledger, 'clock': deepcopy(evaluation['clock']),
        'native_requestable': requestable,
        'native_steps_transport_world_mm': steps if requestable else [],
        'zero_deposit_vertex_indices': zero_vertices, 'passive_excluded_vertex_indices': [0],
        'required_material_energies': deepcopy(evaluation['required_material_energies']),
        'missing_material_energies': deepcopy(evaluation['missing_material_energies']),
        'native_input_status': 'positive_active_deposit_steps_available' if requestable else
            'physical_zero_branch_no_native_request' if zero else 'unknown_physical_density_no_native_request',
        'zero_deposit_rule': 'All declared indices and zero energies remain in the physical ledger. '
            'Passive recoil is not a Ge native step. Unknown density is not a zero waveform or an accepted native input.',
        'scope': SCOPE}


def native_group(history, *, event_id, horizon_ns, geometry_binding, native_request, group_id=0):
    """Use actual GDML/native coordinate proof, with the first ACTIVE at t=0."""
    if (history.get('kind') != HISTORY_KIND or
        history.get('coordinate_frame') != 'canonical_transport_world_mm' or
        history['geometry_identity']['geometry'] != geometry_binding):
        raise ValueError('Bind the actual evaluated canonical geometry and passive-chain history')
    if (type(event_id) is not int or event_id < 0 or type(group_id) is not int or group_id < 0 or
        type(horizon_ns) not in (int, float) or not math.isfinite(horizon_ns) or horizon_ns <= 0):
        raise ValueError('Declare original nonnegative native event/group IDs and a positive finite horizon')
    clock = history['clock']
    if clock is not None and clock['interaction_offsets_ns'][-1] > horizon_ns:
        raise ValueError('The declared native horizon omits an active vertex; do not truncate its flight clock')
    evidence = bridge.coordinate_evidence({'bindings': {'geometry': geometry_binding}}, native_request)
    receipt = {'kind': NATIVE_KIND, 'history_id': history['history_id'],
        'native_requestable': history['native_requestable'], 'status': history['native_input_status'],
        'coordinate_evidence': evidence, 'clock': deepcopy(clock),
        'zero_deposit_vertex_indices': deepcopy(history['zero_deposit_vertex_indices']),
        'passive_excluded_vertex_indices': [0], 'group': None}
    if not history['native_requestable']:
        return receipt
    receipt['group'] = {'event_id': event_id, 'group_id': group_id,
        'primary_time_ns': 0., 'group_origin_time_ns': 0., 'horizon_ns': float(horizon_ns),
        'history_id': history['history_id'], 'source_id': history['source_id'], 'branch': 'absorption',
        'physical_history_sha256': bridge.storage.sha(bridge.storage.encoded(history)),
        'steps': deepcopy(history['native_steps_transport_world_mm'])}
    receipt['status'] = 'native_group_ready_proven_canonical_identity_frame'
    return receipt
