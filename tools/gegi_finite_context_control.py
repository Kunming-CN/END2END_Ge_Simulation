"""Prepare and run one saved-native finite-window anchor-selection control.

Preparation reads the original native store and calls the pinned finite-window
helper. Run uses its retained mean and declared conditional noise seed. Neither
operation launches transport or a native worker, or changes a base aggregate.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import platform

import numpy as np

import gegi_candidate_latent_integral as integral
import gegi_candidate_storage as candidates
from gegi_conditional_adc_context import ConditionalContext
from gegi_conditional_adc_selector import ConditionalSelector
import gegi_finite_context_selection as aggregate
import gegi_full_context_integral as full
import gegi_full_context_selection_mass as selection
import gegi_native_finite_context as finite
import gegi_physical_history_native as bridge
import scenario_workflow as W

KIND = aggregate.CONTROL_KIND
SCOPE = ('One independently declared finite-window control at the unchanged original fixed anchor and all-pre-code '
         'measurement. Physical history, weights, component allocations and N are unchanged. Original global native '
         'qualification stays false. M counts conditional noise draws, not physical histories. Frequencies are '
         'finite Monte Carlo estimates, not true probabilities, confidence bounds or convergence claims.')


def _save_json(path, value):
    if path.exists():
        W.require(W.read(path) == value, 'Keep the original saved control artifact: '+path.name)
    else:
        integral.write_new(path, value)


def _original_inputs(base, full_output, prepared, prefix):
    paths = [base/name for name in ('selection-plan.json', 'selection-progress.json', 'selection-mass.json')]
    paths += [prefix/name for name in ('plan.json', 'native-complete.json', 'native-request.json',
                                      'native-ready.json', 'native.sqlite')]
    paths += [full_output/'prepared.json', full_output/'observed-context.npz']
    paths += [W.safe_path(W.ROOT, item['ref']) for item in prepared['input_bindings']]
    return [bridge.binding(path) for path in dict.fromkeys(paths)]


def _observation(declaration, plan, full_output):
    archives = [bridge.selection._bound(item) for item in declaration['input_bindings'] if item['ref'].endswith('.sqlite')]
    W.require(len(archives) == 1, 'Use the original single candidate archive bound to this selection.')
    original = candidates.load_candidate(archives[0], declaration['original_trigger_id'])
    metadata = original['context']; selector = ConditionalSelector(metadata, plan['native_channels'])
    with np.load(full_output/'observed-context.npz', allow_pickle=False) as saved:
        observed = saved['codes'].copy(); times = saved['times_ns'].copy()
    anchor = declaration['selection_event']['anchor_index']
    W.require(original['decision'] == 'candidate' and np.array_equal(observed, metadata['adc_codes']) and
              float(selector.clock.sample_time_ns(anchor)) == original['trigger_time_ns'] and
              selection.anchor_event(selector.evaluate(observed), anchor) is True,
              'Retain the exact original observed codes, clock and passing fixed trigger anchor.')
    return observed, times, selector


def _prepared(output):
    output = Path(output).resolve(); declared = W.read(output/'control-plan.json')
    state = aggregate._checked_base(W.safe_path(W.ROOT, declared['base_selection_ref']))
    base, declaration, full_output, prepared, prefix, plan, native, result = state
    full._check_bindings(declared['input_bindings'], declared['source_sha256'])
    ordinal = declared['ordinal']
    W.require(type(ordinal) is int and 0 <= ordinal < len(plan['histories']), 'Keep an original control ordinal.')
    history = plan['histories'][ordinal]; raw = native['records'][ordinal]
    stratum = next(item for item in plan['strata'] if item['stratum_id'] == history['stratum_id'])
    W.require(declared['kind'] == KIND and declared['original_physical_history'] == history and
              declared['history_id'] == history['history_id'] and declared['physical_denominator_N'] == stratum['proposal_count'] and
              declared['draws_per_history'] == declaration['draws_per_history'] and
              declared['original_trigger_id'] == prepared['original_trigger_id'] and
              declared['measurement_contract'] == prepared['measurement_contract'] and
              declared['fixed_anchor_sample_index'] == declaration['selection_event']['anchor_index'] and
              declared['original_native_qualified'] is False and declared['finite_window_qualified'] is True and
              all(item in declared['input_bindings'] for item in _original_inputs(base, full_output, prepared, prefix)),
              'Prepared control changed its original history, target, anchor, physical N, noise M or inputs.')
    aggregate.finite_response_row(result['rows'][ordinal], history, raw, declared['window_proof'],
        draws_per_history=declared['draws_per_history'], selected_count=0, unknown_count=0, noise_seed=declared['noise_seed'])
    with np.load(full_output/'observed-context.npz', allow_pickle=False) as saved:
        observed = saved['codes'].copy(); times = saved['times_ns'].copy()
    aggregate._checked_proof(declared, prefix, full_output, history, raw, observed, times)
    return output, declared, state, observed, times


def prepare(output, base_selection, ordinal, *, noise_seed, batch_size=16, extended_native=None):
    """Prove one original saved response and declare its independent noise draw."""
    output = Path(output).resolve(); base_selection = Path(base_selection).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local' and
              type(ordinal) is int and ordinal >= 0 and type(noise_seed) is int and 0 <= noise_seed < 2**64 and
              type(batch_size) is int and batch_size > 0, 'Use local output, an original ordinal, uint64 seed and positive batch size.')
    if (output/'control-plan.json').exists():
        _, declared, state, _, _ = _prepared(output)
        W.require(state[0] == base_selection and declared['ordinal'] == ordinal and
                  declared['noise_seed'] == noise_seed and declared['batch_size'] == batch_size and
                  declared.get('extended_native_ref') == (Path(extended_native).resolve().relative_to(W.ROOT).as_posix()
                                                         if extended_native is not None else None),
                  'Control resume changed its base selection, ordinal, noise seed, batch size or native source.')
        return declared
    base, declaration, full_output, prepared, prefix, plan, native, result = aggregate._checked_base(base_selection)
    W.require(ordinal < len(plan['histories']) and all(output != path and not output.is_relative_to(path) and
              not path.is_relative_to(output) for path in (base, prefix, full_output)),
              'Use a separate control directory and an ordinal in the original physical census.')
    history = plan['histories'][ordinal]; raw = native['records'][ordinal]; old = result['rows'][ordinal]
    W.require(history['native_requestable'] and raw['native_qualified'] is False and
              old['status'] == 'unknown_native' and old['response']['evaluated_draws'] == 0,
              'Prepare only a previously undrawn original raw-native-unqualified history.')
    observed, times, _ = _observation(declaration, plan, full_output)
    store = object.__new__(bridge.storage.Store); store.path = prefix/'native.sqlite'
    store.db = candidates._open_readonly(store.path)
    try:
        saved, signals = store.read(ordinal, 0, with_signals=True)
    finally:
        store.close()
    digest = aggregate._object_sha(bridge.injection_group(history, ordinal))
    W.require(saved['input_event_sha256'] == raw['input_sha256'] == digest and
              saved['status'] == raw.get('native_status', raw['status']) and
              not bridge.digital.terminal_contacts_complete(saved), 'Keep the authentic original failed native response and injected history.')
    request = W.read(prefix/'native-request.json'); extension = None
    if extended_native is not None:
        directory = Path(extended_native).resolve()
        request, extended_done, extension = aggregate._checked_extended_native(directory, prefix, full_output, history, raw)
        original_signals = signals
        store = object.__new__(bridge.storage.Store); store.path = directory/'native.sqlite'
        store.db = candidates._open_readonly(store.path)
        try:
            W.require(list(store.keys()) == [(ordinal, 0)], 'Retain exactly the same one extended native group.')
            saved, signals = store.read(ordinal, 0, with_signals=True)
        finally:
            store.close()
        W.require(saved['input_event_sha256'] == digest and saved['status'] == 'step_limit' and
                  not bridge.digital.terminal_contacts_complete(saved), 'Keep the separate extended raw-native failure.')
        for row in extension['common_prefix_channels']:
            cid = row['contact_id']; old = original_signals[cid]; new = signals[cid]
            count = int(np.count_nonzero(np.asarray(old['time_ns']) <= extension['common_prefix_end_ns']))
            W.require(count == row['samples'] and all(np.asarray(old[key][:count], dtype='<f8').tobytes() ==
                      np.asarray(new[key][:count], dtype='<f8').tobytes() for key in ('time_ns', 'signed_induced_keV')),
                      'Extended native response changed an authentic original common prefix.')
    native_result = finite.evaluate_finite_context(saved, signals, plan['native_channels'], request, times-history['onset_ns'])
    if extension is not None:
        W.require(aggregate._support_fields(native_result.receipt) == aggregate._support_fields(extended_done['control_finite_proof']),
                  'Extended finite support proof differs from its original completed control.')
    inputs = _original_inputs(base, full_output, prepared, prefix)
    if extension is not None:
        inputs += [extension[key] for key in ('complete', 'plan', 'request', 'ready', 'store', 'input_group', 'mean')]
    sources = dict(declaration['source_sha256'])
    for path in (Path(__file__), Path(aggregate.__file__), Path(finite.__file__)):
        sources[path.resolve().relative_to(W.ROOT).as_posix()] = W.sha(path)
    output.mkdir(parents=True, exist_ok=True)
    mean_path = output/'signal-mean.npz'; mean = native_result.signal_mean_V
    if native_result.receipt['finite_window_qualified']:
        arrays = {'signal_mean_V': mean, 'sample_time_from_trigger_ns': times, 'relative_times_ns': times-history['onset_ns']}
        if mean_path.exists():
            with np.load(mean_path, allow_pickle=False) as previous:
                W.require(set(previous.files) == set(arrays) and all(np.array_equal(previous[key], value) for key, value in arrays.items()),
                          'Saved finite mean differs from its original native response.')
        else:
            with mean_path.open('xb') as handle:
                np.savez_compressed(handle, **arrays)
    receipt = {'kind': aggregate.PROOF_KIND, 'ordinal': ordinal, 'history_id': history['history_id'],
        'original_physical_history_sha256': aggregate._object_sha(history), 'raw_native_record': raw,
        'original_native_qualified': False, 'native_input_sha256': digest, 'input_bindings': inputs,
        'source_sha256': sources, 'helper': bridge.binding(Path(finite.__file__)), 'onset_ns': history['onset_ns'],
        'sample_time_from_trigger_ns': times.tolist(), 'window_proof': native_result.receipt,
        'runtime': {'python': platform.python_version(), 'numpy': np.__version__},
        'signal_mean': bridge.binding(mean_path) if mean is not None else None}
    if extension is not None:
        receipt['extended_native'] = extension
        receipt['original_extension_signal_mean_sha256'] = extended_done['control_finite_proof']['signal_mean_sha256']
    _save_json(output/'finite-proof.json', receipt)
    W.require(native_result.receipt['finite_window_qualified'], 'Original native window is unavailable: '+native_result.receipt.get('reason', 'unqualified'))
    window = ConditionalContext(observed, times, onset_support_ns=prepared['onset_support_ns'])
    stratum = next(item for item in plan['strata'] if item['stratum_id'] == history['stratum_id'])
    declared = {'kind': KIND, 'base_selection_ref': base.relative_to(W.ROOT).as_posix(),
        'ordinal': ordinal, 'history_id': history['history_id'], 'original_native_qualified': False,
        'raw_native_status': saved['status'], 'finite_window_qualified': True, 'noise_seed': noise_seed,
        'draws_per_history': declaration['draws_per_history'], 'batch_size': batch_size,
        'original_trigger_id': prepared['original_trigger_id'], 'fixed_anchor_sample_index': declaration['selection_event']['anchor_index'],
        'measurement_contract': prepared['measurement_contract'], 'conditional_context': window.contract,
        'mean_sha256': native_result.receipt['signal_mean_sha256'], 'window_proof': native_result.receipt,
        'finite_proof': bridge.binding(output/'finite-proof.json'), 'signal_mean': bridge.binding(mean_path),
        'input_bindings': inputs+[bridge.binding(output/'finite-proof.json'), bridge.binding(mean_path)],
        'source_sha256': sources, 'physical_denominator_N': stratum['proposal_count'],
        'original_physical_history': history, 'scope': SCOPE}
    if extension is not None:
        declared['extended_native_ref'] = Path(extended_native).resolve().relative_to(W.ROOT).as_posix()
    full._check_bindings(inputs, sources)
    _save_json(output/'control-plan.json', declared)
    _prepared(output)
    return declared


def run(output):
    """Draw a prepared control once; reuse saved codes or its immutable result."""
    output, declared, state, observed, times = _prepared(output)
    base, declaration, full_output, prepared, prefix, plan, native, original = state
    if (output/'COMPLETE.json').exists():
        aggregate._checked_control(output, base, declaration, full_output, prepared, prefix, plan, native, original)
        return W.read(output/'COMPLETE.json')
    observed_again, times_again, selector = _observation(declaration, plan, full_output)
    W.require(np.array_equal(observed_again, observed) and np.array_equal(times_again, times), 'Original observed context changed.')
    m = declared['draws_per_history']; seed = declared['noise_seed']; draw_path = output/'conditional-adc-draws.npz'
    if not draw_path.exists():
        window = ConditionalContext(observed, times, onset_support_ns=prepared['onset_support_ns'])
        W.require(window.contract == declared['conditional_context'], 'Prepared conditional noise target changed.')
        with np.load(bridge.selection._bound(declared['signal_mean']), allow_pickle=False) as saved:
            drawn = window.draw(saved['signal_mean_V'], count=m, seed=seed, batch_size=declared['batch_size'])
        codes = selector._checked_codes(drawn['codes'], batched=True)
        W.require(len(codes) == m, 'Keep the original per-history noise denominator.')
        with draw_path.open('xb') as handle:
            np.savez_compressed(handle, codes=np.asarray(codes, dtype='<i2', order='C'), noise_seed=np.asarray(seed, dtype=np.uint64),
                control_plan_sha256=np.asarray(W.sha(output/'control-plan.json')),
                sampler_diagnostics_json=np.asarray(json.dumps(drawn['sampler_diagnostics'], allow_nan=False)))
    with np.load(draw_path, allow_pickle=False) as saved:
        codes = selector._checked_codes(saved['codes'], batched=True).copy()
        diagnostics = json.loads(str(saved['sampler_diagnostics_json']))
        pre = declared['measurement_contract']['pre_signal_indices']
        W.require(int(saved['noise_seed']) == seed and str(saved['control_plan_sha256']) == W.sha(output/'control-plan.json') and
                  len(codes) == m and np.array_equal(codes[:, :, pre], np.broadcast_to(observed[:, pre], (m, 34, len(pre)))),
                  'Saved conditional draws changed their declaration, seed, count or original pre codes.')
    trials = []
    for index, (code, result) in enumerate(zip(codes, selector.evaluate_draws(codes)['rows'], strict=True)):
        triggers = [{key: trigger[key] for key in ('trigger_id', 'trigger_start_index', 'trigger_time_ns', 'decision',
            'reason', 'context_bounds', 'required_sample_bounds')} | {
            'readout_sha256': aggregate._object_sha(trigger['readout']) if trigger['readout'] is not None else None,
            'card_sha256': aggregate._object_sha(trigger['card']) if trigger['card'] is not None else None}
            for trigger in result['triggers']]
        trials.append({'trial_index': index, 'adc_sha256': aggregate._array_sha(code, '<i2'),
            'selected_at_anchor': selection.anchor_event(result, declared['fixed_anchor_sample_index']),
            'activity_groups': result['activity_groups'], 'unknown_activity_group_indices': result['unknown_activity_group_indices'],
            'unknown_reasons': result['unknown_reasons'], 'triggers': triggers})
    k = sum(trial['selected_at_anchor'] is True for trial in trials); u = sum(trial['selected_at_anchor'] is None for trial in trials)
    done = {'kind': KIND, 'status': 'completed_separate_finite_window_control', 'declaration': bridge.binding(output/'control-plan.json'),
        'draws': bridge.binding(draw_path), 'source_sha256': declared['source_sha256'], 'original_bindings_unchanged': True,
        'original_native_qualified': False, 'raw_native_status': declared['raw_native_status'], 'finite_window_qualified': True,
        'window_proof': declared['window_proof'], 'fixed_anchor_sample_index': declared['fixed_anchor_sample_index'], 'noise_seed': seed,
        'response': {'K': k, 'U': u, 'M': m, 'rejected_at_anchor': m-k-u, 'selected_frequency': k/m,
                     'unknown_frequency': u/m, 'upper_selected_frequency': (k+u)/m},
        'sampler_diagnostics': diagnostics, 'trials': trials, 'native_started': False, 'transport_started': False,
        'runtime': {'python': platform.python_version(), 'numpy': np.__version__},
        'mean_runtime': W.read(bridge.selection._bound(declared['finite_proof']))['runtime'],
        'old_aggregate_modified': False, 'scope': SCOPE}
    full._check_bindings(declared['input_bindings'], declared['source_sha256'])
    _save_json(output/'COMPLETE.json', done)
    aggregate._checked_control(output, base, declaration, full_output, prepared, prefix, plan, native, original)
    return done


def main():
    parser = argparse.ArgumentParser(description=__doc__); commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare'); prep.add_argument('--output', type=Path, required=True)
    prep.add_argument('--base-selection', type=Path, required=True); prep.add_argument('--ordinal', type=int, required=True)
    prep.add_argument('--noise-seed', type=int, required=True); prep.add_argument('--batch-size', type=int, default=16)
    prep.add_argument('--extended-native', type=Path)
    execute = commands.add_parser('run'); execute.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'prepare':
        value = prepare(args.output, args.base_selection, args.ordinal, noise_seed=args.noise_seed,
                        batch_size=args.batch_size, extended_native=args.extended_native)
        artifact = args.output/'control-plan.json'
    else:
        value = run(args.output); artifact = args.output/'COMPLETE.json'
    print(json.dumps({'artifact': bridge.binding(artifact), 'ordinal': value.get('ordinal'),
        'status': value.get('status', 'prepared_finite_window_control'), 'response': value.get('response'),
        'native_started': False, 'transport_started': False}, allow_nan=False))


if __name__ == '__main__':
    main()
