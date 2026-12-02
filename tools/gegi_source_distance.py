"""Explicit measured-only same-ray source-distance declaration and preparation.

S1=r1_fit+2*(S0-r1_fit) uses sealed measured fit slot 1 and the sealed source.
It is a new physical source target, never a source override on an old plan.
The existing guided and KN preparers own the complete target/q calculation.
No native response, transport, noise, fit or source search is run here.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path

import numpy as np

import gegi_candidate_latent_integral as integral
import gegi_candidate_latent_prepare as preparation
import gegi_kn_history_proposal as kn
import gegi_latent_history_proposal as original
import scenario_workflow as W

KIND = 'gegi_measured_same_ray_source_distance_v1'
RAY_SCALE = 2.
SCOPE = ('Measured-only source-distance control S1=r1_fit+2*(S0-r1_fit). The source ray at reference fitted vertex '
         'r1 (saved fit slot 1, not an assumed physical first scatter) is retained. Both photon orders remain; '
         'the other vertex can exhibit parallax. No global inverse-square rescaling or common scattering-angle '
         'assumption replaces per-history target evaluation, '
         'while the physical source target changes explicitly. Preserve the original [-40,20] ns onset prior '
         'relative to the observed trigger and deposit offsets [0,L12/c]. No independent emission clock exists: '
         'no waveform shift or additional source-flight-time observation is introduced. Recompute source-dependent '
         'passive transmission, first-Compton state, conditional atom probabilities and complete physical target/q. '
         'No truth-selected location, fitted source optimum, calibrated distance interval or source comparison result is claimed.')


def _reference(reference_prefix):
    prefix, plan = integral.checked(reference_prefix)
    experiment = W.read(original._bound(plan['experiment']))
    return prefix, plan, experiment


def _sealed_fit(plan):
    """Authenticate saved measured parameters without recomputing a fit/metric."""
    fit = plan['fit']; bindings = fit['bindings']
    complete = W.read(original._bound(bindings['fit_complete']))
    fit_path = original._bound(bindings['final_fit'])
    W.require(complete['fits_sha256'] == W.sha(fit_path) and
              complete['plan_sha256'] == bindings['native_plan']['sha256'] and
              complete['native_run_sha256'] == bindings['native_run']['sha256'], 'Original measured-fit seal changed.')
    for item in preparation.flat_bindings(bindings, fit['source_adc_identity']):
        original._bound(item)
    with gzip.open(fit_path, 'rt', encoding='utf-8') as stream:
        saved = json.load(stream)
    rows = [row for row in saved['fits'] if row['case_id'] == fit['case_id']]
    W.require(saved['plan_sha256'] == complete['plan_sha256'] and
              saved['native_run_sha256'] == complete['native_run_sha256'] and len(rows) == 1,
              'Use one measured fit bound to its original native plan and run.')
    row = rows[0]
    W.require(fit['position_frame'] == 'canonical_native_detector_local_mm' and
              fit['full_parameter_order'] == row['parameter_order'] == original.PARAMETERS and
              fit['mean'] == row['parameters'] and len(row['alternatives']) == 1 and
              row['alternatives'][0]['parameter_names'] == original.PARAMETERS and
              row['alternatives'][0]['parameters'] == fit['mean'] and
              row['source_adc_identity'] == fit['source_adc_identity'] and
              row['original_trigger_id'] == fit['original_trigger_id'] == plan['original_trigger_id'],
              'The reference fitted vertex must come from the exact sealed measured parameter vector and original ADC identity.')
    return fit


def _geometry(first_mm, source_mm):
    first = np.asarray(first_mm, dtype=float); source = np.asarray(source_mm, dtype=float)
    W.require(first.shape == source.shape == (3,) and np.isfinite(first).all() and np.isfinite(source).all(),
              'Use finite canonical reference fitted vertex and source coordinates in millimeters.')
    moved = first+RAY_SCALE*(source-first)
    old_distance = float(np.linalg.norm(source-first)); distance = float(np.linalg.norm(moved-first))
    W.require(old_distance > 0. and np.isfinite(moved).all() and
              math.isclose(distance, RAY_SCALE*old_distance, rel_tol=2e-15, abs_tol=0.),
              'The declared source must be twice the original positive distance from the reference fitted vertex.')
    direction = (first-source)/old_distance; new_direction = (first-moved)/distance
    residual = float(np.linalg.norm(direction-new_direction))
    W.require(residual <= 2e-15, 'The explicit source-distance control changed the ray at the reference fitted vertex.')
    return {'reference_fitted_vertex_mm': first.tolist(), 'base_source_mm': source.tolist(), 'source_mm': moved.tolist(),
        'ray_scale': RAY_SCALE, 'base_distance_mm': old_distance, 'source_distance_mm': distance,
        'distance_ratio': distance/old_distance, 'reference_source_ray_unit_direction': direction.tolist(),
        'both_photon_orders_retained': True,
        'same_ray_residual': residual}


def declare(output, reference_prefix):
    """Save the explicit S0-to-S1 target change from one original guided prefix."""
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local'), 'Keep the new source declaration project-local.')
    prefix, plan, experiment = _reference(reference_prefix); fit = _sealed_fit(plan)
    geometry = _geometry(fit['mean'][:3], plan['source_mm'])
    W.require(experiment['source_mm'] == plan['source_mm'], 'Original source declaration and sealed plan disagree.')
    moved_experiment = {**experiment, 'source_mm': geometry['source_mm']}
    context = preparation.load_physical_context(moved_experiment)
    W.require(context['source_model'].admissible(geometry['source_mm']), 'The derived source is outside the canonical source domain.')
    inputs = preparation.flat_bindings(original.binding(prefix/'plan.json'), plan['experiment'], fit['bindings'],
                                      fit['source_adc_identity'], plan['physical_inputs'])
    result = {'kind': KIND, **geometry, 'formula': 'S1=r1_fit+2*(S0-r1_fit)',
        'original_trigger_id': plan['original_trigger_id'], 'position_frame': fit['position_frame'],
        'reference_prefix': original.binding(prefix/'plan.json'), 'reference_experiment': plan['experiment'],
        'fit_identity': {'case_id': fit['case_id'], 'full_parameter_order': fit['full_parameter_order'],
                         'mean': fit['mean'], 'bindings': fit['bindings'], 'source_adc_identity': fit['source_adc_identity']},
        'physical_inputs': plan['physical_inputs'], 'source_admissible': True,
        'source_domain': context['source_description'], 'input_bindings': inputs,
        'source_distance_producer': original.binding(Path(__file__)), 'native_started': False, 'noise_drawn': False, 'scope': SCOPE}
    if output.exists():
        W.require(W.read(output) == result, 'Existing source declaration changed its measured provenance, source or producer.')
    else:
        output.parent.mkdir(parents=True, exist_ok=True); integral.write_new(output, result)
    return result


def _checked_declaration(path):
    path = Path(path).resolve(); declared = W.read(path)
    W.require(declared['kind'] == KIND and declared['source_distance_producer'] == original.binding(Path(__file__)) and
              declared['source_admissible'] is True, 'Use the explicit authenticated source-distance declaration.')
    for item in declared['input_bindings']:
        original._bound(item)
    prefix = original._bound(declared['reference_prefix']).parent
    _, plan, experiment = _reference(prefix); fit = _sealed_fit(plan)
    W.require(declared['reference_experiment'] == plan['experiment'] and declared['physical_inputs'] == plan['physical_inputs'] and
              declared['original_trigger_id'] == plan['original_trigger_id'] and declared['position_frame'] == fit['position_frame'] and
              declared['fit_identity'] == {'case_id': fit['case_id'], 'full_parameter_order': fit['full_parameter_order'],
                  'mean': fit['mean'], 'bindings': fit['bindings'], 'source_adc_identity': fit['source_adc_identity']} and
              all(declared[name] == value for name, value in _geometry(fit['mean'][:3], plan['source_mm']).items()),
              'Source-distance target changed its exact fitted vertex, original source, frame or same-ray construction.')
    return declared, plan, experiment


def prepare(output, experiment_path, reference_prefix, source_declaration, *, proposal='guided'):
    """Validate the explicit target change, then use the frozen normal preparer."""
    W.require(proposal in ('guided', 'kn'), 'Select the existing guided or conditional-KN proposal.')
    experiment_path = Path(experiment_path).resolve(); source_declaration = Path(source_declaration).resolve()
    declared, original_plan, original_experiment = _checked_declaration(source_declaration)
    reference_prefix, reference, reference_experiment = _reference(reference_prefix)
    experiment = W.read(experiment_path); declaration_binding = original.binding(source_declaration)
    W.require(experiment['source_declaration'] == declaration_binding and
              experiment['source_distance_producer'] == original.binding(Path(__file__)) and
              experiment['source_mm'] == declared['source_mm'],
              'Bind the explicit source target and this producer directly in the new experiment.')
    for name in ('original_trigger_id', 'physical_inputs'):
        W.require(experiment[name] == original_plan[name], 'Keep original '+name+' for the explicit new-source control.')
    for name in ('incident_lines_keV', 'line_masses', 'branches', 'azimuth_samples', 'first_interaction_onset_prior'):
        W.require(experiment[name] == original_experiment[name], 'Change only the declared source target, retaining '+name+'.')
    old_seeds = reference_experiment['seeds']+reference_experiment['proposal'].get('energy_seeds', [])
    seeds = experiment['seeds']+experiment['proposal'].get('energy_seeds', [])
    W.require(all(type(seed) is int and 0 <= seed < 2**64 for seed in seeds) and
              len(set(seeds)) == len(seeds) and not set(seeds).intersection(old_seeds),
              'Declare independent uint64 streams for the new source and both proposal roles.')
    if proposal == 'guided':
        W.require(original.binding(reference_prefix/'plan.json') == declared['reference_prefix'] and
                  reference['source_mm'] == declared['base_source_mm'] and
                  {key: value for key, value in experiment['proposal'].items() if key != 'component_counts'} ==
                  {key: value for key, value in reference_experiment['proposal'].items() if key != 'component_counts'},
                  'Keep the sealed guided proposal template while explicitly declaring its new source.')
        receipt = preparation.prepare(output, experiment_path)
    else:
        W.require(reference['source_mm'] == declared['source_mm'] and
                  reference_experiment.get('source_declaration') == declaration_binding and
                  reference_experiment.get('source_distance_producer') == original.binding(Path(__file__)),
                  'KN preparation must reference the newly declared guided source, preserving its normal source checks.')
        receipt = kn.prepare(output, experiment_path, reference_prefix)
    return {**receipt, 'source_declaration': declaration_binding, 'source_mm': declared['source_mm'], 'proposal': proposal}


def main():
    parser = argparse.ArgumentParser(description=__doc__); commands = parser.add_subparsers(dest='stage', required=True)
    declaration = commands.add_parser('declare'); declaration.add_argument('--output', type=Path, required=True)
    declaration.add_argument('--reference-prefix', type=Path, required=True)
    preparation_parser = commands.add_parser('prepare'); preparation_parser.add_argument('--output', type=Path, required=True)
    preparation_parser.add_argument('--experiment', type=Path, required=True); preparation_parser.add_argument('--reference-prefix', type=Path, required=True)
    preparation_parser.add_argument('--source-declaration', type=Path, required=True)
    preparation_parser.add_argument('--proposal', choices=('guided', 'kn'), required=True)
    args = parser.parse_args()
    if args.stage == 'declare':
        result = declare(args.output, args.reference_prefix)
        print(json.dumps({'declaration': original.binding(args.output), 'source_mm': result['source_mm'],
                          'source_distance_mm': result['source_distance_mm'], 'source_admissible': result['source_admissible']}, allow_nan=False))
    else:
        print(json.dumps(prepare(args.output, args.experiment, args.reference_prefix, args.source_declaration, proposal=args.proposal), allow_nan=False))


if __name__ == '__main__':
    main()
