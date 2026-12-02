"""Conditional draws, independent one-code integral and joint analog moments."""
import math
import unittest
from unittest.mock import patch

import numpy as np
from scipy.integrate import quad
from scipy.special import ndtr

import gegi_conditional_adc_predictive as predictive


class ConditionalADCPredictiveTests(unittest.TestCase):
    def prepared(self, times=(-80., -60., -40., 0., 40.)):
        codes = np.zeros((34, len(times)), dtype=np.int32)
        codes[:, :2] = [3, -2]
        return predictive.window.prepare_window(codes, np.asarray(times))

    def test_one_post_code_histogram_matches_independent_adaptive_integral(self):
        prepared = self.prepared(times=(-80., -60., -40.))
        step = predictive.window.digital._LSB_V; sigma = predictive.window.kernel.SIGMA_V
        signal = np.zeros(prepared.codes.shape); signal[0, 2] = 1.3*step
        coefficient = prepared.basis[2]; center = prepared.codes[0, :2]*step
        effective_sigma = sigma*math.sqrt(1+float(coefficient@coefficient))
        code = 1
        def outer(x):
            def inner(y):
                mean = signal[0, 2]+coefficient@(center+step*np.array([x, y]))
                return ndtr(((code+.5)*step-mean)/effective_sigma)-ndtr(((code-.5)*step-mean)/effective_sigma)
            return quad(inner, -.5, .5, epsabs=1e-12, epsrel=1e-11)[0]
        probability = quad(outer, -.5, .5, epsabs=1e-12, epsrel=1e-11)[0]
        count = 30000
        result = predictive.draw_window(prepared, signal, count=count, seed=2026120411)
        observed = float(np.mean(result['codes'][:, 0, 2] == code))
        standard_error = math.sqrt(probability*(1-probability)/count)
        self.assertLess(abs(observed-probability), 6*standard_error+1/count)
        np.testing.assert_array_equal(result['codes'][:, :, :2], np.broadcast_to(prepared.codes[:, :2], (count, 34, 2)))

    def test_two_pole_analytic_and_sample_moments_include_pre_post_covariance(self):
        prepared = self.prepared(); signal = np.zeros(prepared.codes.shape)
        signal[:, 2:] = [2e-5, 4e-5, 3e-5]
        result = predictive.conditional_moments(prepared, signal)
        step = predictive.window.digital._LSB_V; sigma = predictive.window.kernel.SIGMA_V
        q = step**2/12; variance = q+sigma**2; b = prepared.basis[2:]
        np.testing.assert_allclose(result['cov_analog_V2'][:2, :2], q*np.eye(2), rtol=1e-14)
        np.testing.assert_allclose(result['cov_analog_V2'][2:, 2:], variance*b@b.T+sigma**2*np.eye(3), rtol=1e-14)
        np.testing.assert_allclose(result['cov_analog_V2'][:2, 2:], q*b.T, rtol=1e-14)
        np.testing.assert_allclose(result['cov_pre_means_V2'], variance*np.eye(2), rtol=1e-14)
        self.assertEqual(prepared.contract['pole_taus_ns'], [50000., 20.])
        self.assertNotEqual(result['cov_analog_V2'][2, 3], 0.)
        count = 24000
        draws = predictive.draw_window(prepared, signal, count=count, seed=2026120412)
        residual = draws['analog_V'][:, 0]-result['mean_analog_V'][0]
        expected_cov = result['cov_analog_V2']
        self.assertTrue(np.all(np.abs(residual.mean(axis=0)) < 6*np.sqrt(np.diag(expected_cov)/count)))
        products = residual[:, :, None]*residual[:, None, :]
        error = np.abs(products.mean(axis=0)-expected_cov)
        standard_error = np.sqrt(products.var(axis=0, ddof=1)/count)
        self.assertTrue(np.all(error < 6*standard_error+1e-22))
        z = draws['pre_means_V'][:, 0]-result['mean_pre_means_V'][0]
        product_z = z[:, :, None]*z[:, None, :]
        self.assertTrue(np.all(np.abs(product_z.mean(axis=0)-result['cov_pre_means_V2']) <
                               6*np.sqrt(product_z.var(axis=0, ddof=1)/count)+1e-22))

    def test_reproducible_seed_and_all34_contact_isolation(self):
        prepared = self.prepared(); signal = np.zeros(prepared.codes.shape)
        first = predictive.draw_window(prepared, signal, count=20, seed=2**64-1)
        same = predictive.draw_window(prepared, signal, count=20, seed=2**64-1)
        for key in ('codes', 'analog_V', 'pre_means_V'):
            np.testing.assert_array_equal(first[key], same[key])
        changed = predictive.window.prepare_window(prepared.codes.copy(), prepared.times_ns)
        changed.codes[33, :2] += 7; signal[33, 2:] = .01
        other = predictive.draw_window(changed, signal, count=20, seed=2**64-1)
        for key in ('codes', 'analog_V', 'pre_means_V'):
            np.testing.assert_array_equal(first[key][:, :33], other[key][:, :33])
        self.assertFalse(np.array_equal(first['pre_means_V'][:, 0], first['pre_means_V'][:, 1]))
        self.assertFalse(np.array_equal(first['analog_V'][:, 33], other['analog_V'][:, 33]))

    def test_contact_independence_has_no_shared_random_pole_state(self):
        prepared = self.prepared(times=(-80., -60., -40.)); signal = np.zeros(prepared.codes.shape)
        expected = predictive.conditional_moments(prepared, signal)
        draws = predictive.draw_window(prepared, signal, count=18000, seed=2026120413)
        a = draws['analog_V'][:, 0, 2]-expected['mean_analog_V'][0, 2]
        b = draws['analog_V'][:, 33, 2]-expected['mean_analog_V'][33, 2]
        products = a*b
        self.assertLess(abs(float(products.mean())), 6*float(products.std(ddof=1))/math.sqrt(len(products)))

    def test_rails_use_original_digitizer_and_leave_conditioned_nonrail_codes(self):
        prepared = self.prepared(); digital = predictive.window.digital
        prepared.codes[0, :2] = digital._ADC_MIN+1
        prepared.codes[33, :2] = digital._ADC_MAX-1
        signal = np.zeros(prepared.codes.shape); signal[:17, 2:] = -1.; signal[17:, 2:] = 1.
        result = predictive.draw_window(prepared, signal, count=40, seed=2026120414)
        np.testing.assert_array_equal(result['codes'], digital._digitize(result['analog_V'])[0])
        self.assertTrue(np.all(result['codes'][:, :17, 2:] == digital._ADC_MIN))
        self.assertTrue(np.all(result['codes'][:, 17:, 2:] == digital._ADC_MAX))
        np.testing.assert_array_equal(result['codes'][:, :, :2], np.broadcast_to(prepared.codes[:, :2], (40, 34, 2)))

    def test_original_digitizer_ties_are_not_code_overrides(self):
        prepared = self.prepared(); prepared.codes[:, :2] = 0
        step = predictive.window.digital._LSB_V
        signal = np.zeros(prepared.codes.shape); signal[:, 2:] = np.array([.5, 1.5, 2.5])*step
        class CenterRNG:
            def uniform(self, lower, upper, size):
                return np.broadcast_to((lower+upper)/2, size).copy()
            def normal(self, loc, scale, size):
                return np.zeros(size)
        with patch.object(predictive.np.random, 'Generator', return_value=CenterRNG()):
            tied = predictive.draw_window(prepared, signal, count=1, seed=0)
        np.testing.assert_array_equal(tied['codes'], predictive.window.digital._digitize(tied['analog_V'])[0])
        np.testing.assert_array_equal(tied['codes'][0, :, 2:], np.broadcast_to([0, 2, 2], (34, 3)))

    def test_open_bin_rng_endpoints_quantize_to_original_odd_pre_codes(self):
        class EndpointRNG:
            def uniform(self, lower, upper, size):
                return np.stack((lower, upper))
            def normal(self, loc, scale, size):
                return np.zeros(size)
        prepared = self.prepared(); prepared.codes[:, :2] = [3, -1]
        signal = np.zeros(prepared.codes.shape)
        with patch.object(predictive.np.random, 'Generator', return_value=EndpointRNG()):
            result = predictive.draw_window(prepared, signal, count=2, seed=0)
        digital = predictive.window.digital
        np.testing.assert_array_equal(result['codes'], digital._digitize(result['analog_V'])[0])
        np.testing.assert_array_equal(result['codes'][:, :, :2], np.broadcast_to(prepared.codes[:, :2], (2, 34, 2)))
        center = prepared.codes[:, :2]*digital._LSB_V
        self.assertTrue(np.all(result['analog_V'][:, :, :2] > center-digital._LSB_V/2))
        self.assertTrue(np.all(result['analog_V'][:, :, :2] < center+digital._LSB_V/2))

    def test_existing_signal_boundary_and_integer_sampling_parameters(self):
        prepared = self.prepared(); signal = np.zeros(prepared.codes.shape)
        for call in (predictive.conditional_moments, lambda p, s: predictive.draw_window(p, s, count=1, seed=0)):
            bad = signal.copy(); bad[0, 0] = 1e-20
            with self.assertRaisesRegex(ValueError, 'exactly zero'):
                call(prepared, bad)
            with self.assertRaisesRegex(ValueError, 'all34'):
                call(prepared, signal[:33])
            bad = signal.copy(); bad[0, 2] = np.nan
            with self.assertRaisesRegex(ValueError, 'finite'):
                call(prepared, bad)
        for count in (0, -1, 1.5, True):
            with self.assertRaisesRegex(ValueError, 'positive integer'):
                predictive.draw_window(prepared, signal, count=count, seed=0)
        for seed in (-1, 2**64, .5, True):
            with self.assertRaisesRegex(ValueError, '64-bit'):
                predictive.draw_window(prepared, signal, count=1, seed=seed)


if __name__ == '__main__':
    unittest.main()
