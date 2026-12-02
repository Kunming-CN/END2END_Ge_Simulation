"""Finite observed-code likelihood replacement with authentic retained controls."""
from contextlib import contextmanager
from copy import deepcopy
import math
import unittest
from unittest.mock import patch

import numpy as np

import gegi_finite_context_integral as finite
import gegi_finite_context_selection as selection
import gegi_candidate_latent_integral as integral
import gegi_conditional_adc_context as context
import gegi_physical_history_native as bridge
import test_gegi_finite_context_control as fixtures
import test_gegi_finite_context_selection as selection_fixtures


class DeclaredLikelihood:
    instances = []
    response = {'kind': context.KIND, 'status': 'completed', 'log_probability': math.log(.125)}

    def __init__(self, codes, times_ns, *, onset_support_ns):
        self.codes = np.asarray(codes).copy(); self.times_ns = np.asarray(times_ns).copy()
        self.onset_support_ns = list(onset_support_ns)
        self.pre = np.flatnonzero(self.times_ns < self.onset_support_ns[0]); self.means = []
        self.contract = {'pre_signal_indices': self.pre.tolist(),
            'pre_signal_times_ns': self.times_ns[self.pre].tolist(), 'onset_support_ns': self.onset_support_ns}
        self.__class__.instances.append(self)

    def log_likelihood(self, mean):
        self.means.append(np.asarray(mean).copy())
        return {**deepcopy(self.__class__.response), 'conditioning': deepcopy(self.contract)}

    def draw(self, *args, **kwargs):
        raise AssertionError('Observed-code numerator drew noise')


class FiniteScoreAlgebraTests(unittest.TestCase):
    def setUp(self):
        self.history = {'history_id': 'original-row-2', 'ordinal': 2, 'stratum_id': 'line-0:escape',
            'draw_index': 2, 'incident_keV': 1173.228, 'branch': 'escape', 'status': 'unknown_physical_density',
            'sampled_component_index': 1, 'component_draw_index': 0, 'allocation_importance_factor': 1.,
            'log_allocation_importance_factor': 0., 'log_importance_weight_before_draw_average': math.log(8.),
            'physical_unknown': True, 'log_unknown_importance_upper_bound_before_draw_average': math.log(16.)}
        self.raw = {'history_id': self.history['history_id'], 'ordinal': 2, 'status': 'unknown_native',
            'native_qualified': False, 'native_status': 'step_limit'}
        self.response = {'kind': context.KIND, 'status': 'completed', 'log_probability': math.log(.125)}

    def row(self, history=None, response=None):
        history = self.history if history is None else history
        base = integral.score_history(history, self.raw, None, None)
        return finite.finite_score_row(base, history, self.raw, selection_fixtures.window_proof(),
            deepcopy(self.response) if response is None else response)

    def test_completed_likelihood_multiplies_original_known_and_bounded_unknown_weights(self):
        before = deepcopy((self.history, self.raw)); row = self.row()
        self.assertAlmostEqual(row['log_known_numerator_term_before_draw_average'], 0., places=14)
        self.assertAlmostEqual(row['log_unknown_numerator_upper_term_before_draw_average'], math.log(2.), places=14)
        self.assertTrue(row['has_unknown']); self.assertFalse(row['unknown_bound_unavailable'])
        self.assertFalse(row['original_native_qualified'])
        self.assertEqual(row['native_status'], 'unknown_native'); self.assertEqual(row['raw_native_status'], 'step_limit')
        self.assertTrue(row['finite_window_qualified']); self.assertIsNot(row.get('native_qualified'), True)
        self.assertEqual(row['response'], self.response)
        for key in ('history_id', 'ordinal', 'stratum_id', 'draw_index', 'sampled_component_index',
                'component_draw_index', 'allocation_importance_factor', 'log_allocation_importance_factor',
                'log_importance_weight_before_draw_average', 'physical_unknown'):
            self.assertEqual(row[key], self.history[key])
        self.assertEqual((self.history, self.raw), before)

    def test_unknown_quadrature_and_unbounded_physical_support_keep_original_upper_terms(self):
        response = {'kind': context.KIND, 'status': 'unknown_quadrature', 'log_probability': None,
            'unknown_probability_bounds': [0., 1.]}
        row = self.row(response=response)
        self.assertIsNone(row['log_known_numerator_term_before_draw_average'])
        self.assertAlmostEqual(row['log_unknown_numerator_upper_term_before_draw_average'], math.log(24.), places=14)
        self.assertEqual(row['status'], 'unknown_quadrature'); self.assertTrue(row['has_unknown'])
        history = deepcopy(self.history); history['log_unknown_importance_upper_bound_before_draw_average'] = None
        unbounded = self.row(history)
        self.assertAlmostEqual(unbounded['log_known_numerator_term_before_draw_average'], 0., places=14)
        self.assertIsNone(unbounded['log_unknown_numerator_upper_term_before_draw_average'])
        self.assertTrue(unbounded['has_unknown']); self.assertTrue(unbounded['unknown_bound_unavailable'])


class FiniteContextIntegralTests(unittest.TestCase):
    def setUp(self):
        # Fixture builders retain real proof/mean validation and use declared
        # native/noise records; no previous test methods are rerun.
        self.fixture = fixtures.FiniteContextControlTests()
        self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        self.fixture.prepare(); self.fixture.run_control()
        self.pipeline = self.fixture.pipeline; self.root = self.fixture.root
        self.output = self.root/'finite-numerator'; self.control = self.fixture.output
        self.base_score = bridge.W.read(self.pipeline.output/'score.json')
        self.original_bytes = dict(self.fixture.original_bytes)
        self.original_bytes.update({path: path.read_bytes() for path in self.control.iterdir() if path.is_file()})
        DeclaredLikelihood.instances = []
        DeclaredLikelihood.response = {'kind': context.KIND, 'status': 'completed', 'log_probability': math.log(.125)}

    @contextmanager
    def execution(self):
        with self.pipeline.original_prefix(), patch.object(finite, 'ConditionalContext', DeclaredLikelihood), \
                patch.object(bridge.native.response, 'ResidentWorker', side_effect=AssertionError('Numerator started native')), \
                patch.object(integral, 'score_history', side_effect=AssertionError('Promoted raw qualification for old scorer')):
            yield

    def score(self, output=None):
        with self.execution():
            return finite.score(self.output if output is None else output, self.pipeline.output, [self.control])

    def assert_originals_unchanged(self):
        self.assertEqual({path: path.read_bytes() for path in self.original_bytes}, self.original_bytes)
        self.assertIs(self.pipeline.records[2]['native_qualified'], False)

    def test_authentic_control_scores_observed_likelihood_exact_replacement_and_original_N(self):
        with patch.object(selection, '_checked_proof', wraps=selection._checked_proof) as checked:
            result = self.score()
        self.assertGreater(checked.call_count, 0)
        self.assertEqual(len(DeclaredLikelihood.instances), 1)
        window = DeclaredLikelihood.instances[0]
        np.testing.assert_array_equal(window.codes, self.pipeline.codes)
        np.testing.assert_array_equal(window.times_ns, self.pipeline.times)
        self.assertEqual(window.pre.tolist(), list(range(29)))
        self.assertEqual(window.onset_support_ns, [-40., 20.])
        self.assertEqual(len(window.means), 1)
        with np.load(self.control/'signal-mean.npz', allow_pickle=False) as saved:
            np.testing.assert_array_equal(window.means[0], saved['signal_mean_V'])
        self.assertEqual(result['measurement_contract'], self.base_score['measurement_contract'])
        for ordinal in (0, 1, 3):
            self.assertEqual(result['rows'][ordinal], self.base_score['rows'][ordinal])
        row = result['rows'][2]; history = self.pipeline.plan['histories'][2]
        self.assertEqual(row['history_id'], history['history_id']); self.assertEqual(row['ordinal'], 2)
        self.assertEqual(row['log_importance_weight_before_draw_average'], math.log(16.))
        self.assertAlmostEqual(row['log_known_numerator_term_before_draw_average'], math.log(2.), places=14)
        self.assertIs(row['original_native_qualified'], False)
        self.assertEqual(row['native_status'], 'unknown_native'); self.assertEqual(row['raw_native_status'], 'step_limit')
        self.assertIsNot(row.get('native_qualified'), True)
        summary = result['summary']
        self.assertAlmostEqual(summary['log_known_mc_numerator'], 0., places=14)
        self.assertAlmostEqual(summary['log_estimated_unknown_numerator_upper_bound'], math.log(6.), places=14)
        self.assertEqual(summary['strata'][0]['known']['proposal_count'], 4)
        self.assertEqual(summary['strata'][0]['component_counts'], [2, 2])
        self.assertEqual([item['rows'] for item in summary['strata'][0]['component_census']], [2, 2])
        self.assertEqual([row['history_id'] for row in result['rows']], [history['history_id'] for history in self.pipeline.plan['histories']])
        self.assert_originals_unchanged()

    def test_unknown_likelihood_retains_original_native_unknown_upper_support(self):
        DeclaredLikelihood.response = {'kind': context.KIND, 'status': 'unknown_quadrature', 'log_probability': None,
            'unknown_probability_bounds': [0., 1.]}
        result = self.score(); row = result['rows'][2]
        self.assertIsNone(row['log_known_numerator_term_before_draw_average'])
        self.assertAlmostEqual(row['log_unknown_numerator_upper_term_before_draw_average'], math.log(16.), places=14)
        self.assertEqual(row['status'], 'unknown_quadrature'); self.assertTrue(row['has_unknown'])
        self.assertFalse(row['original_native_qualified'])
        self.assertEqual(result['summary']['log_known_mc_numerator'], self.base_score['summary']['log_known_mc_numerator'])
        self.assertEqual(result['summary']['log_estimated_unknown_numerator_upper_bound'],
            self.base_score['summary']['log_estimated_unknown_numerator_upper_bound'])
        self.assert_originals_unchanged()

    def test_completed_and_progress_reuse_do_not_rescore_or_overwrite_originals(self):
        result = self.score()
        snapshots = {path: path.read_bytes() for path in self.output.iterdir() if path.is_file()}
        with self.execution(), patch.object(DeclaredLikelihood, 'log_likelihood', side_effect=AssertionError('Rescored saved row')):
            self.assertEqual(finite.score(self.output, self.pipeline.output, [self.control]), result)
        self.assertEqual({path: path.read_bytes() for path in snapshots}, snapshots)
        (self.output/'finite-score.json').unlink()
        with self.execution(), patch.object(DeclaredLikelihood, 'log_likelihood', side_effect=AssertionError('Rescored completed progress')):
            resumed = finite.score(self.output, self.pipeline.output, [self.control])
        self.assertEqual(resumed['rows'], result['rows']); self.assertEqual(resumed['summary'], result['summary'])
        self.assert_originals_unchanged()

    def test_changed_mean_and_original_output_destination_are_rejected_before_scoring(self):
        with self.assertRaises(Exception):
            self.score(self.pipeline.output)
        self.assertEqual(DeclaredLikelihood.instances, [])
        mean_path = self.control/'signal-mean.npz'; original = mean_path.read_bytes()
        with np.load(mean_path, allow_pickle=False) as saved:
            arrays = {key: saved[key].copy() for key in saved.files}
        arrays['signal_mean_V'][0, -1] += 1e-5
        np.savez_compressed(mean_path, **arrays)
        with self.assertRaises(Exception):
            self.score()
        self.assertEqual(DeclaredLikelihood.instances, [])
        mean_path.write_bytes(original)
        self.assertFalse((self.output/'finite-score.json').exists())
        self.assert_originals_unchanged()


if __name__ == '__main__':
    unittest.main()
