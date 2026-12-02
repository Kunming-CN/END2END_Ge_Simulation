"""Conditional-selection interface, original selector path and trial denominators."""
import copy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import gegi_adc_selection_response as response
from test_gegi_digital_readout import CHANNELS
from test_gegi_pulse_stream import pulse, prepare

CHANNEL_GEOMETRY = [{**row, 'family': 'X' if row['id'] <= 17 else 'Y', 'guard': row['id'] in (17, 34),
                     'strip_center_mm': 5.*((row['id']-1) % 17)} for row in CHANNELS]


def trials(n=2, phases=(.7,)):
    return [{'trial_id': f'trial-{i}', 'noise_seed': 2026120200+i, 'adc_phase_ns': phases[i % len(phases)]}
            for i in range(n)]


def component(cid, pair, energy, onset=8117.3):
    return {'component_id': cid, 'native': prepare(pulse(pair, energy)), 'onset_ns': onset, 'scale': 1.}


def evaluate(components, declared=None, **settings):
    return response.evaluate_history(history_id='synthetic-interface', components=components, channels=CHANNEL_GEOMETRY,
        trials=trials() if declared is None else declared, live_time_ns=settings.pop('live_time_ns', 16000.),
        electronics_initial_state=response.QUIET_START, **settings)


class ConditionalSelectionTests(unittest.TestCase):
    def test_original_streaming_card_and_candidate_selector_are_the_executed_path(self):
        components = [component('a', (3, 24), 180.), component('b', (11, 26), 420.)]
        with patch.object(response.streaming, 'StreamingReadout', wraps=response.streaming.StreamingReadout) as reader, \
                patch.object(response.dual, '_trigger_card', wraps=response.dual._trigger_card) as card, \
                patch.object(response.storage, 'candidate_decision', wraps=response.storage.candidate_decision) as selector:
            result = evaluate(components, trials(1))
        self.assertEqual(reader.call_count, 1)
        row = result['trials'][0]
        self.assertEqual(row['execution_status'], 'completed')
        self.assertTrue(row['retained_at_least_one'])
        self.assertEqual(selector.call_count, row['observed_trigger_count'])
        self.assertEqual(card.call_count, row['observed_trigger_count'])
        self.assertEqual(row['observed_trigger_count'], row['readout_statistics']['coincident_rises'])
        trigger = row['triggers'][0]
        self.assertEqual(trigger['reason'], 'multistrip_imaging_candidate')
        self.assertEqual(len(trigger['readout']['channels']), 34)
        self.assertEqual(len(trigger['card']['two_strip_pairings']['pairings']), 2)
        self.assertEqual(card.call_args.kwargs['geometry'], CHANNEL_GEOMETRY)
        self.assertEqual(row['localization_qualification'], 'not_evaluated')
        self.assertEqual(result['by_adc_phase'][0]['conditional_retention_fraction'], 1.)
        self.assertLess(result['by_adc_phase'][0]['wilson95_noise_interval'][0], 1.)
        json.dumps(result, allow_nan=False)

    def test_clean_single_pair_rejection_and_zero_count_interval_keep_all_trials(self):
        result = evaluate([component('single', (3, 24), 240.)], trials(3))
        self.assertEqual([r['trial_id'] for r in result['trials']], [r['trial_id'] for r in trials(3)])
        self.assertEqual(result['summary']['declared_trials'], 3)
        self.assertEqual(result['summary']['retained_trials'], 0)
        self.assertEqual(result['summary']['trigger_decision_reason_counts'], {'qualified_single_strip_pair': 3})
        phase = result['by_adc_phase'][0]
        self.assertEqual(phase['conditional_retention_fraction'], 0.)
        self.assertGreater(phase['wilson95_noise_interval'][1], 0.)
        self.assertLessEqual(phase['wilson95_noise_interval'][0], 1e-15)

    def test_no_trigger_is_a_known_zero_and_multiple_triggers_are_all_retained(self):
        quiet = evaluate([], trials(2))
        self.assertEqual(quiet['summary']['no_trigger_trials'], 2)
        self.assertEqual(quiet['summary']['unknown_retention_trials'], 0)
        self.assertTrue(all(r['retained_at_least_one'] is False for r in quiet['trials']))
        components = [component('a', (3, 24), 180.), component('b', (11, 26), 420.),
                      component('c', (3, 24), 180., 14117.3), component('d', (11, 26), 420., 14117.3)]
        multiple = evaluate(components, trials(1), live_time_ns=24000.)
        row = multiple['trials'][0]
        self.assertEqual(row['trigger_outcome'], 'multiple_triggers')
        self.assertEqual(row['observed_trigger_count'], 2)
        self.assertEqual([t['trigger_id'] for t in row['triggers']], [1, 2])
        self.assertEqual(row['observed_retained_count'], 2)

    def test_normal_edge_mask_keeps_known_rejection_separate_from_quality_unknown(self):
        result = evaluate([component('edge', (3, 24), 240., 117.3)], trials(1), live_time_ns=6000.)
        row = result['trials'][0]
        self.assertEqual(row['triggers'][0]['reason'], 'unknown_native_history')
        self.assertTrue(row['unknown_quality'])
        self.assertIs(row['retained_at_least_one'], False)
        self.assertEqual(result['summary']['unknown_retention_trials'], 0)
        self.assertEqual(result['normal_edge_mask']['PRE_ns'], 6000)
        self.assertEqual(result['normal_edge_mask']['POST_ns'], 4000)

    def test_uncertain_candidate_is_known_retention_without_localization_qualification(self):
        original = response.dual._trigger_card
        def uncertain(*args, **kwargs):
            card = original(*args, **kwargs)
            card['x_collecting_strips'] = None
            return card
        with patch.object(response.dual, '_trigger_card', side_effect=uncertain):
            result = evaluate([component('single', (3, 24), 240.)], trials(1))
        row = result['trials'][0]
        self.assertEqual(row['triggers'][0]['reason'], 'uncertain_strip_census')
        self.assertIs(row['retained_at_least_one'], True)
        self.assertTrue(row['unknown_quality'])
        self.assertEqual(result['summary']['unknown_retention_trials'], 0)

    def test_trial_failure_keeps_original_denominator_and_unknown_bounds(self):
        original = response.streaming.StreamingReadout
        def reader(**settings):
            if settings['noise_seed'] == trials(2)[1]['noise_seed']:
                raise RuntimeError('Retained synthetic interface failure')
            return original(**settings)
        with patch.object(response.streaming, 'StreamingReadout', side_effect=reader):
            result = evaluate([], trials(3))
        self.assertEqual(result['summary']['declared_trials'], 3)
        self.assertEqual(len(result['trials']), 3)
        self.assertEqual(result['summary']['completed_trials'], 2)
        self.assertEqual(result['summary']['unknown_retention_trials'], 1)
        self.assertEqual(result['summary']['conditional_retention_fraction_bounds'], [0., 1/3])
        self.assertIsNone(result['summary']['conditional_retention_fraction'])
        self.assertIsNone(result['by_adc_phase'][0]['wilson95_noise_interval'])
        self.assertEqual(result['trials'][1]['error']['message'], 'Retained synthetic interface failure')

    def test_fixed_phase_intervals_are_separate_and_reused_seeds_disable_interval(self):
        result = evaluate([], trials(4, (.7, 13.1)))
        self.assertNotIn('wilson95_noise_interval', result['summary'])
        self.assertEqual([p['declared_trials'] for p in result['by_adc_phase']], [2, 2])
        repeated = trials(2); repeated[1]['noise_seed'] = repeated[0]['noise_seed']
        result = evaluate([], repeated)
        self.assertEqual(result['summary']['declared_trials'], 2)
        self.assertIsNone(result['by_adc_phase'][0]['wilson95_noise_interval'])

    def test_failure_after_callbacks_preserves_partial_trigger_ledger(self):
        class FailedAfterReadout(response.streaming.StreamingReadout):
            def finalize(self, live_time_ns):
                super().finalize(live_time_ns)
                raise RuntimeError('Synthetic failure after original callbacks')
        components = [component('a', (3, 24), 180.), component('b', (11, 26), 420.)]
        with patch.object(response.streaming, 'StreamingReadout', FailedAfterReadout):
            result = evaluate(components, trials(1))
        row = result['trials'][0]
        self.assertEqual(row['execution_status'], 'failed')
        self.assertEqual(row['observed_retained_count'], 1)
        self.assertEqual(len(row['triggers']), 1)
        self.assertIsNone(row['retained_at_least_one'])
        self.assertEqual(result['summary']['declared_trials'], 1)
        self.assertEqual(result['summary']['unknown_retention_trials'], 1)

    def test_missing_history_preserves_all_declared_trials_as_unknown(self):
        result = evaluate([], trials(2), input_error={'type': 'ValueError', 'message': 'Original native unavailable'})
        self.assertEqual(result['summary']['unknown_retention_trials'], 2)
        self.assertEqual(result['summary']['conditional_retention_fraction_bounds'], [0., 1.])
        self.assertTrue(all(r['execution_status'] == 'unknown_input_history' for r in result['trials']))

    def test_invalid_ids_or_nonquiet_initial_state_are_not_silently_reinterpreted(self):
        duplicate = trials(2); duplicate[1]['trial_id'] = duplicate[0]['trial_id']
        with self.assertRaisesRegex(ValueError, 'IDs must be unique'): evaluate([], duplicate)
        with self.assertRaisesRegex(ValueError, 'quiet_zero_at_t0'):
            response.evaluate_history(history_id='bad', components=[], channels=CHANNEL_GEOMETRY, trials=trials(1),
                                      live_time_ns=16000., electronics_initial_state='unspecified')


class HistoryInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=response.W.ROOT / '.local'); self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name); self.store = self.root/'native.sqlite'; self.store.write_bytes(b'synthetic bound store')
        self.ready = self.root/'native-ready.json'; response.W.write(self.ready, {'channels': CHANNEL_GEOMETRY, 'source_code_sha256': {'producer': 'a'*64}})
        self.complete = self.root/'native-complete.json'
        self.record = {'event_id': 0, 'qualified': True, 'status': 'completed', 'input_sha256': '1'*64}
        self.saved = {'event_id': 0, 'group_id': 0, 'status': 'completed', 'input_event_sha256': '1'*64,
                      'steps': [{'endpoints': [{'status': 'contact', 'contact_ids': [3], 'step_limit_reached': False},
                                               {'status': 'contact', 'contact_ids': [24], 'step_limit_reached': False}]}]}
        self.document = {'kind': response.INPUT_KIND, 'history_id': 'bound-synthetic-input',
                         'electronics_initial_state': response.QUIET_START, 'live_time_ns': 16000.,
                         'components': [{'component_id': 'original-0', 'event_id': 0, 'group_id': 0,
                                         'onset_ns': 8117.3, 'scale': .48}]}
        self.refresh()

    def binding(self, path):
        return {'ref': path.relative_to(response.W.ROOT).as_posix(), 'sha256': response.W.sha(path)}

    def refresh(self):
        response.W.write(self.complete, {'records': [self.record], 'native_response_identity': {'kind': 'synthetic'},
            'artifacts': {self.store.name: response.W.sha(self.store), self.ready.name: response.W.sha(self.ready)}})
        self.document.update(native_store=self.binding(self.store), native_ready=self.binding(self.ready),
                             native_complete=self.binding(self.complete))

    def patched_store(self):
        self.reader = patch.object(response.native_store.Store, 'read', return_value=(self.saved, pulse((3,24),500.)))
        self.connection = patch.object(response.storage, '_open_readonly')
        self.reader.start(); self.connection.start(); self.addCleanup(self.reader.stop); self.addCleanup(self.connection.stop)

    def test_loader_uses_bound_completion_and_checked_terminal_evidence(self):
        self.patched_store()
        with patch.object(response.pulse, 'prepare_native', wraps=response.pulse.prepare_native) as prepared:
            components, channels, provenance = response.load_history(self.document)
        self.assertEqual(components[0]['component_id'], 'original-0')
        self.assertEqual(components[0]['native_input_event_sha256'], '1'*64)
        self.assertEqual(components[0]['scale'], .48)
        self.assertEqual(channels, CHANNEL_GEOMETRY)
        self.assertIs(prepared.call_args.kwargs['terminal_complete'], True)
        self.assertEqual(provenance['native_complete'], self.document['native_complete'])

    def test_rehashed_unqualified_or_mismatched_completion_cannot_prepare_a_pulse(self):
        self.patched_store()
        for change in ('qualification', 'input_identity', 'endpoints'):
            self.record.update(qualified=True, input_sha256='1'*64)
            self.saved['steps'][0]['endpoints'][0]['status'] = 'contact'
            if change == 'qualification': self.record['qualified'] = False
            elif change == 'input_identity': self.record['input_sha256'] = '2'*64
            else: self.saved['steps'][0]['endpoints'][0]['status'] = 'step_limit'
            self.refresh()
            with self.subTest(change=change), patch.object(response.pulse, 'prepare_native') as prepared:
                with self.assertRaises(ValueError): response.load_history(self.document)
                prepared.assert_not_called()

    def test_cli_input_failure_writes_all_unknown_trials_without_constructing_readout(self):
        self.patched_store(); self.record['qualified'] = False; self.refresh()
        input_path = self.root/'history.json'; trial_path = self.root/'trials.json'; output = self.root/'result.json'
        response.W.write(input_path, self.document); response.W.write(trial_path, trials(2))
        printed = io.StringIO()
        with patch.object(response.streaming, 'StreamingReadout') as readout, \
                patch.object(sys, 'argv', ['selection', '--input', str(input_path), '--trials', str(trial_path), '--output', str(output)]), \
                redirect_stdout(printed), self.assertRaises(SystemExit) as stopped:
            response.main()
        readout.assert_not_called()
        self.assertEqual(stopped.exception.code, 2)
        summary = json.loads(printed.getvalue())
        result = response.W.read(output)
        self.assertEqual(summary['status'], 'completed_with_unknown_trials')
        self.assertEqual(result['summary']['declared_trials'], 2)
        self.assertEqual(result['summary']['unknown_retention_trials'], 2)
        self.assertEqual(result['summary']['conditional_retention_fraction_bounds'], [0., 1.])
        self.assertEqual([r['trial_id'] for r in result['trials']], [r['trial_id'] for r in trials(2)])
        self.assertEqual(result['input_provenance']['declared_input']['components'], self.document['components'])


if __name__ == '__main__':
    unittest.main()
