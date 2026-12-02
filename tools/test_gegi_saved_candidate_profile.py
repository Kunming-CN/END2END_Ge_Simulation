"""Saved-candidate adapter identity, raw unknown mass and declared source grid."""
from copy import deepcopy
from contextlib import closing
import gzip
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import gegi_saved_candidate_profile as saved


def mode(weight=1., compatible=True):
    return dict(weight=weight, model_compatible=compatible, positions_mm=[[0., 0., 0.], [3., 1., 0.]],
        energies_keV=[98., 542.], cells=[[15, 29], [15, 30]], onset_relative_to_trigger_ns=-2.,
        local_covariance_status='local_linearized', covariance_scope='conditional and unqualified',
        boundaries=[], optimizer_success=False, optimization_status='stopped_no_decrease')


class SavedCandidateProfileTests(unittest.TestCase):
    def test_conditional_marginal_reuses_joint_nodes_with_fixed_energy_and_onset(self):
        original_mode = mode()
        covariance = np.diag([.01, .02, .03, 4., .04, .05, .06, 9., 1.])
        covariance[0, 4] = covariance[4, 0] = .007
        covariance[0, 3] = covariance[3, 0] = .04
        original_mode['joint_covariance'] = covariance.tolist()
        fit = dict(status='fitted', alternatives=[original_mode])
        unchanged = deepcopy(fit)
        with patch.object(saved.uncertainty, 'joint_measure', wraps=saved.uncertainty.joint_measure) as shared:
            measure = saved.position_measure(fit, 'conditional-marginal')
        shared.assert_called_once_with(fit['alternatives'], fit['status'], mode='position_marginal')
        self.assertEqual(len(measure['nodes']), 12)
        self.assertTrue(all(node['weight'] > 0. for node in measure['nodes']))
        self.assertAlmostEqual(sum(node['weight'] for node in measure['nodes']), 1.)
        self.assertTrue(all(node['energies_keV'] == original_mode['energies_keV'] and
                            node['onset_relative_to_trigger_ns'] == original_mode['onset_relative_to_trigger_ns']
                            for node in measure['nodes']))
        self.assertEqual(fit, unchanged)
        self.assertEqual(saved.parser().parse_args(['--output-root', 'unused']).position_mode, 'point')
        self.assertEqual(saved.position_measure(fit), saved.point_mode_measure(fit))

    def test_conditional_missing_covariance_mass_remains_unknown_in_source_response(self):
        supported = mode(.6)
        supported['position_covariance_mm2'] = (np.eye(6)*.01).tolist()
        fit = dict(status='ambiguous', alternatives=[supported, mode(.4)])
        measure = saved.position_measure(fit, 'conditional-marginal')
        self.assertAlmostEqual(measure['represented_mass'], .6)
        self.assertEqual(measure['unknown_mass'], .4)
        self.assertEqual(measure['full_mode_ledger'][1]['unknown_mass'], .4)
        self.assertAlmostEqual(sum(node['weight'] for node in measure['nodes']), .6)
        observation = dict(archive_adc_sha256='adc', archive_record_sha256='record', measured_energy_keV=640.,
                           diagnostic_input_group_ordinals=[2, 5, 6, 7])
        crystal = np.r_[np.eye(3), -np.eye(3)], np.full(6, 10.)
        indexed, models = saved.measured_index(fit, observation, measure, crystal, 2.)
        rate = saved.prepare.photon.PhotonRates(.1, .02, .06)
        data = SimpleNamespace(indexed=indexed, crystal=crystal, kernel={}, sigma_first=2., rates={50.: rate, 1400.: rate},
            closed={key: [dict(model=model, status='unknown')] for key, model in models.items()})
        response = saved.single.CandidateResponse(data, saved.cobalt.LINES[0], [4])
        self.assertAlmostEqual(sum(branch[1] for branch in response.branches[4]), .6)
        self.assertEqual(response.unknown_position_mass[4], .4)
        self.assertIsNone(response.at([20., 0., 0.]))

    def test_reused_escape_bank_uses_strict_readonly_contract_without_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bank = root/'retained.sqlite'
            output_bank = root/'new-output'/'escape.sqlite'
            model = dict(first_fitted_mm=[0., 0., 0.], second_fitted_mm=[3., 1., 0.],
                         measured_second_site_keV=542., sigma_second_keV=2.)
            key = saved.W.digest(model)
            calibration = dict(kernel='k', geometry='g', rates=['r'])
            curve = dict(model=model, status=saved.single.response.tails.VERIFIED, domain_keV=[50., 1400.],
                         comparison=dict(matches_log_target=True))
            with closing(sqlite3.connect(bank)) as db, db:
                db.execute('CREATE TABLE manifest (id INTEGER, recipe TEXT)')
                db.execute('CREATE TABLE curves (curve TEXT, summary TEXT)')
                db.execute('INSERT INTO manifest VALUES (1,?)', (json.dumps(dict(calibration=calibration)),))
                db.execute('INSERT INTO curves VALUES (?,?)', (key, json.dumps(curve)))
            before = saved.W.sha(bank)
            closed, bindings = saved.escape_inputs([bank], output_bank, {key: model}, dict(nonempty_basis=True),
                                                   [], calibration, 'normal')
            self.assertEqual(closed[key], [curve])
            self.assertEqual(bindings, [dict(ref=str(bank), sha256=before)])
            self.assertFalse(output_bank.parent.exists())
            self.assertEqual(saved.W.sha(bank), before)
            with self.assertRaises(saved.W.ControlError):
                saved.escape_inputs([bank], output_bank, {key: model}, dict(nonempty_basis=True), [],
                                    dict(calibration, kernel='different'), 'normal')
            with self.assertRaises(saved.W.ControlError):
                saved.escape_inputs([bank], bank, {key: model}, dict(nonempty_basis=True), [], calibration, 'normal')
            self.assertEqual(saved.W.sha(bank), before)

    def test_conditional_geometry_weights_do_not_discard_raw_unknown_mass(self):
        fit = dict(status='ambiguous', alternatives=[mode(.6), mode(.4, False)])
        measure = saved.point_mode_measure(fit)
        self.assertEqual(measure['represented_mass'], .6)
        self.assertEqual(measure['unknown_mass'], .4)
        self.assertEqual([n['weight'] for n in measure['nodes']], [.6])
        self.assertEqual([n['conditional_weight'] for n in measure['normalized_conditional_geometry_measure']], [1.])
        observation = dict(archive_adc_sha256='adc', archive_record_sha256='record', measured_energy_keV=640.,
                           diagnostic_input_group_ordinals=[2, 5, 6, 7])
        crystal = np.r_[np.eye(3), -np.eye(3)], np.full(6, 10.)
        indexed, models = saved.measured_index(fit, observation, measure, crystal, 2.)
        rate = saved.prepare.photon.PhotonRates(.1, .02, .06)
        data = SimpleNamespace(indexed=indexed, crystal=crystal, kernel={}, sigma_first=2., rates={50.: rate, 1400.: rate},
            closed={key: [dict(model=model, status='unknown')] for key, model in models.items()})
        response = saved.single.CandidateResponse(data, saved.cobalt.LINES[0], [4])
        self.assertAlmostEqual(sum(branch[1] for branch in response.branches[4]), .6)
        self.assertEqual(response.unknown_position_mass[4], .4)
        self.assertIsNone(response.at([20., 0., 0.]))

    def test_grid_is_an_explicit_original_plan_subset(self):
        plan = dict(trial_grid=dict(origin_mm=[0., 0., 0.], radii_mm=[20., 50., 100.],
                                    unit_vectors=[[1., 0., 0.], [0., 1., 0.]]))
        grid, points = saved.declared_grid(plan, [0, 2])
        self.assertEqual(grid['radii_mm'], [20., 100.])
        np.testing.assert_array_equal(points, [[20., 0., 0.], [0., 20., 0.], [100., 0., 0.], [0., 100., 0.]])
        with self.assertRaises(saved.W.ControlError):
            saved.declared_grid(plan, [0, 0])

    def test_saved_adc_interface_identity_and_bound_covariance_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            observation = dict(original_trigger_id=4, archive_adc_sha256='adc', adc_window_volts_sha256=
                               saved.storage.sha(np.zeros((34, 2), dtype='<f8')))
            observation_path = root/'observation.json'
            saved.W.write(observation_path, observation)
            with (root/'adc.npz').open('xb') as stream:
                np.savez(stream, **{'4': np.zeros((34, 2), dtype='<i4')})
            geometry = root/'geometry.gdml'
            geometry.write_text('bound geometry', encoding='utf-8')
            retained = mode()
            retained['joint_covariance'] = np.eye(9).tolist()
            fit = dict(case_id='trigger4', observation_id=4, original_trigger_id=4, status='fitted',
                original_status='unknown_model_incompatible', optimization_status='stopped_no_decrease', alternatives=[retained],
                source_adc_identity=dict(archive_adc_sha256='adc', voltage_window_sha256=observation['adc_window_volts_sha256'],
                    file_binding=dict(ref='adc.npz', sha256=saved.W.sha(root/'adc.npz')),
                    input_binding=dict(candidate_observation=dict(ref='observation.json', sha256=saved.W.sha(observation_path)))))
            fit_path = root/'fits.json.gz'
            fit_path.write_bytes(gzip.compress(json.dumps(dict(fits=[fit])).encode()))
            fit_bytes = fit_path.read_bytes()
            case = dict(case_id='trigger4', observation_id=4, original_trigger_id=4, status='fitted',
                position_fit_state=saved.uncertainty.fit_state(fit), conditional_represented_mass=1., conditional_unknown_mass=0.,
                orders=[dict(site_index_order=order, diagnostic_prior=.5) for order in ([0, 1], [1, 0])])
            interface = dict(input_sha256=dict(native_local_fits=saved.W.sha(fit_path), geometry=saved.W.sha(geometry)), cases=[case])
            interface_path = root/'interface.json'
            saved.W.write(interface_path, interface)
            original = deepcopy(retained['joint_covariance'])
            with patch.object(saved.W, 'ROOT', root):
                loaded, _, _, measure = saved.candidate_inputs(fit_path, interface_path, observation_path, geometry)
                self.assertEqual(loaded['alternatives'][0]['joint_covariance'], original)
                self.assertEqual(measure['integration_mode'], 'conditional_sealed_point_modes')
                self.assertEqual(fit_path.read_bytes(), fit_bytes)
                case['original_trigger_id'] = 5
                saved.W.write(interface_path, interface)
                with self.assertRaises(saved.W.ControlError):
                    saved.candidate_inputs(fit_path, interface_path, observation_path, geometry)

    def test_postfit_scoring_waits_for_seal_and_uses_original_truth_identity_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root/'output'
            output.mkdir()
            truth_path = root/'same-event.json'
            truth = dict(original_trigger_id=4, acquisition_id='normal-entry-corrected-100-dec01',
                original_candidate=dict(archive_adc_sha256='adc', voltage_window_sha256='volts'),
                source_truth_for_scoring_only=dict(position_global_mm=[40., 0., 40.], depositing_emission_id=['run', 79, 13]),
                current_transport_identity=dict(block_index=1, driver_id=79, new_parent_decay_id=79, parent_decay_id=79,
                    initial_daughter_id=None, source_id='co60_point_decay_v1', transport_event_id=29),
                association=dict(current_group_ordinal=7), native_group=dict(group_id=0),
                partial_absorption=dict(status='not_full_absorption_at_photon_birth_energy'))
            saved.W.write(truth_path, truth)
            with self.assertRaises(FileNotFoundError):
                saved.score_after(output, truth_path, saved.W.sha(truth_path))
            result = dict(original_trigger_id=4, model_condition='conditional_on_declared_cobalt_model',
                original_adc_identity=dict(archive_adc_sha256='adc', voltage_window_sha256='volts'),
                continuous_fit=dict(selected=dict(source_mm=[20., 0., 0.])))
            saved.write_new(output/'profile.json', result)
            digest = saved.W.sha(output/'profile.json')
            saved.write_new(output/'COMPLETE.json', dict(status='sealed_before_truth_score', artifacts={'profile.json': digest}))
            actual = saved.score_after(output, truth_path, saved.W.sha(truth_path))
            self.assertEqual(actual['current_transport_identity']['driver_id'], 79)
            self.assertEqual(actual['current_transport_identity']['transport_event_id'], 29)
            self.assertEqual(actual['current_input_group_ordinal'], 7)
            self.assertEqual(actual['current_native_group_id'], 0)
            self.assertAlmostEqual(actual['direction_error_deg'], 45.)
            self.assertEqual(saved.W.sha(output/'profile.json'), digest)


if __name__ == '__main__':
    unittest.main()
