"""Finite-window selection keeps original weights, census and raw native flags."""
from copy import deepcopy
from contextlib import contextmanager
import json
import math
import unittest
from unittest.mock import patch

import numpy as np

import gegi_finite_context_selection as finite
import gegi_full_context_selection_mass as selection
import gegi_conditional_adc_context as context
import gegi_physical_history_native as bridge
import test_gegi_full_context_selection_mass as fixtures


def window_proof(status='step_limit'):
    return {'kind': 'gegi_native_finite_context_v1', 'finite_window_qualified': True,
        'terminal_contacts_complete': False, 'native_global_qualification_changed': False,
        'raw_native_status': status, 'signal_mean_sha256': '1'*64,
        'required_right_knot_ns': 986., 'conservative_real_support_end_ns': 998.}


class FiniteResponseAlgebraTests(unittest.TestCase):
    def setUp(self):
        self.history = {'history_id': 'original-row-2', 'ordinal': 2, 'stratum_id': 'line-0:escape',
            'draw_index': 2, 'incident_keV': 1173.228, 'branch': 'escape',
            'status': 'weighted_known_history', 'sampled_component_index': 1,
            'component_draw_index': 0, 'allocation_importance_factor': 1.,
            'log_allocation_importance_factor': 0.,
            'log_importance_weight_before_draw_average': math.log(8.),
            'log_unknown_importance_upper_bound_before_draw_average': math.log(16.),
            'physical_unknown': True}
        self.native = {'history_id': self.history['history_id'], 'ordinal': 2,
            'native_qualified': False, 'status': 'unknown_native', 'native_status': 'step_limit'}

    def row(self, history=None, native=None, proof=None, **counts):
        history = deepcopy(self.history if history is None else history)
        native = deepcopy(self.native if native is None else native)
        base = selection.selection_row(history, native, draws_per_history=4, selected_count=0,
            unknown_count=4, noise_seed=9002, evaluated_draws=0)
        return finite.finite_response_row(base, history, native, window_proof() if proof is None else proof,
            draws_per_history=4, selected_count=counts.get('selected_count', 1),
            unknown_count=counts.get('unknown_count', 1), noise_seed=9002)

    def test_known_and_bounded_unknown_use_K_U_over_original_M_without_global_promotion(self):
        original = deepcopy((self.history, self.native))
        proof = window_proof(); row = self.row(proof=proof)
        self.assertAlmostEqual(row['log_known_numerator_term_before_draw_average'], math.log(2.), places=14)
        self.assertAlmostEqual(row['log_unknown_numerator_upper_term_before_draw_average'], math.log(10.), places=14)
        self.assertFalse(row['unknown_bound_unavailable'])
        self.assertTrue(row['has_unknown'])
        self.assertFalse(row['original_native_qualified'])
        self.assertEqual(row['native_status'], 'unknown_native')
        self.assertEqual(row['raw_native_status'], 'step_limit')
        self.assertTrue(row['finite_window_qualified'])
        self.assertIsNot(row.get('native_qualified'), True)
        self.assertEqual(row['response']['declared_draws'], 4)
        self.assertEqual(row['response']['evaluated_draws'], 4)
        self.assertEqual(row['response']['selected_count'], 1)
        self.assertEqual(row['response']['unknown_count'], 1)
        self.assertEqual(row['response']['rejected_count'], 2)
        self.assertEqual(row['response']['window_proof'], proof)
        for key in ('history_id', 'ordinal', 'stratum_id', 'draw_index', 'sampled_component_index',
                'component_draw_index', 'allocation_importance_factor', 'log_allocation_importance_factor',
                'log_importance_weight_before_draw_average', 'log_unknown_importance_upper_bound_before_draw_average'):
            self.assertEqual(row[key], self.history[key])
        self.assertEqual((self.history, self.native), original)

    def test_unbounded_physical_unknown_survives_finite_noise_result_and_zero_counts(self):
        history = deepcopy(self.history)
        history['log_unknown_importance_upper_bound_before_draw_average'] = None
        row = self.row(history)
        self.assertAlmostEqual(row['log_known_numerator_term_before_draw_average'], math.log(2.), places=14)
        self.assertAlmostEqual(row['log_unknown_numerator_upper_term_before_draw_average'], math.log(2.), places=14)
        self.assertTrue(row['unknown_bound_unavailable'])
        self.assertTrue(row['has_unknown'])
        zero = self.row(history, selected_count=0, unknown_count=0)
        self.assertIsNone(zero['log_known_numerator_term_before_draw_average'])
        self.assertIsNone(zero['log_unknown_numerator_upper_term_before_draw_average'])
        self.assertTrue(zero['unknown_bound_unavailable'])
        self.assertTrue(zero['has_unknown'])
        self.assertEqual(zero['response']['rejected_count'], 4)

    def test_false_finite_proof_or_true_global_qualification_is_rejected(self):
        for key, value in (('kind', 'wrong_proof'), ('finite_window_qualified', False),
                ('terminal_contacts_complete', True), ('native_global_qualification_changed', True),
                ('raw_native_status', 'completed')):
            with self.subTest(key=key):
                proof = window_proof(); proof[key] = value
                with self.assertRaises(Exception):
                    self.row(proof=proof)
        with self.assertRaises(Exception):
            self.row(native=dict(self.native, native_qualified=True))
        with self.assertRaises(Exception):
            self.row(selected_count=3, unknown_count=2)


class FiniteSelectionAggregateTests(unittest.TestCase):
    def setUp(self):
        # Reuse fixture builders only; none of the old test methods run here.
        self.base = fixtures.FullContextSelectionMassTests()
        self.base.setUp(); self.addCleanup(self.base.doCleanups)
        self.pipeline = self.base.fixture
        self.pipeline.records[2]['native_status'] = 'step_limit'
        bridge.W.write(self.pipeline.prefix/'native-complete.json', self.pipeline.complete)
        self.base.prepare_full()
        with self.base.execution():
            self.base_result = self.base.run_selection()
        self.output = self.pipeline.root/'finite-aggregate'
        self.control = self.pipeline.root/'finite-control'; self.control.mkdir()
        self.history = self.pipeline.plan['histories'][2]
        self.prepared = bridge.W.read(self.pipeline.output/'prepared.json')
        paths = [self.base.output/'selection-mass.json', self.pipeline.prefix/'plan.json',
            self.pipeline.prefix/'native-complete.json', self.pipeline.prefix/'native-request.json',
            self.pipeline.prefix/'native-ready.json', self.pipeline.prefix/'native.sqlite',
            self.pipeline.prefix/'signal-means.npz', self.pipeline.output/'prepared.json',
            self.pipeline.output/'observed-context.npz', self.pipeline.archive]
        paths.extend(bridge.W.safe_path(bridge.W.ROOT, item['ref']) for item in self.prepared['input_bindings'])
        self.original_bytes = {path: path.read_bytes() for path in paths}

    def write_control(self, mutate=None, mutate_complete=None):
        sources = selection._source_hashes(self.prepared)
        for name in ('gegi_native_finite_context.py', 'gegi_finite_context_selection.py'):
            path = bridge.W.ROOT/'tools'/name
            sources[path.relative_to(bridge.W.ROOT).as_posix()] = bridge.W.sha(path)
        declaration = {'kind': 'gegi_single_history_finite_context_selection_control_v1',
            'ordinal': 2, 'history_id': self.history['history_id'],
            'original_physical_history': deepcopy(self.history),
            'original_native_qualified': False, 'raw_native_status': 'step_limit',
            'finite_window_qualified': True, 'noise_seed': 9002, 'draws_per_history': 8, 'batch_size': 3,
            'physical_denominator_N': 4, 'original_trigger_id': 4, 'fixed_anchor_sample_index': 31,
            'measurement_contract': deepcopy(self.prepared['measurement_contract']),
            'conditional_context': {'pre_signal_indices': self.prepared['measurement_contract']['pre_signal_indices'],
                'pre_signal_times_ns': self.pipeline.times[self.prepared['measurement_contract']['pre_signal_indices']].tolist(),
                'onset_support_ns': self.prepared['onset_support_ns']},
            'window_proof': window_proof(), 'mean_sha256': '1'*64,
            'input_bindings': [bridge.binding(path) for path in self.original_bytes],
            'source_sha256': sources}
        if mutate is not None:
            mutate(declaration)
        plan_path = self.control/'control-plan.json'; bridge.W.write(plan_path, declaration)
        codes = np.broadcast_to(self.pipeline.codes, (8, *self.pipeline.codes.shape)).copy()
        codes[:, 0, -1] = np.arange(8) % 4
        draw_path = self.control/'conditional-adc-draws.npz'
        np.savez_compressed(draw_path, codes=np.asarray(codes, dtype='<i2'),
            noise_seed=np.asarray(9002, dtype=np.uint64),
            control_plan_sha256=np.asarray(bridge.W.sha(plan_path)),
            sampler_diagnostics_json=np.asarray(json.dumps({'kind': 'declared_unit_draws', 'count': 8})))
        trials = []
        selector = fixtures.DeclaredSelector({'adc_phase_ns': 0., 'sample_period_ns': 20.}, [])
        for index, code in enumerate(codes):
            result = selector.evaluate(code)
            trials.append({'trial_index': index, 'adc_sha256': bridge.storage.sha(np.asarray(code, dtype='<i2', order='C')),
                'selected_at_anchor': selection.anchor_event(result, 31), 'triggers': result['triggers'],
                'unknown_activity_group_indices': result['unknown_activity_group_indices'],
                'activity_groups': result['activity_groups'], 'unknown_reasons': result['unknown_reasons']})
        complete = {'kind': declaration['kind'], 'status': 'completed_separate_finite_window_control',
            'declaration': bridge.binding(plan_path), 'draws': bridge.binding(draw_path), 'source_sha256': sources,
            'original_bindings_unchanged': True, 'original_native_qualified': False,
            'raw_native_status': 'step_limit', 'finite_window_qualified': True,
            'window_proof': window_proof(), 'fixed_anchor_sample_index': 31, 'noise_seed': 9002,
            'response': {'K': 2, 'U': 2, 'M': 8, 'rejected_at_anchor': 4,
                'selected_frequency': .25, 'unknown_frequency': .25, 'upper_selected_frequency': .5},
            'physical_contribution': {'original_log_weight_before_draw_average': math.log(16.),
                'original_N': 4, 'original_weight_over_N': 4.,
                'log_known_contribution': 0., 'known_contribution': 1.,
                'log_unknown_upper_contribution': 0., 'unknown_upper_contribution': 1.},
            'sampler_diagnostics': {'kind': 'declared_unit_draws', 'count': 8}, 'trials': trials,
            'native_started': False, 'transport_started': False, 'old_aggregate_modified': False}
        if mutate_complete is not None:
            mutate_complete(complete)
        bridge.W.write(self.control/'COMPLETE.json', complete)

    @contextmanager
    def execution(self):
        # Native support proof has its own seven tests. This fixture isolates
        # aggregation, authentic input bindings and retained ADC trial census.
        with self.pipeline.original_prefix(), \
                patch.object(finite, '_checked_proof', return_value={'ref': 'unit-proof', 'sha256': 'unit-proof'}), \
                patch.object(context.ConditionalContext, 'draw', side_effect=AssertionError('Aggregate redrew saved noise')):
            yield

    def test_aggregate_keeps_original_N_components_other_rows_and_completed_repeat(self):
        self.write_control()
        with self.execution():
            result = finite.assemble(self.output, self.base.output, [self.control])
        rows = result['rows']; summary = result['summary']
        self.assertEqual([r['history_id'] for r in rows], [h['history_id'] for h in self.pipeline.plan['histories']])
        self.assertEqual([r['ordinal'] for r in rows], list(range(4)))
        for ordinal in (0, 1, 3):
            self.assertEqual(rows[ordinal], self.base_result['rows'][ordinal])
        row = rows[2]
        self.assertFalse(row['original_native_qualified'])
        self.assertEqual(row['native_status'], 'unknown_native')
        self.assertEqual(row['raw_native_status'], 'step_limit')
        self.assertEqual(row['noise_seed'], 9002)
        self.assertIsNot(row.get('native_qualified'), True)
        self.assertAlmostEqual(summary['log_known_mc_selection_mass'], math.log(1.5), places=14)
        self.assertAlmostEqual(summary['log_estimated_unknown_selection_mass_upper_bound'], math.log(4.5), places=14)
        self.assertAlmostEqual(summary['log_total_mc_selection_mass_upper'], math.log(6.), places=14)
        stratum = summary['strata'][0]
        self.assertEqual(stratum['known']['proposal_count'], 4)
        self.assertEqual(stratum['component_counts'], [2, 2])
        self.assertEqual([c['rows'] for c in stratum['component_census']], [2, 2])
        self.assertEqual(summary['unknown_rows'], 3)
        output_bytes = {path: path.read_bytes() for path in self.output.iterdir() if path.is_file()}
        with self.execution(), patch.object(selection, 'run', side_effect=AssertionError('Rebuilt original selection')):
            self.assertEqual(finite.assemble(self.output, self.base.output, [self.control]), result)
        self.assertEqual({path: path.read_bytes() for path in output_bytes}, output_bytes)
        self.assertEqual({path: path.read_bytes() for path in self.original_bytes}, self.original_bytes)
        self.assertEqual(self.pipeline.records[2]['native_qualified'], False)

    def test_rehashed_wrong_history_target_and_physical_denominator_are_rejected(self):
        mutations = {
            'history': lambda value: value.update(history_id='unrelated-history'),
            'target': lambda value: value['measurement_contract'].update(kind='old_two_pre_code_target'),
            'denominator': lambda value: value.update(physical_denominator_N=3),
        }
        for label, mutate in mutations.items():
            with self.subTest(label=label):
                self.write_control(mutate=mutate)
                with self.execution(), self.assertRaises(Exception):
                    finite.assemble(self.pipeline.root/f'rejected-{label}', self.base.output, [self.control])
        self.assertEqual({path: path.read_bytes() for path in self.original_bytes}, self.original_bytes)

    def test_control_hash_mismatch_is_rejected(self):
        self.write_control(mutate_complete=lambda value: value['draws'].update(sha256='0'*64))
        with self.execution(), self.assertRaises(Exception):
            finite.assemble(self.output, self.base.output, [self.control])
        self.assertEqual({path: path.read_bytes() for path in self.original_bytes}, self.original_bytes)


if __name__ == '__main__':
    unittest.main()
