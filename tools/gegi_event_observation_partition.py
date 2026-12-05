"""Bind original ADC observations and partition their shared sample variables.

This reads the candidate archive only. An interval describes saved ADC sample
indices, never a physical readout-memory cutoff. Disjoint intervals exclude
duplicate ADC variables; they do not establish independent events, parents,
prehistory currents, backgrounds or source draws.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from copy import deepcopy
import json
import math
from pathlib import Path

import numpy as np

import gegi_candidate_storage as candidates
import scenario_workflow as W

KIND = 'gegi_event_observation_partition_v1'
SCOPE = ('Original full-context ADC sample-variable partition only. Absolute indices and the '
         'recorded acquisition clock identify shared channel/sample observations. Readout flags '
         'and archived input associations are retained without selecting events, sources or '
         'photon orders. No memory truncation, physical-event independence, unique parent '
         'assignment or joint physical likelihood is established.')
ISOLATION_CONFLICT_FLAGS = {
    'fast_pileup': 'Another recorded activity overlaps the fast-feature gate.',
    'slow_pileup': 'Another recorded activity overlaps the slow-feature gate.',
    'preamp_cfd_pileup': 'Another recorded activity overlaps the preamplifier timing gate.'}


def _intersection(left, right):
    first, stop = max(left[0], right[0]), min(left[1], right[1])
    return [first, stop] if first < stop else None


def _count(interval):
    return 0 if interval is None else interval[1]-interval[0]


def inspect_observations(root, archive_binding, selected_original_trigger_ids, *, onset_support_ns):
    """Return small bound clock/flag records and pairwise ADC-variable overlaps.

    ``archive_binding`` is the original ``{ref, sha256}``; IDs remain in their
    declared order, including missing/rejected observations. ``onset_support_ns``
    must be the actual conditional measurement model's declared support. Samples
    strictly before its lower endpoint condition that model; all others are
    predicted. Full ADC arrays are verified in memory and are not copied into
    the returned document. Consumers can reload them through the original
    archive binding and trigger ID.
    """
    root = Path(root).resolve(); ids = selected_original_trigger_ids
    W.require(type(ids) is list and ids and len(set(ids)) == len(ids) and
              all(type(value) is int and value > 0 for value in ids),
              'Keep all distinct selected positive original trigger IDs in their declared order.')
    support = np.asarray(onset_support_ns, dtype=float)
    W.require(support.shape == (2,) and np.isfinite(support).all() and support[0] < support[1],
              'Bind the conditional measurement model\'s actual finite onset support.')
    path = W.safe_path(root, archive_binding['ref'])
    W.require(W.sha(path) == archive_binding['sha256'], 'The original candidate archive binding changed.')
    summary = candidates.store_summary(path)
    W.require(summary['status'] == 'completed', 'Use an immutable completed candidate acquisition archive.')
    events = []; codes = {}
    with closing(candidates._open_readonly(path)) as db:
        for tid in ids:
            row = db.execute('SELECT trigger_time_ns,decision,adc_sha256,record_sha256 FROM triggers WHERE trigger_id=?',
                             (tid,)).fetchone()
            event = {'original_trigger_id': tid, 'known_isolation_conflicts': [],
                     'physical_parent_assignment_status': 'unknown', 'background_status': 'unknown'}
            if row is None:
                event.update(observation_status='unknown_original_id_absent', full_shape=None,
                             conditioning_sample_interval=None, predicted_sample_interval=None)
                events.append(event); continue
            trigger_time, decision, adc_sha, record_sha = row
            record = candidates.load_candidate(path, tid)
            W.require(record['trigger_id'] == tid and record['trigger_time_ns'] == trigger_time and
                      record['decision'] == decision, 'Original trigger anchor or candidate decision changed.')
            event.update(trigger_time_ns=trigger_time, decision=decision, reason=record['reason'],
                adc_sha256=adc_sha, record_sha256=record_sha,
                recorded_input_associations=deepcopy(record['identities']),
                association_scope='Original archive-producer associations; not a measured unique-parent assignment.')
            if decision != 'candidate':
                event.update(observation_status='unavailable_rejected_context_not_retained', full_shape=None,
                             saved_readout_markers=deepcopy(record['summary']),
                             conditioning_sample_interval=None, predicted_sample_interval=None)
                events.append(event); continue
            context = record['context']; code = np.asarray(context['adc_codes'])
            first, stop = context['first_sample_index'], context['stop_sample_index']
            period, phase = context['sample_period_ns'], context['adc_phase_ns']
            channels = context['contact_ids']
            W.require(context['kind'] == candidates.stream.CONTEXT_KIND and
                      context['readout_trigger_id'] == tid and channels == list(range(1, 35)) and
                      type(first) is int and type(stop) is int and first < stop and
                      code.shape == (34, stop-first) and code.dtype == np.dtype('<i2') and
                      math.isfinite(period) and period > 0 and math.isfinite(phase) and
                      math.isfinite(trigger_time),
                      'Use the original all34 ADC context, absolute clock and trigger anchor.')
            absolute_times = np.arange(first, stop)*period+phase
            relative_times = absolute_times-trigger_time
            pre_count = int(np.count_nonzero(relative_times < support[0]))
            pivot = context['pivot_activity_index']; groups = context['activity_groups']
            W.require(type(pivot) is int and 0 <= pivot < len(groups), 'The saved activity pivot changed.')
            event.update(observation_status='available_original_full_context',
                channel_ids=deepcopy(channels), first_sample_index=first, stop_sample_index=stop,
                sample_period_ns=period, adc_phase_ns=phase, full_shape=list(code.shape),
                sample_time_first_ns=float(absolute_times[0]), sample_time_last_ns=float(absolute_times[-1]),
                relative_sample_time_first_ns=float(relative_times[0]),
                relative_sample_time_last_ns=float(relative_times[-1]),
                conditioning_sample_interval=[first, first+pre_count],
                predicted_sample_interval=[first+pre_count, stop],
                conditioning_status='available_pre_sample_partition' if pre_count >= 2 else 'unavailable_fewer_than_two_pre_samples',
                conditioned_adc_code_count=34*pre_count, predicted_adc_code_count=34*(stop-first-pre_count),
                activity_groups=deepcopy(groups), pivot_activity_index=pivot,
                following_activity_start_index=context['following_activity_start_index'],
                readout_rejection_reason=context['readout_rejection_reason'],
                context_identity={key: deepcopy(context[key]) for key in
                    ('kind', 'digital_profile_sha256', 'digital_timing_sha256', 'readout_source_sha256',
                     'volts_per_code', 'acquisition_baseline_v', 'acquisition_live_samples')},
                saved_readout_markers={'card_flags': deepcopy(record['card']['flags']),
                    'event_energy_flags': deepcopy(record['card']['event_energy_flags']),
                    'readout_flags': deepcopy(record['readout']['flags']),
                    'channel_flags': [{'contact_id': channel['contact_id'], 'flags': deepcopy(channel['flags'])}
                                      for channel in record['readout']['channels']]},
                unmeasured_parent_or_background_dependence='unknown')
            markers = event['saved_readout_markers']
            flag_sources = [('saved_readout_markers.'+name, markers[name])
                            for name in ('card_flags', 'event_energy_flags', 'readout_flags')]
            flag_sources.extend(('saved_readout_markers.channel_flags.'+str(index)+'.flags', channel['flags'])
                                for index, channel in enumerate(markers['channel_flags']))
            event['known_isolation_conflicts'] = [
                {'kind': 'recorded_readout_pileup', 'evidence_path': evidence_path,
                 'flag': flag, 'meaning': ISOLATION_CONFLICT_FLAGS[flag]}
                for evidence_path, flags in flag_sources for flag in flags if flag in ISOLATION_CONFLICT_FLAGS]
            codes[tid] = code; events.append(event)
    pairs = []
    for left_index, left in enumerate(events):
        for right in events[left_index+1:]:
            pair = {'left_original_trigger_id': left['original_trigger_id'],
                    'right_original_trigger_id': right['original_trigger_id'],
                    'physical_event_independence_status': 'not_established'}
            if left['original_trigger_id'] not in codes or right['original_trigger_id'] not in codes:
                pair.update(comparison_status='unknown_unavailable_observation', shared_sample_interval=None,
                            shared_sample_count=None, shared_adc_code_count=None)
                pairs.append(pair); continue
            clock_fields = ('digital_profile_sha256', 'digital_timing_sha256', 'readout_source_sha256', 'volts_per_code')
            if (any(left[key] != right[key] for key in ('channel_ids', 'sample_period_ns', 'adc_phase_ns')) or
                    any(left['context_identity'][key] != right['context_identity'][key] for key in clock_fields)):
                pair.update(comparison_status='unsupported_clock_or_readout_identity_mismatch',
                            shared_sample_interval=None, shared_sample_count=None, shared_adc_code_count=None)
                pairs.append(pair); continue
            full = _intersection([left['first_sample_index'], left['stop_sample_index']],
                                 [right['first_sample_index'], right['stop_sample_index']])
            pair.update(comparison_status='compared_original_sample_variables', shared_sample_interval=full,
                        shared_sample_count=_count(full), shared_adc_code_count=34*_count(full))
            for left_role in ('conditioning', 'predicted'):
                for right_role in ('conditioning', 'predicted'):
                    interval = _intersection(left[left_role+'_sample_interval'], right[right_role+'_sample_interval'])
                    pair[left_role+'_with_'+right_role] = {'sample_interval': interval,
                        'sample_count': _count(interval), 'adc_code_count': 34*_count(interval)}
            if full is not None:
                a = codes[left['original_trigger_id']][:, full[0]-left['first_sample_index']:full[1]-left['first_sample_index']]
                b = codes[right['original_trigger_id']][:, full[0]-right['first_sample_index']:full[1]-right['first_sample_index']]
                pair['shared_adc_bytes_equal'] = a.tobytes(order='C') == b.tobytes(order='C')
                if not pair['shared_adc_bytes_equal']:
                    pair['comparison_status'] = 'unknown_conflicting_original_adc_values'
            else:
                pair['shared_adc_bytes_equal'] = None
            pairs.append(pair)
    W.require(W.sha(path) == archive_binding['sha256'], 'The archive changed while reading original observations.')
    return {'kind': KIND, 'archive': deepcopy(archive_binding), 'selected_original_trigger_ids': deepcopy(ids),
        'onset_support_ns': support.tolist(), 'events': events, 'pairs': pairs,
        'sample_interval_convention': 'Absolute acquisition sample indices [first, stop), for every recorded contact.',
        'conditioning_rule': 'All original samples strictly before trigger_time_ns + onset_support_ns[0].',
        'metadata_sha256': candidates._digest(candidates.encoded(summary['metadata'])),
        'physical_event_independence_status': 'not_established',
        'new_native': 0, 'new_scores': 0, 'new_noise': 0,
        'source_sha256': {Path(module.__file__).resolve().relative_to(root).as_posix(): W.sha(module.__file__)
                          for module in (candidates, candidates.stream, W)},
        'producer_sha256': W.sha(__file__), 'scope': SCOPE}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--archive-ref', required=True); parser.add_argument('--archive-sha256', required=True)
    parser.add_argument('--ids', type=int, nargs='+', required=True)
    parser.add_argument('--onset-support-ns', type=float, nargs=2, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); root = args.root.resolve()
    result = inspect_observations(root, {'ref': args.archive_ref, 'sha256': args.archive_sha256},
                                  args.ids, onset_support_ns=args.onset_support_ns)
    output = args.output.resolve()
    W.require(output.is_relative_to(root/'.local'), 'Save the observation partition under this project\'s .local directory.')
    body = W.encoded(result)
    if output.exists():
        W.require(output.read_bytes() == body, 'Preserve a different existing observation partition.')
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open('xb') as stream:stream.write(body)
    print(json.dumps({'output': output.relative_to(root).as_posix(), 'events': len(result['events']),
                      'pairs': len(result['pairs']), 'new_scores': 0}, allow_nan=False))


if __name__ == '__main__':
    main()
