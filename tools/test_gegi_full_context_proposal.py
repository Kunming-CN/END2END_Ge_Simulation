"""Saved-node stencil, full-window nuisance projection and slot identities."""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import gegi_full_context_proposal as P


class FullContextProposalTests(unittest.TestCase):
    def test_raw_stencil_matches_closed_form_spatial_energy_and_onset_derivatives(self):
        times = np.arange(-620., 981., 20.)
        channel = np.arange(1., 35.)[:, None]
        point = np.asarray([1., 2., 3., 50., 4., 5., 6., 70., -3.5]); cells = [[3, 24], [11, 29]]
        def response(xyz, cell, onset):
            amplitude = np.dot(xyz, [1., 2., 3.])+cell[0]
            return channel*amplitude*((times-onset)/1000.)**2
        frozen = point.copy()
        prediction, jacobian = P.linearize(point, cells, response)
        t = (times-point[-1])/1000.; expected = []; onset = np.zeros((34, len(times)))
        for (*xyz, energy), cell in zip(point[:-1].reshape(-1, 4), cells, strict=True):
            for coefficient in (1., 2., 3.):
                expected.append((energy*channel*coefficient*t**2).ravel())
            amplitude = np.dot(xyz, [1., 2., 3.])+cell[0]
            expected.append((channel*amplitude*t**2).ravel())
            onset += -2*energy*channel*amplitude*t/1000.
        expected.append(onset.ravel())
        np.testing.assert_allclose(jacobian, np.column_stack(expected), rtol=2e-10, atol=2e-8)
        np.testing.assert_allclose(prediction, P.predict(point, cells, response), rtol=0., atol=0.)
        np.testing.assert_array_equal(point, frozen)

    def test_required_nodes_are_exact_and_missing_nodes_are_not_approximated(self):
        point = np.asarray([1., 2., 3., 50., 4., 5., 6., 70., -3.5]); cells = [[3, 24], [11, 29]]
        required = P.required_nodes(point, cells)
        self.assertEqual(len(required), 14)
        response = P.SavedResponses(np.arange(-80., 481., 20.))
        center = required[0]
        response.catalog_source(Path('synthetic-source'), [{'cell': center['cell'], 'position_mm': center['position_mm']}], [])
        self.assertEqual(len(response.missing(required)), 13)
        nearby = dict(center, position_mm=[np.nextafter(center['position_mm'][0], 2.), *center['position_mm'][1:]])
        self.assertEqual(response.missing([nearby]), [nearby])
        with self.assertRaisesRegex(P.W.ControlError, 'missing; no new point'):
            response(required[1]['position_mm'], required[1]['cell'], -3.5)
        self.assertEqual(response.nodes, {})

    def test_full81_qr_removes_both_poles_and_keeps_channel_major_shape(self):
        times = np.arange(-620., 981., 20.)
        poles = np.exp(-times[:, None]/np.asarray(P.metric.window.POLE_TAUS_NS))
        normalized = poles/np.linalg.norm(poles, axis=0)
        homogeneous = np.stack([(i+1)*normalized[:, 0]+(34-i)*normalized[:, 1] for i in range(34)])
        residual = P.project_two(homogeneous, times)
        self.assertLessEqual(np.linalg.norm(residual), len(times)*np.finfo(float).eps*np.linalg.norm(homogeneous))
        values = np.arange(34*len(times)*9, dtype=float).reshape(34*len(times), 9)/1e4
        frozen = values.copy(); projected = P.project_two(values, times)
        np.testing.assert_allclose(P.project_two(projected, times), projected, rtol=2e-13, atol=2e-13)
        self.assertEqual(projected.shape, values.shape)
        np.testing.assert_array_equal(values, frozen)

    def test_ordered_history_is_restored_to_original_fit_slots(self):
        history = {'sampling_site_permutation': [1, 0], 'r1_mm': [1., 2., 3.], 'r2_mm': [4., 5., 6.],
                   'deposited_energies_keV': [542., 98.], 'onset_ns': -3.}
        np.testing.assert_array_equal(P.history_parameters(history), [4., 5., 6., 98., 1., 2., 3., 542., -3.])

    def test_missing_candidate_nodes_remain_unavailable_without_linearization(self):
        base = {'kind': P.KIND, 'original_fit_mean': [1., 2., 3., 50., 4., 5., 6., 70., -3.5]}
        responses = P.SavedResponses(np.arange(-620., 981., 20.))
        with patch.object(P, 'linearize', side_effect=AssertionError('Missing nodes were computed')):
            shape, numerical = P._numerical_shape(None, base, {}, {'cells': [[3, 24], [11, 29]]},
                responses, None, responses.times, None, None, 29)
        self.assertEqual(shape['status'], 'unavailable_missing_saved_nodes')
        self.assertEqual(len(shape['missing_nodes']), 14)
        self.assertIsNone(numerical)

    def test_candidate_context_keeps_original_id_ADC_record_and_clock(self):
        import gegi_candidate_storage as candidates
        with tempfile.TemporaryDirectory(dir=P.W.ROOT/'.local') as temporary:
            root = Path(temporary);archive = root/'candidates.sqlite';observation = root/'observation.json'
            with closing(sqlite3.connect(archive)) as db:
                db.execute('CREATE TABLE triggers (trigger_id INTEGER, adc_sha256 TEXT, record_sha256 TEXT)')
                db.execute('INSERT INTO triggers VALUES (17,"original_adc","original_record")')
                db.commit()
            P.W.write(observation, {'original_trigger_id': 17, 'archive_adc_sha256': 'original_adc',
                'archive_record_sha256': 'original_record', 'adc_window_volts_sha256': 'original_window', 'trigger_time_ns': 620.})
            bind = lambda p: {'ref': p.relative_to(P.W.ROOT).as_posix(), 'sha256': P.W.sha(p)}
            fit = {'original_trigger_id': 17, 'source_adc_identity': {'archive_adc_sha256': 'original_adc',
                'voltage_window_sha256': 'original_window',
                'input_binding': {'candidate_archive': bind(archive), 'candidate_observation': bind(observation)}}}
            codes = np.zeros((34, 81), dtype=np.int16);codes[0, 60] = -9
            record = {'trigger_id': 17, 'decision': 'candidate', 'trigger_time_ns': 620.,
                'context': {'adc_codes': codes, 'first_sample_index': 0, 'stop_sample_index': 81,
                    'sample_period_ns': 20., 'adc_phase_ns': 0.}}
            original = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in (archive, observation)}
            with patch.object(candidates, 'load_candidate', return_value=record) as reader:
                values, times, pre, binding = P._candidate_context(P.Inputs(P.W.ROOT), fit, archive)
                reader.assert_called_once_with(archive, 17)
                np.testing.assert_array_equal(values, codes*P.digital._LSB_V)
                np.testing.assert_array_equal(times, np.arange(-620., 981., 20.))
                self.assertEqual(pre, 29);self.assertEqual(binding, bind(archive))
                changed = {**fit, 'original_trigger_id': 18}
                with self.assertRaisesRegex(P.W.ControlError, 'original candidate ID'):
                    P._candidate_context(P.Inputs(P.W.ROOT), changed, archive)
                with closing(sqlite3.connect(archive)) as db:
                    db.execute('UPDATE triggers SET record_sha256="another_record"')
                    db.commit()
                fit['source_adc_identity']['input_binding']['candidate_archive'] = bind(archive)
                with self.assertRaisesRegex(P.W.ControlError, 'scalar/context record'):
                    P._candidate_context(P.Inputs(P.W.ROOT), fit, archive)
            self.assertEqual((observation.read_bytes(), observation.stat().st_mtime_ns), original[observation])

    def test_candidate_entry_cannot_bypass_unknown_or_excluded_modes(self):
        from test_gegi_latent_candidate_fit import CandidateFitInputTests
        fixture = CandidateFitInputTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        fixture.seal(change=lambda plan, modes, aggregate: aggregate.update(status='unknown_model_incompatible'))
        with self.assertRaisesRegex(P.W.ControlError, 'ambiguity and unknown support'):
            P.build_candidate(P.W.ROOT, fixture.root, fixture.root/'absent-archive.sqlite', fixture.case_id)
        fixture.seal()
        with self.assertRaisesRegex(P.W.ControlError, 'unique retained candidate representative'):
            P.build_candidate(P.W.ROOT, fixture.root, fixture.root/'absent-archive.sqlite', 'trigger-137-mode-2')

    def test_shared_full_context_shape_reproduces_old_crop_and_loads_existing_schema(self):
        import gegi_candidate_latent_prepare as prepare
        import gegi_latent_history_proposal as proposal
        with tempfile.TemporaryDirectory(dir=P.W.ROOT/'.local') as temporary:
            root = Path(temporary);adc = root/'adc.npz';np.savez(adc, **{'17': np.zeros((34, 29), dtype=np.int16)})
            binding = proposal.binding(adc);times = np.arange(-620., 981., 20.)
            old_times = np.arange(-80., 481., 20.);crop = np.flatnonzero((times >= -80.) & (times <= 480.))
            rng = np.random.default_rng(17)
            prediction = rng.normal(size=(34, 81));raw_j = rng.normal(size=(34*81, 9))
            old_j = raw_j.reshape(34, 81, 9)[:, crop, :]
            old_arrays = (prediction[:, crop], P.project_one(prediction[:, crop], old_times).ravel(),
                np.column_stack([P.project_one(old_j[:, :, i], old_times).ravel() for i in range(9)]))
            point = [1., 2., 3., 50., 4., 5., 6., 70., -3.5]
            base = {'kind': P.KIND, 'case_id': 'trigger-17-mode-0', 'original_trigger_id': 17,
                'original_fit_mean': point, 'parameter_order': proposal.PARAMETERS,
                'original_fit_binding': binding, 'source_adc_identity': {'original': 'adc'},
                'position_frame': 'canonical_native_detector_local_mm', 'observation_binding': binding, 'scope': 'Unit proposal.'}
            responses = SimpleNamespace(missing=lambda needed: [], load=lambda needed: None, receipts=[])
            inputs = P.Inputs(P.W.ROOT)
            with patch.object(P, 'linearize', return_value=(prediction, raw_j)):
                shape, numerical = P._numerical_shape(inputs, base, {'noise_model': {'sigma_V': 1.}},
                    {'cells': [[3, 24], [11, 29]], 'source_adc': binding, 'observation_id': 17}, responses,
                    np.zeros((34, 81)), times, old_arrays, np.eye(9), 29)
            self.assertIsNotNone(numerical);self.assertEqual(shape['status'], 'available')
            self.assertTrue(shape['crop_validation']['prediction_exact'])
            self.assertEqual(shape['crop_validation']['residual_max_abs_error'], 0.)
            self.assertEqual(shape['crop_validation']['jacobian_max_abs_error'], 0.)
            shape['input_bindings'] = inputs.unchanged();path = root/'shape.json';P.W.write(path, shape)
            fit = {'case_id': base['case_id'], 'original_trigger_id': 17, 'mean': point,
                'full_parameter_order': proposal.PARAMETERS, 'bindings': {'final_fit': binding},
                'source_adc_identity': base['source_adc_identity'], 'position_frame': base['position_frame']}
            loaded = prepare.load_numerical_shape({'numerical_shape': proposal.binding(path)}, fit)
            self.assertEqual(loaded['mean'], shape['proposal_mean'])
            self.assertEqual(loaded['joint_metric'], shape['proposal_metric_matrix'])

    def test_cli_accepts_candidate_archive_and_keeps_legacy_arguments(self):
        with tempfile.TemporaryDirectory(dir=P.W.ROOT/'.local') as temporary:
            root = Path(temporary)
            for extra, expected in ((['--archive', str(root/'archive.sqlite')], 'candidate'),
                                    (['--full-context', str(root/'full'), '--run-complete', str(root/'run.json')], 'legacy')):
                argv = ['proposal', '--fit-root', str(root/'fit'), '--case-id', 'declared-case',
                        '--output', str(root/(expected+'.json'))]+extra
                with patch.object(sys, 'argv', argv), patch.object(P, 'build_candidate', return_value={'status': 'unit'}) as candidate, \
                        patch.object(P, 'build', return_value={'status': 'unit'}) as legacy:
                    P.main()
                self.assertEqual(candidate.call_count, int(expected == 'candidate'))
                self.assertEqual(legacy.call_count, int(expected == 'legacy'))


if __name__ == '__main__':
    unittest.main()
