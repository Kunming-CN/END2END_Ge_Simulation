"""Conditional ADC candidate selection for one declared saved pulse history.

Every trial starts from the normal readout's quiet electronic state. This is a
conditional measurement response, not source efficiency or a source normalizer.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import NormalDist

import numpy as np

import gegi_candidate_storage as storage
import gegi_digital_readout as digital
import gegi_dual_source as dual
import gegi_event_energy as event_energy
import gegi_event_store as native_store
import gegi_exposure_stream as exposure
from gegi_missing_history import MissingHistory
import gegi_missing_history as missing_history
import gegi_pulse_stream as pulse
import gegi_streaming_readout as streaming
import scenario_workflow as W

KIND = 'gegi_conditional_adc_selection_response_v1'
INPUT_KIND = 'gegi_adc_selection_history_v1'
QUIET_START = 'quiet_zero_at_t0'
READOUT_SETTINGS = {'block_samples', 'max_context_samples', 'max_active_components'}


def producer_hashes():
    modules = (__file__, streaming.__file__, pulse.__file__, exposure.__file__, digital.__file__,
               dual.__file__, storage.__file__, native_store.__file__, event_energy.__file__, missing_history.__file__)
    return {Path(path).name: W.sha(path) for path in modules}


def _pulse_binding(native):
    if not isinstance(native, pulse.NativePulse):
        raise ValueError('Use an all34 NativePulse from prepare_native.')
    fields = {}
    for name in ('time_ns', 'drive_V', 'knot_V'):
        values = np.asarray(getattr(native, name), dtype='<f8', order='C')
        if not np.isfinite(values).all():
            raise ValueError('Prepared pulse samples must be finite.')
        fields[name] = {'shape': list(values.shape), 'sha256': native_store.sha(values.tobytes())}
    return {'kind': 'gegi_prepared_all34_two_pole_pulse_v1', 'arrays': fields,
            'sha256': native_store.sha(native_store.encoded(fields))}


def _trials(trials):
    if type(trials) is not list or not trials:
        raise ValueError('Declare a nonempty trial table with original trial IDs, seeds and phases.')
    ids = []
    for row in trials:
        if (type(row) is not dict or type(row.get('trial_id')) not in (str, int) or
                type(row['trial_id']) is str and not row['trial_id'] or
                type(row.get('noise_seed')) is not int or not 0 <= row['noise_seed'] < 2**64 or
                type(row.get('adc_phase_ns')) not in (int, float) or
                not math.isfinite(row['adc_phase_ns']) or not 0 <= row['adc_phase_ns'] < digital._DT):
            raise ValueError('Each trial needs a nonempty string/integer ID, uint64 noise seed and phase within one ADC period.')
        ids.append(row['trial_id'])
    if len(ids) != len(set(ids)):
        raise ValueError('Original trial IDs must be unique; do not discard duplicate declarations.')
    return trials


def _retention(rows):
    """Keep failed trials in the declared denominator; never call them rejections."""
    total = len(rows); kept = sum(row['retained_at_least_one'] is True for row in rows)
    unknown = sum(row['retained_at_least_one'] is None for row in rows)
    result = {'declared_trials': total, 'retained_trials': kept, 'unknown_retention_trials': unknown,
              'conditional_retention_fraction': None if unknown else kept/total,
              'conditional_retention_fraction_bounds': [kept/total, (kept+unknown)/total]}
    eligible = (not unknown and all(row['execution_status'] == 'completed' for row in rows) and
                len({row['noise_seed'] for row in rows}) == total)
    result['wilson95_noise_interval'] = None
    if eligible:
        z = NormalDist().inv_cdf(.975); p = kept/total; denominator = 1+z*z/total
        center = (p+z*z/(2*total))/denominator
        half = z*math.sqrt(p*(1-p)/total+z*z/(4*total*total))/denominator
        result['wilson95_noise_interval'] = [max(0., center-half), min(1., center+half)]
    result['noise_interval_status'] = ('independent_seed_binomial_conditional_on_fixed_phase' if eligible else
                                       'unavailable_unknown_trials_or_reused_noise_seeds')
    return result


def evaluate_history(*, history_id, components, channels, trials, live_time_ns,
                     electronics_initial_state, trigger_profile='standard', readout_settings=None,
                     input_provenance=None, input_error=None, on_adc_block=None):
    """Run the normal all34 acquisition/selector path independently per trial.

    Components contain ``native`` (prepared NativePulse), component_id, onset_ns
    and scale. Optional on_adc_block(trial, first_index, codes) borrows each
    original block, including preamble; copy it to retain it. No truth, fitted
    source or localization qualification enters here.
    """
    trials = _trials(trials)
    if type(history_id) is not str or not history_id or electronics_initial_state != QUIET_START:
        raise ValueError('Name one history and explicitly declare quiet_zero_at_t0.')
    if type(live_time_ns) not in (int, float) or not math.isfinite(live_time_ns) or live_time_ns <= 0:
        raise ValueError('Declare a finite positive recording duration in ns.')
    settings = dict(readout_settings or {})
    if set(settings)-READOUT_SETTINGS:
        raise ValueError('Only the normal readout block/context/component settings may be overridden.')
    pulse.trigger_profile_definition(trigger_profile)
    receipts = []
    if input_error is None:
        ids = []; last = -math.inf
        for item in components:
            cid = item['component_id']; onset = item['onset_ns']; scale = item['scale']
            if (type(cid) not in (str, int) or type(onset) not in (int, float) or not math.isfinite(onset) or
                    not 0 <= onset < live_time_ns or onset < last or type(scale) not in (int, float) or
                    not math.isfinite(scale) or scale <= 0):
                raise ValueError('Declare finite chronological in-recording component onsets and positive linear scales.')
            ids.append(cid); last = onset
            receipts.append({**{key: value for key, value in item.items() if key != 'native'},
                             'prepared_waveform': _pulse_binding(item['native'])})
        if len(ids) != len(set(ids)):
            raise ValueError('History component IDs must be unique.')
        neighbors = dual._strip_neighbors(channels)
    records = []
    for trial in trials:
        row = {**trial, 'history_id': history_id, 'execution_status': 'not_started', 'triggers': [],
               'retained_at_least_one': None, 'readout_statistics': None, 'error': input_error}
        readout = None
        try:
            if input_error is not None:
                row['execution_status'] = 'unknown_input_history'
            else:
                # Reuse the normal finite-recording PRE/POST mask even with no
                # unavailable native groups. Quiet initialization does not waive it.
                missing = MissingHistory(live_time_ns)
                def observe(event, context):
                    card = dual._trigger_card(event, neighbors, geometry=channels)
                    reason = context['readout_rejection_reason']
                    if missing.contains(event['rise_end_ns'], trigger_time_ns=event['trigger_time_ns']):
                        reason = 'unknown_native_history'
                    keep, decision_reason = storage.candidate_decision(card, rejection_reason=reason)
                    code = np.asarray(context['adc_codes'], dtype='<i2', order='C')
                    row['triggers'].append({'trigger_id': context['readout_trigger_id'],
                        'trigger_time_ns': event['trigger_time_ns'], 'rise_end_ns': event['rise_end_ns'],
                        'decision': 'candidate' if keep else 'rejected', 'reason': decision_reason,
                        'readout_rejection_reason': context['readout_rejection_reason'],
                        'normal_history_rejection_reason': reason, 'card': card, 'readout': event,
                        'adc_context_sha256': native_store.sha(code.tobytes()),
                        'context': {key: value for key, value in context.items() if key != 'adc_codes'}})
                readout = streaming.StreamingReadout(noise_seed=trial['noise_seed'], phase_ns=trial['adc_phase_ns'],
                    live_time_ns=live_time_ns, trigger_profile=trigger_profile, on_readout_context=observe,
                    on_adc_block=(lambda first, code: on_adc_block(trial, first, code)) if on_adc_block is not None else None,
                    **settings)
                for item in components:
                    readout.push(item['native'], item['onset_ns'], item['scale'])
                stats = readout.finalize(live_time_ns)
                if len(row['triggers']) != stats['coincident_rises']:
                    raise RuntimeError('Normal readout trigger census differs from the complete callback ledger.')
                row['readout_statistics'] = stats; row['execution_status'] = 'completed'
                row['retained_at_least_one'] = any(t['decision'] == 'candidate' for t in row['triggers'])
        except Exception as error:
            # This is the declared-trial boundary: preserve partial callbacks and
            # the failure in the denominator instead of treating it as no trigger.
            row['execution_status'] = 'failed'; row['error'] = {'type': type(error).__name__, 'message': str(error)}
            if hasattr(error, 'checkpoint_state'):
                row['failure_checkpoint'] = error.checkpoint_state
            if readout is not None:
                row['readout_statistics'] = readout.statistics()
        count = len(row['triggers'])
        row['observed_trigger_count'] = count
        row['observed_retained_count'] = sum(t['decision'] == 'candidate' for t in row['triggers'])
        row['observed_rejected_count'] = count-row['observed_retained_count']
        row['trigger_outcome'] = ('unknown' if row['execution_status'] != 'completed' else
                                  'no_trigger' if count == 0 else 'single_trigger' if count == 1 else 'multiple_triggers')
        row['unknown_quality'] = (row['execution_status'] != 'completed' or any(
            t['reason'] in ('unknown_native_history', 'uncertain_strip_census', 'uncertain_imaging_candidate')
            for t in row['triggers']))
        row['localization_qualification'] = 'not_evaluated'
        records.append(row)
    phases = []
    for phase in sorted({row['adc_phase_ns'] for row in records}):
        selected = [row for row in records if row['adc_phase_ns'] == phase]
        phases.append({'adc_phase_ns': phase, **_retention(selected)})
    summary = _retention(records)
    # Different fixed phases are separate experimental conditions, never one
    # binomial sample. The pooled fraction/bounds are descriptive only.
    summary.pop('wilson95_noise_interval'); summary.pop('noise_interval_status')
    summary.update(completed_trials=sum(row['execution_status'] == 'completed' for row in records),
                   no_trigger_trials=sum(row['trigger_outcome'] == 'no_trigger' for row in records),
                   multiple_trigger_trials=sum(row['trigger_outcome'] == 'multiple_triggers' for row in records),
                   unknown_quality_trials=sum(row['unknown_quality'] for row in records),
                   execution_status_counts=dict(Counter(row['execution_status'] for row in records)),
                   trigger_decision_reason_counts=dict(Counter(t['reason'] for row in records for t in row['triggers'])))
    return {'kind': KIND, 'history_id': history_id,
            'status': 'completed' if summary['completed_trials'] == len(trials) else 'completed_with_unknown_trials',
            'electronics_initial_state': electronics_initial_state, 'live_time_ns': live_time_ns,
            'trigger_profile': pulse.trigger_profile_definition(trigger_profile), 'readout_settings': settings,
            'normal_edge_mask': {'implementation': 'gegi_missing_history.MissingHistory.contains',
                'PRE_ns': dual.PRE_NS, 'POST_ns': dual.POST_NS,
                'excluded_intervals_ns': MissingHistory(live_time_ns).intervals(),
                'native_failure_intervals': [], 'quiet_start_does_not_waive_edge_mask': True},
            'components': receipts, 'input_provenance': input_provenance or {}, 'producer_sha256': producer_hashes(),
            'digital_profile_sha256': digital.PROFILE_SHA256, 'digital_timing_sha256': digital.TIMING_SHA256,
            'selection_policy': storage.POLICY, 'summary': summary, 'by_adc_phase': phases, 'trials': records,
            'probability_definition': 'Probability of at least one retained candidate in the complete declared history window. Multiple triggers, noise candidates and uncertain retained candidates count as retention; this does not associate a rise with an input photon/component or qualify localization.',
            'interval_scope': 'Wilson 95% intervals apply only within a fixed ADC phase with distinct noise seeds and no unknown trials. They describe independent conditional noise sampling, including nonzero width at 0/N and N/N; not independent physical positions or source efficiency.',
            'scope': 'Saved pulse history and declared linear scales, quiet electronic start, normal all34 streaming ADC/readout/candidate selector. No transport/native solve, source-population efficiency, localization acceptance or source-normalizer replacement.'}


def _bound(binding):
    path = W.safe_path(W.ROOT, binding['ref'])
    if W.sha(path) != binding['sha256']:
        raise ValueError('Saved input waveform/provenance changed: '+binding['ref'])
    return path


def load_history(document):
    """Read exact saved NativeStore arrays without cloning waveform files."""
    if document.get('kind') != INPUT_KIND:
        raise ValueError('Select one declared GeGI ADC selection history.')
    path = _bound(document['native_store']); ready_path = _bound(document['native_ready'])
    complete_path = _bound(document['native_complete']); ready = W.read(ready_path); complete = W.read(complete_path)
    if (complete['artifacts'].get(path.name) != document['native_store']['sha256'] or
            complete['artifacts'].get(ready_path.name) != document['native_ready']['sha256']):
        raise ValueError('Native completion does not bind the selected waveform store and channel metadata.')
    store = object.__new__(native_store.Store); store.path = path; store.db = storage._open_readonly(path)
    components = []
    try:
        for item in document['components']:
            saved, signals = store.read(item['event_id'], item['group_id'], with_signals=True)
            matched = [row for row in complete['records'] if row['event_id'] == item['event_id'] and
                       row.get('group_id', 0) == item['group_id']]
            if (len(matched) != 1 or matched[0]['qualified'] is not True or matched[0]['status'] != saved['status'] or
                    matched[0]['input_sha256'] != saved['input_event_sha256']):
                raise ValueError('Native completion does not qualify this exact original event/group: '+str(item['component_id']))
            terminal_complete = digital.terminal_contacts_complete(saved)
            if signals is None or not terminal_complete:
                raise ValueError('Declared history contains an unavailable/incomplete native response: '+str(item['component_id']))
            prepared = pulse.prepare_native(signals, ready['channels'], terminal_complete=terminal_complete)
            components.append({**item, 'native': prepared, 'native_status': saved['status'],
                               'native_input_event_sha256': saved['input_event_sha256'],
                               'signed_native_waveforms_sha256': native_store.sha(native_store.encoded(signals))})
    finally:
        store.close()
    return components, ready['channels'], {'native_store': document['native_store'], 'native_ready': document['native_ready'],
        'native_complete': document['native_complete'], 'native_response_identity': complete.get('native_response_identity'),
        'native_source_code_sha256': ready.get('source_code_sha256'),
        'independence': 'New noise/phase trials on the same saved physical pulse inputs; no new independent transport positions.'}


def run(input_path, trials_path, output):
    input_path, trials_path, output = map(Path, (input_path, trials_path, output))
    if output.exists():
        raise ValueError('Keep existing selection results; choose a fresh output file.')
    document = W.read(input_path); trials = _trials(W.read(trials_path))
    input_sha = {'history': W.sha(input_path), 'trials': W.sha(trials_path)}
    try:
        components, channels, provenance = load_history(document); error = None
    except Exception as exc:
        # Valid trial declarations survive missing/corrupt waveform inputs as
        # explicit unknowns. They never create a false zero-retention estimate.
        components, channels = [], []; provenance = {'declared_input': document}
        error = {'type': type(exc).__name__, 'message': str(exc)}
    result = evaluate_history(history_id=document['history_id'], components=components, channels=channels,
        trials=trials, live_time_ns=document['live_time_ns'], electronics_initial_state=document['electronics_initial_state'],
        trigger_profile=document.get('trigger_profile', 'standard'), readout_settings=document.get('readout_settings'),
        input_provenance=provenance, input_error=error)
    if input_sha != {'history': W.sha(input_path), 'trials': W.sha(trials_path)}:
        raise ValueError('Declared history or trials changed during selection measurement.')
    if error is None:
        for name in ('native_store', 'native_ready', 'native_complete'):
            _bound(document[name])
    result['input_sha256'] = input_sha
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as stream:
        stream.write(native_store.encoded(result)+b'\n')
    return {'status': result['status'], 'history_id': result['history_id'], 'output': str(output),
            'sha256': W.sha(output), 'summary': result['summary'], 'by_adc_phase': result['by_adc_phase']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True); parser.add_argument('--trials', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = run(args.input, args.trials, args.output)
    print(json.dumps(result, allow_nan=False))
    if result['status'] != 'completed':
        raise SystemExit(2)


if __name__ == '__main__':
    main()
