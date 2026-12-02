"""Score four fixed same-event Compton-angle substitutions on both saved orders.

No reconstruction, source search, transport, native query, response curve or
covariance propagation is performed. A declared incident line, not the deposit
sum or the true birth energy, supplies the conditional free-electron kinematics.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path

import gegi_event_store as storage
import gegi_incident_geometry as geometry
import gegi_incident_hypotheses as kinematics
import gegi_point_source_response as point
import scenario_workflow as W


SAME_EVENT_SHA256 = 'ff4fba2f18c8841bba7cae6e75761b1b7e99ac26b1ec5fe6f8ce68bb355ee53c'
FIT_SHA256 = '153fc1479327c22b276ab2d450f27a50b39f6160d9e3c95904bde49894a598e1'
INCIDENT_KEV = 1173.228


def checked_inputs(path, *, expected_sha256=SAME_EVENT_SHA256, expected_fit_sha256=FIT_SHA256):
    """Bind the already completed mode and its ADC identity before truth scoring."""
    raw = Path(path).read_bytes()
    W.require(storage.sha(raw) == expected_sha256, 'The sealed same-event correspondence changed')
    event = json.loads(raw)
    W.require(event['kind'] == 'gegi_same_event_trigger_identity_v1', 'Use the sealed same-event correspondence')
    sealed = event['sealed_fit']
    fit_path = W.ROOT/sealed['binding']['ref']
    fit_raw = fit_path.read_bytes()
    digest = storage.sha(fit_raw)
    W.require(digest == sealed['binding']['sha256'] == expected_fit_sha256 and
              event['input_sha256'][sealed['binding']['ref']] == digest,
              'The completed native fit differs from the correspondence binding')
    fits = json.loads(gzip.decompress(fit_raw))['fits']
    matches = [fit for fit in fits if fit['case_id'] == sealed['case_id']]
    W.require(len(matches) == 1, 'The completed fit case is missing or duplicated')
    fit = matches[0]
    W.require(fit['case_id'] == 'trigger4' and fit['original_trigger_id'] == event['original_trigger_id'] == 4 and
              fit['observation_id'] == 4 and fit['parameters'] == sealed['parameters'] and
              len(fit['alternatives']) == 1, 'Keep the original trigger and its single sealed point mode unchanged')
    mode = fit['alternatives'][0]
    W.require(mode['parameters'] == fit['parameters'] and mode['cells'] == sealed['cells'] and
              fit['source_adc_identity']['archive_adc_sha256'] == event['original_candidate']['archive_adc_sha256'] and
              fit['source_adc_identity']['voltage_window_sha256'] == event['original_candidate']['voltage_window_sha256'],
              'The fixed mode or original ADC identity changed')
    interactions = event['interactions_in_photon_order']
    W.require(len(interactions) == 2 and sorted(row['fit_site_index'] for row in interactions) == [0, 1],
              'The sealed two-partition/site correspondence changed')
    for row in interactions:
        index = row['fit_site_index']
        W.require(row['reconstructed_position_mm'] == mode['positions_mm'][index] and
                  row['reconstructed_energy_keV'] == mode['energies_keV'][index] and
                  row['native_endpoint_cell'] == mode['cells'][index],
                  'A correspondence row changed the sealed reconstructed position, energy or cell')
    return event, fit, fit_path


def closure_groups(photon_vertices, partition_energies, fitted_positions, fitted_energies, source_mm, incident_keV):
    """All four substitutions and both orders; no ranking or truth-selected mode."""
    kinematics.configuration([incident_keV])
    groups = []
    for name, positions, energies in (
            ('photon_vertices_partition_energies', photon_vertices, partition_energies),
            ('fit_positions_partition_energies', fitted_positions, partition_energies),
            ('photon_vertices_fit_energies', photon_vertices, fitted_energies),
            ('fit_positions_fit_energies', fitted_positions, fitted_energies)):
        # Reuse the existing fixed-line escape hypotheses, including both
        # recoil admissibility checks and their raw cosines.
        prepared = geometry.escape_geometry(energies, [incident_keV], positions)
        line = prepared['incident_line_hypotheses'][0]
        orders = []
        for order, branch in zip(kinematics.ORDERS, line['two_resolved_scatter_escape_orders'], strict=True):
            W.require(tuple(branch['site_index_order']) == order, 'The fixed diagnostic order changed')
            first, second = (positions[index] for index in order)
            state = point.first_compton_state(source_mm, first, second, incident_keV)
            spatial_angle = math.degrees(math.acos(state['first_scatter_cosine']))
            energy_angle = branch['scatters'][0]['scatter_angle_deg']
            residual = None if energy_angle is None else spatial_angle-energy_angle
            if branch['cone'] is not None:
                independent = geometry.angular_residual_deg(branch['cone'], source_mm)
                W.require(math.isclose(residual, independent, rel_tol=0., abs_tol=1e-10),
                          'Finite-source ray and existing cone-axis conventions disagree')
            orders.append(dict(site_index_order=list(order),
                first_scatter_geometry_angle_deg=spatial_angle,
                first_scatter_energy_angle_deg=energy_angle,
                geometry_minus_energy_angle_deg=residual,
                first_scatter_geometry_cosine=state['first_scatter_cosine'],
                first_scatter_energy_raw_cosine=branch['scatters'][0]['raw_cosine'],
                first_scatter_nominally_admissible=branch['scatters'][0]['nominally_admissible'],
                two_scatter_escape_nominally_admissible=branch['nominally_admissible'],
                conditional_second_scatter_energy_angle_deg=branch['scatters'][1]['scatter_angle_deg'],
                hypothesized_after_first_keV=branch['scatters'][0]['outgoing_photon_keV'],
                hypothesized_after_second_keV=branch['scatters'][1]['outgoing_photon_keV'],
                outgoing_energy_observation_status='not_observed; values above are declared-line energy-balance hypotheses'))
        groups.append(dict(name=name, positions_mm=positions, partition_or_fit_energies_keV=energies,
                           incident_line_keV=incident_keV, orders=orders))
    return groups


def score(path, output, *, incident_keV=INCIDENT_KEV, expected_sha256=SAME_EVENT_SHA256,
          expected_fit_sha256=FIT_SHA256):
    output = Path(output)
    W.require(not output.exists(), 'Preserve the existing same-event closure receipt')
    event, fit, fit_path = checked_inputs(path, expected_sha256=expected_sha256,
                                        expected_fit_sha256=expected_fit_sha256)
    # Freeze the stored point mode and both orders before accessing scoring
    # truth. The source below is never optimized or compared with other points.
    mode = fit['alternatives'][0]
    fitted_positions, fitted_energies = mode['positions_mm'], mode['energies_keV']
    fixed_orders = [list(order) for order in kinematics.ORDERS]
    interactions = sorted(event['interactions_in_photon_order'], key=lambda row: row['fit_site_index'])
    source = event['source_truth_for_scoring_only']['position_global_mm']
    vertices = [row['photon_vertex_mm'] for row in interactions]
    centroids = [row['deposit_energy_centroid_mm'] for row in interactions]
    energies = [row['deposited_energy_keV'] for row in interactions]
    groups = closure_groups(vertices, energies, fitted_positions, fitted_energies, source, incident_keV)
    decomposition = []
    for index, order in enumerate(fixed_orders):
        values = [group['orders'][index]['geometry_minus_energy_angle_deg'] for group in groups]
        if all(value is not None for value in values):
            baseline, position_only, energy_only, combined = values
            decomposition.append(dict(site_index_order=order, truth_partition_model_baseline_deg=baseline,
                position_substitution_delta_deg=position_only-baseline,
                energy_substitution_delta_deg=energy_only-baseline, combined_substitution_delta_deg=combined-baseline,
                additive_decomposition_roundoff_deg=(combined-baseline)-(position_only-baseline)-(energy_only-baseline)))
    errors = []
    for index, row in enumerate(interactions):
        vertex_error = [a-b for a, b in zip(fitted_positions[index], vertices[index], strict=True)]
        centroid_error = [a-b for a, b in zip(fitted_positions[index], centroids[index], strict=True)]
        errors.append(dict(fit_site_index=index, photon_interaction_index=row['interaction_index'],
            native_endpoint_cell=row['native_endpoint_cell'], fit_minus_photon_vertex_mm=vertex_error,
            distance_to_photon_vertex_mm=math.hypot(*vertex_error), fit_minus_deposit_centroid_mm=centroid_error,
            distance_to_deposit_centroid_mm=math.hypot(*centroid_error),
            fit_minus_partition_energy_keV=fitted_energies[index]-energies[index]))
    truth = event['source_truth_for_scoring_only']
    birth = truth['depositing_birth_energy_keV']
    result = dict(kind='gegi_fixed_same_event_compton_closure_v1', original_trigger_id=event['original_trigger_id'],
        acquisition_id=event['acquisition_id'], transport_identity={key: event['current_transport_identity'][key]
            for key in ('block_index', 'driver_id', 'new_parent_decay_id', 'parent_decay_id',
                        'initial_daughter_id', 'source_id', 'transport_event_id')},
        depositing_emission_id=truth['depositing_emission_id'],
        fixed_fit=dict(case_id=fit['case_id'], alternative_index=0, alternative_count=1,
            positions_mm=fitted_positions, energies_keV=fitted_energies, status=fit['status'],
            original_status=fit['original_status'], current_response_status=fit['current_response_status'],
            optimization_status=fit['optimization_status'], stop_reason=fit['stop_reason']),
        fixed_site_orders=fixed_orders, truth_photon_order_for_scoring_only=event['truth_photon_order_in_fit_site_indices'],
        source_position_for_scoring_only_mm=source, declared_incident_line_keV=incident_keV,
        electron_rest_energy_keV=kinematics.ELECTRON_REST_KEV, groups=groups,
        closure_substitution_decomposition=decomposition, position_and_energy_errors=errors,
        energy_bookkeeping_diagnostic=dict(actual_birth_energy_keV=birth, declared_minus_birth_keV=incident_keV-birth,
            ge_partition_sum_keV=math.fsum(energies), fitted_site_sum_keV=math.fsum(fitted_energies),
            declared_line_minus_ge_partition_sum_keV=math.fsum((incident_keV, *(-energy for energy in energies))),
            birth_minus_ge_partition_sum_keV=event['partial_absorption']['birth_energy_minus_Ge_deposit_keV'],
            observed_escaped_photon_energy_at_boundary_keV=event['partial_absorption']['escaped_photon_energy_at_boundary_keV'],
            per_step_gamma_kinetic_observation=event['partial_absorption']['photon_step_observation'],
            other_emitted_photon_positive_ge_deposits=truth['other_photon_positive_Ge_deposits'],
            interpretation='Birth/line minus Ge deposition are bookkeeping or conditional model balances; neither is a measured outgoing photon energy.'),
        input_sha256=dict(same_event=storage.sha(Path(path).read_bytes()), native_local_fits=W.sha(fit_path)),
        source_sha256={Path(module.__file__).name: W.sha(module.__file__) for module in (kinematics, geometry, point)} |
                      {Path(__file__).name: W.sha(__file__)},
        uncertainty_qualification='unqualified_position_uncertainty; no covariance propagation in this point-estimate control',
        scope='Score only the sealed reconstruction at one fixed source truth point. Both diagnostic orders and all four '
              'substitutions are retained without ranking, weighting or source search. Photon Compton vertices and finite '
              'deposit centroids are different scoring targets. Angles condition on the declared line, one scatter per '
              'partition and free stationary electrons; even the truth-vertex/partition-energy baseline need not close '
              'exactly. Per-step photon kinetic energies/processes are unavailable, so no unique residual cause or observed '
              'escape energy is inferred. No birth clocks, fit updates, transport/native queries, response curves, source '
              'profiles, covariance coverage or independent statistical validation are used.')
    W.require(result['input_sha256']['same_event'] == expected_sha256 and
              result['input_sha256']['native_local_fits'] == expected_fit_sha256,
              'A pinned input changed during same-event scoring')
    with output.open('xb') as stream:
        stream.write(W.encoded(result)+b'\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--same-event', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--incident-kev', type=float, default=INCIDENT_KEV)
    parser.add_argument('--same-event-sha256', default=SAME_EVENT_SHA256)
    parser.add_argument('--fit-sha256', default=FIT_SHA256)
    args = parser.parse_args()
    result = score(args.same_event, args.output, incident_keV=args.incident_kev,
                   expected_sha256=args.same_event_sha256, expected_fit_sha256=args.fit_sha256)
    print(json.dumps(dict(original_trigger_id=result['original_trigger_id'],
        declared_incident_line_keV=result['declared_incident_line_keV'],
        closure_substitution_decomposition=result['closure_substitution_decomposition']), allow_nan=False))


if __name__ == '__main__':
    main()
