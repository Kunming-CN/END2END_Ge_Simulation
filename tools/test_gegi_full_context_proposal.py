"""Saved-node stencil, full-window nuisance projection and slot identities."""
from pathlib import Path
import unittest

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


if __name__ == '__main__':
    unittest.main()
