"""Prepare and run source-constrained native numerical proposal refinements.

Preparation builds complete deterministic atom mixtures, never physical draws.
Run uses one existing resident native worker and the saved field cache. Original
measured-fit bindings, physical targets, ADCs and old samples remain unchanged.
The source-constrained points and local arrays are numerical proposal evidence,
not exact ADC likelihoods, source probabilities or calibrated uncertainties.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import time

import numpy as np

import gegi_native_forward_refinement as F

W = F.W
KIND = 'gegi_source_constrained_native_proposal_v1'
PARAMETER_ORDER = ['x1_mm', 'y1_mm', 'z1_mm', 'energy1_keV',
                   'x2_mm', 'y2_mm', 'z2_mm', 'energy2_keV', 'onset_ns']
NONLINEAR_ENERGY = {'max_steps': 12, 'exact_curvature': True}
SOURCE_FILES = ('gegi_source_native_proposal.py', 'gegi_source_constrained_fit.py',
    'gegi_source_native_response.py', 'gegi_candidate_latent_prepare.py',
    'gegi_latent_history_proposal.py', 'gegi_full_context_proposal.py',
    'gegi_atom_aware_continuous_proposal.py', 'gegi_empirical_atom_anchors.py',
    'gegi_nonlinear_energy_proposal.py', 'gegi_affine_energy_proposal.py',
    'gegi_native_forward_refinement.py', 'gegi_pulse_stream.py', 'gegi_digital_readout.py')


def binding(path):
    path = Path(path).resolve()
    W.require(path.is_relative_to(W.ROOT), 'Keep bound source-native inputs inside this project.')
    return {'ref': path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(path)}


def _bound(item):
    path = W.safe_path(W.ROOT, item['ref'])
    W.require(W.sha(path) == item['sha256'], 'Saved source-native input changed: ' + item['ref'])
    return path


def _new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(F.storage.encoded(value) + b'\n')


def _full9(latent, source, incident, atom, order, rest_mass):
    from gegi_empirical_atom_anchors import empirical_atom_first_energy_and_gradient
    latent = np.asarray(latent, dtype=float)
    energy, _ = empirical_atom_first_energy_and_gradient(atom['residual_value'], incident,
        rest_mass, source, latent[:6])
    result = np.empty(9)
    for site, xyz in zip(order, (latent[:3], latent[3:6]), strict=True):
        result[4 * site:4 * site + 3] = xyz
    result[4 * order[0] + 3] = energy
    result[4 * order[1] + 3] = latent[6]
    result[8] = latent[7]
    return result


def _violations(point, bounds):
    low, high = map(np.asarray, bounds)
    return [{'parameter_index': int(i), 'parameter': PARAMETER_ORDER[i],
             'value': float(point[i]), 'lower': float(low[i]), 'upper': float(high[i])}
            for i in np.flatnonzero((point <= low) | (point >= high) | ~np.isfinite(point))]


def _old_sources(fit, fit_plan, shape_document):
    roots = {_bound(fit['bindings']['fit_complete']).parent}
    roots.update(W.safe_path(W.ROOT, row['source_ref']) for row in shape_document['saved_nodes'])
    roots.update(W.safe_path(W.ROOT, row['source_prefix_ref']) for row in fit_plan.get('reuse_prefix_sources', []))
    result = []
    for root in sorted(roots):
        result.append({'source_ref': root.relative_to(W.ROOT).as_posix(),
            'files': {name: binding(root / name) for name in
                      ('native.sqlite', 'native-ready.json', 'native-request.json', 'forward-progress.json')},
            'injection_energy_keV': F.native.ENERGY_KEV})
    return result


def prepare(output, experiment_path, archive):
    """Declare every line/order and preserve its complete original atom mixture."""
    import gegi_candidate_latent_prepare as declared
    import gegi_latent_history_proposal as latent
    import gegi_full_context_proposal as context
    import gegi_atom_aware_continuous_proposal as atoms
    import gegi_source_constrained_fit as solver

    output, experiment_path, archive = map(lambda p: Path(p).resolve(), (output, experiment_path, archive))
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local' and
              not (output / 'plan.json').exists() and not (output / 'baseline-models.json').exists(),
              'Preserve existing source-native evidence; use a new project-local preparation root.')
    declaration_binding = binding(experiment_path)
    experiment = declared.checked_experiment(experiment_path)
    fit = declared.load_declared_fit(experiment)
    experiment, experiment_binding = declared.resolve_numerical_shape(output, experiment, declaration_binding, fit)
    proposal_settings = deepcopy(experiment['proposal'])
    proposal_settings.pop('source_native_shapes_request', None)  # This stage produces that future artifact.
    shape = declared.load_numerical_shape(proposal_settings, fit)
    W.require(shape is not None and 'order_shapes' in shape and
              shape['interaction_timing']['onset_reference'] == 'first_interaction_relative_to_trigger_ns',
              'Declare both full-context finite-flight numerical shapes for this original measured fit.')
    shape_document = W.read(_bound(shape['binding']))
    fit_plan = W.read(_bound(fit['bindings']['native_plan']))
    original_case = next(row for row in fit_plan['cases'] if row['case_id'] == fit['case_id'])
    W.require(fit['full_parameter_order'] == PARAMETER_ORDER and len(original_case['cells']) == 2,
              'Use the existing physical full9 two-site parameter convention.')
    inputs = context.Inputs(W.ROOT)
    observed, times, pre_count, archive_binding = context._candidate_context(inputs, fit, archive)
    codes = np.asarray(np.rint(observed / F.digital._LSB_V), dtype='<i2')
    W.require(np.array_equal(codes * F.digital._LSB_V, observed), 'Keep the exact original full ADC codes.')
    config = solver.checked_config(experiment.get('source_native_refinement'))
    continuous = declared.continuous_proposal_config(experiment)
    W.require(continuous is not None and 'saved_direction_component' not in continuous,
              'Use the complete atom-aware proposal without an added saved-sample tail.')
    kernel_binding = experiment['physical_inputs']['kernel']
    kernel = W.read(_bound(kernel_binding))
    rest_mass = kernel['native_metadata']['native_electron_rest_keV']
    settings = proposal_settings
    nonlinear_energy = deepcopy(continuous.get('nonlinear_energy', NONLINEAR_ENERGY))
    base = latent.proposal_model(fit, 'escape', df=settings['df'],
        scale_multiplier=settings['scale_multiplier'], permutation_masses=settings['permutation_masses'],
        numerical_shape=shape)
    models, cases = {}, []
    for line_index, (incident, line_mass) in enumerate(zip(experiment['incident_lines_keV'], experiment['line_masses'], strict=True)):
        key = f'line-{line_index}:escape'
        model = atoms.build_model(base, kernel, incident, experiment['source_mm'],
            base_mass_fraction=continuous['base_mass_fraction'], nonlinear_energy=nonlinear_energy)
        models[key] = {'incident_keV': incident, 'line_mass': line_mass, 'base_model': deepcopy(base),
                       'complete_atom_model': model}
        for component_index, (base_component, component) in enumerate(zip(base['components'], model['components'], strict=True)):
            order = component['site_permutation']
            eligible = [(i, child) for i, child in enumerate(component['subcomponents'])
                        if 'atom_anchor' in child and child['log_mass'] is not None]
            child_index, child = max(eligible, key=lambda pair: pair[1]['log_mass'])
            atom = deepcopy(child['atom_anchor'])
            start = base_component['mean']  # One uniform rule for all lines and orders.
            start_full = _full9(start, experiment['source_mm'], incident, atom, order, rest_mass)
            child_full = _full9(child['mean'], experiment['source_mm'], incident, atom, order, rest_mass)
            bounds = deepcopy(original_case['bounds'])
            violations = _violations(start_full, bounds)
            indices = [4 * site + axis for site in order for axis in range(3)] + [4 * order[1] + 3, 8]
            cases.append({'case_id': f'line-{line_index}-order-{order[0]}{order[1]}',
                'original_trigger_id': fit['original_trigger_id'], 'branch': 'escape', 'stratum_id': key,
                'incident_keV': incident, 'line_mass': line_mass, 'source_position_mm': experiment['source_mm'],
                'position_frame': fit['position_frame'], 'interaction_order': order,
                'cells': deepcopy(original_case['cells']), 'bounds': bounds,
                'latent_bounds': [[row[i] for i in indices] for row in bounds],
                'parameter_order': PARAMETER_ORDER, 'latent_parameter_indices': indices,
                'start_latent8': deepcopy(start), 'start_full9': start_full.tolist(),
                'preparation_status': 'ready' if not violations else 'unavailable_start_outside_frozen_bounds',
                'start_bounds_violations': violations,
                'start_rule': 'Original base-component ordered mean, with exact fixed-atom first energy; identical rule for every line and order.',
                'atom': atom, 'atom_identity': [incident, atom['angular_bin_index'], atom['residual_index']],
                'reference_component_index': component_index, 'reference_child_index': child_index,
                'reference_child_log_numerical_mass': child['log_mass'],
                'reference_child_latent8': child['mean'], 'reference_child_full9': child_full.tolist(),
                'reference_child_bounds_violations': _violations(child_full, bounds),
                'reference_child_energy_refinement': child['energy_refinement'],
                'reference_rule': 'Maximum log numerical mass original empirical atom within this declared line and order; no truth or old history weights.'})
    output.mkdir(parents=True, exist_ok=True)
    with (output / 'observed-context.npz').open('xb') as stream:
        np.savez_compressed(stream, codes=codes, times_ns=times)
    _new(output / 'baseline-models.json', {'kind': KIND + '_baselines', 'models': models,
        'nonlinear_energy': nonlinear_energy, 'scope': 'Every original atom, both orders and the positive original base floor; no physical draw or old-history reweighting.'})
    old_sources = _old_sources(fit, fit_plan, shape_document)
    input_bindings = declared.flat_bindings(declaration_binding, experiment_binding, experiment,
        fit['bindings'], fit['source_adc_identity'], shape, archive_binding,
        [row['files'] for row in old_sources], binding(output / 'baseline-models.json'), binding(output / 'observed-context.npz'))
    for item in input_bindings:
        _bound(item)
    plan = {'kind': KIND, 'original_trigger_id': fit['original_trigger_id'],
        'experiment': experiment_binding, 'declared_experiment': declaration_binding,
        'original_fit': fit, 'numerical_shape': shape, 'baseline_models': binding(output / 'baseline-models.json'),
        'archive': archive_binding, 'observation': binding(output / 'observed-context.npz'),
        'observation_full_shape': list(codes.shape), 'sample_times_ns': times.tolist(), 'pre_signal_samples': pre_count,
        'observed_volts_sha256': F.storage.sha(np.asarray(observed, dtype='<f8', order='C')),
        'source_adc_identity': deepcopy(fit['source_adc_identity']),
        'position_frame': fit['position_frame'], 'source_position_mm': experiment['source_mm'],
        'incident_lines_keV': experiment['incident_lines_keV'], 'line_masses': experiment['line_masses'],
        'physical_inputs': experiment['physical_inputs'], 'electron_rest_keV': rest_mass,
        'native_response_identity': fit_plan['native_response_identity'], 'old_sources': old_sources,
        'config': config, 'nonlinear_energy': nonlinear_energy, 'cases': cases,
        'input_bindings': input_bindings,
        'source_sha256': {'tools/' + name: W.sha(Path(__file__).with_name(name)) for name in SOURCE_FILES},
        'native_request_creation': 'Run creates the existing reuse-only request on the native host before starting its worker.',
        'scope': 'Source-constrained native proposal preparation only. Original physical fit and ADC remain separate; every line/order is retained, including unavailable starts. No native worker, transport, field solve, random draw, ADC likelihood or source normalization was run.'}
    _new(output / 'plan.json', plan)
    return {'kind': KIND, 'status': 'prepared_native_not_started', 'original_trigger_id': fit['original_trigger_id'],
        'plan': binding(output / 'plan.json'), 'cases': len(cases),
        'preparation_status_counts': dict(Counter(row['preparation_status'] for row in cases)), 'native_started': False}


def checked(output):
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local',
              'Use this project-local source-native output.')
    plan = W.read(output / 'plan.json')
    W.require(plan['kind'] == KIND, 'Use the declared source-native proposal plan.')
    for item in plan['input_bindings']:
        _bound(item)
    for ref, digest in plan['source_sha256'].items():
        W.require(W.sha(W.safe_path(W.ROOT, ref)) == digest, 'Source-native producer changed: ' + ref)
    return output, plan


def _save_arrays(path, arrays):
    values = {key: np.asarray(value) for key, value in (arrays or {}).items() if value is not None}
    if not values:
        return None
    if path.exists():
        with np.load(path, allow_pickle=False) as saved:
            W.require(set(saved.files) == set(values) and all(np.array_equal(saved[key], value)
                for key, value in values.items()), 'Preserve a different existing final case array.')
    else:
        temporary = path.with_suffix('.pending')
        with temporary.open('xb') as stream:
            np.savez_compressed(stream, **values)
        temporary.rename(path)
    return {'file': binding(path), 'available_keys': list(values),
        'missing_keys': [key for key, value in (arrays or {}).items() if value is None],
        'convention': 'prediction_volts is raw full34 voltage; residual, jacobian_full9 and jacobian_latent8 are channel-major two-pole projected and sigma-whitened. raw_jacobian_full9_volts is unprojected V per physical full9 coordinate; embedding maps ordered latent8 to physical full9.'}


def _completed_case(path, plan_binding):
    if not path.exists():
        return None
    saved = W.read(path)
    W.require(saved['plan'] == plan_binding, 'Completed source-native case belongs to another plan.')
    _bound(saved['result'])
    if saved['arrays'] is not None:
        _bound(saved['arrays'])
    return saved


def _finish_case(folder, plan, plan_binding, case, result, arrays):
    """Seal the core result and arrays once; the small manifest owns resume."""
    result = {**result, 'case_id': case['case_id'], 'original_trigger_id': plan['original_trigger_id'],
        'source_position_mm': plan['source_position_mm'], 'incident_keV': case['incident_keV'],
        'interaction_order': case['interaction_order'], 'physical_parameter_order': PARAMETER_ORDER}
    path = folder / 'case-result.json'
    if path.exists():
        W.require(W.read(path) == result, 'Preserve a different existing source-native case result.')
    else:
        _new(path, result)
    contract = _save_arrays(folder / 'arrays.npz', arrays)
    saved = {'kind': KIND + '_case', 'plan': plan_binding, 'case_id': case['case_id'],
        'original_trigger_id': plan['original_trigger_id'], 'source_position_mm': plan['source_position_mm'],
        'incident_keV': case['incident_keV'], 'interaction_order': case['interaction_order'],
        'physical_parameter_order': PARAMETER_ORDER, 'result': binding(path),
        'arrays': None if contract is None else contract['file'], 'array_contract': contract}
    _new(folder / 'COMPLETE.json', saved)
    return saved


def run(output):
    """Run only missing declared cases, using one cached-field native worker."""
    import gegi_full_context_proposal as context
    import gegi_source_constrained_fit as solver
    from gegi_source_native_response import SourceNativeResponses

    output, plan = checked(output)
    plan_binding = binding(output / 'plan.json')
    complete_path = output / 'RUN_COMPLETE.json'
    if complete_path.exists():
        complete = W.read(complete_path)
        W.require(complete['plan'] == plan_binding, 'Completed native run belongs to another plan.')
        for item in complete['artifacts'].values():
            _bound(item)
        return complete
    # Re-read the original archive rather than treating a derivative as a new ADC.
    inputs = context.Inputs(W.ROOT)
    observed, times, _, _ = context._candidate_context(inputs, plan['original_fit'], _bound(plan['archive']))
    W.require(F.storage.sha(np.asarray(observed, dtype='<f8', order='C')) == plan['observed_volts_sha256'] and
              times.tolist() == plan['sample_times_ns'], 'Source-native run must retain the complete original ADC and clock.')
    with np.load(_bound(plan['observation']), allow_pickle=False) as archive:
        W.require(np.array_equal(archive['codes'] * F.digital._LSB_V, observed) and
                  np.array_equal(archive['times_ns'], times), 'Prepared full-context ADC differs from its original archive.')
    states = {}
    for case in plan['cases']:
        folder = output / 'cases' / case['case_id']
        folder.mkdir(parents=True, exist_ok=True)
        saved = _completed_case(folder / 'COMPLETE.json', plan_binding)
        if saved is None and case['preparation_status'] != 'ready':
            result = {'optimization_status': case['preparation_status'], 'response_status': 'unknown',
                'stop_reason': 'exact_source_constrained_start_outside_original_bounds',
                'accepted_full9': case['start_full9'], 'accepted_latent8': case['start_latent8'],
                'parameters': case['start_full9'], 'latent8': case['start_latent8'],
                'start_bounds_violations': case['start_bounds_violations'], 'local_metrics': {'full9': None, 'source_tangent8': None}}
            saved = _finish_case(folder, plan, plan_binding, case, result, None)
        if saved is not None:
            states[case['case_id']] = saved
    missing = [case for case in plan['cases'] if case['case_id'] not in states]
    worker = store = response = None
    monitor = F.Monitor(output)
    monitor.data['available_memory_before_worker_bytes'] = F.available_memory()
    begun = time.perf_counter()
    load_seconds = 0.
    try:
        if missing:
            request_path = output / 'native-request.json'
            if not request_path.exists():
                F.native.mixed.native_request(output, 1, response_mode='native_signals_only_v1',
                    event_id_policy=F.native.mixed.STREAMING_EVENT_ID_POLICY, drift_cap_ns=1000., corrected_native=True)
            request = W.read(request_path)
            worker = F.native.response.ResidentWorker(request_path, output / 'native-spool')
            with monitor:
                started = time.perf_counter()
                ready = worker.start()
                load_seconds = time.perf_counter() - started
                monitor.pids['native'] = worker.process.pid
                monitor.sample()
                actual = F.admission.native_response_identity(request, field_precision_bits=ready['fields']['precision_bits'])
                W.require(actual == plan['native_response_identity'] and ready['new_field_solve'] is False and
                    ready['field_cache_sha256'] == request['field_cache']['sha256'] and
                    ready['fields']['drift_precision_bits'] == actual['drift_precision_bits'] and
                    ready['native_boundary_policy']['analytic_semiconductor_boundary'] == actual['analytic_semiconductor_boundary'] and
                    all(ready['source_code_sha256'].get(key) == value for key, value in actual['source_sha256'].items()),
                    'Source-native worker must reuse the original fields, arithmetic, boundary and model identity.')
                W.write(output / 'native-ready.json', ready)
                old_sources = []
                for source in plan['old_sources']:
                    for item in source['files'].values():
                        _bound(item)
                    old_ready = W.read(_bound(source['files']['native-ready.json']))
                    old_request = W.read(_bound(source['files']['native-request.json']))
                    old_identity = F.admission.native_response_identity(old_request, field_precision_bits=old_ready['fields']['precision_bits'])
                    W.require(old_identity == actual and old_ready['new_field_solve'] is False,
                              'A reused exact native node belongs to another native response model.')
                    old_sources.append({'source': W.safe_path(W.ROOT, source['source_ref']),
                        'groups': W.read(_bound(source['files']['forward-progress.json']))['groups'],
                        'channels': old_ready['channels'], 'injection_energy_keV': source['injection_energy_keV']})
                path = output / 'native.sqlite'
                store = F.storage.Store(path, {'plan_sha256': plan_binding['sha256'], 'request_sha256': W.sha(request_path)}, create=not path.exists())
                response = SourceNativeResponses(worker, store, ready['channels'], output, monitor, times, old_sources=old_sources)
                for case in missing:
                    folder = output / 'cases' / case['case_id']
                    checkpoint_path = folder / 'checkpoint.json'
                    resume = W.read(checkpoint_path) if checkpoint_path.exists() else None
                    def checkpoint(state):
                        W.write(checkpoint_path, state)
                    identity = {'plan': plan_binding, 'case_id': case['case_id'],
                        'original_trigger_id': plan['original_trigger_id'], 'original_fit': plan['original_fit']['bindings'],
                        'source_adc_identity': plan['source_adc_identity'], 'native_response_identity': actual}
                    result, arrays = solver.solve_case(case['start_latent8'], case['cells'], observed, times,
                        plan['source_position_mm'], case['incident_keV'], case['atom'], case['interaction_order'],
                        case['bounds'], response, plan['config'], checkpoint,
                        electron_rest_keV=plan['electron_rest_keV'], identity=identity, resume=resume)
                    saved = _finish_case(folder, plan, plan_binding, case, result, arrays)
                    states[case['case_id']] = saved
                    W.write(output / 'run-progress.json', {'plan': plan_binding,
                        'completed_case_ids': list(states), 'declared_cases': len(plan['cases'])})
                W.write(output / 'reuse-census.json', response.receipt())
                expected = [(row['event_id'], 0) for row in response.records]
                W.require(list(store.keys()) == expected, 'Retain every newly queried native node, including failures.')
                if store.db.execute('SELECT 1 FROM completion').fetchone() is None:
                    store.seal({'plan_sha256': plan_binding['sha256'], 'native_group_keys': expected})
                store.close()
                store = None
        artifacts = {'case-' + case['case_id']: binding(output / 'cases' / case['case_id'] / 'COMPLETE.json') for case in plan['cases']}
        for name in ('native-request.json', 'native-ready.json', 'native.sqlite', 'forward-progress.json', 'reuse-census.json'):
            if (output / name).exists():
                artifacts[name] = binding(output / name)
        ordered = [states[case['case_id']] for case in plan['cases']]
        case_results = {row['case_id']: W.read(_bound(row['result'])) for row in ordered}
        complete = {'kind': KIND, 'status': 'completed_native_numerical_refinement',
            'original_trigger_id': plan['original_trigger_id'], 'source_position_mm': plan['source_position_mm'],
            'position_frame': plan['position_frame'], 'plan': plan_binding, 'plan_sha256': plan_binding['sha256'],
            'original_fit_binding': plan['original_fit']['bindings']['final_fit'], 'source_adc_identity': plan['source_adc_identity'],
            'native_response_identity': plan['native_response_identity'], 'cases': ordered,
            'case_status_counts': dict(Counter(row['optimization_status'] for row in case_results.values())),
            'unknown_cases': [key for key, row in case_results.items() if row['response_status'] != 'available'],
            'worker_load_seconds': load_seconds, 'elapsed_seconds': time.perf_counter() - begun,
            'newly_executed_native_groups': 0 if response is None else response.new_groups,
            'artifacts': artifacts, 'new_field_solve': False,
            'scope': 'Every declared line/order native result is retained, including unavailable responses and stopped refinements. The exact constrained points and local Gaussian proposal metrics remain separate from the original fit. No old history, ADC score, selector normalization, noise or source precision was recomputed.'}
        _new(complete_path, complete)
        return complete
    except BaseException as error:
        with (output / 'run-failures.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'utc': W.utc(), 'error_type': type(error).__name__, 'error': str(error),
                'completed_case_ids': list(states)}, allow_nan=False) + '\n')
        raise
    finally:
        if store is not None:
            store.close()
        if worker is not None:
            worker.close()
        W.write(output / 'resources.json', monitor.data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'run'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--experiment', type=Path)
    parser.add_argument('--archive', type=Path)
    args = parser.parse_args()
    if args.stage == 'prepare':
        W.require(args.experiment is not None and args.archive is not None, 'Declare the experiment and original candidate archive.')
        result = prepare(args.output, args.experiment, args.archive)
    else:
        result = run(args.output)
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
