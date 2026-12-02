"""Authenticated saved finite controls, fixed target and immutable reuse."""
from contextlib import closing, contextmanager
from copy import deepcopy
import json
import math
from pathlib import Path
import platform
import sqlite3
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

import gegi_finite_context_control as control
import gegi_finite_context_selection as aggregate
import gegi_full_context_integral as full
import gegi_conditional_adc_context as context
import gegi_candidate_adc_window as old_window
import gegi_physical_history_native as bridge
import test_gegi_full_context_integral as full_fixtures
import test_gegi_full_context_selection_mass as fixtures
import test_gegi_native_finite_context as native_fixtures


class DeclaredPredictive(fixtures.DeclaredPredictive):
    def __init__(self, codes, times_ns, **kwargs):
        super().__init__(codes, times_ns, **kwargs)
        self.contract = {'pre_signal_indices': self.pre.tolist(),
            'pre_signal_times_ns': self.times_ns[self.pre].tolist(),
            'onset_support_ns': list(kwargs['onset_support_ns'])}


class DeclaredSelector(fixtures.DeclaredSelector):
    def evaluate(self, codes):
        result = super().evaluate(codes)
        for trigger in result['triggers']:
            trigger['required_sample_bounds'] = [0, 81]
        return result


class FiniteContextControlTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.FullContextSelectionMassTests()
        self.base.setUp(); self.addCleanup(self.base.doCleanups)
        self.pipeline = self.base.fixture; self.root = self.pipeline.root
        self.output = self.root/'finite-control'; self.aggregate_output = self.root/'finite-aggregate'
        self.history = self.pipeline.plan['histories'][2]
        self.history['native_requestable'] = True
        self.partial, self.signals, self.request = native_fixtures.fixture(samples=1001, grid_stop=1001)
        self.request['numerics']['drift_cap_ns'] = 1000.
        # Keep the two injected deposits and their original relative times.
        second = deepcopy(self.partial['steps'][0])
        second['deposition_delay_ns'] = self.history['interaction_offsets_ns'][1]
        for endpoint in second['endpoints']:
            endpoint.update(status='contact', samples=4, step_limit_reached=False, contact_ids=[3])
        self.partial['steps'].append(second)
        digest = bridge.storage.sha(bridge.storage.encoded(bridge.injection_group(self.history, 2)))
        self.partial['input_event_sha256'] = digest
        self.pipeline.records[2].update(native_status='step_limit', input_sha256=digest)
        bridge.W.write(self.pipeline.prefix/'plan.json', self.pipeline.plan)
        bridge.W.write(self.pipeline.prefix/'native-complete.json', self.pipeline.complete)
        bridge.W.write(self.pipeline.prefix/'native-request.json', self.request)
        ready = bridge.W.read(self.pipeline.prefix/'native-ready.json')
        ready.update(field_cache_sha256='unit-existing-field',
            fields={'unit_saved_field': True, 'load_or_solve_seconds': 1.2, 'solve_seconds': 0.},
            model_sha256='unit-model', profile_sha256='unit-profile', source_code_sha256='unit-native-code',
            source_sha256=dict(self.request['source_sha256']),
            request_sha256=bridge.W.sha(self.pipeline.prefix/'native-request.json'))
        bridge.W.write(self.pipeline.prefix/'native-ready.json', ready)
        self.prepare_full_context()
        with self.pipeline.original_prefix(), patch.object(context, 'ConditionalContext', full_fixtures.DeclaredContext):
            full.score(self.pipeline.output)
        with self.base.execution():
            self.base_result = self.base.run_selection()
        paths = set(self.pipeline.prefix.iterdir()) | set(self.pipeline.output.iterdir()) | set(self.base.output.iterdir())
        paths.update((self.base.output/'histories').iterdir()); paths.update((self.base.output/'draws').iterdir())
        paths.add(self.pipeline.archive)
        self.original_bytes = {path: path.read_bytes() for path in paths if path.is_file()}
        DeclaredPredictive.calls = []

    def observed_record(self):
        return {'decision': 'candidate', 'trigger_time_ns': 620., 'readout': {'unit_original_readout': True},
            'context': {'adc_codes': self.pipeline.codes, 'first_sample_index': 0, 'stop_sample_index': 81,
                'sample_period_ns': 20., 'adc_phase_ns': 0.}}

    def native_read(self, store, ordinal, group, *, with_signals):
        self.assertEqual(group, 0); self.assertTrue(with_signals)
        if ordinal == 2:
            if getattr(self, 'extended_directory', None) is not None and Path(store.path).parent == self.extended_directory:
                return deepcopy(self.extended_event), deepcopy(self.extended_signals)
            return deepcopy(self.partial), deepcopy(self.signals)
        return {'status': 'completed', 'input_event_sha256': self.pipeline.records[ordinal]['input_sha256'],
            'steps': [{'endpoints': [{'status': 'contact', 'contact_ids': [cid], 'step_limit_reached': False}
                for cid in (3, 24)]}]}, self.pipeline.signals

    def prepare_full_context(self):
        archive_db = MagicMock()
        archive_db.execute.return_value.fetchone.return_value = ('unit_original_adc', 'unit_original_record')
        def open_readonly(path):
            return archive_db if Path(path) == self.pipeline.archive else sqlite3.connect(path)
        old_observation = {'bindings': self.pipeline.plan['observation']['bindings'],
            'times_ns': self.pipeline.old_times, 'codes': np.zeros((34, 29), dtype=np.int16)}
        with self.pipeline.original_prefix(), \
                patch.object(full.candidates, '_open_readonly', side_effect=open_readonly), \
                patch.object(full.candidates, 'load_candidate', return_value=self.observed_record()), \
                patch.object(full.candidates.stream, 'replay_readout_context', return_value={'unit_original_readout': True}), \
                patch.object(old_window, 'load_observation', return_value=old_observation), \
                patch.object(bridge.storage.Store, 'read', autospec=True, side_effect=self.native_read), \
                patch.object(bridge.storage.Store, 'keys', return_value=iter(((0, 0), (2, 0), (3, 0)))):
            full.prepare(self.pipeline.output, self.pipeline.prefix, self.pipeline.archive, 4)

    @contextmanager
    def execution(self):
        with self.pipeline.original_prefix(), \
                patch.object(control.candidates, 'load_candidate', return_value=self.observed_record()), \
                patch.object(control, 'ConditionalContext', DeclaredPredictive), \
                patch.object(control, 'ConditionalSelector', DeclaredSelector), \
                patch.object(bridge.storage.Store, 'read', autospec=True, side_effect=self.native_read):
            yield

    def prepare(self, output=None):
        with self.execution():
            return control.prepare(self.output if output is None else output, self.base.output, 2,
                noise_seed=9202, batch_size=3)

    def run_control(self):
        with self.execution():
            return control.run(self.output)

    def assert_originals_unchanged(self):
        self.assertEqual({path: path.read_bytes() for path in self.original_bytes}, self.original_bytes)
        self.assertIs(self.pipeline.records[2]['native_qualified'], False)

    def test_prepare_authenticates_actual_saved_prefix_mean_and_original_target(self):
        declared = self.prepare()
        self.assertEqual(declared['ordinal'], 2)
        self.assertEqual(declared['history_id'], self.history['history_id'])
        self.assertEqual(declared['original_physical_history'], self.history)
        self.assertEqual(declared['physical_denominator_N'], 4)
        self.assertEqual(declared['draws_per_history'], 8)
        self.assertEqual(declared['fixed_anchor_sample_index'], 31)
        self.assertIs(declared['original_native_qualified'], False)
        self.assertIs(declared['finite_window_qualified'], True)
        proof = bridge.W.read(self.output/'finite-proof.json')
        self.assertEqual(proof['raw_native_record'], self.pipeline.records[2])
        self.assertEqual(proof['native_input_sha256'], self.partial['input_event_sha256'])
        self.assertEqual(proof['original_physical_history_sha256'],
            bridge.storage.sha(bridge.storage.encoded(self.history)))
        self.assertEqual(proof['window_proof'], declared['window_proof'])
        self.assertFalse(proof['window_proof']['native_global_qualification_changed'])
        self.assertEqual(proof['runtime'], {'python': platform.python_version(), 'numpy': np.__version__})
        self.assertEqual(declared['finite_proof'], bridge.binding(self.output/'finite-proof.json'))
        self.assertEqual(declared['signal_mean'], bridge.binding(self.output/'signal-mean.npz'))
        native = bridge.pulse.prepare_native(self.signals, self.pipeline.plan['native_channels'], terminal_complete=True)
        expected = np.zeros(self.pipeline.codes.shape); active = self.pipeline.times >= 0
        expected[:, active] = bridge.pulse._sample_pulse(native, self.pipeline.times[active])
        with np.load(self.output/'signal-mean.npz', allow_pickle=False) as saved:
            np.testing.assert_array_equal(saved['signal_mean_V'], expected)
            np.testing.assert_array_equal(saved['sample_time_from_trigger_ns'], self.pipeline.times)
            np.testing.assert_array_equal(saved['relative_times_ns'], self.pipeline.times-self.history['onset_ns'])
        self.assertEqual(DeclaredPredictive.calls, [])
        self.assertFalse((self.output/'conditional-adc-draws.npz').exists())
        self.assert_originals_unchanged()

    def test_saved_control_assembles_same_prefix_and_completed_reuse_never_redraws(self):
        declared = self.prepare(); result = self.run_control()
        self.assertEqual(result['response']['M'], 8)
        self.assertEqual(result['response']['K'], 2)
        self.assertEqual(result['response']['U'], 2)
        self.assertEqual([item['seed'] for item in DeclaredPredictive.calls], [9202])
        self.assertEqual([item['count'] for item in DeclaredPredictive.calls], [8])
        with self.execution():
            combined = aggregate.assemble(self.aggregate_output, self.base.output, [self.output])
        for ordinal in (0, 1, 3):
            self.assertEqual(combined['rows'][ordinal], self.base_result['rows'][ordinal])
        self.assertAlmostEqual(combined['summary']['log_known_mc_selection_mass'], math.log(1.5), places=14)
        self.assertAlmostEqual(combined['summary']['log_estimated_unknown_selection_mass_upper_bound'], math.log(4.5), places=14)
        self.assertEqual(combined['summary']['strata'][0]['known']['proposal_count'], 4)
        self.assertEqual(combined['summary']['strata'][0]['component_counts'], [2, 2])
        self.assertIs(combined['rows'][2]['original_native_qualified'], False)
        self.assertEqual(combined['rows'][2]['raw_native_status'], 'step_limit')
        snapshots = {path: path.read_bytes() for path in self.output.iterdir() if path.is_file()}
        with self.execution(), patch.object(DeclaredPredictive, 'draw', side_effect=AssertionError('Redrew completed control')), \
                patch.object(control.finite, 'evaluate_finite_context', side_effect=AssertionError('Recomputed completed proof')):
            self.assertEqual(control.prepare(self.output, self.base.output, 2, noise_seed=9202, batch_size=3), declared)
            self.assertEqual(control.run(self.output), result)
            self.assertEqual(aggregate.assemble(self.aggregate_output, self.base.output, [self.output]), combined)
        self.assertEqual({path: path.read_bytes() for path in snapshots}, snapshots)
        self.assert_originals_unchanged()

    def test_insufficient_real_support_retains_unqualified_receipt_without_control_or_draws(self):
        self.partial, self.signals, _ = native_fixtures.fixture(samples=970, grid_stop=970)
        self.partial['input_event_sha256'] = self.pipeline.records[2]['input_sha256']
        with self.assertRaises(Exception):
            self.prepare()
        proof = bridge.W.read(self.output/'finite-proof.json')
        self.assertIs(proof['window_proof']['finite_window_qualified'], False)
        self.assertIs(proof['original_native_qualified'], False)
        self.assertIsNone(proof['signal_mean'])
        for filename in ('control-plan.json', 'signal-mean.npz', 'conditional-adc-draws.npz', 'COMPLETE.json'):
            self.assertFalse((self.output/filename).exists())
        self.assertEqual(DeclaredPredictive.calls, [])
        self.assert_originals_unchanged()

    def test_run_rejects_changed_original_identity_anchor_and_noise_denominator(self):
        self.prepare(); path = self.output/'control-plan.json'; original = bridge.W.read(path)
        mutations = {'history': lambda d: d.update(history_id='other-history'),
            'anchor': lambda d: d.update(fixed_anchor_sample_index=32),
            'M': lambda d: d.update(draws_per_history=9)}
        for label, mutate in mutations.items():
            with self.subTest(label=label):
                changed = deepcopy(original); mutate(changed); bridge.W.write(path, changed)
                with self.assertRaises(Exception):
                    self.run_control()
                self.assertFalse((self.output/'conditional-adc-draws.npz').exists())
        bridge.W.write(path, original)
        self.assertEqual(DeclaredPredictive.calls, [])
        self.assert_originals_unchanged()

    def test_rehashed_wrong_proof_history_and_changed_mean_are_rejected(self):
        self.prepare(); plan_path = self.output/'control-plan.json'; proof_path = self.output/'finite-proof.json'
        original_plan = bridge.W.read(plan_path); original_proof = proof_path.read_bytes()
        proof = bridge.W.read(proof_path); proof['original_physical_history_sha256'] = '0'*64
        bridge.W.write(proof_path, proof)
        changed = deepcopy(original_plan); changed['finite_proof'] = bridge.binding(proof_path)
        changed['input_bindings'] = [bridge.binding(proof_path) if item['ref'] == changed['finite_proof']['ref'] else item
            for item in changed['input_bindings']]
        bridge.W.write(plan_path, changed)
        with self.assertRaises(Exception):
            self.run_control()
        proof_path.write_bytes(original_proof); bridge.W.write(plan_path, original_plan)
        mean_path = self.output/'signal-mean.npz'
        with np.load(mean_path, allow_pickle=False) as saved:
            arrays = {key: saved[key].copy() for key in saved.files}
        arrays['signal_mean_V'][0, -1] += 1e-5
        np.savez_compressed(mean_path, **arrays)
        with self.assertRaises(Exception):
            self.run_control()
        self.assertEqual(DeclaredPredictive.calls, [])
        self.assert_originals_unchanged()

    def test_rehashed_saved_draws_with_changed_pre_code_or_count_are_rejected(self):
        self.prepare(); self.run_control()
        draw_path = self.output/'conditional-adc-draws.npz'; complete_path = self.output/'COMPLETE.json'
        original_complete = bridge.W.read(complete_path)
        with np.load(draw_path, allow_pickle=False) as saved:
            original = {key: saved[key].copy() for key in saved.files}
        for label in ('precode', 'M'):
            with self.subTest(label=label):
                arrays = {key: value.copy() for key, value in original.items()}
                if label == 'precode':
                    arrays['codes'][0, 0, 0] += 1
                else:
                    arrays['codes'] = arrays['codes'][:-1]
                np.savez_compressed(draw_path, **arrays)
                changed = deepcopy(original_complete); changed['draws'] = bridge.binding(draw_path)
                bridge.W.write(complete_path, changed)
                with self.assertRaises(Exception):
                    self.run_control()
                with self.execution(), self.assertRaises(Exception):
                    aggregate.assemble(self.aggregate_output, self.base.output, [self.output])
        self.assert_originals_unchanged()

    def test_extended_response_keeps_input_cap_only_request_and_exact_all34_prefix(self):
        self.extended_directory = self.root/'extended-native'; self.extended_directory.mkdir()
        self.extended_event, self.extended_signals, _ = native_fixtures.fixture(samples=1041, grid_stop=1041)
        self.extended_event['steps'].append(deepcopy(self.partial['steps'][1]))
        self.extended_event['input_event_sha256'] = self.partial['input_event_sha256']
        request = deepcopy(self.request); request['numerics']['drift_cap_ns'] = 1040.
        bridge.W.write(self.extended_directory/'native-request.json', request)
        ready = bridge.W.read(self.pipeline.prefix/'native-ready.json')
        ready['fields']['load_or_solve_seconds'] = 2.3
        ready['request_sha256'] = bridge.W.sha(self.extended_directory/'native-request.json')
        bridge.W.write(self.extended_directory/'native-ready.json', ready)
        with closing(sqlite3.connect(self.extended_directory/'native.sqlite')) as db:
            db.execute('CREATE TABLE unit_fixture (value INTEGER)')
        bridge.W.write(self.extended_directory/'input-group.json', bridge.injection_group(self.history, 2))
        inputs = [bridge.binding(self.pipeline.prefix/name) for name in
            ('plan.json', 'native-request.json', 'native-ready.json', 'native-complete.json', 'native.sqlite')]
        inputs.append(bridge.binding(self.pipeline.output/'observed-context.npz'))
        change = {'numerics.drift_cap_ns': {'original': 1000., 'control': 1040.}}
        plan = {'kind': 'gegi_single_history_extended_native_control_plan_v1', 'ordinal': 2,
            'history_id': self.history['history_id'], 'original_physical_history': deepcopy(self.history),
            'input_sha256': self.partial['input_event_sha256'], 'input_bindings': inputs,
            'producer': bridge.binding(Path(control.finite.__file__)), 'native_groups': 1,
            'new_physical_histories': 0, 'only_request_change': change, 'common_prefix_end_ns': 998.}
        bridge.W.write(self.extended_directory/'plan.json', plan)
        original_proof = control.finite.evaluate_finite_context(self.partial, self.signals,
            self.pipeline.plan['native_channels'], self.request, self.pipeline.times-self.history['onset_ns']).receipt
        new_result = control.finite.evaluate_finite_context(self.extended_event, self.extended_signals,
            self.pipeline.plan['native_channels'], request, self.pipeline.times-self.history['onset_ns'])
        new_proof = new_result.receipt
        # Model a one-bit runtime rounding difference while preserving every
        # physical support field and authenticating each mean's exact bytes.
        original_mean = new_result.signal_mean_V.copy()
        flat = original_mean.ravel(); first_nonzero = np.flatnonzero(flat)[0]
        flat[first_nonzero] = np.nextafter(flat[first_nonzero], np.inf)
        recorded_proof = deepcopy(new_proof)
        recorded_proof['signal_mean_sha256'] = aggregate._array_sha(original_mean, '<f8')
        self.assertNotEqual(recorded_proof['signal_mean_sha256'], new_proof['signal_mean_sha256'])
        np.savez_compressed(self.extended_directory/'finite-mean.npz', signal_mean_V=original_mean,
            sample_time_from_trigger_ns=self.pipeline.times,
            relative_times_ns=self.pipeline.times-self.history['onset_ns'])
        complete = {'kind': 'gegi_single_history_extended_native_control_v1', 'status': 'completed_control',
            'declaration': bridge.binding(self.extended_directory/'plan.json'), 'input_bindings': inputs,
            'ordinal': 2, 'history_id': self.history['history_id'], 'input_sha256': self.partial['input_event_sha256'],
            'original_native_qualified': False, 'original_bindings_unchanged': True, 'accepted_for_finite_use': True,
            'common_prefix_equal': True, 'native_groups': 1, 'new_field_solve': False, 'new_transport_calls': 0,
            'original_native_status': 'step_limit', 'control_native_status': 'step_limit',
            'native_request': bridge.binding(self.extended_directory/'native-request.json'),
            'native_ready': bridge.binding(self.extended_directory/'native-ready.json'),
            'native_store': bridge.binding(self.extended_directory/'native.sqlite'), 'only_request_change': change,
            'common_prefix_end_ns': 998., 'original_finite_proof': original_proof, 'control_finite_proof': recorded_proof,
            'common_prefix_channels': [{'contact_id': cid, 'samples': 999, 'time_bytes_equal': True,
                'charge_bytes_equal': True, 'max_abs_charge_difference_keV': 0.} for cid in bridge.digital.CONTACT_IDS]}
        complete_path = self.extended_directory/'COMPLETE.json'; bridge.W.write(complete_path, complete)
        with self.execution(), patch.object(bridge.storage.Store, 'keys', side_effect=lambda: iter(((2, 0),))):
            declared = control.prepare(self.output, self.base.output, 2, noise_seed=9202, batch_size=3,
                extended_native=self.extended_directory)
        self.assertEqual(declared['window_proof']['conservative_real_support_end_ns'], 1038.)
        self.assertEqual(declared['original_physical_history'], self.history)
        receipt = bridge.W.read(self.output/'finite-proof.json')
        self.assertEqual(receipt['original_extension_signal_mean_sha256'], recorded_proof['signal_mean_sha256'])
        self.assertEqual(receipt['window_proof']['signal_mean_sha256'], new_proof['signal_mean_sha256'])
        self.assertNotEqual(receipt['original_extension_signal_mean_sha256'], declared['mean_sha256'])
        self.assertEqual(receipt['runtime'], {'python': platform.python_version(), 'numpy': np.__version__})
        with np.load(self.output/'signal-mean.npz', allow_pickle=False) as saved:
            self.assertEqual(aggregate._array_sha(saved['signal_mean_V'], '<f8'), declared['mean_sha256'])
        finished = self.run_control()
        self.assertEqual(finished['mean_runtime'], receipt['runtime'])
        self.assertEqual(finished['runtime'], {'python': platform.python_version(), 'numpy': np.__version__})
        with self.execution():
            combined = aggregate.assemble(self.aggregate_output, self.base.output, [self.output])
        self.assertIs(combined['rows'][2]['original_native_qualified'], False)
        complete['control_finite_proof']['required_right_knot_ns'] += 1.
        bridge.W.write(complete_path, complete)
        with self.execution(), patch.object(bridge.storage.Store, 'keys', side_effect=lambda: iter(((2, 0),))), \
                self.assertRaisesRegex(Exception, 'proof'):
            control.prepare(self.root/'reject-support', self.base.output, 2, noise_seed=9202, batch_size=3,
                extended_native=self.extended_directory)
        complete['control_finite_proof']['required_right_knot_ns'] -= 1.
        bridge.W.write(complete_path, complete)
        original_mean_path = self.extended_directory/'finite-mean.npz'
        original_mean_bytes = original_mean_path.read_bytes()
        with np.load(original_mean_path, allow_pickle=False) as saved:
            arrays = {key: saved[key].copy() for key in saved.files}
        arrays['signal_mean_V'][0, -1] += 1e-5
        np.savez_compressed(original_mean_path, **arrays)
        with self.execution(), self.assertRaisesRegex(Exception, 'Original extended-native mean'):
            control.prepare(self.root/'reject-original-mean', self.base.output, 2, noise_seed=9202, batch_size=3,
                extended_native=self.extended_directory)
        original_mean_path.write_bytes(original_mean_bytes)
        # The saved receipt claims equality; prepare must compare actual bytes.
        original_charge = self.extended_signals[3]['signed_induced_keV'][10]
        self.extended_signals[3]['signed_induced_keV'][10] = original_charge+1e-8
        with self.execution(), patch.object(bridge.storage.Store, 'keys', side_effect=lambda: iter(((2, 0),))), \
                self.assertRaisesRegex(Exception, 'common prefix'):
            control.prepare(self.root/'reject-prefix', self.base.output, 2, noise_seed=9202, batch_size=3,
                extended_native=self.extended_directory)
        self.extended_signals[3]['signed_induced_keV'][10] = original_charge
        ready['fields']['unit_saved_field'] = False
        bridge.W.write(self.extended_directory/'native-ready.json', ready)
        complete['native_ready'] = bridge.binding(self.extended_directory/'native-ready.json')
        bridge.W.write(complete_path, complete)
        with self.execution(), self.assertRaisesRegex(Exception, 'fields'):
            control.prepare(self.root/'reject-field', self.base.output, 2, noise_seed=9202, batch_size=3,
                extended_native=self.extended_directory)
        ready['fields']['unit_saved_field'] = True
        # Rehashing an additional request edit cannot disguise a physics change.
        request['numerics']['diffusion'] = True
        bridge.W.write(self.extended_directory/'native-request.json', request)
        ready['request_sha256'] = bridge.W.sha(self.extended_directory/'native-request.json')
        bridge.W.write(self.extended_directory/'native-ready.json', ready)
        complete['native_request'] = bridge.binding(self.extended_directory/'native-request.json')
        complete['native_ready'] = bridge.binding(self.extended_directory/'native-ready.json')
        bridge.W.write(complete_path, complete)
        with self.execution(), self.assertRaisesRegex(Exception, 'Only an explicitly increased drift cap'):
            control.prepare(self.root/'reject-request', self.base.output, 2, noise_seed=9202, batch_size=3,
                extended_native=self.extended_directory)
        bridge.W.write(self.extended_directory/'input-group.json', {'different_original_input': True})
        with self.execution(), self.assertRaisesRegex(Exception, 'original history'):
            control.prepare(self.root/'reject-input', self.base.output, 2, noise_seed=9202, batch_size=3,
                extended_native=self.extended_directory)
        self.assert_originals_unchanged()


if __name__ == '__main__':
    unittest.main()
