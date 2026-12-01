"""Check joint moments, discrete identities, unknown mass and source adapters."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import gegi_joint_position_measure as measure
import gegi_candidate_empirical_prepare as prepare
import gegi_empirical_measured_grid as response


def alternative(weight=1., covariance=None):
    return dict(weight=weight, positions_mm=[[0., 0., 0.], [3., 1., 0.]],
                energies_keV=[180., 420.], onset_relative_to_trigger_ns=3.2,
                position_covariance_mm2=covariance, cells=[[3, 29], [10, 23]])


def trigger(pair):
    return dict(original_trigger_id=11, pairs=[dict(pair_index=0, original_pair_mass=1.,
        fitted_vertices_mm=pair['positions_mm'], measured_site_energies_keV=pair['energies_keV'],
        cells=pair['cells'], position_alternatives=[pair], orders=[dict(site_index_order=order,
            lines=[dict(incident_line_keV=661.657, status='prepared_conditional_state')])
            for order in ([0, 1], [1, 0])])])


class JointPositionMeasureTests(unittest.TestCase):
    def test_exact_zero_limit_is_one_declared_point(self):
        mode = alternative(covariance=np.zeros((6, 6)).tolist())
        result = measure.joint_measure([mode])
        self.assertEqual(result['represented_mass'], 1.)
        self.assertEqual(result['unknown_mass'], 0.)
        self.assertEqual(len(result['nodes']), 1)
        self.assertEqual(result['nodes'][0]['positions_mm'], mode['positions_mm'])

    def test_full_joint_units_and_correlations_match_moments(self):
        rng = np.random.default_rng(26012026)
        # Deliberately mix mm, keV, ns scales and strong off-diagonal terms.
        root = rng.normal(size=(9, 5))*np.asarray([.3, .2, .1, 4., .6, .4, .2, 6., 7.])[:, None]
        covariance = root@root.T
        mode = alternative()
        mode['joint_covariance'] = covariance.tolist()
        result = measure.joint_measure([mode], mode='full_joint_sensitivity')
        matrix = np.asarray([np.r_[np.column_stack((node['positions_mm'], node['energies_keV'])).ravel(),
                                     node['onset_relative_to_trigger_ns']] for node in result['nodes']])
        weights = np.asarray([node['weight'] for node in result['nodes']])
        expected = np.r_[np.column_stack((mode['positions_mm'], mode['energies_keV'])).ravel(), 3.2]
        np.testing.assert_allclose(weights@matrix, expected, atol=1e-12)
        centered = matrix-expected
        np.testing.assert_allclose((centered.T*weights)@centered, covariance, atol=2e-11)
        self.assertEqual(len(result['nodes']), 10)

    def test_common_translation_keeps_both_vertices_correlated(self):
        root = np.r_[np.eye(3), np.eye(3)]*.2
        mode = alternative(covariance=(root@root.T).tolist())
        result = measure.joint_measure([mode])
        for node in result['nodes']:
            np.testing.assert_allclose(np.diff(node['positions_mm'], axis=0), [[3., 1., 0.]], atol=1e-14)

    def test_discrete_modes_and_unknown_mass_are_not_renormalized(self):
        known = alternative(.3, np.zeros((6, 6)).tolist())
        unknown = alternative(.5)
        result = measure.joint_measure([known, unknown], 'ambiguous')
        self.assertAlmostEqual(result['represented_mass'], .3)
        self.assertAlmostEqual(result['unknown_mass'], .7)
        self.assertEqual(result['nodes'][0]['weight'], .3)
        self.assertEqual(result['nodes'][0]['alternative_index'], 0)
        incompatible = measure.joint_measure([dict(known, weight=1.)], 'unknown_model_incompatible')
        self.assertEqual(incompatible['nodes'], [])
        self.assertEqual(incompatible['unknown_mass'], 1.)

    def test_weight_roundoff_does_not_invent_unknown_but_tiny_explicit_unknown_survives(self):
        known = alternative(float(np.nextafter(1., 0.)), np.zeros((6, 6)).tolist())
        result = measure.joint_measure([known])
        self.assertEqual(result['unknown_mass'], 0.)
        self.assertEqual(result['nodes'][0]['weight'], known['weight'])
        tiny_unknown = alternative(1e-14)
        result = measure.joint_measure([dict(known, weight=1.-1e-14), tiny_unknown])
        self.assertEqual(result['unknown_mass'], 1e-14)

    def test_nonpositive_energy_nodes_become_unknown_without_truncation(self):
        mode = alternative()
        mode['energies_keV'][0] = 1.
        covariance = np.zeros((9, 9)); covariance[3, 3] = 4.
        mode['joint_covariance'] = covariance.tolist()
        result = measure.joint_measure([mode], mode='full_joint_sensitivity')
        self.assertEqual(result['represented_mass'], .5)
        self.assertEqual(result['unknown_mass'], .5)

    def test_invalid_covariance_is_rejected(self):
        for cov in (np.diag([-1., 1.]), [[1., 2.], [2., 1.]], [[0., 1.], [1., 1.]]):
            with self.assertRaises(ValueError):
                measure.covariance_nodes(np.zeros(2), cov)

    def test_geometry_retains_original_orders_and_node_energies(self):
        mode = alternative()
        covariance = np.zeros((9, 9)); covariance[3, 3] = 4.; covariance[7, 7] = 9.
        mode['joint_covariance'] = covariance.tolist()
        crystal = np.r_[np.eye(3), -np.eye(3)], np.full(6, 10.)
        fitted = trigger(mode)
        fitted['pairs'][0]['position_measure'] = measure.joint_measure([mode], mode='full_joint_sensitivity')
        rows, models = prepare.geometry_index([fitted], crystal, 2., position_quadrature=True)
        self.assertEqual([row['site_index_order'] for row in rows], [[0, 1], [1, 0]])
        self.assertTrue(all(len(row['position_nodes']) == 4 for row in rows))
        data = SimpleNamespace(indexed=dict(measured_triggers=[fitted], branch_rows=rows),
                               closed={key: [dict(model=model)] for key, model in models.items()})
        with patch.object(response, 'compiled_segments', return_value=[]):
            branches, unknown = measure.compile_candidate_branches(data, 661.657, [11])
        self.assertEqual(unknown[11], 0.)
        self.assertAlmostEqual(sum(row[1] for row in branches[11]), 1.)
        self.assertGreater(len({row[0]['measured_first_site_keV'] for row in branches[11]}), 2)

    def test_default_uses_position_marginal_without_remeasuring_energy(self):
        mode = alternative()
        root = np.asarray([[.2], [.1], [.3], [4.], [.4], [.2], [.1], [-3.], [7.]])
        covariance = root@root.T
        mode['joint_covariance'] = covariance.tolist()
        result = measure.joint_measure([mode])
        self.assertEqual(result['integration_mode'], 'position_marginal')
        self.assertEqual(len(result['nodes']), 2)
        weights = np.asarray([node['weight'] for node in result['nodes']])
        xyz = np.asarray([np.ravel(node['positions_mm']) for node in result['nodes']])
        centered = xyz-np.ravel(mode['positions_mm'])
        indices = [0, 1, 2, 4, 5, 6]
        np.testing.assert_allclose((centered.T*weights)@centered, covariance[np.ix_(indices, indices)], atol=1e-14)
        for node in result['nodes']:
            self.assertEqual(node['energies_keV'], mode['energies_keV'])
            self.assertEqual(node['onset_relative_to_trigger_ns'], mode['onset_relative_to_trigger_ns'])

    def test_local_fit_optimizer_state_and_real_trigger_identity_survive_geometry(self):
        mode = alternative(covariance=np.eye(6).tolist())
        mode.update(optimizer_success=False, optimization_status='stopped_no_decrease')
        fit = dict(observation_id=4, original_trigger_id=4, case_id='trigger4', status='fitted',
            original_status='unknown_model_incompatible', current_response_status='nominal_noise_consistent',
            optimization_status='stopped_no_decrease', stop_reason='backtracking_did_not_reduce_native_chi2',
            uncertainty_calibration_status='not_independently_validated_for_direct_native_estimator',
            source_adc_identity=dict(archive_adc_sha256='unchanged-adc'), alternatives=[mode])
        crystal = np.r_[np.eye(3), -np.eye(3)], np.full(6, 10.)
        state = measure.fit_state(fit)
        fitted = trigger(mode)
        fitted['original_trigger_id'] = 4
        fitted['pairs'][0]['position_fit_state'] = state
        rows, _ = prepare.geometry_index([fitted], crystal, 2., position_quadrature=True)
        blind_rows, _ = prepare.blind_geometry_index(fit, [661.657], crystal, 2.)
        for row in rows+blind_rows:
            self.assertEqual(row['original_trigger_id'], 4)
            self.assertEqual(row['position_fit_state'], state)
            self.assertEqual(row['position_measure']['unknown_mass'], 0.)
            for node in row['position_nodes']:
                self.assertEqual(node['position_fit_state'], state)
                self.assertFalse(node['optimizer_success'])
                self.assertEqual(node['optimization_status'], 'stopped_no_decrease')

    def test_grid_integration_is_linear_in_declared_weights(self):
        rows = [dict(position_measure=dict(unknown_mass=0.), position_nodes=[
            dict(position_node_weight=.25, geometry_status='available_geometry'),
            dict(position_node_weight=.75, geometry_status='available_geometry')])]
        data = SimpleNamespace(indexed=dict(branch_rows=rows), closed={}, points=np.zeros((1, 3)),
            crystal=None, rates={}, normalization={'recipe': {'line_energies_keV': [661.657]}})
        values = {key: np.log([[2.], [6.]]) for key in response.FIELDS}
        values['escape_unknown_atom_mass'] = np.zeros((2, 1))
        with patch.object(prepare, 'first_arrival_grid', return_value=np.zeros((2, 1))), \
                patch.object(response, 'evaluate', return_value=values):
            result = prepare.evaluate_position_grid(data, np.array([0]))
            self.assertAlmostEqual(np.exp(result[response.FIELDS[0]][0, 0]), 5.)
            rows[0]['position_measure']['unknown_mass'] = .1
            result = prepare.evaluate_position_grid(data, np.array([0]))
            self.assertTrue(np.isnan(result[response.FIELDS[0]][0, 0]))


if __name__ == '__main__':
    unittest.main()
