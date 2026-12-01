"""Numerical measurement-selection checks independent of photon transport."""

import math
import unittest

import numpy as np
from scipy.integrate import quad
from scipy.special import ndtr

from gegi_measured_energy_selection import EnergySelection, normal_interval, selected_weights, ABSORPTION, ESCAPE


class EnergySelectionTests(unittest.TestCase):
    def test_unrestricted_and_single_selection_analytic_limits(self):
        first, second = np.array([1., 40., 600.]), np.array([2., 60., 300.])
        np.testing.assert_array_equal(EnergySelection().probability(first, second, 2., 3.), np.ones(3))
        np.testing.assert_allclose(EnergySelection(5.).probability(first, second, 2., 3.),
                                   ndtr((first-5.)/2.)*ndtr((second-5.)/3.), rtol=1e-14)
        selection = EnergySelection(sum_window_keV=(90., 110.))
        self.assertAlmostEqual(float(selection.probability(40., 60., 3., 4.)), float(ndtr(2.)-ndtr(-2.)), places=14)

    def test_joint_threshold_and_sum_against_independent_energy_integral(self):
        # Integrate first energy directly as an independent reference; the
        # implementation instead conditions on total measured energy.
        cases = [(4., 7., 2., 3., 5., (10., 16.)), (12., 9., 1., 4., 8., (16., 23.)),
                 (400., 200., 3., 5., 5., (590., 610.)), (2., 2., .2, .3, 3., (6., 7.))]
        for m1, m2, s1, s2, threshold, window in cases:
            with self.subTest(means=(m1, m2)):
                low, high = window
                def integrand(x):
                    a, b = max(threshold, low-x), high-x
                    return (math.exp(-.5*((x-m1)/s1)**2)/(math.sqrt(2*math.pi)*s1)
                            *float(normal_interval((a-m2)/s2, (b-m2)/s2)))
                a, b = max(threshold, m1-12*s1), min(high-threshold, m1+12*s1)
                expected = quad(integrand, a, b, epsabs=1e-12, epsrel=1e-10,
                                points=[p for p in (m1, low-threshold) if a < p < b])[0] if a < b else 0.
                actual = float(EnergySelection(threshold, window, 96).probability(m1, m2, s1, s2))
                self.assertAlmostEqual(actual, expected, delta=2e-10)

    def test_exchange_symmetry_and_quadrature_convergence(self):
        m1, m2 = np.array([2., 5., 9., 18.]), np.array([20., 13., 8., 3.])
        a = EnergySelection(5., (12., 23.), 64).probability(m1, m2, 2., 3.)
        b = EnergySelection(5., (12., 23.), 128).probability(m2, m1, 3., 2.)
        np.testing.assert_allclose(a, b, atol=2e-13, rtol=1e-11)
        self.assertTrue(np.all((a >= 0.) & (a <= 1.)))

    def test_observed_cut_is_symmetric_and_impossible_region_has_zero_mass(self):
        selection = EnergySelection(5., (10., 20.))
        np.testing.assert_array_equal(selection.contains([5., 4., 8., 12.], [5., 9., 12., 8.]), [True, False, True, True])
        self.assertEqual(float(EnergySelection(8., (10., 15.)).probability(9., 9., 2., 3.)), 0.)

    def test_selection_preserves_census_and_unknown_mass(self):
        original = np.arange(12, dtype=float).reshape(3, 4)+1
        result = selected_weights(original, {ABSORPTION: np.array([0., .25, 1.]), ESCAPE: np.array([1., .5, 0.])})
        np.testing.assert_array_equal(result[:, [0, 3]], original[:, [0, 3]])
        np.testing.assert_array_equal(result[:, 1], original[:, 1]*[0., .25, 1.])
        np.testing.assert_array_equal(original, np.arange(12, dtype=float).reshape(3, 4)+1)


if __name__ == '__main__':
    unittest.main()
