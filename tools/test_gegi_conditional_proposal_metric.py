"""Independent projection and least-squares controls; no saved science is read."""
import unittest
from unittest.mock import patch

import numpy as np

import gegi_conditional_proposal_metric as metric


def project_raw(values, times, taus):
    """Independent raw-data projection using least-squares pole amplitudes."""
    values = np.asarray(values, dtype=float)
    shape = values.shape
    poles = np.exp(-times[:, None]/np.asarray(taus))
    channels = values.reshape(34, len(times), -1)
    return np.stack([channel-poles@np.linalg.lstsq(poles, channel, rcond=None)[0]
                     for channel in channels]).reshape(shape)


class ConditionalProposalMetricTests(unittest.TestCase):
    def setUp(self):
        self.times = np.arange(-80., 481., 20.)
        self.rng = np.random.default_rng(20261203)
        self.raw_j = self.rng.normal(size=(34*len(self.times), 9))/metric.PARAMETER_SCALES
        self.raw_r = self.rng.normal(size=34*len(self.times))

    def single(self, values):
        return project_raw(values, self.times, [metric.digital._TAU])

    def double(self, values):
        return project_raw(values, self.times, metric.window.POLE_TAUS_NS)

    def test_nested_saved_projection_matches_raw_two_poles_and_standard_shift(self):
        saved_j, saved_r = self.single(self.raw_j), self.single(self.raw_r)
        frozen_j, frozen_r = saved_j.copy(), saved_r.copy()
        result = metric.proposal_metric(saved_j, saved_r, self.times)
        direct_j, direct_r = self.double(self.raw_j), self.double(self.raw_r)
        nested_j, nested_r = self.double(saved_j), self.double(saved_r)
        np.testing.assert_allclose(nested_j, direct_j, rtol=2e-13, atol=2e-13)
        np.testing.assert_allclose(nested_r, direct_r, rtol=2e-13, atol=2e-13)
        np.testing.assert_allclose(result['metric'], np.linalg.inv(direct_j.T@direct_j), rtol=2e-12, atol=2e-12)
        np.testing.assert_allclose(result['shift'], np.linalg.lstsq(direct_j, -direct_r, rcond=None)[0], rtol=2e-12, atol=2e-12)
        np.testing.assert_array_equal(saved_j, frozen_j)
        np.testing.assert_array_equal(saved_r, frozen_r)
        self.assertEqual((result['original_rank'], result['new_rank']), (9, 9))
        self.assertEqual(result['diagnostics']['samples_per_channel'], 29)
        self.assertEqual(result['status'], 'available')
        self.assertIn('quantization variance', result['diagnostics']['whitening_scope'])
        self.assertIn('supplied samples only', result['scope'])

    def sensitive_design(self, signal_scale):
        orthogonal = self.double(self.raw_j)
        unit, _ = np.linalg.qr(orthogonal)
        second = np.zeros((34, len(self.times)))
        second[0] = np.exp(-self.times/metric.window.POLE_TAUS_NS[1])
        raw = unit.copy()
        raw[:, 0] = second.ravel()+signal_scale*unit[:, 0]
        return raw

    def test_removing_second_nuisance_pole_broadens_affected_parameter_covariance(self):
        raw = self.sensitive_design(.1)
        result = metric.proposal_metric(self.single(raw), self.single(self.raw_r), self.times)
        old, new = np.asarray(result['original_metric']), np.asarray(result['metric'])
        self.assertAlmostEqual(new[0, 0], 100., places=8)
        self.assertGreater(new[0, 0]/old[0, 0], 100.)
        self.assertGreaterEqual(np.linalg.eigvalsh(new-old).min(), -1e-10)
        np.testing.assert_allclose(new[1:, 1:], np.eye(8), rtol=2e-12, atol=2e-12)

    def test_rank_lost_to_second_pole_is_explicitly_unavailable(self):
        result = metric.proposal_metric(self.single(self.sensitive_design(0.)), self.single(self.raw_r), self.times)
        self.assertEqual(result['original_rank'], 9)
        self.assertEqual(result['new_rank'], 8)
        self.assertEqual(result['status'], 'unavailable_rank_deficient')
        self.assertIsNone(result['metric'])
        self.assertIsNone(result['shift'])
        self.assertIsNotNone(result['original_metric'])

    def test_input_projection_shape_and_nested_pole_contracts_are_checked(self):
        with self.assertRaisesRegex(ValueError, 'original single-pole projection'):
            metric.proposal_metric(self.raw_j, self.raw_r, self.times)
        with self.assertRaisesRegex(ValueError, 'all34 full9'):
            metric.proposal_metric(self.single(self.raw_j)[:, :8], self.single(self.raw_r), self.times)
        with patch.object(metric.window, 'POLE_TAUS_NS', (35., 70.)):
            with self.assertRaisesRegex(ValueError, 'not contained'):
                metric.proposal_metric(self.single(self.raw_j), self.single(self.raw_r), self.times)


if __name__ == '__main__':
    unittest.main()
