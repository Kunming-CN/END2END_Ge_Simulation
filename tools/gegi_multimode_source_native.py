"""Prepare complete-mode source-native cases and convert the existing run.

Preparation reads saved shaped models without rebuilding them. Run/checked are
the existing source-native functions, not another worker or solver. Every mode,
line and photon order remains mapped through case_id; unavailable starts and
native failures prevent an incomplete source-native mixture from being sampled.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

import numpy as np

import gegi_atom_aware_continuous_proposal as atoms
import gegi_multimode_shaped_proposal as shaped
import gegi_source_constrained_fit as solver
import gegi_source_native_proposal as native

W = native.W
KIND = 'gegi_multimode_source_native_v1'
SHAPES_KIND = KIND + '_shapes'
run = native.run
checked = native.checked


def _saved_models(binding):
    saved = W.read(native._bound(binding))
    W.require(saved.get('kind') == shaped.KIND and saved['status'] == 'prepared_models_only',
              'Bind the existing complete shaped-proposal model artifact, not a history plan.')
    experiment = W.read(native._bound(saved['experiment']))
    packet = shaped.multimode.load_modes(experiment['measured_fit'])
    bundle = shaped.load_bundle(packet, saved['shape_bundle'])
    ids = [mode['mode_id'] for mode in packet['modes']]
    expected = [f'line-{i}:{branch}' for i in range(len(experiment['incident_lines_keV']))
                for branch in experiment['branches']]
    W.require(saved['original_trigger_id'] == packet['original_trigger_id'] == experiment['original_trigger_id']
        and saved['mode_ids'] == ids and saved['mode_count'] == len(ids)
        and [row['stratum_id'] for row in saved['strata']] == expected
        and set(saved['models']) == set(expected) and saved['model_count'] == len(expected)
        and saved['source_mm'] == experiment['source_mm']
        and saved['physical_inputs'] == experiment['physical_inputs']
        and saved['source_adc_identity'] == packet['source_adc_identity']
        and saved['native_response_identity'] == packet['native_response_identity'],
        'Saved models must retain their complete original event, strata, physical inputs and native/ADC identities.')
    for key, model in saved['models'].items():
        W.require(model['kind'] == shaped.multimode.KIND and model['source_mm'] == saved['source_mm']
            and model['proposal_config'] == experiment['proposal']
            and model['shape_bundle'] == saved['shape_bundle']
            and [mode['mode_id'] for mode in model['modes']] == ids,
            'Every saved stratum must retain the same complete numerical mode recipe.')
        for mode, entry in zip(packet['modes'], model['modes'], strict=True):
            W.require(entry['base_model']['fit'] == mode['fit']
                and entry['base_model']['numerical_shape']['binding'] == saved['shape_bundle']
                and entry['base_model']['numerical_shape']['mode_id'] == mode['mode_id'],
                'Bind each saved mode to its original full9 fit and ordered shape.')
    for item in saved['input_bindings']:
        native._bound(item)
    for ref, digest in saved['producer_sha256'].items():
        native._bound({'ref': ref, 'sha256': digest})
    return saved, experiment, packet, bundle


def _point(latent, source, incident, atom, order, rest):
    if atom is None:
        return None, 'unavailable_reference_atom'
    if np.array_equal(latent[:3], latent[3:6]) or np.array_equal(latent[:3], source):
        return None, 'unavailable_start_degenerate_source_geometry'
    return native._full9(latent, source, incident, atom, order, rest), 'computed'


def prepare(output, models_binding, archive, config, *, config_binding=None):
    """Save the generic native.run plan; never start it or rebuild q models.

    All four existing solver configuration fields must be explicitly declared.
    Only escape Cartesian8 cases use the existing solver; absorption models stay
    unchanged. Common-onset M1 values are first-interaction *initial guesses*;
    every later native residual includes the actual ordered photon flight.
    """
    output, archive = (Path(path).resolve() for path in (output, archive))
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local'
        and not (output / 'plan.json').exists() and not (output / 'observed-context.npz').exists(),
        'Preserve old source-native plans and observations; use a new project-local root.')
    W.require(isinstance(config, dict) and set(config) == set(solver.DEFAULT_CONFIG),
              'Explicitly declare max_steps and all existing stopping tolerances; no default step ladder.')
    config = solver.checked_config(config)
    if config_binding is not None:
        W.require(W.read(native._bound(config_binding)) == config, 'The bound native configuration differs.')
    saved, experiment, packet, bundle = _saved_models(models_binding)
    continuous = experiment['proposal'].get('continuous_proposal_config')
    W.require(continuous is not None and 'saved_direction_component' not in continuous,
              'Use the existing complete atom-aware models without an extra saved-history component.')
    fit_plan = W.read(native._bound(packet['bindings']['native_plan']))
    original_cases = {case['case_id']: case for case in fit_plan['cases']}
    kernel = W.read(native._bound(experiment['physical_inputs']['kernel']))
    rest = kernel['native_metadata']['native_electron_rest_keV']
    inputs = shaped.shapes.context.Inputs(W.ROOT)
    observed, times, pre_count, archive_binding = shaped.shapes.context._candidate_context(inputs, packet, archive)
    codes = np.asarray(np.rint(observed / native.F.digital._LSB_V), dtype='<i2')
    W.require(np.array_equal(codes * native.F.digital._LSB_V, observed), 'Retain the exact original full ADC codes.')
    cases = []
    for mode_index, mode in enumerate(packet['modes']):
        mode_id = mode['mode_id']
        W.require(Path(mode_id).name == mode_id and '/' not in mode_id and '\\' not in mode_id,
                  'Keep an exact mode ID that can be used as a case-directory component.')
        original_case = original_cases[mode_id]
        for line_index, (incident, line_mass) in enumerate(zip(experiment['incident_lines_keV'], experiment['line_masses'], strict=True)):
            key = f'line-{line_index}:escape'
            entry = saved['models'][key]['modes'][mode_index]
            base, model = entry['base_model'], entry['continuous_model']
            W.require('atom_aware_continuous' in model,
                      'Retain the already constructed complete escape atom mixture.')
            for component_index, (original, component) in enumerate(zip(base['components'], model['components'], strict=True)):
                order = component['site_permutation']
                W.require(order == original['site_permutation'] and order == [[0, 1], [1, 0]][component_index],
                          'Keep both original photon orders in their declared sequence.')
                eligible = [(i, child) for i, child in enumerate(component['subcomponents'])
                            if 'atom_anchor' in child and child['log_mass'] is not None]
                child_index, child = max(eligible, key=lambda pair: pair[1]['log_mass']) if eligible else (None, None)
                atom = None if child is None else deepcopy(child['atom_anchor'])
                indices = [4 * site + axis for site in order for axis in range(3)] + [4 * order[1] + 3, 8]
                # Deliberately use the sealed M1 parameters for every mode,
                # not the possibly out-of-bounds unconstrained q mean.
                start = np.asarray(mode['mean'], dtype=float)[indices].tolist()
                full, point_status = _point(start, experiment['source_mm'], incident, atom, order, rest)
                child_full, child_status = ((None, 'unavailable_reference_atom') if child is None else
                    _point(child['mean'], experiment['source_mm'], incident, atom, order, rest))
                bounds = deepcopy(original_case['bounds'])
                violations = [] if full is None else native._violations(full, bounds)
                status = point_status if full is None else ('ready' if not violations else 'unavailable_start_outside_frozen_bounds')
                cases.append({'case_id': f'{mode_id}--line-{line_index}--order-{order[0]}{order[1]}',
                    'mode_id': mode_id, 'mode_index': mode_index,
                    'initial_mode_indices': deepcopy(mode['initial_mode_indices']),
                    'source_fit_status': deepcopy(mode['source_fit_status']),
                    'original_trigger_id': packet['original_trigger_id'], 'branch': 'escape', 'stratum_id': key,
                    'incident_keV': incident, 'line_mass': line_mass, 'source_position_mm': experiment['source_mm'],
                    'position_frame': packet['position_frame'], 'interaction_order': order,
                    'cells': deepcopy(original_case['cells']), 'bounds': bounds,
                    'latent_bounds': [[row[i] for i in indices] for row in bounds],
                    'parameter_order': native.PARAMETER_ORDER, 'latent_parameter_indices': indices,
                    'start_latent8': start, 'start_full9': None if full is None else full.tolist(),
                    'start_geometry_status': point_status, 'start_bounds_violations': violations,
                    'preparation_status': status,
                    'start_rule': 'Every mode uses its own exact sealed M1 parameters, permuted to ordered Cartesian8; replace only first energy by the fixed reference atom constraint. No clipping, score-based start choice or use of the unconstrained proposal mean.',
                    'start_onset_approximation': 'The sealed common-onset value is an initial guess for first-interaction onset only. The existing solver evaluates the second interaction with actual L/c throughout.',
                    'stencil_rule': 'An interior start near a frozen stencil boundary is left to the existing solver, which retains stopped_boundary and unavailable local metrics; no one-sided or clipped stencil is invented.',
                    'atom': atom, 'atom_identity': None if atom is None else [incident, atom['angular_bin_index'], atom['residual_index']],
                    'reference_component_index': component_index, 'reference_child_index': child_index,
                    'reference_child_log_numerical_mass': None if child is None else child['log_mass'],
                    'reference_child_latent8': None if child is None else child['mean'],
                    'reference_child_full9': None if child_full is None else child_full.tolist(),
                    'reference_child_geometry_status': child_status,
                    'reference_child_bounds_violations': [] if child_full is None else native._violations(child_full, bounds),
                    'reference_child_energy_refinement': None if child is None else child.get('energy_refinement'),
                    'reference_rule': 'Maximum saved log numerical atom mass within each exact mode/line/order, as in the existing source-native route; no truth, observed source score or history weight selects the reference.'})
    output.mkdir(parents=True, exist_ok=True)
    with (output / 'observed-context.npz').open('xb') as stream:
        np.savez_compressed(stream, codes=codes, times_ns=times)
    old_sources = native._old_sources(packet, fit_plan,
        {'saved_nodes': [node for mode in bundle['modes'] for node in mode.get('saved_nodes', [])]})
    bindings = shaped.declared.flat_bindings(models_binding, saved['input_bindings'], packet['bindings'],
        saved['shape_bundle'], archive_binding, [source['files'] for source in old_sources],
        native.binding(output / 'observed-context.npz'), config_binding)
    for item in bindings:
        native._bound(item)
    source_files = set(native.SOURCE_FILES) | {'gegi_multimode_source_native.py',
        'gegi_multimode_full_context.py', 'gegi_multimode_shaped_proposal.py', 'gegi_multimode_latent_proposal.py'}
    plan = {'kind': native.KIND, 'adapter_kind': KIND, 'original_trigger_id': packet['original_trigger_id'],
        'experiment': saved['experiment'], 'declared_experiment': saved['experiment'],
        'shaped_models': deepcopy(models_binding), 'baseline_models': deepcopy(models_binding),
        'original_fit': packet, 'numerical_shape': deepcopy(saved['shape_bundle']),
        'archive': archive_binding, 'observation': native.binding(output / 'observed-context.npz'),
        'observation_full_shape': list(codes.shape), 'sample_times_ns': times.tolist(), 'pre_signal_samples': pre_count,
        'observed_volts_sha256': native.F.storage.sha(np.asarray(observed, dtype='<f8', order='C')),
        'source_adc_identity': deepcopy(packet['source_adc_identity']), 'position_frame': packet['position_frame'],
        'source_position_mm': deepcopy(saved['source_mm']),
        'incident_lines_keV': deepcopy(experiment['incident_lines_keV']), 'line_masses': deepcopy(experiment['line_masses']),
        'physical_inputs': deepcopy(experiment['physical_inputs']), 'electron_rest_keV': rest,
        'native_response_identity': deepcopy(packet['native_response_identity']), 'old_sources': old_sources,
        'mode_ids': deepcopy(saved['mode_ids']), 'candidate_mode_ledger': deepcopy(packet['candidate_mode_ledger']),
        'config': config, 'nonlinear_energy': deepcopy(continuous.get('nonlinear_energy')), 'cases': cases,
        'input_bindings': bindings,
        'source_sha256': {'tools/' + name: W.sha(Path(__file__).with_name(name)) for name in sorted(source_files)},
        'native_request_creation': 'Only the separately invoked existing native.run creates its reuse-only request and worker.',
        'scope': 'Complete mode/line/order escape refinement preparation using saved shaped models, not rebuilt proposals. All original M1 outcomes, atoms, base floors and absorption models remain. No native, fitter, sample, noise, ADC score or normalization has run; root must separately fix and launch this plan.'}
    native._new(output / 'plan.json', plan)
    return {'kind': KIND, 'status': 'prepared_native_not_started', 'plan': native.binding(output / 'plan.json'),
        'mode_count': len(saved['mode_ids']), 'cases': len(cases),
        'preparation_status_counts': dict(Counter(case['preparation_status'] for case in cases)), 'native_started': False}


def build_shapes(output, plan_path, result_path):
    """Convert one complete existing native.run result; never run missing cases."""
    output, plan_path, result_path = (Path(path).resolve() for path in (output, plan_path, result_path))
    W.require(output.is_relative_to(W.ROOT / '.local') and not output.exists() and plan_path.name == 'plan.json',
              'Preserve source-native results; bind the generic plan.json and a new shape artifact.')
    _, plan = native.checked(plan_path.parent)
    W.require(plan.get('adapter_kind') == KIND, 'Use this complete-mode source-native plan.')
    run_result = W.read(result_path)
    plan_binding, run_binding = native.binding(plan_path), native.binding(result_path)
    W.require(run_result['plan'] == plan_binding and run_result['kind'] == native.KIND
        and run_result['native_response_identity'] == plan['native_response_identity']
        and run_result['source_adc_identity'] == plan['source_adc_identity']
        and [row['case_id'] for row in run_result['cases']] == [case['case_id'] for case in plan['cases']],
        'Retain every original mode/line/order result bound to the exact plan and native/ADC identity.')
    saved, experiment, packet, _ = _saved_models(plan['shaped_models'])
    groups, cases, bindings = {}, [], [plan_binding, run_binding]
    for case, row in zip(plan['cases'], run_result['cases'], strict=True):
        result = W.read(native._bound(row['result']))
        bindings.append(row['result'])
        if row['arrays'] is not None:
            native._bound(row['arrays']); bindings.append(row['arrays'])
        W.require(result['case_id'] == case['case_id'] and result['original_trigger_id'] == plan['original_trigger_id']
            and result['source_position_mm'] == plan['source_position_mm']
            and result['incident_keV'] == case['incident_keV'] and result['interaction_order'] == case['interaction_order'],
            'Keep the exact case-to-mode/line/order mapping in the native result.')
        metric = result.get('local_metrics', {}).get('full9')
        available = result.get('response_status') == 'available' and metric is not None and metric['status'] == 'available'
        summary = {'case_id': case['case_id'], 'mode_id': case['mode_id'], 'mode_index': case['mode_index'],
            'initial_mode_indices': deepcopy(case['initial_mode_indices']), 'source_fit_status': deepcopy(case['source_fit_status']),
            'stratum_id': case['stratum_id'], 'incident_keV': case['incident_keV'],
            'interaction_order': case['interaction_order'], 'atom_identity': case['atom_identity'],
            'preparation_status': case['preparation_status'], 'optimization_status': result['optimization_status'],
            'stop_reason': result['stop_reason'], 'response_status': result.get('response_status'),
            'shape_status': 'available' if available else 'unavailable_local_shape',
            'start_bounds_violations': case['start_bounds_violations'], 'result': row['result'], 'arrays': row['arrays']}
        if available:
            point, shift, covariance = (np.asarray(value, dtype=float) for value in
                (result['parameters'], metric['shift'], metric['metric']))
            mean = point + shift
            W.require(point.shape == shift.shape == (9,) and covariance.shape == (9, 9)
                and np.isfinite(mean).all() and np.isfinite(covariance).all(),
                      'Retain finite native full9 parameters and their local numerical metric.')
            np.linalg.cholesky(covariance)
            summary.update(accepted_full9=point.tolist(), proposal_mean=mean.tolist(),
                           native_objective_chi2=result['native_objective_chi2'])
            groups.setdefault((case['stratum_id'], case['mode_id']), []).append({
                'site_permutation': case['interaction_order'], 'mean': mean.tolist(), 'joint_metric': covariance.tolist()})
        cases.append(summary)
    available = all(case['shape_status'] == 'available' for case in cases)
    models = {}
    if available:
        kernel = W.read(native._bound(plan['physical_inputs']['kernel']))
        settings = experiment['proposal']['continuous_proposal_config']
        for key, baseline in saved['models'].items():
            model = deepcopy(baseline)
            if baseline['branch'] == 'escape':
                for entry in model['modes']:
                    order_shapes = groups[(key, entry['mode_id'])]
                    W.require([row['site_permutation'] for row in order_shapes] == [[0, 1], [1, 0]],
                              'Keep both native orders for every mode and line; no incomplete mixture is normalized.')
                    numerical = {'order_shapes': order_shapes, 'plan': plan_binding, 'result': run_binding,
                                 'mode_id': entry['mode_id']}
                    corrected = atoms.build_model(entry['base_model'], kernel, baseline['incident_keV'], saved['source_mm'],
                        base_mass_fraction=settings['base_mass_fraction'], nonlinear_energy=plan['nonlinear_energy'],
                        numerical_shape=numerical)
                    for old, new in zip(entry['continuous_model']['components'], corrected['components'], strict=True):
                        W.require([child.get('atom_anchor') for child in old['subcomponents']] ==
                            [child.get('atom_anchor') for child in new['subcomponents']]
                            and old['subcomponents'][0] == new['subcomponents'][0],
                            'Keep every original atom and the exact positive base floor after native shaping.')
                    entry['continuous_model'] = corrected
                model['source_native_shape_binding'] = {'plan': plan_binding, 'result': run_binding}
                model['native_shape_adapter_kind'] = SHAPES_KIND
            models[key] = model
    document = {'kind': SHAPES_KIND, 'status': 'available' if available else
        ('unknown_native_response' if any(case['response_status'] == 'unknown' for case in cases) else 'unavailable_local_shape'),
        'original_trigger_id': plan['original_trigger_id'], 'original_fit_status': saved['original_fit_status'],
        'source_adc_identity': deepcopy(plan['source_adc_identity']),
        'native_response_identity': deepcopy(plan['native_response_identity']),
        'source_position_mm': deepcopy(plan['source_position_mm']), 'position_frame': plan['position_frame'],
        'physical_inputs': deepcopy(plan['physical_inputs']), 'plan': plan_binding, 'result': run_binding,
        'baseline_models': deepcopy(plan['shaped_models']), 'mode_ids': deepcopy(plan['mode_ids']),
        'candidate_mode_ledger': deepcopy(plan['candidate_mode_ledger']), 'cases': cases, 'models': models,
        'case_status_counts': dict(Counter(case['shape_status'] for case in cases)),
        'input_bindings': shaped.declared.flat_bindings(bindings, plan['input_bindings']),
        'source_sha256': {'tools/' + name: W.sha(Path(__file__).with_name(name)) for name in
            ('gegi_multimode_source_native.py', 'gegi_atom_aware_continuous_proposal.py')},
        'scope': 'Complete source-native continuous escape proposal only. All original mode masses, '
            'photon orders, atom identities, positive base floors and base atom guidance remain; '
            'absorption models are copied unchanged. Unknown or unavailable cases prevent the whole '
            'new model set from being supplied. Native numerical stopping states do not promote M1 '
            'status or establish convergence, a full joint mode/atom coverage repair or source accuracy.'}
    native._new(output, document)
    return {'kind': SHAPES_KIND, 'status': document['status'], 'artifact': native.binding(output),
            'cases': len(cases), 'models': len(models), 'native_started': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'shapes'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--models-ref'); parser.add_argument('--models-sha256')
    parser.add_argument('--archive', type=Path); parser.add_argument('--config', type=Path)
    parser.add_argument('--plan', type=Path); parser.add_argument('--result', type=Path)
    args = parser.parse_args()
    if args.stage == 'prepare':
        W.require(all(value is not None for value in
            (args.models_ref, args.models_sha256, args.archive, args.config)),
            'Prepare needs the bound saved model artifact, original archive and explicit configuration JSON.')
        config_binding = native.binding(args.config)
        result = prepare(args.output, {'ref': args.models_ref, 'sha256': args.models_sha256},
            args.archive, W.read(native._bound(config_binding)), config_binding=config_binding)
    else:
        W.require(args.plan is not None and args.result is not None, 'Bind the complete native plan and existing RUN_COMPLETE result.')
        result = build_shapes(args.output, args.plan, args.result)
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
