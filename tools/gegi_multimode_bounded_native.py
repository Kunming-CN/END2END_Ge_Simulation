"""Explicit bounded-native execution of a separately bound complete-mode plan.

Prepare is metadata only. Run uses the existing resident native worker/store,
SourceNativeResponses and case sealing, with the opt-in bounded solver. Plan
and run kinds are distinct so the old runner cannot silently execute them.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
import time

import numpy as np

import gegi_multimode_source_native as source_adapter
import gegi_source_constrained_bounded_fit as solver
import gegi_source_constrained_saved_step as saved_step
import gegi_source_native_proposal as native
from gegi_source_native_response import SourceNativeResponses

W, F = native.W, native.F
context = solver.context
KIND = 'gegi_multimode_bounded_native_v1'
PLAN_KIND, RUN_KIND, SHAPES_KIND = KIND + '_plan', KIND + '_run', KIND + '_shapes'


def _algorithm(source_plan, initial_step):
    return {'kind': KIND, 'solver_kind': solver.KIND, 'solver_algorithm': solver.ALGORITHM_IDENTITY,
        'solver': native.binding(solver.__file__), 'driver': native.binding(__file__),
        'source_plan': deepcopy(source_plan), 'initial_saved_step_result': deepcopy(initial_step)}


def prepare(output, source_plan_binding, saved_step_binding, execution_case_ids):
    """Bind a new algorithm/output without changing cases, config or observations."""
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local'
        and not (output / 'plan.json').exists(), 'Use a new project-local bounded-native output root.')
    old_path = native._bound(source_plan_binding)
    W.require(old_path.name == 'plan.json', 'Bind the original standard source-native plan.json.')
    _, original = native.checked(old_path.parent)
    W.require(original.get('adapter_kind') == source_adapter.KIND,
              'Bind the existing complete-mode source-native plan without rebuilding it.')
    initial = W.read(native._bound(saved_step_binding))
    original_ids = [case['case_id'] for case in original['cases']]
    W.require(initial.get('kind') == saved_step.KIND and initial['plan'] == source_plan_binding
        and initial['new_native'] == 0 and initial['accepted_native_steps'] == 0
        and initial['source_adc_identity'] == original['source_adc_identity']
        and initial['native_response_identity'] == original['native_response_identity']
        and [row['case_id'] for row in initial['cases']] == original_ids,
        'The saved initial matrices must retain every original case and the exact source plan/ADC/native identity.')
    W.require(isinstance(execution_case_ids, list) and execution_case_ids
        and len(set(execution_case_ids)) == len(execution_case_ids)
        and [case_id for case_id in original_ids if case_id in execution_case_ids] == execution_case_ids,
        'Declare one nonempty unique execution subsequence in original case order; all other cases remain not executed.')
    W.require(solver.checked_config(original['config']) == original['config'],
              'Keep the original complete configuration, including max_steps and all stopping tolerances.')
    native._bound(initial['arrays'])
    plan = deepcopy(original)
    plan.update(kind=PLAN_KIND, adapter_kind=KIND, source_plan=deepcopy(source_plan_binding),
        initial_saved_step_result=deepcopy(saved_step_binding),
        initial_saved_arrays=deepcopy(initial['arrays']),
        initial_case_statuses={row['case_id']: row['status'] for row in initial['cases']},
        execution_case_ids=deepcopy(execution_case_ids),
        algorithm_identity=_algorithm(source_plan_binding, saved_step_binding))
    plan['input_bindings'] = source_adapter.shaped.declared.flat_bindings(original['input_bindings'],
        source_plan_binding, saved_step_binding, initial['arrays'])
    for name in ('gegi_multimode_bounded_native.py', 'gegi_source_constrained_bounded_fit.py',
                 'gegi_source_constrained_saved_step.py', 'gegi_multimode_source_native.py'):
        plan['source_sha256']['tools/' + name] = W.sha(Path(__file__).with_name(name))
    plan['scope'] = ('Separately declared bounded-native algorithm. Original complete cases, mode ledger, '
        'configuration and observation bindings are unchanged; only execution_case_ids run. Initial saved '
        'matrices/directions are reused, not recomputed. Preparation starts no worker and no field solve. '
        'Unexecuted/unknown cases remain in the original denominator; absorption models are unchanged.')
    native._new(output / 'plan.json', plan)
    return {'kind': PLAN_KIND, 'status': 'prepared_native_not_started', 'plan': native.binding(output / 'plan.json'),
        'original_case_count': len(original_ids), 'execution_case_count': len(execution_case_ids),
        'algorithm_identity': plan['algorithm_identity'], 'native_started': False}


def checked(output):
    """Explicit new-kind admission; the old native.checked must reject this plan."""
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local',
              'Use this project-local bounded-native output.')
    plan = W.read(output / 'plan.json')
    W.require(plan.get('kind') == PLAN_KIND and plan.get('adapter_kind') == KIND
        and plan['algorithm_identity'] == _algorithm(plan['source_plan'], plan['initial_saved_step_result']),
        'Use the exact separately declared bounded solver/driver identity.')
    for item in plan['input_bindings']:
        native._bound(item)
    for ref, digest in plan['source_sha256'].items():
        native._bound({'ref': ref, 'sha256': digest})
    original = W.read(native._bound(plan['source_plan']))
    W.require(plan['cases'] == original['cases'] and plan['config'] == original['config']
        and plan['observation'] == original['observation'] and plan['old_sources'] == original['old_sources'],
        'The new algorithm must retain original cases/config/observation/reuse sources without mutation.')
    ids = [case['case_id'] for case in plan['cases']]
    scope = plan['execution_case_ids']
    W.require(scope and len(set(scope)) == len(scope) and [case_id for case_id in ids if case_id in scope] == scope,
              'Retain the explicit unique original-order execution scope.')
    return output, plan


def _completed(path, plan_binding, algorithm):
    saved = native._completed_case(path, plan_binding)
    if saved is not None:
        result = W.read(native._bound(saved['result']))
        W.require(result['kind'] == solver.KIND and result['algorithm_identity'] == solver.ALGORITHM_IDENTITY
            and result['execution_algorithm'] == algorithm, 'A completed case belongs to another native algorithm.')
    return saved


@contextmanager
def _responses(output, plan, plan_binding):
    """Existing native bootstrap/reuse/store primitives with one owned lifetime."""
    worker = store = response = None
    monitor = F.Monitor(output)
    monitor.data['available_memory_before_worker_bytes'] = F.available_memory()
    stats = {'worker_load_seconds': 0.}
    try:
        request_path = output / 'native-request.json'
        if not request_path.exists():
            F.native.mixed.native_request(output, 1, response_mode='native_signals_only_v1',
                event_id_policy=F.native.mixed.STREAMING_EVENT_ID_POLICY, drift_cap_ns=1000., corrected_native=True)
        request = W.read(request_path)
        W.require(request['numerics']['field_policy'] == 'reuse-only'
            and F.admission.native_response_identity(request,
                field_precision_bits=plan['native_response_identity']['field_precision_bits']) == plan['native_response_identity'],
            'The bounded-native run must reuse the exact original fields and physical response model.')
        old_sources = []
        for source in plan['old_sources']:
            old_ready = W.read(native._bound(source['files']['native-ready.json']))
            old_request = W.read(native._bound(source['files']['native-request.json']))
            W.require(F.admission.native_response_identity(old_request,
                field_precision_bits=old_ready['fields']['precision_bits']) == plan['native_response_identity']
                and old_ready['new_field_solve'] is False, 'A reused native source has another response identity.')
            old_sources.append({'source': W.safe_path(W.ROOT, source['source_ref']),
                'groups': W.read(native._bound(source['files']['forward-progress.json']))['groups'],
                'channels': old_ready['channels'], 'injection_energy_keV': source['injection_energy_keV']})
        worker = F.native.response.ResidentWorker(request_path, output / 'native-spool')
        with monitor:
            begun = time.perf_counter(); ready = worker.start()
            stats['worker_load_seconds'] = time.perf_counter() - begun
            monitor.pids['native'] = worker.process.pid; monitor.sample()
            actual = F.admission.native_response_identity(request, field_precision_bits=ready['fields']['precision_bits'])
            W.require(actual == plan['native_response_identity'] and ready['new_field_solve'] is False
                and ready['field_cache_sha256'] == request['field_cache']['sha256']
                and ready['fields']['drift_precision_bits'] == actual['drift_precision_bits']
                and ready['native_boundary_policy']['analytic_semiconductor_boundary'] == actual['analytic_semiconductor_boundary']
                and all(ready['source_code_sha256'].get(key) == value for key, value in actual['source_sha256'].items()),
                'The existing worker must retain the original fields, arithmetic and native boundary identity.')
            W.write(output / 'native-ready.json', ready)
            path = output / 'native.sqlite'
            store = F.storage.Store(path, {'plan_sha256': plan_binding['sha256'],
                'request_sha256': W.sha(request_path), 'algorithm_identity': plan['algorithm_identity']}, create=not path.exists())
            response = SourceNativeResponses(worker, store, ready['channels'], output, monitor,
                                             np.asarray(plan['sample_times_ns']), old_sources=old_sources)
            yield response, stats
            expected = [(row['event_id'], 0) for row in response.records]
            W.require(list(store.keys()) == expected, 'Retain every new/restored native node and unique failure.')
            if store.db.execute('SELECT 1 FROM completion').fetchone() is None:
                store.seal({'plan_sha256': plan_binding['sha256'], 'native_group_keys': expected,
                            'algorithm_identity': plan['algorithm_identity']})
    finally:
        try:
            if response is not None:
                W.write(output / 'reuse-census.json', response.receipt())
                stats['newly_executed_native_groups'] = response.new_groups
        finally:
            try:
                if store is not None:
                    store.close()
            finally:
                if worker is not None:
                    worker.close()
                W.write(output / 'resources.json', monitor.data)


def run(output):
    """Execute/resume only the explicit scope with the bounded native solver."""
    output, plan = checked(output)
    plan_binding = native.binding(output / 'plan.json')
    complete_path = output / 'RUN_COMPLETE.json'
    if complete_path.exists():
        complete = W.read(complete_path)
        W.require(complete['kind'] == RUN_KIND and complete['plan'] == plan_binding
            and complete['algorithm_identity'] == plan['algorithm_identity'], 'The completed run has another algorithm or plan.')
        for item in complete['artifacts'].values():
            native._bound(item)
        return complete
    inputs = context.Inputs(W.ROOT)
    observed, times, _, _ = context._candidate_context(inputs, plan['original_fit'], native._bound(plan['archive']))
    W.require(times.tolist() == plan['sample_times_ns']
        and F.storage.sha(np.asarray(observed, dtype='<f8', order='C')) == plan['observed_volts_sha256'],
        'Keep the complete original ADC and clock for the bounded-native run.')
    with np.load(native._bound(plan['observation']), allow_pickle=False) as saved_observation:
        W.require(np.array_equal(saved_observation['codes'] * F.digital._LSB_V, observed)
            and np.array_equal(saved_observation['times_ns'], times), 'Original observation bytes changed.')
    selected = set(plan['execution_case_ids'])
    cases = [case for case in plan['cases'] if case['case_id'] in selected]
    states = {}
    for case in cases:
        folder = output / 'cases' / case['case_id']; folder.mkdir(parents=True, exist_ok=True)
        saved = _completed(folder / 'COMPLETE.json', plan_binding, plan['algorithm_identity'])
        if saved is None and (case['preparation_status'] != 'ready' or plan['initial_case_statuses'][case['case_id']]
                not in ('computed', 'computed_bounded_linear_unresolved')):
            unavailable = {'kind': solver.KIND, 'algorithm_identity': solver.ALGORITHM_IDENTITY,
                'execution_algorithm': plan['algorithm_identity'], 'optimization_status': 'unavailable_declared_start_or_saved_local',
                'response_status': 'unknown', 'stop_reason': 'declared_start_or_initial_saved_matrices_unavailable',
                'parameters': case['start_full9'], 'latent8': case['start_latent8'],
                'local_metrics': {'full9': None, 'source_tangent8': None}, 'native_evaluated': False}
            saved = native._finish_case(folder, plan, plan_binding, case, unavailable, None)
        if saved is not None:
            states[case['case_id']] = saved
    missing = [case for case in cases if case['case_id'] not in states]
    begun = time.perf_counter(); stats = {'worker_load_seconds': 0., 'newly_executed_native_groups': 0}
    try:
        if missing:
            with _responses(output, plan, plan_binding) as (response, stats):
                for case in missing:
                    folder = output / 'cases' / case['case_id']; checkpoint_path = folder / 'checkpoint.json'
                    resume = W.read(checkpoint_path) if checkpoint_path.exists() else None
                    def checkpoint(state):
                        W.write(checkpoint_path, state)
                    identity = {'plan': plan_binding, 'case_id': case['case_id'],
                        'original_trigger_id': plan['original_trigger_id'], 'original_fit': plan['original_fit']['bindings'],
                        'source_adc_identity': plan['source_adc_identity'], 'native_response_identity': plan['native_response_identity'],
                        'execution_algorithm': plan['algorithm_identity']}
                    result, arrays = solver.solve_case(case['start_latent8'], case['cells'], observed, times,
                        plan['source_position_mm'], case['incident_keV'], case['atom'], case['interaction_order'],
                        case['bounds'], response, plan['config'], checkpoint,
                        electron_rest_keV=plan['electron_rest_keV'], identity=identity, resume=resume,
                        initial_saved_step={'result': plan['initial_saved_step_result'], 'case_id': case['case_id']})
                    W.require(result['kind'] == solver.KIND and result['algorithm_identity'] == solver.ALGORITHM_IDENTITY,
                              'A case must be produced by the declared bounded native algorithm.')
                    result['execution_algorithm'] = deepcopy(plan['algorithm_identity'])
                    result['mode_id'] = case['mode_id']; result['source_fit_status'] = deepcopy(case['source_fit_status'])
                    states[case['case_id']] = native._finish_case(folder, plan, plan_binding, case, result, arrays)
                    W.write(output / 'run-progress.json', {'kind': RUN_KIND, 'plan': plan_binding,
                        'completed_case_ids': list(states), 'execution_case_ids': plan['execution_case_ids'],
                        'original_case_count': len(plan['cases']), 'algorithm_identity': plan['algorithm_identity']})
        artifacts = {'case-' + case['case_id']: native.binding(output / 'cases' / case['case_id'] / 'COMPLETE.json') for case in cases}
        for name in ('native-request.json', 'native-ready.json', 'native.sqlite', 'forward-progress.json', 'reuse-census.json'):
            if (output / name).exists():
                artifacts[name] = native.binding(output / name)
        outcomes = [W.read(native._bound(states[case['case_id']]['result'])) for case in cases]
        pending = [case['case_id'] for case in plan['cases'] if case['case_id'] not in selected]
        complete = {'kind': RUN_KIND, 'status': 'completed_declared_subset' if pending else 'completed_bounded_native_refinement',
            'plan': plan_binding, 'algorithm_identity': plan['algorithm_identity'],
            'source_plan': plan['source_plan'], 'initial_saved_step_result': plan['initial_saved_step_result'],
            'original_trigger_id': plan['original_trigger_id'], 'source_position_mm': plan['source_position_mm'],
            'source_adc_identity': plan['source_adc_identity'], 'native_response_identity': plan['native_response_identity'],
            'position_frame': plan['position_frame'], 'cases': [states[case['case_id']] for case in cases],
            'execution_case_ids': plan['execution_case_ids'], 'original_case_count': len(plan['cases']),
            'not_executed_case_ids': pending, 'case_status_counts': dict(Counter(row['optimization_status'] for row in outcomes)),
            'unknown_cases': [case['case_id'] for case, result in zip(cases, outcomes, strict=True) if result['response_status'] != 'available'],
            'artifacts': artifacts, **stats, 'elapsed_seconds': time.perf_counter() - begun, 'new_field_solve': False,
            'scope': 'Actual bounded-native numerical refinement for the explicit execution scope only. '
                'Initial matrices/directions were reused; new native trials determine acceptance. '
                'All original cases and unexecuted/unknown denominators remain. No sampling, noise, '
                'ADC score, source normalization, source accuracy or calibrated uncertainty is supplied.'}
        native._new(complete_path, complete)
        return complete
    except BaseException as error:
        with (output / 'run-failures.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'utc': W.utc(), 'kind': RUN_KIND, 'plan': plan_binding,
                'algorithm_identity': plan['algorithm_identity'], 'error_type': type(error).__name__,
                'error': str(error), 'completed_case_ids': list(states)}, allow_nan=False) + '\n')
        raise


def build_shapes(output, plan_binding, result_binding):
    """Explicit new-kind shape consumer; never relabel a bounded run as old."""
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT / '.local') and not output.exists(), 'Save new bounded-native shapes without replacing old results.')
    plan_path = native._bound(plan_binding); _, plan = checked(plan_path.parent)
    complete = W.read(native._bound(result_binding))
    W.require(complete['kind'] == RUN_KIND and complete['plan'] == plan_binding
        and complete['algorithm_identity'] == plan['algorithm_identity']
        and [row['case_id'] for row in complete['cases']] == plan['execution_case_ids'],
        'Shape consumption requires this exact bounded-native run, algorithm and declared case scope.')
    completed = {row['case_id']: row for row in complete['cases']}
    cases, groups, bindings = [], {}, [plan_binding, result_binding]
    for case in plan['cases']:
        summary = {key: deepcopy(case[key]) for key in ('case_id', 'mode_id', 'mode_index', 'initial_mode_indices',
            'source_fit_status', 'stratum_id', 'incident_keV', 'interaction_order', 'atom_identity')}
        if case['case_id'] not in completed:
            cases.append(summary | {'shape_status': 'not_executed', 'response_status': 'not_evaluated'})
            continue
        manifest = native._bound(complete['artifacts']['case-' + case['case_id']])
        saved = _completed(manifest, plan_binding, plan['algorithm_identity'])
        W.require(saved == completed[case['case_id']], 'The case completion differs from its sealed bounded run.')
        result = W.read(native._bound(saved['result'])); bindings.append(saved['result'])
        if saved['arrays'] is not None:
            native._bound(saved['arrays']); bindings.append(saved['arrays'])
        W.require(result['case_id'] == case['case_id'] and result['interaction_order'] == case['interaction_order']
            and result['incident_keV'] == case['incident_keV'] and result['source_position_mm'] == plan['source_position_mm'],
            'The exact bounded case-to-mode/line/order mapping changed.')
        metric = result.get('local_metrics', {}).get('full9')
        available = result['response_status'] == 'available' and metric is not None and metric['status'] == 'available'
        summary.update(shape_status='available' if available else 'unavailable_local_shape',
            response_status=result['response_status'], optimization_status=result['optimization_status'],
            stop_reason=result['stop_reason'], result=saved['result'], arrays=saved['arrays'],
            algorithm_identity=result['algorithm_identity'])
        if available:
            point = np.asarray(result['parameters']); covariance = np.asarray(metric['metric']); mean = point + np.asarray(metric['shift'])
            W.require(mean.shape == (9,) and covariance.shape == (9, 9) and np.isfinite(mean).all()
                and np.isfinite(covariance).all(), 'Keep the finite bounded-native local full9 metric.')
            np.linalg.cholesky(covariance)
            groups.setdefault((case['stratum_id'], case['mode_id']), []).append({'site_permutation': case['interaction_order'],
                'mean': mean.tolist(), 'joint_metric': covariance.tolist()})
            summary.update(accepted_full9=point.tolist(), proposal_mean=mean.tolist(), native_objective_chi2=result['native_objective_chi2'])
        cases.append(summary)
    available = all(row['shape_status'] == 'available' for row in cases)
    models = {}
    if available:
        baseline, experiment, _, _ = source_adapter._saved_models(plan['shaped_models'])
        kernel = W.read(native._bound(plan['physical_inputs']['kernel']))
        settings = experiment['proposal']['continuous_proposal_config']
        for key, original in baseline['models'].items():
            model = deepcopy(original)
            if original['branch'] == 'escape':
                for entry in model['modes']:
                    orders = groups[(key, entry['mode_id'])]
                    W.require([row['site_permutation'] for row in orders] == [[0, 1], [1, 0]], 'Keep every mode and both bounded-native orders.')
                    shape = {'order_shapes': orders, 'plan': plan_binding, 'result': result_binding,
                        'mode_id': entry['mode_id'], 'algorithm_identity': plan['algorithm_identity']}
                    corrected = source_adapter.atoms.build_model(entry['base_model'], kernel, original['incident_keV'],
                        plan['source_position_mm'], base_mass_fraction=settings['base_mass_fraction'],
                        nonlinear_energy=plan['nonlinear_energy'], numerical_shape=shape)
                    for old, new in zip(entry['continuous_model']['components'], corrected['components'], strict=True):
                        W.require([child.get('atom_anchor') for child in old['subcomponents']] ==
                            [child.get('atom_anchor') for child in new['subcomponents']]
                            and old['subcomponents'][0] == new['subcomponents'][0], 'Retain every original atom and exact positive base floor.')
                    entry['continuous_model'] = corrected
                model['bounded_native_algorithm'] = deepcopy(plan['algorithm_identity'])
            models[key] = model
    document = {'kind': SHAPES_KIND, 'status': 'available' if available else 'unavailable_complete_bounded_shapes',
        'plan': plan_binding, 'result': result_binding, 'algorithm_identity': plan['algorithm_identity'],
        'source_plan': plan['source_plan'], 'initial_saved_step_result': plan['initial_saved_step_result'],
        'original_trigger_id': plan['original_trigger_id'], 'source_position_mm': plan['source_position_mm'],
        'position_frame': plan['position_frame'], 'physical_inputs': plan['physical_inputs'],
        'incident_lines_keV': plan['incident_lines_keV'], 'line_masses': plan['line_masses'],
        'source_adc_identity': plan['source_adc_identity'], 'native_response_identity': plan['native_response_identity'],
        'mode_ids': plan['mode_ids'], 'candidate_mode_ledger': plan['candidate_mode_ledger'],
        'baseline_models': plan['shaped_models'], 'cases': cases, 'models': models,
        'not_executed_case_ids': complete['not_executed_case_ids'],
        'input_bindings': source_adapter.shaped.declared.flat_bindings(bindings, plan['input_bindings']),
        'source_sha256': {'tools/gegi_multimode_bounded_native.py': W.sha(__file__)},
        'scope': 'Explicit bounded-native continuous escape shapes, with solver/driver algorithm identity retained. '
            'All original modes/orders/atoms/floors remain; absorption and base atom guidance are unchanged. '
            'Pending or unknown cases prevent whole-model output; no subset is renormalized. '
            'This is numerical guidance, not a fitted M1 promotion or validated source inference.'}
    native._new(output, document)
    return {'kind': SHAPES_KIND, 'status': document['status'], 'artifact': native.binding(output), 'models': len(models)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'run', 'shapes'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source-plan-ref'); parser.add_argument('--source-plan-sha256')
    parser.add_argument('--saved-step-ref'); parser.add_argument('--saved-step-sha256')
    parser.add_argument('--case-id', action='append')
    parser.add_argument('--plan-ref'); parser.add_argument('--plan-sha256')
    parser.add_argument('--result-ref'); parser.add_argument('--result-sha256')
    args = parser.parse_args()
    if args.stage == 'prepare':
        W.require(all(value is not None for value in (args.source_plan_ref, args.source_plan_sha256,
            args.saved_step_ref, args.saved_step_sha256, args.case_id)), 'Bind source plan, saved step and explicit execution case IDs.')
        result = prepare(args.output, {'ref': args.source_plan_ref, 'sha256': args.source_plan_sha256},
            {'ref': args.saved_step_ref, 'sha256': args.saved_step_sha256}, args.case_id)
    elif args.stage == 'run':
        result = run(args.output)
    else:
        W.require(all(value is not None for value in (args.plan_ref, args.plan_sha256, args.result_ref, args.result_sha256)),
                  'Bind the explicit new-kind bounded plan and run result.')
        result = build_shapes(args.output, {'ref': args.plan_ref, 'sha256': args.plan_sha256},
                              {'ref': args.result_ref, 'sha256': args.result_sha256})
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
