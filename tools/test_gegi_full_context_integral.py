"""Full-context adapter wiring, unchanged latent weights and stage identity."""
from copy import deepcopy
from contextlib import closing, contextmanager
import json
import math
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

import gegi_full_context_integral as full
import gegi_candidate_latent_integral as integral
import gegi_conditional_adc_context as context
import gegi_candidate_adc_window as old_window
import gegi_physical_history_native as bridge
from test_gegi_digital_readout import CHANNELS
from test_gegi_pulse_stream import pulse


class DeclaredContext:
    instances = []

    def __init__(self, codes, times_ns, **kwargs):
        self.codes = np.asarray(codes); self.times_ns = np.asarray(times_ns)
        self.pre = np.flatnonzero(self.times_ns < kwargs['onset_support_ns'][0])
        self.means = []; self.__class__.instances.append(self)

    def log_likelihood(self, mean):
        self.means.append(np.asarray(mean).copy())
        if len(self.means) == 1:
            return {'kind': context.KIND, 'status': 'completed', 'log_probability': math.log(.25)}
        return {'kind': context.KIND, 'status': 'unknown_quadrature', 'log_probability': None, 'unknown_probability_bounds': [0., 1.]}


class FullContextIntegralTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=bridge.W.ROOT/'.local')
        self.addCleanup(temporary.cleanup); self.root = Path(temporary.name)
        self.prefix = self.root/'prefix'; self.prefix.mkdir(); self.output = self.root/'full-context'
        self.archive = self.root/'toy-archive.sqlite'; self.archive.write_bytes(b'unit fixture archive binding')
        self.old_times = np.arange(-80., 481., 20.); self.times = np.arange(-620., 981., 20.)
        self.codes = np.zeros((34, len(self.times)), dtype=np.int16)
        for filename in ('old-observation.json', 'old-observation-plan.json'):
            bridge.W.write(self.root/filename, {'kind': 'unit_old_observation_binding'})
        np.savez_compressed(self.root/'old-adc.npz', **{'4': np.zeros((34, 29), dtype=np.int16)})
        observation = {'original_trigger_id': 4, 'document': bridge.binding(self.root/'old-observation.json'),
            'codes_file': bridge.binding(self.root/'old-adc.npz'), 'bindings': {'original_trigger_id': 4,
                'plan': bridge.binding(self.root/'old-observation-plan.json'),
                'original_archive_adc_sha256': 'unit_original_adc', 'original_archive_record_sha256': 'unit_original_record'}}
        histories = []
        for i in range(4):
            histories.append({'history_id': f'original-row-{i}', 'ordinal': i, 'stratum_id': 'line-0:escape',
                'draw_index': i, 'branch': 'escape', 'incident_keV': 1173.228, 'status': 'physical_zero',
                'sampled_component_index': i//2, 'component_draw_index': i % 2,
                'allocation_importance_factor': 1., 'log_allocation_importance_factor': 0.,
                'log_importance_weight_before_draw_average': None, 'physical_unknown': False,
                'log_unknown_importance_upper_bound_before_draw_average': None,
                'onset_ns': 17.3 if i == 3 else 0., 'first_mm': [0., 0., 0.], 'second_mm': [1., 0., 0.],
                'interaction_offsets_ns': [0., 1./bridge.C_MM_PER_NS], 'deposited_energies_keV': [100., 100.],
                'native_requestable': i in (0, 3), 'source_id': 'toy_source', 'sobol_row_index': None})
        histories[0].update(log_importance_weight_before_draw_average=math.log(8.), status='weighted_known_history')
        histories[2].update(log_importance_weight_before_draw_average=math.log(16.), status='weighted_known_history')
        histories[3].update(physical_unknown=True, log_unknown_importance_upper_bound_before_draw_average=math.log(24.),
                            status='unknown_physical_density')
        self.plan = {'kind': integral.KIND, 'histories': histories,
            'strata': [{'stratum_id': 'line-0:escape', 'branch': 'escape', 'incident_keV': 1173.228, 'proposal_count': 4,
                'sampling_design': 'fixed_component_counts', 'component_counts': [2, 2], 'component_masses': [.5, .5]}],
            'sample_time_from_trigger_ns': self.old_times.tolist(), 'onset_support_ns': [-40., 20.],
            'original_trigger_id': 4, 'source_mm': [10., 0., 10.], 'source_choice': 'toy declaration',
            'observation': observation, 'native_channels': CHANNELS,
            'native_response_identity': {'kind': 'toy_retained_identity'}}
        bridge.W.write(self.prefix/'plan.json', self.plan)
        bridge.W.write(self.prefix/'native-ready.json', {'channels': CHANNELS, 'new_field_solve': False})
        bridge.W.write(self.prefix/'native-request.json', {'kind': 'toy_existing_request'})
        self.records = []
        for i, h in enumerate(histories):
            digest = bridge.storage.sha(bridge.storage.encoded(bridge.injection_group(h, i))) if h['native_requestable'] else None
            self.records.append({'history_id': h['history_id'], 'ordinal': i, 'native_qualified': i in (0, 3),
                'status': 'native_qualified' if i in (0, 3) else 'unknown_native' if i == 2 else 'not_requested',
                'input_sha256': digest})
        self.complete = {'kind': integral.KIND, 'records': self.records, 'elapsed_seconds': 1.,
            'native_response_identity': self.plan['native_response_identity'], 'new_field_solve': False}
        bridge.W.write(self.prefix/'native-complete.json', self.complete)
        with closing(sqlite3.connect(self.prefix/'native.sqlite')) as db:
            db.execute('CREATE TABLE unit_fixture (value INTEGER)')
        self.signals = pulse((3, 24), 200.)
        prepared_pulse = bridge.pulse.prepare_native(self.signals, CHANNELS, terminal_complete=True)
        self.expected = {}; old = {}
        for i in (0, 3):
            relative = self.times-histories[i]['onset_ns']; value = np.zeros((34, len(self.times)))
            active = relative >= 0.; value[:, active] = bridge.pulse._sample_pulse(prepared_pulse, relative[active])
            self.expected[str(i)] = value
            old[str(i)] = value[:, (self.times >= -80.) & (self.times <= 480.)].copy()
        np.savez_compressed(self.prefix/'signal-means.npz', **old)
        DeclaredContext.instances = []

    @contextmanager
    def original_prefix(self):
        # The old prefix's validation is independently covered. Keep new stage
        # checks real, while admitting this small explicit retained-pulse fixture.
        with patch.object(full.integral, 'checked', return_value=(self.prefix, self.plan)), \
                patch.object(full.integral, 'checked_complete', return_value=self.complete):
            yield

    def prepare_fixture(self):
        archive_db = MagicMock()
        archive_db.execute.return_value.fetchone.return_value = ('unit_original_adc', 'unit_original_record')
        def open_readonly(path):
            return archive_db if Path(path) == self.archive else sqlite3.connect(path)
        def native_read(store, ordinal, group, *, with_signals):
            self.assertEqual(group, 0); self.assertTrue(with_signals)
            event = {'status': 'completed', 'input_event_sha256': self.records[ordinal]['input_sha256'],
                'steps': [{'endpoints': [{'status': 'contact', 'contact_ids': [cid], 'step_limit_reached': False}
                                        for cid in (3, 24)]}]}
            return event, self.signals
        record = {'decision': 'candidate', 'trigger_time_ns': 620., 'readout': {'unit_original_readout': True},
            'context': {'adc_codes': self.codes, 'first_sample_index': 0, 'stop_sample_index': 81,
                        'sample_period_ns': 20., 'adc_phase_ns': 0.}}
        old_observation = {'bindings': self.plan['observation']['bindings'], 'times_ns': self.old_times,
                           'codes': np.zeros((34, 29), dtype=np.int16)}
        with self.original_prefix(), \
                patch.object(full.candidates, '_open_readonly', side_effect=open_readonly), \
                patch.object(full.candidates, 'load_candidate', return_value=record), \
                patch.object(full.candidates.stream, 'replay_readout_context', return_value=record['readout']), \
                patch.object(old_window, 'load_observation', return_value=old_observation), \
                patch.object(full.bridge.storage.Store, 'read', autospec=True, side_effect=native_read), \
                patch.object(full.bridge.storage.Store, 'keys', return_value=iter(((0, 0), (3, 0)))), \
                patch.object(full.bridge.native.response, 'ResidentWorker', side_effect=AssertionError('Preparation started native')):
            return full.prepare(self.output, self.prefix, self.archive, 4)

    def test_prepare_resamples_saved_pulses_and_binds_exact_original_crop_without_native(self):
        original_histories = deepcopy(self.plan['histories']); original_strata = deepcopy(self.plan['strata'])
        prepared = self.prepare_fixture()
        self.assertFalse(prepared['native_started'])
        self.assertEqual(prepared['measurement_contract']['kind'], full.MEASUREMENT_KIND)
        self.assertEqual(prepared['measurement_contract']['full_shape'], [34, 81])
        self.assertEqual(prepared['measurement_contract']['conditioned_codes'], 34*29)
        self.assertEqual(len(prepared['rows']), 4)
        with np.load(self.output/'signal-means.npz') as means, np.load(self.prefix/'signal-means.npz') as old:
            self.assertEqual(set(means.files), {'0', '3'})
            for key in means.files:
                np.testing.assert_array_equal(means[key], self.expected[key])
                np.testing.assert_array_equal(means[key][:, prepared['original_crop_indices']], old[key])
        self.assertEqual(self.plan['histories'], original_histories)
        self.assertEqual(self.plan['strata'], original_strata)

    def test_score_calls_full_context_and_keeps_old_weights_zero_unknown_and_N(self):
        prepared = self.prepare_fixture()
        with self.original_prefix(), patch.object(context, 'ConditionalContext', DeclaredContext), \
                patch.object(old_window, 'prepare_window', side_effect=AssertionError('Used old29 adapter')), \
                patch.object(full.integral, 'score_history', wraps=integral.score_history) as scorer:
            result = full.score(self.output)
        self.assertEqual(scorer.call_count, 4)
        self.assertEqual(len(DeclaredContext.instances), 1)
        used = DeclaredContext.instances[0]
        self.assertEqual(used.codes.shape, (34, 81))
        np.testing.assert_array_equal(used.times_ns, self.times)
        self.assertEqual(len(used.pre), 29)
        self.assertEqual(len(used.means), 2)
        for mean, key in zip(used.means, ('0', '3'), strict=True):
            np.testing.assert_array_equal(mean, self.expected[key])
        rows = result['rows']; summary = result['summary']
        self.assertEqual([r['history_id'] for r in rows], [h['history_id'] for h in self.plan['histories']])
        self.assertEqual([r['status'] for r in rows], ['computed', 'known_physical_zero', 'unknown_native', 'unknown_quadrature'])
        self.assertAlmostEqual(summary['log_known_mc_numerator'], math.log(.5), places=14)
        self.assertAlmostEqual(summary['log_estimated_unknown_numerator_upper_bound'], math.log(10.), places=14)
        self.assertEqual(summary['unknown_rows'], 2)
        self.assertEqual(summary['strata'][0]['known']['proposal_count'], 4)
        self.assertEqual(summary['strata'][0]['component_counts'], [2, 2])
        for row, history in zip(rows, self.plan['histories'], strict=True):
            for key in ('log_importance_weight_before_draw_average', 'sampled_component_index',
                        'component_draw_index', 'allocation_importance_factor'):
                self.assertEqual(row[key], history[key])
        self.assertEqual(result['measurement_contract'], prepared['measurement_contract'])
        with self.original_prefix(), patch.object(context, 'ConditionalContext', side_effect=AssertionError('Recomputed completed score')):
            self.assertEqual(full.score(self.output), result)

    def test_preparation_rejects_a_changed_original_mean_crop(self):
        with np.load(self.prefix/'signal-means.npz') as old:
            changed = {key: old[key].copy() for key in old.files}
        changed['0'][0, 0] = 1e-9
        np.savez_compressed(self.prefix/'signal-means.npz', **changed)
        with self.assertRaisesRegex(Exception, 'original short-window mean byte'):
            self.prepare_fixture()
        self.assertFalse((self.output/'prepared.json').exists())

    def test_old_measurement_rows_and_changed_prepared_source_cannot_resume(self):
        self.prepare_fixture()
        with self.original_prefix(), patch.object(context, 'ConditionalContext', DeclaredContext):
            result = full.score(self.output)
        old_target = deepcopy(result); old_target['bindings']['measurement_kind'] = 'old_two_pre_code_target'
        bridge.W.write(self.output/'score.json', old_target)
        with self.original_prefix(), self.assertRaisesRegex(Exception, 'different prepared inputs or ADC target'):
            full.score(self.output)
        old_rows = deepcopy(result); old_rows['rows'][0]['response']['kind'] = old_window.KIND
        bridge.W.write(self.output/'score.json', old_rows)
        with self.original_prefix(), self.assertRaisesRegex(Exception, 'old ADC target'):
            full.score(self.output)
        bridge.W.write(self.output/'score.json', result)
        bad_summary = deepcopy(result)
        bad_summary['summary']['log_known_mc_numerator'] += 1.
        bridge.W.write(self.output/'score.json', bad_summary)
        with self.original_prefix(), self.assertRaisesRegex(Exception, 'summary'):
            full.score(self.output)
        bridge.W.write(self.output/'score.json', result)
        prepared = bridge.W.read(self.output/'prepared.json')
        prepared['source_sha256']['tools/gegi_full_context_integral.py'] = '0'*64
        bridge.W.write(self.output/'prepared.json', prepared)
        with self.original_prefix(), self.assertRaisesRegex(Exception, 'Full-context producer changed'):
            full.score(self.output)


if __name__ == '__main__':
    unittest.main()
