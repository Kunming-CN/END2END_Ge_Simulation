"""Anchor-specific selection algebra and retained latent/noise stage identities."""
from copy import deepcopy
from contextlib import contextmanager
import math
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

import gegi_full_context_selection_mass as selection
import gegi_conditional_adc_context as context
import gegi_conditional_adc_selector as selector
import gegi_full_context_integral as full
import gegi_physical_history_native as bridge
import test_gegi_full_context_integral as fixture_helpers


def ledger(anchor=31, decision=None, *, start=None, boundary=False):
    triggers = [] if decision is None else [{'trigger_id': 1, 'trigger_start_index': anchor if start is None else start,
        'trigger_time_ns': float(20*(anchor if start is None else start)), 'decision': decision,
        'reason': 'declared_test_outcome', 'context_bounds': [0, 81], 'readout': None, 'card': None}]
    return {'triggers': triggers, 'retained_at_least_one': decision == 'candidate',
        'activity_groups': [[1, 40, True]] if boundary else [],
        'unknown_activity_group_indices': [0] if boundary else [],
        'unknown_reasons': ['left_activity_boundary_unclosed'] if boundary else [],
        'provided_sample_bounds': [0, 81], 'search_sample_bounds': [1, 80]}


class DeclaredPredictive:
    calls = []

    def __init__(self, codes, times_ns, **kwargs):
        self.codes = np.asarray(codes); self.times_ns = np.asarray(times_ns)
        self.pre = np.flatnonzero(self.times_ns < kwargs['onset_support_ns'][0])

    def log_likelihood(self, mean):
        raise AssertionError('Selection mass must not recompute the observed likelihood')

    def draw(self, mean, *, count, seed, batch_size):
        self.__class__.calls.append({'count': count, 'seed': seed, 'batch_size': batch_size, 'mean': np.asarray(mean).copy()})
        codes = np.broadcast_to(self.codes, (count, *self.codes.shape)).copy()
        codes[:, 0, -1] = np.arange(count) % 4
        return {'codes': codes, 'sampler_diagnostics': {'kind': 'declared_unit_draws', 'count': count}}


class DeclaredSelector:
    def __init__(self, metadata, channels, **kwargs):
        self.anchor = round((620.-metadata['adc_phase_ns'])/metadata['sample_period_ns'])
        self.clock = SimpleNamespace(sample_time_ns=lambda i: i*metadata['sample_period_ns']+metadata['adc_phase_ns'])

    def _checked_codes(self, codes, *, batched=False):
        return np.asarray(codes)

    def evaluate(self, codes):
        token = int(codes[0, -1])
        return (ledger(self.anchor, 'candidate') if token == 0 else
                ledger(self.anchor, 'unknown') if token == 1 else
                ledger(self.anchor, 'candidate', start=self.anchor+2) if token == 2 else ledger())

    def evaluate_draws(self, codes):
        rows = [{'draw_index': i, **self.evaluate(code)} for i, code in enumerate(codes)]
        return {'rows': rows, 'declared_draws': len(rows)}


class FullContextSelectionMassTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture_helpers.FullContextIntegralTests()
        self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        self.output = self.fixture.root/'selection'
        DeclaredPredictive.calls = []

    def test_anchor_event_rejects_other_candidates_and_retains_anchor_unknown(self):
        self.assertIs(selection.anchor_event(ledger(decision='candidate'), 31), True)
        self.assertIs(selection.anchor_event(ledger(decision='unknown'), 31), None)
        self.assertIs(selection.anchor_event(ledger(decision='rejected'), 31), False)
        self.assertIs(selection.anchor_event(ledger(decision='candidate', start=35), 31), False)
        self.assertIs(selection.anchor_event(ledger(decision='unknown', start=35), 31), False)
        self.assertIs(selection.anchor_event(ledger(boundary=True), 31), None)

    def test_weighted_known_unknown_algebra_uses_noise_fraction_then_original_physical_N(self):
        history = deepcopy(self.fixture.plan['histories'][0])
        history.update(physical_unknown=True, log_unknown_importance_upper_bound_before_draw_average=math.log(16.))
        native = self.fixture.records[0]
        row = selection.selection_row(history, native, draws_per_history=4, selected_count=1, unknown_count=1,
                                      noise_seed=9000, evaluated_draws=4)
        self.assertAlmostEqual(row['log_known_numerator_term_before_draw_average'], math.log(2.), places=14)
        self.assertAlmostEqual(row['log_unknown_numerator_upper_term_before_draw_average'], math.log(10.), places=14)
        self.assertEqual(row['log_importance_weight_before_draw_average'], math.log(8.))
        self.assertEqual(row['response']['declared_draws'], 4)
        self.assertEqual(row['response']['evaluated_draws'], 4)
        self.assertEqual(row['response']['selected_count'], 1)
        self.assertEqual(row['response']['unknown_count'], 1)
        self.assertTrue(row['has_unknown'])

    def test_native_unavailable_keeps_unit_unknown_support_and_physical_zero_stays_zero(self):
        history = deepcopy(self.fixture.plan['histories'][0])
        history.update(physical_unknown=True, log_unknown_importance_upper_bound_before_draw_average=math.log(16.))
        native = dict(self.fixture.records[0], native_qualified=False, status='unknown_native')
        row = selection.selection_row(history, native, draws_per_history=4, selected_count=0, unknown_count=0,
                                      noise_seed=9000, evaluated_draws=0)
        self.assertIsNone(row['log_known_numerator_term_before_draw_average'])
        self.assertAlmostEqual(row['log_unknown_numerator_upper_term_before_draw_average'], math.log(24.), places=14)
        self.assertTrue(row['has_unknown'])
        zero = self.fixture.plan['histories'][1]
        row = selection.selection_row(zero, self.fixture.records[1], draws_per_history=4,
                                      selected_count=0, unknown_count=0, noise_seed=9001, evaluated_draws=0)
        self.assertIsNone(row['log_known_numerator_term_before_draw_average'])
        self.assertIsNone(row['log_unknown_numerator_upper_term_before_draw_average'])
        self.assertFalse(row['has_unknown'])

    def prepare_full(self):
        self.fixture.prepare_fixture()
        with self.fixture.original_prefix(), patch.object(context, 'ConditionalContext', fixture_helpers.DeclaredContext):
            return full.score(self.fixture.output)

    @contextmanager
    def execution(self):
        record = {'decision': 'candidate', 'trigger_time_ns': 620.,
            'context': {'adc_codes': self.fixture.codes, 'first_sample_index': 0, 'stop_sample_index': 81,
                        'sample_period_ns': 20., 'adc_phase_ns': 0.}}
        with self.fixture.original_prefix(), patch.object(selection.candidates, 'load_candidate', return_value=record), \
                patch.object(context, 'ConditionalContext', DeclaredPredictive), \
                patch.object(selector, 'ConditionalSelector', DeclaredSelector):
            yield

    def run_selection(self, **settings):
        options = {'draws_per_history': 8, 'seed_base': 9000, 'batch_size': 3} | settings
        return selection.run(self.output, self.fixture.output, self.fixture.archive, **options)

    def test_run_keeps_physical_N_ids_seeds_zero_and_unknown_and_reuses_saved_draws(self):
        numerator = self.prepare_full()
        numerator_hash = bridge.W.sha(self.fixture.output/'score.json')
        with self.execution():
            result = self.run_selection()
        self.assertEqual([r['seed'] for r in DeclaredPredictive.calls], [9000, 9003])
        self.assertEqual([r['count'] for r in DeclaredPredictive.calls], [8, 8])
        self.assertEqual([r['batch_size'] for r in DeclaredPredictive.calls], [3, 3])
        for call, key in zip(DeclaredPredictive.calls, ('0', '3'), strict=True):
            np.testing.assert_array_equal(call['mean'], self.fixture.expected[key])
        rows = result['rows']; summary = result['summary']
        self.assertEqual([row['history_id'] for row in rows], [h['history_id'] for h in self.fixture.plan['histories']])
        self.assertEqual([row['noise_seed'] for row in rows], [9000, 9001, 9002, 9003])
        self.assertAlmostEqual(summary['log_known_mc_selection_mass'], math.log(.5), places=14)
        self.assertAlmostEqual(summary['log_estimated_unknown_selection_mass_upper_bound'], math.log(7.5), places=14)
        self.assertAlmostEqual(summary['log_total_mc_selection_mass_lower'], math.log(.5), places=14)
        self.assertAlmostEqual(summary['log_total_mc_selection_mass_upper'], math.log(8.), places=14)
        self.assertEqual(summary['strata'][0]['known']['proposal_count'], 4)
        self.assertEqual(summary['strata'][0]['component_counts'], [2, 2])
        self.assertEqual(summary['unknown_rows'], 3)
        self.assertEqual(result['retained_full_numerator']['sha256'], numerator_hash)
        self.assertEqual(bridge.W.sha(self.fixture.output/'score.json'), numerator_hash)
        self.assertAlmostEqual(numerator['summary']['log_known_mc_numerator'], math.log(.5), places=14)
        self.assertEqual({p.name for p in (self.output/'draws').glob('*.npz')}, {'history-0.npz', 'history-3.npz'})
        for ordinal in range(4):
            receipt = bridge.W.read(self.output/'histories'/f'history-{ordinal}.json')
            self.assertEqual(receipt['row']['noise_seed'], 9000+ordinal)
            if ordinal in (0, 3):
                self.assertEqual([trial['trial_index'] for trial in receipt['trial_decisions']], list(range(8)))
                self.assertEqual([trial['selected_at_anchor'] for trial in receipt['trial_decisions']], [True, None, False, False]*2)
            else:
                self.assertEqual(receipt['trial_decisions'], [])
                self.assertIsNone(receipt['codes_binding'])
        # A legitimate stop after history3's ADC file but before its receipt:
        # reuse the saved ADC bytes, retaining the original ordinal and seed.
        (self.output/'selection-mass.json').unlink()
        (self.output/'histories'/'history-3.json').unlink()
        progress = bridge.W.read(self.output/'selection-progress.json')
        progress['history_receipts'] = progress['history_receipts'][:3]
        bridge.W.write(self.output/'selection-progress.json', progress)
        with self.execution(), patch.object(DeclaredPredictive, 'draw', side_effect=AssertionError('Resampled saved ADC')):
            resumed = self.run_selection()
            self.assertEqual(resumed, result)
            self.assertEqual(self.run_selection(), result)
            with self.assertRaisesRegex(Exception, 'resume changed'):
                self.run_selection(seed_base=9001)
        self.assertEqual(len(DeclaredPredictive.calls), 2)

    def test_old_measurement_and_changed_completed_rows_or_refs_are_rejected(self):
        numerator = self.prepare_full()
        old = deepcopy(numerator); old['bindings']['measurement_kind'] = 'old_two_pre_target'
        bridge.W.write(self.fixture.output/'score.json', old)
        with self.execution(), self.assertRaisesRegex(Exception, 'exact full-context measurement target'):
            self.run_selection()
        bridge.W.write(self.fixture.output/'score.json', numerator)
        with self.execution():
            result = self.run_selection()
        for mutate in ('row', 'refs'):
            changed = deepcopy(result)
            if mutate == 'row':
                changed['rows'][0]['noise_seed'] += 1
            else:
                changed['history_receipts'] = []
            bridge.W.write(self.output/'selection-mass.json', changed)
            with self.execution(), self.assertRaises(Exception):
                self.run_selection()
        bridge.W.write(self.output/'selection-mass.json', result)


if __name__ == '__main__':
    unittest.main()
