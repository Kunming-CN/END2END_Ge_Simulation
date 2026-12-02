"""Physical-weight bookkeeping and normal ADC batch interfaces; no native work."""
import copy
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import gegi_physical_adc_response as response
from test_gegi_adc_selection_response import CHANNEL_GEOMETRY
from test_gegi_pulse_stream import pulse, prepare


def row(hid, branch, weight, *, available=True, estimate=.5, bounds=None, unknown=0.):
    return {'history_id': hid, 'branch': branch, 'per_emitted_photon_weight': weight,
            'proposal_weight': 16*weight, 'per_emitted_photon_unknown_weight': unknown,
            'unresolved_proposal_weight': 16*unknown, 'response_available': available,
            'selected_mass': None if not available else {'estimate': estimate, 'bounds': bounds or [estimate, estimate]}}


class PhysicalWeightTests(unittest.TestCase):
    def test_raw_physical_weights_are_not_divided_again_and_allknown_algebra_matches(self):
        rows = [row('a', 'absorption', .02, estimate=.5), row('e', 'escape', .06, estimate=.75)]
        result = response.physical_mixture(rows, {'a': math.log(.2), 'e': math.log(.4)}, observation_selected=True)
        self.assertAlmostEqual(result['raw_physical_weight_sum'], .08)
        self.assertAlmostEqual(math.exp(result['known_selected_numerator_log_contribution']), .028)
        self.assertAlmostEqual(result['denominator_MC_estimate'], .055)
        self.assertAlmostEqual(math.exp(result['conditional_selected_log_probability']), .028/.055)
        self.assertLess(result['all_known_normalized_weight_algebra']['absolute_difference'], 1e-12)
        audit = response._weight_audit(rows, 16)
        self.assertEqual(audit['proposal_count'], 16)
        self.assertEqual(audit['history_records'], 2)
        self.assertAlmostEqual(audit['sum_per_emitted_photon_weight'], .08)
        changed = copy.deepcopy(rows); changed[0]['per_emitted_photon_weight'] /= 16
        with self.assertRaisesRegex(ValueError, 'proposal weight/N'): response._weight_audit(changed, 16)

    def test_unavailable_native_weight_stays_missing_without_available_support_renormalization(self):
        rows = [row('a', 'absorption', .02), row('e', 'escape', .06, estimate=.75), row('missing', 'escape', .03, available=False)]
        result = response.physical_mixture(rows, {'a': math.log(.2), 'e': math.log(.4)}, observation_selected=True)
        self.assertAlmostEqual(math.exp(result['known_selected_numerator_log_contribution']), .028)
        self.assertAlmostEqual(math.exp(result['selected_numerator_log_bounds']['upper']), .058)
        self.assertEqual(result['unknown_native_or_response_weight'], .03)
        self.assertAlmostEqual(result['denominator_unknown_trial_or_history_identification_bounds'][0], .055)
        self.assertAlmostEqual(result['denominator_unknown_trial_or_history_identification_bounds'][1], .085)
        self.assertIsNone(result['denominator_MC_estimate'])
        self.assertIsNone(result['conditional_selected_log_probability'])
        self.assertIsNone(result['all_known_normalized_weight_algebra'])

    def test_physical_exit_bound_is_added_once_and_is_not_an_extra_emitted_photon(self):
        rows = [row('a', 'absorption', .02), row('unknown-exit', 'escape', 0., available=False, unknown=.0075)]
        result = response.physical_mixture(rows, {'a': math.log(.2)}, observation_selected=True)
        self.assertEqual(result['unknown_physical_exit_weight_upper'], .0075)
        self.assertAlmostEqual(math.exp(result['selected_numerator_log_bounds']['upper']), .004+.0075)
        self.assertEqual(result['conditional_status'], 'unknown_positive_missing_weight')
        self.assertEqual(result['unknown_native_or_response_weight'], 0.)

    def test_partial_selection_failure_retains_known_adc_numerator_and_precise_trial_bounds(self):
        rows = [row('a', 'absorption', .02, estimate=None, bounds=[.25, .75]), row('e', 'escape', .06, estimate=.5)]
        result = response.physical_mixture(rows, {'a': math.log(.2), 'e': math.log(.4)}, observation_selected=True)
        self.assertAlmostEqual(math.exp(result['known_selected_numerator_log_contribution']), .028)
        self.assertEqual(result['missing_numerator_weight_upper_bound'], 0.)
        self.assertEqual(result['unknown_selection_weight'], .02)
        self.assertAlmostEqual(result['denominator_unknown_trial_or_history_identification_bounds'][0], .035)
        self.assertAlmostEqual(result['denominator_unknown_trial_or_history_identification_bounds'][1], .045)
        self.assertIsNone(result['conditional_selected_log_probability'])

    def test_observed_rejection_zeroes_only_selected_numerator_not_raw_diagnostics(self):
        rows = [row('a', 'absorption', .02)]
        result = response.physical_mixture(rows, {'a': math.log(.2)}, observation_selected=False)
        self.assertAlmostEqual(math.exp(result['known_raw_log_probability_contribution']), .004)
        self.assertIsNone(result['known_selected_numerator_log_contribution'])
        self.assertEqual(result['selected_numerator_log_bounds'], {'lower': None, 'upper': None, 'null_means_zero_mass': True})
        self.assertEqual(result['conditional_status'], 'zero_by_observed_selection')

    def test_capture_choice_precedes_native_availability_and_never_chooses_next_success(self):
        rows = [row('zero', 'absorption', 0.), row('missing-first', 'absorption', .02, available=False),
                row('available-later', 'absorption', .03), row('escape', 'escape', .04)]
        targets = response.capture_targets(rows)
        self.assertEqual([r['history_id'] for r in targets], ['missing-first', 'escape'])
        self.assertEqual(targets[0]['trial_id'], 'missing-first:noise-0')


class PhysicalBatchTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=response.W.ROOT/'.local'); self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name); self.bound = self.root/'native-fixture.txt'; self.bound.write_text('synthetic native binding')
        self.rows = []
        for i, (hid, branch, weight, available) in enumerate((('a0', 'absorption', .01, True),
                ('e0', 'escape', .02, True), ('a1-missing', 'absorption', .03, False))):
            r = row(hid, branch, weight, available=available)
            r.update(sobol_row_index=i, status='available' if available else 'unknown_native',
                measure_status='weighted_known_history', native_event_ordinal=i, native_failure=None if available else {'status': 'step_limit'})
            self.rows.append(r)
        physical = [{**{k:r[k] for k in ('history_id', 'sobol_row_index', 'branch', *response.WEIGHTS)},
                     'status': r['measure_status']} for r in self.rows]
        self.measure = self.root/'physical-histories.json'
        response.W.write(self.measure, {'kind': response.MEASURE_KIND, 'proposal_count': 16, 'histories': physical,
            'line_census': {'proposal_rows': 16}, 'weight_summary': {'unknown_upper': 0.}})
        self.plan = self.root/'plan.json'; self.loaded = {}
        for ordinal,r in enumerate(self.rows):
            if r['status'] != 'available':
                r.update(history=None, trials=None); continue
            document = {'kind': response.selection.INPUT_KIND, 'history_id': r['history_id'],
                'electronics_initial_state': response.selection.QUIET_START, 'live_time_ns': 16000.,
                'native_store': self.binding(self.bound), 'native_ready': self.binding(self.bound), 'native_complete': self.binding(self.bound),
                'components': [{'component_id': 'combined', 'event_id': ordinal, 'group_id': 0, 'onset_ns': 8117.3, 'scale': 1.}]}
            history = self.root/(r['history_id']+'.history.json'); response.W.write(history, document)
            trials = self.root/(r['history_id']+'.trials.json')
            response.W.write(trials, [{'trial_id': r['history_id']+f':noise-{draw}', 'noise_seed': 2026120200+100*ordinal+draw, 'adc_phase_ns': .7} for draw in range(4)])
            r.update(history=self.binding(history), trials=self.binding(trials))
            # First absorption is a clean single-pair rejection; capture must not
            # replace it with a retained history. Escape has a two-pair waveform.
            signals = pulse((3,24), 240. if ordinal == 0 else 180.)
            if ordinal == 1:
                other = pulse((11,26), 420.)
                for cid in signals:
                    signals[cid]['signed_induced_keV'] = [a+b for a,b in zip(signals[cid]['signed_induced_keV'], other[cid]['signed_induced_keV'], strict=True)]
            self.loaded[r['history_id']] = ([{**document['components'][0], 'native': prepare(signals)}], CHANNEL_GEOMETRY, {})
        self.document = {'kind': response.INDEX_KIND, 'proposal_count': 16, 'physical_histories': self.binding(self.measure),
            'adc': {'first_interaction_onset_ns': 8117.3, 'live_time_ns': 16000., 'adc_phase_ns': .7, 'noise_draws': 4}, 'histories': self.rows}
        response.W.write(self.plan, self.document)

    def binding(self, path):
        return {'ref': path.relative_to(response.W.ROOT).as_posix(), 'sha256': response.W.sha(path)}

    def loader(self, document): return self.loaded[document['history_id']]

    def test_batch_preserves_every_weight_and_predeclares_rejected_capture_before_noise(self):
        original = response.selection.evaluate_history
        def checked(**settings):
            declared = response.W.read(self.root/'out/response-index.json')['captures']
            self.assertEqual([r['history_id'] for r in declared], ['a0', 'e0'])
            return original(**settings)
        with patch.object(response.selection, 'load_history', side_effect=self.loader), \
                patch.object(response.selection, 'evaluate_history', side_effect=checked):
            indexed = response.select_batch(self.plan, self.root/'out')
        state = response.W.read(indexed)
        self.assertEqual(len(state['histories']), 3)
        self.assertEqual([r['per_emitted_photon_weight'] for r in state['histories']], [.01, .02, .03])
        self.assertIsNone(state['histories'][2]['selection'])
        self.assertEqual(len(list((self.root/'out').glob('*.selection.json'))), 2)
        self.assertEqual(len(list((self.root/'out').glob('capture-*.npz'))), 2)
        self.assertTrue(all(c['status'] == 'captured_complete' for c in state['captures']))
        first = response.W.read(response.selection._bound(state['histories'][0]['selection']))
        self.assertFalse(first['trials'][0]['retained_at_least_one'])
        self.assertEqual([r['trial_id'] for r in first['trials']], [f'a0:noise-{i}' for i in range(4)])
        self.assertGreater(first['by_adc_phase'][0]['wilson95_noise_interval'][1], 0.)
        with patch.object(response.selection, 'load_history', side_effect=self.loader), \
                patch.object(response.selection, 'evaluate_history', side_effect=AssertionError('Scoring cannot rerun noise')):
            result = response.score_batch(indexed, self.root/'out')
        scored = response.W.read(result['output'])
        self.assertEqual(len(scored['observations']), 2)
        self.assertTrue(all(r['physical_response']['conditional_status'] == 'unknown_positive_missing_weight' for r in scored['observations']))
        self.assertTrue(all(r['physical_response']['unknown_native_or_response_weight'] == .03 for r in scored['observations']))
        self.assertTrue(all(len(r['cross_history']) == 3 for r in scored['observations']))
        self.assertEqual(scored['observations'][0]['physical_response']['selected_numerator_status'], 'zero_by_observed_selection')

    def test_index_cannot_drop_unknown_row_or_redivide_physical_weight(self):
        modified = copy.deepcopy(self.document); modified['histories'] = modified['histories'][:-1]
        response.W.write(self.plan, modified)
        with self.assertRaisesRegex(ValueError, 'complete original'): response.load_index(self.plan)
        modified = copy.deepcopy(self.document); modified['histories'][0]['per_emitted_photon_weight'] /= 16
        response.W.write(self.plan, modified)
        with self.assertRaisesRegex(ValueError, 'raw weight'): response.load_index(self.plan)

    def test_physical_history_cannot_change_native_scale_or_phase(self):
        current = self.rows[0]; document = response.W.read(response.selection._bound(current['history']))
        document['components'][0]['scale'] = .5
        path = self.root/'wrong.history.json'; response.W.write(path, document)
        changed = {**current, 'history': self.binding(path)}
        with self.assertRaisesRegex(ValueError, 'draw00 identity'): response._history_inputs(changed, self.document['adc'])


if __name__ == '__main__':
    unittest.main()
