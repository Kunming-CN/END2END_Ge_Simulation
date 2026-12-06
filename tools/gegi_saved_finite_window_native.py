"""Derive finite-window native inputs from a sealed, globally unknown prefix.

Only the existing pinned causal proof evaluates support and native means. No
worker, score, conditional-noise draw or selector is run. Original global flags,
histories, weights and complete proposal denominators remain bound and unchanged.
Missing individual carrier timestamps are not inferred from the longest summed
signal grid. Insufficient support is an explicit unavailable row, never a zero.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path

import numpy as np

import gegi_candidate_storage as candidates
import gegi_event_store as storage
import gegi_native_finite_context as finite
import gegi_physical_history_native as bridge
import scenario_workflow as W

KIND = 'gegi_saved_finite_window_native_input_v1'


def _binding(path):
    return bridge.binding(path)


def _checked(item):
    path = W.safe_path(W.ROOT, item['ref'])
    W.require(W.sha(path) == item['sha256'], 'A saved finite-window input changed: '+item['ref'])
    return path


def _carrier_support(event, proof):
    """Expose the proof's lower bound only for its identified unique carrier."""
    proven = proof.get('unfinished_carrier', {})
    rows = []
    for step_index, step in enumerate(event.get('steps') or []):
        for endpoint in step['endpoints']:
            unique = (step_index == proven.get('step_index') and
                      endpoint['species'] == proven.get('species'))
            rows.append({'step_index': step_index, 'species': endpoint['species'],
                'deposition_delay_ns': step['deposition_delay_ns'],
                'raw_endpoint': deepcopy(endpoint), 'actual_terminal_time_ns': None,
                'time_support_status': ('completed_contact' if endpoint['status'] == 'contact' else
                    'proven_lower_bound' if unique else 'unknown_individual_carrier_timestamps'),
                'carrier_time_lower_bound_ns': proven.get('carrier_time_lower_bound_ns') if unique else None,
                'qualified_local_native_grid_end_ns': proven.get('qualified_local_native_grid_end_ns') if unique else None,
                'bound_source': proof.get('support_method') if unique else None})
    return rows


def derive(output, full_context_prepared, ordinals):
    """Save separate finite means/proofs for declared original unknown ordinals.

    ``full_context_prepared`` is an existing prepared.json path. Its exact
    complete observation and native-prefix bindings remain the target authority.
    Returned ``rows`` bind the original physical history and global native row;
    only ``finite_window_qualified`` may be true. Means are indexed by ordinal
    in a separate NPZ, and unavailable ordinals have no signal array.
    """
    output = Path(output).resolve(); prepared_path = Path(full_context_prepared).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local' and
              not output.exists(), 'Choose a new project-local finite-window output; preserve original results.')
    W.require(type(ordinals) is list and bool(ordinals) and len(set(ordinals)) == len(ordinals) and
              all(type(i) is int and i >= 0 for i in ordinals), 'Declare distinct original nonnegative ordinals.')
    prepared_binding = _binding(prepared_path); prepared = W.read(prepared_path)
    W.require(prepared['kind'] == 'gegi_full_context_latent_integral_v1' and
              prepared['measurement_contract']['kind'] == 'gegi_all_pre_codes_conditional_adc_target_v1',
              'Use the original complete all-pre-code ADC-window preparation.')
    prefix = W.safe_path(W.ROOT, prepared['prefix_ref']); full_output = prepared_path.parent
    W.require(output != prefix and not output.is_relative_to(prefix) and
              output != full_output and not output.is_relative_to(full_output),
              'Keep finite-window derivation separate from the original native and full-context outputs.')
    original_inputs = list(prepared['input_bindings'])
    for item in original_inputs: _checked(item)
    for name, digest in prepared['artifacts'].items():
        W.require(W.sha(full_output/name) == digest, 'A prepared full-context array changed: '+name)
    plan_path = prefix/'plan.json'; plan = W.read(plan_path)
    complete = W.read(prefix/'native-complete.json'); request = W.read(prefix/'native-request.json')
    ready = W.read(prefix/'native-ready.json')
    W.require(plan['kind'] == complete['kind'] == 'gegi_candidate_latent_integral_v1' and
              complete['plan_sha256'] == W.sha(plan_path) and
              complete['native_response_identity'] == plan['native_response_identity'] == prepared['native_response_identity'] and
              ready['channels'] == plan['native_channels'] and
              prepared['original_trigger_id'] == plan['original_trigger_id'] and
              prepared['original_histories_sha256'] == storage.sha(storage.encoded(plan['histories'])) and
              prepared['original_strata_sha256'] == storage.sha(storage.encoded(plan['strata'])),
              'Retain the exact native identity, original ID, histories, weights and strata.')
    for name, digest in complete['artifacts'].items():
        W.require(W.sha(prefix/name) == digest, 'A sealed original native artifact changed: '+name)
    W.require(len(complete['records']) == len(plan['histories']) and
              all(i < len(plan['histories']) for i in ordinals), 'Keep ordinals in the full original history census.')
    inputs = [prepared_binding] + original_inputs
    for path in [prefix/name for name in ('plan.json', 'native-complete.json', 'native-request.json',
                                         'native-ready.json', 'native.sqlite')] + [full_output/'observed-context.npz']:
        item = _binding(path)
        if item not in inputs: inputs.append(item)
    W.require(_binding(plan_path) in prepared['input_bindings'] and
              _binding(prefix/'native-complete.json') in prepared['input_bindings'],
              'The original full context must explicitly bind this native prefix.')
    with np.load(full_output/'observed-context.npz', allow_pickle=False) as saved:
        times = saved['times_ns'].copy(); codes = saved['codes'].copy()
    W.require(times.tolist() == prepared['sample_time_from_trigger_ns'] and
              list(codes.shape) == prepared['measurement_contract']['full_shape'] and
              codes.shape == (34, len(times)), 'Retain the exact full34 ADC window and original sample clock.')
    store = object.__new__(storage.Store); store.path = prefix/'native.sqlite'
    store.db = candidates._open_readonly(store.path)
    means = {}; rows = []
    try:
        identity = store.db.execute('SELECT body FROM identity WHERE singleton=1').fetchone()
        seal = store.db.execute('SELECT body FROM completion WHERE singleton=1').fetchone()
        W.require(identity is not None and identity[0] == storage.encoded({'kind': storage.KIND, 'identity':
            {'plan_sha256': W.sha(plan_path), 'request_sha256': W.sha(prefix/'native-request.json')}}) and
            seal is not None and json.loads(seal[0]) ==
            {'plan_sha256': W.sha(plan_path), 'records': complete['records']},
            'Use the original sealed store and its exact plan/request/record identity.')
        for ordinal in ordinals:
            history = plan['histories'][ordinal]; raw = complete['records'][ordinal]
            W.require(raw['ordinal'] == ordinal == history['ordinal'] and raw['history_id'] == history['history_id'] and
                      history['native_requestable'] is True and raw['native_qualified'] is False and
                      raw['status'] == 'unknown_native' and raw['terminal_contacts_complete'] is False,
                      'Derive only declared original native-unknown histories; keep global qualification false.')
            event, signals = store.read(ordinal, 0, with_signals=True)
            group = bridge.injection_group(history, ordinal); digest = storage.sha(storage.encoded(group))
            W.require(event['input_event_sha256'] == raw['input_sha256'] == digest and
                      event['input_group'] == group and event['status'] == raw['native_status'] and
                      not bridge.digital.terminal_contacts_complete(event),
                      'Keep the original injected physical history and incomplete native response.')
            relative = times-history['onset_ns']
            result = finite.evaluate_finite_context(event, signals, plan['native_channels'], request, relative)
            qualified = result.receipt['finite_window_qualified']
            if qualified: means[str(ordinal)] = result.signal_mean_V
            stratum = next(row for row in plan['strata'] if row['stratum_id'] == history['stratum_id'])
            rows.append({'ordinal': ordinal, 'history_id': history['history_id'],
                'status': 'finite_window_qualified' if qualified else 'unavailable_finite_window',
                'finite_window_qualified': qualified, 'original_native_qualified': False,
                'terminal_contacts_complete': False, 'raw_native_status': event['status'],
                'original_native_record': deepcopy(raw), 'original_physical_history': deepcopy(history),
                'physical_denominator_N': stratum['proposal_count'], 'native_input_sha256': digest,
                'onset_ns': history['onset_ns'], 'relative_sample_times_ns': relative.tolist(),
                'latest_required_native_time_ns': result.receipt.get('required_native_time_ns'),
                'saved_native_grid_end_ns': signals[1]['time_ns'][-1] if signals is not None else None,
                'carrier_support': _carrier_support(event, result.receipt), 'window_proof': result.receipt,
                'signal_mean_key': str(ordinal) if qualified else None})
    finally:
        store.close()
    # Recheck bound inputs before publishing; no original file is opened writable.
    for item in inputs: _checked(item)
    output.mkdir(parents=True)
    means_binding = None
    if means:
        mean_path = output/'signal-means.npz'
        with mean_path.open('xb') as stream:
            np.savez_compressed(stream, sample_time_from_trigger_ns=times, **means)
        means_binding = _binding(mean_path)
    sources = {Path(path).resolve().relative_to(W.ROOT).as_posix(): W.sha(path) for path in
        (__file__, candidates.__file__, storage.__file__, finite.__file__, bridge.__file__,
         bridge.digital.__file__, bridge.pulse.__file__, W.__file__)}
    value = {'kind': KIND, 'status': 'completed_saved_finite_window_derivation', 'input_bindings': inputs,
        'original_prepared': prepared_binding, 'original_source_sha256': {'plan': plan['source_sha256'],
            'full_context': prepared['source_sha256']}, 'source_sha256': sources,
        **{key: deepcopy(plan[key]) for key in ('original_trigger_id', 'source_mm', 'physical_inputs',
            'physical_context', 'native_response_identity', 'native_channels', 'onset_support_ns')},
        'original_archive': prepared['original_archive'], 'measurement_contract': prepared['measurement_contract'],
        'sample_time_from_trigger_ns': times.tolist(), 'signal_mean_unit': 'V',
        'native_time_unit': 'ns', 'native_signed_charge_unit': 'keV', 'rows': rows, 'signal_means': means_binding,
        'finite_window_qualified_ordinals': [row['ordinal'] for row in rows if row['finite_window_qualified']],
        'unavailable_ordinals': [row['ordinal'] for row in rows if not row['finite_window_qualified']],
        'native_global_qualification_changed': False, 'native_started': False, 'noise_drawn': False,
        'likelihood_recomputed': False, 'selection_evaluated': False,
        'scope': 'Derived finite-window noiseless V means only. Original unknown records, full target/q and N '
                 'remain unchanged. No score, selector frequency, source likelihood or accuracy claim is supplied.'}
    with (output/'finite-window-input.json').open('xb') as stream:
        stream.write(storage.encoded(value)+b'\n')
    return value


def load_input(artifact_binding, ordinal):
    """Read one saved derived input for an explicitly separate score/selector.

    The caller must match ``original_prepared`` and the unchanged measurement
    contract to its target. Pass ``signal_mean_V`` only when qualified; None is
    unavailable, never zero. This loader does not promote the original native
    record or evaluate a likelihood/selector.
    """
    value = W.read(_checked(artifact_binding))
    W.require(value['kind'] == KIND and value['native_global_qualification_changed'] is False,
              'Use a separately saved finite-window input with unchanged global native qualification.')
    for item in value['input_bindings']: _checked(item)
    selected = [row for row in value['rows'] if row['ordinal'] == ordinal]
    W.require(len(selected) == 1, 'Select exactly one declared original finite-window ordinal.')
    row = selected[0]; mean = None
    if row['finite_window_qualified']:
        with np.load(_checked(value['signal_means']), allow_pickle=False) as saved:
            times = saved['sample_time_from_trigger_ns'].copy(); mean = saved[row['signal_mean_key']].copy()
        W.require(times.tolist() == value['sample_time_from_trigger_ns'] and
                  list(mean.shape) == value['measurement_contract']['full_shape'] and
                  storage.sha(np.asarray(mean, dtype='<f8', order='C').tobytes()) == row['window_proof']['signal_mean_sha256'],
                  'The saved derived mean changed its exact window, shape or bytes.')
    return {'artifact': deepcopy(artifact_binding), 'original_prepared': value['original_prepared'],
        'measurement_contract': value['measurement_contract'], 'row': deepcopy(row),
        'sample_time_from_trigger_ns': np.asarray(value['sample_time_from_trigger_ns'], dtype=float),
        'signal_mean_V': mean}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full-context-prepared', type=Path, required=True)
    parser.add_argument('--ordinal', type=int, action='append', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    value = derive(args.output, args.full_context_prepared, args.ordinal)
    print(json.dumps({key: value[key] for key in ('kind', 'status', 'finite_window_qualified_ordinals',
                                               'unavailable_ordinals')}, allow_nan=False))


if __name__ == '__main__':
    main()
