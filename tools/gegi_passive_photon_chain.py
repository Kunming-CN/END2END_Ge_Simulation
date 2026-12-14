"""Nominal direct or once-scattered incidence followed by Ge absorption or escape.

For vertices r_0 (Al/air) and r_1,...,r_N (Ge), N>=1, each incoming
leg contributes exp(-sum_m mu_tot(m,E)*ell_m)/L**2. Multiply by 1/(4*pi),
mu_C*normalized unpolarized free-electron KN at every nonterminal vertex,
and mu_photo at the terminal Ge vertex. Energies follow the existing
canonical Compton relation. The measure is product_{k=0}^N d^3 r_k,
with density mm**[-3*(N+1)] per emitted photon. There is no empirical
Ge atom, energy Jacobian, chain-length/order prior or multiplicity factor.
An explicit passive_mm=None omits r_0 and its scattering and volume
factors. The source-to-first-Ge leg still attenuates in all materials.
The resulting active-only spatial density has units mm**(-3*N).

Initialized material total rates include competing processes; combining them
with free-electron KN final states is an explicit nominal approximation, not
Livermore bound-electron final-state equivalence or charged-secondary
transport. For escape the last Ge point scatters instead of absorbing. Its
outgoing direction adds dOmega, a Compton rate and angular density followed
by no-interaction survival to the world boundary. No spatial density factor
belongs to that boundary crossing.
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
ESCAPE_KIND = 'gegi_nominal_passive_compton_active_escape_chain_v1'
DIRECT_KIND = 'gegi_nominal_unscattered_incidence_active_absorption_chain_v1'
DIRECT_ESCAPE_KIND = 'gegi_nominal_unscattered_incidence_active_escape_chain_v1'
DIRECT_SCOPE = ('Direct uncollided incidence with full material survival before the first '
    'Ge interaction. Ordered local active deposits, nominal free-electron Klein-Nishina '
    'scatters and either terminal photoabsorption or directed escape. No empirical first '
    'atom, passive interaction, cascade, secondary transport or source inference.')
ESCAPE_SCOPE = ('One passive Al/air scatter then N>=1 ordered active Ge scatters and '
    'an explicitly directed uncollided exit to the world boundary. A nominal '
    'free-electron Klein-Nishina submeasure with initialized material rates. '
    'No angular marginalization, secondary transport, further passive scatter, '
    'cascade or source inference.')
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


def _clock(lengths, passive_count=1):
    """Separate source-emission flight from the active-only native clock."""
    start = passive_count + 1
    first_active = math.fsum(lengths[:start]) / bridge.C_MM_PER_NS
    offsets = [math.fsum(lengths[start:i+start]) / bridge.C_MM_PER_NS
               for i in range(len(lengths)-passive_count)]
    prior = [lengths[0] / bridge.C_MM_PER_NS] if passive_count else []
    return {'clock': 'first_active_interaction_relative_ns',
        'interaction_offsets_ns': offsets,
        'all_interaction_offsets_ns': ([-lengths[1] / bridge.C_MM_PER_NS] if passive_count else []) + offsets,
        'interaction_times_from_source_emission_ns':
            prior + [first_active + offset for offset in offsets],
        'source_to_passive_flight_ns': prior[0] if prior else None,
        'source_to_first_active_flight_ns': first_active,
        'source_to_first_flight_ns': first_active,
        'all_leg_lengths_mm': list(lengths), 'leg_lengths_mm': list(lengths[start:]),
        'speed_of_light_mm_per_ns': bridge.C_MM_PER_NS,
        'onset_rule': ('Direct incidence. Apply the first active onset once. Source flight stays separate.'
            if not passive_count else 'The externally declared onset is the first ACTIVE interaction. '
            'Apply it once to active interaction_offsets_ns; source-to-passive and '
            'source-to-first-active flight remain separate source-emission bookkeeping. '
            'The passive negative offset is never a native Ge deposit.')}


def _set_branch(result, status, *, log_density=None, zero=False):
    result['status'] = status
    branch = result['branch']
    result[branch] = vertex._branch(status, log_density=log_density,
        zero=zero, unbounded_unknown=log_density is None and not zero)
    known = log_density is not None
    raw = result[branch]['density_per_emitted_photon']
    result['target_flags'] = {branch: {'status': 'known' if known else
        'physical_zero' if zero else 'unknown', 'is_known': known,
        'is_physical_zero': bool(zero), 'is_unknown': not known and not zero,
        'raw_density_underflow': known and raw == 0.,
        'raw_density_overflow': known and raw is None}}
    return result


def evaluate(*, geometry, source_mm, passive_mm, active_vertices_mm,
             incident_keV, rate_at, rate_identity, escape_direction=None, saved_incidence=None):
    """A declared unit escape direction selects the density per solid angle.

    geometry exposes identity, source_admissible, material_at and segment.
    rate_at(material, energy_keV) returns existing PhotonRates or None. All
    kinematics and leg decompositions precede coefficient lookup, so every
    required exact material/energy pair is retained even when rates are absent.
    Vacuum attenuation is explicitly zero and needs no rate-table entry.
    """
    source = np.asarray(source_mm, float)
    passive = None if passive_mm is None else np.asarray(passive_mm, float)
    n_passive = int(passive is not None)
    active = np.asarray(active_vertices_mm, float)
    if (source.shape != (3,) or active.ndim != 2 or
        (n_passive and (passive.shape != (3,) or not np.isfinite(passive).all())) or
        active.shape[1:] != (3,) or len(active) < 1 or
        not all(np.isfinite(item).all() for item in (source, active)) or
        type(incident_keV) not in (int, float) or not math.isfinite(incident_keV) or
        incident_keV <= 0 or not callable(rate_at) or type(rate_identity) is not dict):
        raise ValueError('Declare finite source/passive/active xyz, N>=1, positive photon energy and exact material rates')
    if (type(geometry.identity) is not dict or
        geometry.identity.get('geometry') != rate_identity.get('geometry') or
        geometry.identity.get('geometry') is None):
        raise ValueError('Geometry paths and initialized rates must bind the same actual GDML')
    points = np.vstack((passive, active)) if n_passive else active
    absorption_kind = KIND if n_passive else DIRECT_KIND
    escape_kind = ESCAPE_KIND if n_passive else DIRECT_ESCAPE_KIND
    coordinates = ('product d3(passive) ' if n_passive else '') + 'product_i d3(active_i)'
    count = len(points)
    escape = escape_direction is not None
    branch = 'escape' if escape else 'absorption'
    if escape:
        direction = np.asarray(escape_direction, float)
        if direction.shape != (3,) or not math.isclose(math.hypot(*direction), 1., rel_tol=0., abs_tol=1e-12):
            raise ValueError('Use a unit outgoing photon direction in canonical world coordinates.')
    result = {'kind': escape_kind if escape else absorption_kind, 'branch': branch,
        'source_mm': source.tolist(), 'passive_mm': passive.tolist() if n_passive else None,
        'active_vertices_mm': active.tolist(), 'vertices_mm': points.tolist(),
        'incident_keV': float(incident_keV), 'vertex_count': count,
        'total_vertex_count': count, 'passive_vertex_count': n_passive,
        'active_vertex_count': len(active),
        'coordinate_frame': 'canonical_transport_world_mm',
        'geometry_identity': deepcopy(geometry.identity), 'rate_identity': deepcopy(rate_identity),
        'canonical_electron_rest_keV': photon.ELECTRON_REST_KEV,
        'measure': {'coordinates': coordinates,
            'density_unit': 'mm^(-' + str(3*count) + ')',
            'normalization': 'per emitted photon, isotropic source 1/(4*pi)',
            'energy_measure': 'deterministic canonical Compton energies; terminal absorption',
            'extra_atom_energy_order_or_N_factors': False},
        'declared_vertices': [{'vertex_index': i, 'active_vertex_index': None if i < n_passive else i-n_passive,
            'role': 'passive' if i < n_passive else 'active', 'position_mm': point.tolist()}
            for i, point in enumerate(points)],
        'clock': None, branch+'_ledger': None, 'legs': [], 'compton_vertices': [],
        'terminal_photoelectric': None, 'required_material_energies': [],
        'missing_material_energies': [], 'material_energy_requirements_complete': False,
        'scope': (ESCAPE_SCOPE if escape else SCOPE) if n_passive else DIRECT_SCOPE, 'references': deepcopy(REFERENCES)}
    if escape:
        result['escape_direction'] = direction.tolist()
        result['measure'].update(coordinates=coordinates+' dOmega_exit',
            density_unit=f'mm^(-{3*count}) sr^(-1)',
            energy_measure='Deterministic Compton recoils at every vertex. Escape energy follows the outgoing angle.')
    prefix = saved_incidence
    if prefix is not None:
        # Only the incoming legs and preceding scatters are shared. Never
        # divide by the old absorption coefficient or reuse its last deposit.
        if (not escape or prefix['kind'] != absorption_kind or prefix['branch'] != 'absorption'
                or prefix['status'] != 'computed' or not prefix['target_flags']['absorption']['is_known']
                or any(prefix[k] != result[k] for k in ('source_mm', 'vertices_mm', 'incident_keV',
                                                        'coordinate_frame', 'canonical_electron_rest_keV'))
                or len(prefix['legs']) != count or len(prefix['compton_vertices']) != count-1
                or {k: v for k, v in prefix['geometry_identity'].items() if k != 'source_sha256'} !=
                   {k: v for k, v in geometry.identity.items() if k != 'source_sha256'}
                or prefix['rate_identity']['ge_table_bindings'] != rate_identity['ge_table_bindings']
                or not all(item in rate_identity['passive_receipts'] for item in prefix['rate_identity']['passive_receipts'])):
            raise ValueError('Use known incidence with identical positions, line, geometry, clocks and all original rates.')
        result['reused_incoming_legs'] = count
        result['reused_preterminal_scatters'] = count-1
    if not geometry.source_admissible(source):
        return _set_branch(result, 'zero_source_outside_declared_source_domain', zero=True)
    materials = deepcopy(prefix['vertex_materials']) if prefix else [geometry.material_at(point) for point in points]
    result['vertex_materials'] = materials
    if n_passive and materials[0] is not None and materials[0] not in ('G4_Al', 'G4_AIR'):
        return _set_branch(result, 'zero_passive_vertex_not_Al_or_air', zero=True)
    if any(material is not None and material != 'G4_Ge' for material in materials[n_passive:]):
        return _set_branch(result, 'zero_active_vertex_not_Ge', zero=True)
    previous_points = np.vstack((source, points[:-1]))
    lengths = prefix['clock']['all_leg_lengths_mm'] if prefix else [
        math.dist(a, b) for a, b in zip(previous_points, points, strict=True)]
    if any(not math.isfinite(length) or length <= 0 for length in lengths):
        return _set_branch(result, 'unknown_degenerate_or_nonfinite_leg')
    clock = deepcopy(prefix['clock']) if prefix else _clock(lengths, n_passive)
    if not all(math.isfinite(value) for value in
               [*clock['interaction_times_from_source_emission_ns'],
                *clock['all_interaction_offsets_ns']]):
        return _set_branch(result, 'unknown_nonfinite_flight_clock')
    result['clock'] = clock
    if escape:
        exit_segment = geometry.world_exit(active[-1], direction)
        result['exit_segment'] = exit_segment
        if exit_segment.get('end_mm') is None or not exit_segment.get('length_mm'):
            return _set_branch(result, 'unknown_world_exit_geometry')
        flight = exit_segment['length_mm']/bridge.C_MM_PER_NS
        clock.update(terminal_to_world_exit_flight_ns=flight,
                     world_exit_from_source_emission_ns=clock['interaction_times_from_source_emission_ns'][-1]+flight)

    incoming, outgoing, deposits = [], [], []
    energy = float(incident_keV)
    for i in range(count):
        incoming.append(energy)
        if prefix and i < count-1:
            scatter = deepcopy(prefix['compton_vertices'][i])
            if scatter['vertex_index'] != i or scatter['incoming_keV'] != energy:
                raise ValueError('Saved incidence has inconsistent vertex indices or energies.')
            result['compton_vertices'].append(scatter)
            deposits.append(scatter['deposited_energy_keV'])
            energy = scatter['outgoing_keV']
            outgoing.append(energy)
            continue
        if i == count-1 and not escape:
            outgoing.append(0.); deposits.append(energy)
            break
        destination = points[i+1] if i < count-1 else exit_segment['end_mm']
        state = kinematics.first_compton_state(previous_points[i], points[i], destination, energy)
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
    ledger = {'branch': branch, 'coordinate_frame': 'canonical_transport_world_mm',
        'vertices': [{**deepcopy(result['declared_vertices'][i]), 'material': materials[i],
            'incoming_photon_keV': incoming[i], 'outgoing_photon_keV': outgoing[i],
            'deposited_energy_keV': deposits[i],
            'time_from_first_active_interaction_ns': clock['all_interaction_offsets_ns'][i],
            'time_from_first_interaction_ns': clock['all_interaction_offsets_ns'][i],
            'time_from_source_emission_ns': clock['interaction_times_from_source_emission_ns'][i]}
            for i in range(count)],
        'incident_keV': float(incident_keV), 'escaped_photon_keV': 0.,
        'passive_deposited_keV': deposits[0] if n_passive else 0.,
        'active_deposited_keV': math.fsum(deposits[n_passive:]),
        'total_deposited_keV': math.fsum(deposits),
        'energy_balance_residual_keV': math.fsum([*deposits, -incident_keV]),
        'energy_rule': 'Canonical recoil at every scatter, all incoming energy at terminal absorption. '
            'Passive recoil is retained here and never transferred into native Ge steps; no closure rescaling.'}
    if escape:
        ledger.update(escaped_photon_keV=outgoing[-1], escape_direction=direction.tolist(),
            world_exit_mm=deepcopy(exit_segment['end_mm']),
            world_exit_from_source_emission_ns=clock['world_exit_from_source_emission_ns'],
            energy_balance_residual_keV=math.fsum([*deposits, outgoing[-1], -incident_keV]),
            energy_rule='Passive recoil + all active recoils + outgoing photon equals the incident energy. '
                        'Only active recoils generate charge. No energy or timing rescaling.')
    result[branch+'_ledger'] = ledger

    # Gather all path and interaction requirements before looking up any rate.
    requirements = {}

    def require(material, energy_keV, usage):
        key = (material, energy_keV)
        if key not in requirements:
            requirements[key] = {'material': material, 'energy_keV': energy_keV, 'uses': []}
        requirements[key]['uses'].append(usage)

    geometry_known = all(material is not None for material in materials)
    for i in range(count + int(escape)):
        exiting = i == count
        start = active[-1] if exiting else previous_points[i]
        end = np.asarray(exit_segment['end_mm']) if exiting else points[i]
        leg_energy = outgoing[-1] if exiting else incoming[i]
        if prefix and not exiting:
            leg = deepcopy(prefix['legs'][i])
            if leg['energy_keV'] != leg_energy or leg['start_mm'] != start.tolist() or leg['end_mm'] != end.tolist():
                raise ValueError('Saved leg does not match the declared incidence.')
            segment = leg['segment']
        else:
            segment = exit_segment if exiting else geometry.segment(start, end)
            leg = {'leg_index': i, 'start_vertex_index': None if i == 0 else i-1,
                'end_vertex_index': None if exiting else i, 'start_mm': start.tolist(), 'end_mm': end.tolist(),
                'energy_keV': leg_energy, 'segment': deepcopy(segment),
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
                require(material, leg_energy, {'kind': 'world_exit_survival' if exiting else 'leg_survival',
                                               'leg_index': i})
    for row in result['compton_vertices']:
        if row['material'] is not None:
            require(row['material'], row['incoming_keV'],
                    {'kind': 'compton_vertex', 'vertex_index': row['vertex_index']})
    if not escape and materials[-1] is not None:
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
        if prefix and leg['end_vertex_index'] is not None:
            factors.extend((leg['log_survival'], leg['log_inverse_square_per_mm2']))
            continue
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
        if not math.isfinite(depth):
            return _set_branch(result, 'unknown_nonfinite_leg_density')
        leg.update(optical_depth=depth, log_survival=-depth)
        factors.append(-depth)
        if leg['end_vertex_index'] is not None:
            inverse_square = -2*math.log(segment['length_mm'])
            if not math.isfinite(inverse_square):
                return _set_branch(result, 'unknown_nonfinite_leg_density')
            leg['log_inverse_square_per_mm2'] = inverse_square
            factors.append(inverse_square)
    zero_factors = []
    for row in result['compton_vertices']:
        rate = rates[(row['material'], row['incoming_keV'])].compton_per_mm
        angular = (row['normalized_kn_per_sr'] if prefix and row['vertex_index'] < count-1 else
                   photon.solid_angle_density_per_sr(row['incoming_keV'], row['scatter_cosine']))
        row.update(compton_rate_per_mm=rate, normalized_kn_per_sr=angular)
        if not math.isfinite(angular) or angular < 0:
            return _set_branch(result, 'unknown_invalid_normalized_kn')
        if rate == 0. or angular == 0.:
            zero_factors.append({'kind': 'compton', 'vertex_index': row['vertex_index']})
        else:
            factors.extend((math.log(rate), math.log(angular)))
    if not escape:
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
    branch = evaluation.get('branch')
    count = evaluation['passive_vertex_count']
    pair = (KIND, ESCAPE_KIND) if count else (DIRECT_KIND, DIRECT_ESCAPE_KIND)
    if (count not in (0, 1) or (branch, evaluation.get('kind')) not in (('absorption', pair[0]), ('escape', pair[1])) or
        type(history_id) is not str or not history_id or type(source_id) is not str or not source_id):
        raise ValueError('Use the declared passive-chain branch and explicit history/source identities')
    ledger = deepcopy(evaluation[branch+'_ledger'])
    flags = evaluation['target_flags'][branch]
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
    return {'kind': evaluation['kind']+'_history', 'history_id': history_id, 'source_id': source_id,
        'branch': branch, 'vertex_count': evaluation['vertex_count'],
        'total_vertex_count': evaluation['total_vertex_count'],
        'active_vertex_count': evaluation['active_vertex_count'], 'passive_vertex_count': count,
        'incident_keV': evaluation['incident_keV'], 'source_mm': deepcopy(evaluation['source_mm']),
        'coordinate_frame': 'canonical_transport_world_mm',
        'geometry_identity': deepcopy(evaluation['geometry_identity']),
        'rate_identity': deepcopy(evaluation['rate_identity']),
        'status': 'known_chain_density' if known and valid else
            'physical_zero_branch' if zero else 'unknown_chain_density',
        'physical_branch_density': deepcopy(evaluation[branch]),
        'target_flags': deepcopy(evaluation['target_flags']),
        'declared_vertices': deepcopy(evaluation['declared_vertices']),
        'ledger': ledger, 'clock': deepcopy(evaluation['clock']),
        'native_requestable': requestable,
        'native_steps_transport_world_mm': steps if requestable else [],
        'zero_deposit_vertex_indices': zero_vertices, 'passive_excluded_vertex_indices': list(range(count)),
        'required_material_energies': deepcopy(evaluation['required_material_energies']),
        'missing_material_energies': deepcopy(evaluation['missing_material_energies']),
        'native_input_status': 'positive_active_deposit_steps_available' if requestable else
            'known_zero_active_deposits_no_native_request' if known and valid else
            'physical_zero_branch_no_native_request' if zero else 'unknown_physical_density_no_native_request',
        'zero_deposit_rule': 'All declared indices and zero energies remain in the physical ledger. '
            'Passive recoil is not a Ge native step. Unknown density is not a zero waveform or an accepted native input.',
        'scope': evaluation['scope']}


def native_group(history, *, event_id, horizon_ns, geometry_binding, native_request, group_id=0):
    """Use actual GDML/native coordinate proof, with the first ACTIVE at t=0."""
    count = history['passive_vertex_count']
    pair = (KIND, ESCAPE_KIND) if count else (DIRECT_KIND, DIRECT_ESCAPE_KIND)
    if (count not in (0, 1) or (history.get('branch'), history.get('kind')) not in
        (('absorption', pair[0]+'_history'), ('escape', pair[1]+'_history')) or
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
    receipt = {'kind': NATIVE_KIND if count else DIRECT_KIND+'_native_adapter', 'history_id': history['history_id'],
        'native_requestable': history['native_requestable'], 'status': history['native_input_status'],
        'coordinate_evidence': evidence, 'clock': deepcopy(clock),
        'zero_deposit_vertex_indices': deepcopy(history['zero_deposit_vertex_indices']),
        'passive_excluded_vertex_indices': list(range(count)), 'group': None}
    if not history['native_requestable']:
        return receipt
    receipt['group'] = {'event_id': event_id, 'group_id': group_id,
        'primary_time_ns': 0., 'group_origin_time_ns': 0., 'horizon_ns': float(horizon_ns),
        'history_id': history['history_id'], 'source_id': history['source_id'], 'branch': history['branch'],
        'physical_history_sha256': bridge.storage.sha(bridge.storage.encoded(history)),
        'steps': deepcopy(history['native_steps_transport_world_mm'])}
    receipt['status'] = 'native_group_ready_proven_canonical_identity_frame'
    return receipt
