import math
import unittest

import numpy as np

from gegi_affine_energy_proposal import affine_gaussian_shape, energy_embedding


def gaussian_log_density(value, mean, covariance):
    delta = np.asarray(value) - np.asarray(mean)
    sign, logdet = np.linalg.slogdet(covariance)
    if sign != 1:
        raise AssertionError("test covariance must be positive definite")
    return -0.5 * (
        len(delta) * math.log(2.0 * math.pi)
        + logdet
        + delta @ np.linalg.solve(covariance, delta)
    )


class AffineGaussianShapeTests(unittest.TestCase):
    def test_independent_normal_slice_has_univariate_normalizer(self):
        mean = np.arange(9, dtype=float) - 2.0
        variances = np.arange(1, 10, dtype=float) * 0.25
        covariance = np.diag(variances)
        kept = [0, 1, 2, 4, 5, 6, 7, 8]
        mapping = np.eye(9)[:, kept]
        offset = np.zeros(9)
        offset[3] = 2.75
        result = affine_gaussian_shape(mean, covariance, mapping, offset)
        np.testing.assert_allclose(result["mean"], mean[kept], atol=1e-14)
        np.testing.assert_allclose(result["covariance"], covariance[np.ix_(kept, kept)], atol=1e-14)
        expected_quadratic = (offset[3] - mean[3]) ** 2 / variances[3]
        self.assertAlmostEqual(result["minimum_quadratic"], expected_quadratic, places=13)
        expected_log_normalizer = gaussian_log_density(
            [offset[3]], [mean[3]], np.array([[variances[3]]])
        )
        self.assertAlmostEqual(result["log_normalizer"], expected_log_normalizer, places=13)

    def test_correlated_slice_matches_analytic_conditional_normal(self):
        factor = np.eye(9) + np.tril(np.ones((9, 9)), -1) * 0.08
        covariance = factor @ np.diag(np.linspace(0.3, 1.9, 9)) @ factor.T
        mean = np.linspace(-1.2, 2.1, 9)
        excluded = 7
        kept = [index for index in range(9) if index != excluded]
        mapping = np.eye(9)[:, kept]
        offset = np.zeros(9)
        offset[excluded] = 1.25
        result = affine_gaussian_shape(mean, covariance, mapping, offset)

        cross = covariance[kept, excluded]
        variance = covariance[excluded, excluded]
        conditional_mean = mean[kept] + cross / variance * (offset[excluded] - mean[excluded])
        conditional_covariance = covariance[np.ix_(kept, kept)] - np.outer(cross, cross) / variance
        np.testing.assert_allclose(result["mean"], conditional_mean, rtol=2e-14, atol=2e-14)
        np.testing.assert_allclose(result["covariance"], conditional_covariance, rtol=2e-14, atol=2e-14)
        expected = gaussian_log_density([offset[excluded]], [mean[excluded]], [[variance]])
        self.assertAlmostEqual(result["log_normalizer"], expected, places=13)

    def test_general_embedding_preserves_quadratic_and_density_factorization(self):
        factor = np.eye(9) + np.tril(np.arange(81).reshape(9, 9), -1) / 400.0
        covariance = factor @ np.diag(np.linspace(0.4, 1.2, 9)) @ factor.T
        mean = np.linspace(-0.5, 0.9, 9)
        mapping = np.eye(9)[:, :8]
        mapping[8] = np.linspace(-0.25, 0.3, 8)
        mapping[:, 2] *= 1.7
        offset = np.linspace(0.3, -0.2, 9)
        original_inputs = [value.copy() for value in (mean, covariance, mapping, offset)]
        result = affine_gaussian_shape(mean, covariance, mapping, offset)
        latent_mean = np.asarray(result["mean"])
        latent_covariance = np.asarray(result["covariance"])
        for delta in (np.zeros(8), np.linspace(-0.7, 0.4, 8), np.arange(8) / 11.0):
            latent = latent_mean + delta
            physical = mapping @ latent + offset
            physical_delta = physical - mean
            full_quadratic = physical_delta @ np.linalg.solve(covariance, physical_delta)
            latent_quadratic = delta @ np.linalg.solve(latent_covariance, delta)
            self.assertAlmostEqual(
                full_quadratic, result["minimum_quadratic"] + latent_quadratic, places=12
            )
            self.assertAlmostEqual(
                gaussian_log_density(physical, mean, covariance),
                result["log_normalizer"] + gaussian_log_density(latent, latent_mean, latent_covariance),
                places=12,
            )
        for actual, original in zip((mean, covariance, mapping, offset), original_inputs):
            np.testing.assert_array_equal(actual, original)

    def test_invalid_covariance_and_rank_are_not_regularized(self):
        covariance = np.eye(9)
        mapping = np.eye(9)[:, :8]
        bad_covariance = covariance.copy()
        bad_covariance[4, 4] = 0.0
        with self.assertRaisesRegex(ValueError, "positive definite"):
            affine_gaussian_shape(np.zeros(9), bad_covariance, mapping, np.zeros(9))
        bad_covariance = covariance.copy()
        bad_covariance[0, 1] = 0.2
        with self.assertRaisesRegex(ValueError, "symmetric"):
            affine_gaussian_shape(np.zeros(9), bad_covariance, mapping, np.zeros(9))
        mapping[:, 1] = mapping[:, 0]
        with self.assertRaisesRegex(ValueError, "full column rank"):
            affine_gaussian_shape(np.zeros(9), covariance, mapping, np.zeros(9))


class EnergyEmbeddingTests(unittest.TestCase):
    def test_both_orders_anchor_and_displaced_positions(self):
        anchor = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 702.0, -2.5])
        gradient = np.array([0.3, -0.1, 0.2, -0.4, 0.05, 0.7])
        first_energy = 471.25
        displacement = np.array([0.2, -0.4, 0.1, 0.3, 0.5, -0.2, 1.7, 0.8])
        for order in ([0, 1], [1, 0]):
            with self.subTest(order=order):
                mapping, offset = energy_embedding(order, anchor, first_energy, gradient)
                self.assertEqual(mapping.shape, (9, 8))
                self.assertEqual(offset.shape, (9,))
                self.assertEqual(np.linalg.matrix_rank(mapping), 8)
                for latent in (anchor, anchor + displacement):
                    physical = mapping @ latent + offset
                    np.testing.assert_array_equal(physical[4 * order[0]:4 * order[0] + 3], latent[:3])
                    np.testing.assert_array_equal(physical[4 * order[1]:4 * order[1] + 3], latent[3:6])
                    self.assertAlmostEqual(
                        physical[4 * order[0] + 3],
                        first_energy + gradient @ (latent[:6] - anchor[:6]),
                        places=12,
                    )
                    self.assertEqual(physical[4 * order[1] + 3], latent[6])
                    self.assertEqual(physical[8], latent[7])
                # The affine map derivative is exact for every latent direction.
                for index in range(8):
                    delta = np.eye(8)[index] * 0.25
                    np.testing.assert_allclose(
                        mapping @ (anchor + delta) + offset - (mapping @ anchor + offset),
                        mapping[:, index] * 0.25,
                        rtol=0.0,
                        atol=8e-14,
                    )

    def test_invalid_order_is_rejected(self):
        for order in ([0, 0], [1, 2], [0.0, 1.0], [True, False]):
            with self.subTest(order=order), self.assertRaisesRegex(ValueError, "order"):
                energy_embedding(order, np.zeros(8), 1.0, np.zeros(6))


if __name__ == "__main__":
    unittest.main()
