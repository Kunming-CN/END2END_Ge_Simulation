"""Score a retained latent prefix under the distinct all-pre-code ADC target.

Preparation only reads completed native signals and resamples their original
pulses. Scoring uses the continuous two-pole context likelihood and the original
history weights, component allocations and denominators. No proposal, native
worker, transport, field solve or selector normalization is run here.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import time

import numpy as np

import gegi_candidate_latent_integral as integral
import gegi_candidate_storage as candidates
import gegi_physical_history_native as bridge
import gegi_saved_conditional_response as saved_response
import scenario_workflow as W

KIND = 'gegi_full_context_latent_integral_v1'
MEASUREMENT_KIND = 'gegi_all_pre_codes_conditional_adc_target_v1'
SCOPE = ('Observed full-context numerator conditional on all strictly pre-signal codes at the original trigger alignment. '
         'The original physical proposal, weights, component allocations and N are retained. '
         'This target is separate from the old two-pre-code integral. No selector normalizer, source search or convergence claim.')


def _source_hashes():
    paths = [Path(__file__), Path(integral.__file__), Path(candidates.__file__), Path(bridge.__file__),
        Path(bridge.storage.__file__), Path(bridge.pulse.__file__), Path(bridge.digital.__file__), Path(W.__file__),
        Path(saved_response.__file__),
        Path(candidates.stream.__file__), W.ROOT/'tools/gegi_conditional_adc_context.py',
        W.ROOT/'tools/gegi_candidate_adc_window.py', W.ROOT/'tools/gegi_adc_measurement_kernel.py']
    return {path.resolve().relative_to(W.ROOT).as_posix(): W.sha(path) for path in paths}


def _check_bindings(bindings, sources):
    for item in bindings:
        bridge.selection._bound(item)
    for ref, digest in sources.items():
        W.require(W.sha(W.safe_path(W.ROOT, ref)) == digest, 'Full-context producer changed: '+ref)


def prepare(output, prefix, archive, trigger_id, reuse_scores=None):
    """Read an existing completed prefix and write only new full-window means."""
    output = Path(output).resolve(); archive = Path(archive).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local' and
        all(not (output/name).exists() for name in ('prepared.json', 'observed-context.npz',
            'signal-means.npz', 'score-progress.json', 'score.json')),
        'Keep existing evidence; full-context preparation requires new output files.')
    W.require(type(trigger_id) is int and trigger_id > 0, 'Select one original positive integer trigger ID.')
    prefix, plan = integral.checked(prefix); complete = integral.checked_complete(prefix, plan)
    inputs = [bridge.binding(prefix/name) for name in ('plan.json', 'native-complete.json',
        'native.sqlite', 'native-ready.json', 'signal-means.npz')]+[bridge.binding(archive)]
    sources = _source_hashes()
    observed = plan['observation']
    W.require(trigger_id == plan['original_trigger_id'] == observed['original_trigger_id'],
              'The full context must extend the same original observed trigger.')
    with closing(candidates._open_readonly(archive)) as db:
        identity = db.execute('SELECT adc_sha256,record_sha256 FROM triggers WHERE trigger_id=?', (trigger_id,)).fetchone()
    W.require(identity is not None and tuple(identity) == (
        observed['bindings']['original_archive_adc_sha256'], observed['bindings']['original_archive_record_sha256']),
        'Original archive ADC or scalar/context record identity changed.')
    record = candidates.load_candidate(archive, trigger_id)
    W.require(record['decision'] == 'candidate', 'The selected original trigger must retain its actual ADC context.')
    context = record['context']; codes = np.asarray(context['adc_codes'])
    W.require(candidates.stream.replay_readout_context(context) == record['readout'],
              'The original full context must reproduce its exact saved readout.')
    times = (np.arange(context['first_sample_index'], context['stop_sample_index'])*context['sample_period_ns']+
             context['adc_phase_ns']-record['trigger_time_ns'])
    # This loader validates saved arrays/bindings without importing SciPy.
    import gegi_candidate_adc_window as old_window
    old = old_window.load_observation(bridge.selection._bound(observed['document']),
        adc_windows=bridge.selection._bound(observed['codes_file']),
        plan=bridge.selection._bound(observed['bindings']['plan']))
    W.require(old['bindings'] == observed['bindings'] and old['times_ns'].tolist() == plan['sample_time_from_trigger_ns'],
              'The original short-window observation or clock changed.')
    crop = []
    for value in plan['sample_time_from_trigger_ns']:
        matches = np.flatnonzero(times == value)
        W.require(len(matches) == 1, 'Every original short-window time must occur exactly in the full context.')
        crop.append(int(matches[0]))
    W.require(np.array_equal(codes[:, crop], old['codes']), 'Full-context ADC crop differs from the original observed codes.')
    pre = np.flatnonzero(times < plan['onset_support_ns'][0])
    W.require(len(pre) >= 2 and not np.any((codes[:, pre] == bridge.digital._ADC_MIN) |
        (codes[:, pre] == bridge.digital._ADC_MAX)), 'Condition on at least two original nonrail pre-signal frames.')
    ready = W.read(prefix/'native-ready.json')
    W.require(ready['new_field_solve'] is False and ready['channels'] == plan['native_channels'] and
              [row['id'] for row in ready['channels']] == list(bridge.digital.CONTACT_IDS),
              'Keep the original all34 native response and channel identities.')
    store = object.__new__(bridge.storage.Store)
    store.path = prefix/'native.sqlite'; store.db = candidates._open_readonly(store.path)
    means = {}; rows = []; started = time.perf_counter()
    try:
        with np.load(prefix/'signal-means.npz', allow_pickle=False) as old_means:
            expected = {str(i) for i, row in enumerate(complete['records']) if row['native_qualified']}
            W.require(set(old_means.files) == expected, 'Keep every original qualified short-window mean.')
            W.require(list(store.keys()) == [(i, 0) for i, history in enumerate(plan['histories']) if history['native_requestable']],
                      'The saved native store must retain every original requested ordinal, including failures.')
            for ordinal, (history, native_record) in enumerate(zip(plan['histories'], complete['records'], strict=True)):
                row = {'ordinal': ordinal, 'history_id': history['history_id'],
                       'native_qualified': native_record['native_qualified']}
                if history['native_requestable']:
                    saved, signals = store.read(ordinal, 0, with_signals=True)
                    digest = bridge.storage.sha(bridge.storage.encoded(bridge.injection_group(history, ordinal)))
                    W.require(digest == native_record['input_sha256'] == saved['input_event_sha256'],
                              'Saved native input identity differs from the unchanged physical history.')
                    row['native_input_sha256'] = digest
                    if native_record['native_qualified']:
                        W.require(bridge.digital.terminal_contacts_complete(saved) and signals is not None and
                                  set(signals) == set(bridge.digital.CONTACT_IDS),
                                  'A qualified saved response must retain all34 native electrode signals.')
                        native = bridge.pulse.prepare_native(signals, ready['channels'], terminal_complete=True)
                        relative = times-history['onset_ns']; active = relative >= 0.
                        signal = np.zeros(codes.shape)
                        signal[:, active] = bridge.pulse._sample_pulse(native, relative[active])
                        original = old_means[str(ordinal)]; cropped = signal[:, crop]
                        W.require(np.isfinite(signal).all() and np.all(signal[:, pre] == 0.) and
                            np.array_equal(cropped, original) and
                            bridge.storage.sha(np.asarray(cropped, dtype='<f8', order='C')) ==
                            bridge.storage.sha(np.asarray(original, dtype='<f8', order='C')),
                            'The full mean must retain every original short-window mean byte and exactly zero pre-signal input.')
                        means[str(ordinal)] = signal
                        row.update(full_mean_sha256=bridge.storage.sha(np.asarray(signal, dtype='<f8', order='C')),
                            original_mean_sha256=bridge.storage.sha(np.asarray(original, dtype='<f8', order='C')),
                            signed_native_waveforms_sha256=bridge.storage.sha(bridge.storage.encoded(signals)),
                            original_mean_crop_exact=True)
                rows.append(row)
    finally:
        store.close()
    W.require(set(means) == {str(i) for i, row in enumerate(complete['records']) if row['native_qualified']},
              'Keep every qualified full mean and no fabricated physical-zero waveform.')
    _check_bindings(inputs, sources)
    output.mkdir(parents=True, exist_ok=True)
    with (output/'observed-context.npz').open('xb') as stream:
        np.savez_compressed(stream, codes=codes, times_ns=times)
    with (output/'signal-means.npz').open('xb') as stream:
        np.savez_compressed(stream, **means)
    prepared = {'kind': KIND, 'prefix_ref': prefix.relative_to(W.ROOT).as_posix(),
        'input_bindings': inputs, 'source_sha256': sources,
        'original_archive': bridge.binding(archive),
        'artifacts': {name: W.sha(output/name) for name in ('observed-context.npz', 'signal-means.npz')},
        'original_trigger_id': trigger_id, 'original_histories_sha256': bridge.storage.sha(bridge.storage.encoded(plan['histories'])),
        'original_strata_sha256': bridge.storage.sha(bridge.storage.encoded(plan['strata'])),
        'native_response_identity': complete['native_response_identity'], 'rows': rows,
        'original_crop_indices': crop, 'sample_time_from_trigger_ns': times.tolist(),
        'onset_support_ns': plan['onset_support_ns'], 'measurement_contract': {'kind': MEASUREMENT_KIND,
            'pre_signal_indices': pre.tolist(), 'conditioned_codes': int(34*len(pre)),
            'predicted_codes': int(codes.size-34*len(pre)), 'full_shape': list(codes.shape),
            'rule': 'All strictly pre-signal ADC codes condition the same flat two-pole state measure; all later context codes are predicted.',
            'separate_from_old_two_pre_code_target': True},
        'preparation_elapsed_seconds': time.perf_counter()-started,
        'native_started': False, 'scope': SCOPE}
    if reuse_scores:
        target = {'codes': codes, 'times_ns': times, 'archive': bridge.binding(archive),
            **{key: prepared[key] for key in ('original_trigger_id', 'onset_support_ns',
                'measurement_contract', 'native_response_identity', 'source_sha256')}}
        reuse = saved_response.declare(reuse_scores, target)
        prepared['reuse_conditional_responses'] = reuse
        for source in reuse['sources']:
            for role in ('score', 'prepared', 'observed', 'means'):
                if source[role] not in prepared['input_bindings']:
                    prepared['input_bindings'].append(source[role])
    integral.write_new(output/'prepared.json', prepared)
    return prepared


def checked(output):
    """Resolve original inputs and the distinct prepared target without copies."""
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local', 'Use a project-local full-context output.')
    prepared = W.read(output/'prepared.json')
    W.require(prepared['kind'] == KIND and prepared['measurement_contract']['kind'] == MEASUREMENT_KIND,
              'Use the distinct all-pre-code full-context measurement target.')
    _check_bindings(prepared['input_bindings'], prepared['source_sha256'])
    W.require(all(W.sha(output/name) == digest for name, digest in prepared['artifacts'].items()),
              'Prepared full-context arrays changed.')
    prefix, plan = integral.checked(W.safe_path(W.ROOT, prepared['prefix_ref']))
    complete = integral.checked_complete(prefix, plan)
    W.require(prepared['original_histories_sha256'] == bridge.storage.sha(bridge.storage.encoded(plan['histories'])) and
        prepared['original_strata_sha256'] == bridge.storage.sha(bridge.storage.encoded(plan['strata'])) and
        prepared['native_response_identity'] == complete['native_response_identity'],
        'Original history weights, component allocations, census or native response identity changed.')
    return output, prepared, prefix, plan, complete


def _checked_rows(rows, plan, complete):
    W.require(len(rows) <= len(plan['histories']), 'Retained full-context score contains extra rows.')
    for ordinal, row in enumerate(rows):
        history = plan['histories'][ordinal]
        names = ('history_id', 'ordinal', 'stratum_id', 'draw_index', 'incident_keV', 'branch',
                 'sampled_component_index', 'component_draw_index', 'allocation_importance_factor',
                 'log_allocation_importance_factor', 'log_importance_weight_before_draw_average', 'physical_unknown')
        W.require(all(row.get(name) == history.get(name) for name in names) and
            row['native_status'] == complete['records'][ordinal]['status'] and
            (row['response'] is None or row['response']['kind'] == 'gegi_conditional_two_pole_adc_context_v1'),
            'Retained score rows changed original identity/weight/allocation or use the old ADC target.')


def score(output):
    """Resume original rows under the new conditional context, using SciPy only here."""
    output, prepared, prefix, plan, complete = checked(output)
    basis = {'prepared_sha256': W.sha(output/'prepared.json'), 'measurement_kind': MEASUREMENT_KIND,
             'source_sha256': prepared['source_sha256']}
    if (output/'score.json').exists():
        result = W.read(output/'score.json')
        W.require(result['kind'] == KIND and result['bindings'] == basis, 'Existing score uses different prepared inputs or ADC target.')
        _checked_rows(result['rows'], plan, complete)
        W.require(result['summary'] == integral.summarize_rows(plan, result['rows']),
                  'Completed full-context summary differs from its retained rows in the scoring environment.')
        return result
    from gegi_conditional_adc_context import ConditionalContext
    with np.load(output/'observed-context.npz', allow_pickle=False) as observed:
        W.require(observed['times_ns'].tolist() == prepared['sample_time_from_trigger_ns'] and
            list(observed['codes'].shape) == prepared['measurement_contract']['full_shape'], 'Prepared full-context clock or code shape changed.')
        window = ConditionalContext(observed['codes'], observed['times_ns'], onset_support_ns=prepared['onset_support_ns'])
        reuse = prepared.get('reuse_conditional_responses',
                             {'kind': saved_response.KIND, 'sources': [], 'scope': saved_response.SCOPE})
        archive = prepared['original_archive'] if reuse['sources'] else None
        target = {'codes': observed['codes'], 'times_ns': observed['times_ns'], 'archive': archive,
            **{key: prepared[key] for key in ('original_trigger_id', 'onset_support_ns',
                'measurement_contract', 'native_response_identity', 'source_sha256')}}
        scorer = saved_response.SavedConditionalResponses(window, reuse, target)
    W.require(window.pre.tolist() == prepared['measurement_contract']['pre_signal_indices'], 'All original pre codes must condition the new target.')
    previous = W.read(output/'score-progress.json') if (output/'score-progress.json').exists() else {
        'bindings': basis, 'rows': [], 'rows_sha256': bridge.storage.sha(bridge.storage.encoded([]))}
    W.require(previous['bindings'] == basis and previous['rows_sha256'] == bridge.storage.sha(bridge.storage.encoded(previous['rows'])),
              'Retained full-context progress belongs to different inputs, source or rows.')
    rows = previous['rows']; _checked_rows(rows, plan, complete); started = time.perf_counter()
    try:
        with np.load(output/'signal-means.npz', allow_pickle=False) as means:
            expected = {str(i) for i, row in enumerate(complete['records']) if row['native_qualified']}
            W.require(set(means.files) == expected, 'Every qualified full-context mean must remain available.')
            for ordinal in range(len(rows), len(plan['histories'])):
                record = complete['records'][ordinal]
                scorer.begin_row()
                row = integral.score_history(plan['histories'][ordinal], record,
                    means[str(ordinal)] if record['native_qualified'] else None, scorer)
                if scorer.last_reuse is not None:
                    row['conditional_response_reuse'] = scorer.last_reuse
                rows.append(row)
                W.write(output/'score-progress.json', {'bindings': basis, 'rows': rows,
                    'rows_sha256': bridge.storage.sha(bridge.storage.encoded(rows)),
                    'conditional_response_reuse': scorer.receipt(rows)})
        result = {'kind': KIND, 'status': 'completed_with_unknown_contributions' if any(row['has_unknown'] for row in rows)
            else 'completed_known_conditional_numerator', 'bindings': basis,
            'measurement_contract': prepared['measurement_contract'], 'rows': rows,
            'summary': integral.summarize_rows(plan, rows), 'source_mm': plan['source_mm'],
            'source_choice': plan['source_choice'], 'current_score_elapsed_seconds': time.perf_counter()-started,
            'conditional_response_reuse': scorer.receipt(rows),
            'native_started': False, 'scope': SCOPE}
        integral.write_new(output/'score.json', result)
        return result
    except BaseException as error:
        with (output/'score-failures.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'type': type(error).__name__, 'error': str(error), 'completed_rows': len(rows)})+'\n')
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'score'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--prefix', type=Path); parser.add_argument('--archive', type=Path)
    parser.add_argument('--trigger-id', type=int)
    parser.add_argument('--reuse-score', type=Path, action='append',
                        help='Bind a completed full-context score for exact-target/mean ADC response reuse; repeat for more sources.')
    args = parser.parse_args()
    if args.stage == 'prepare':
        W.require(args.prefix is not None and args.archive is not None and args.trigger_id is not None,
                  'Preparation needs the existing prefix, original candidate archive and trigger ID.')
        result = prepare(args.output, args.prefix, args.archive, args.trigger_id, reuse_scores=args.reuse_score)
    else:
        result = score(args.output)
    summary = result.get('summary', {})
    print(json.dumps({'stage': args.stage, 'status': result.get('status', 'prepared'),
        'artifact': bridge.binding(args.output/('prepared.json' if args.stage == 'prepare' else 'score.json')),
        'rows': len(result['rows']), 'native_started': False,
        'summary': {name: summary[name] for name in ('log_known_mc_numerator',
            'known_mc_relative_standard_error', 'unknown_rows', 'unknown_bound_unavailable_rows') if name in summary}}, allow_nan=False))


if __name__ == '__main__':
    main()
