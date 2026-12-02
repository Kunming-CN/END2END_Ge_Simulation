"""Two-pole multi-pre conditioning: independent integrals and predictive controls."""
import math
import unittest

import numpy as np
from scipy.integrate import quad
from scipy.special import ndtr

import gegi_conditional_adc_context as context
import gegi_conditional_adc_predictive as predictive
import gegi_candidate_adc_window as window


def physical_basis(times):
    """Closed two-exponential solution in earliest-two mean coordinates."""
    t = np.asarray(times)-times[0]
    slow = np.exp(-t/50000.); fast = np.exp(-t/20.)
    a, b = slow[1], fast[1]
    return np.column_stack(((a*fast-b*slow)/(a-b), (slow-fast)/(a-b)))


def bin_probabilities(codes, means):
    """Independent original Gaussian-bin probabilities, with reflected tails."""
    step, sigma = window.digital._LSB_V, window.kernel.SIGMA_V
    low = ((np.asarray(codes)-.5)*step-means)/sigma
    high = ((np.asarray(codes)+.5)*step-means)/sigma
    return np.where(low > 0., ndtr(-low)-ndtr(-high), ndtr(high)-ndtr(low))


class ConditionalContextTests(unittest.TestCase):
    def test_two_pre_limit_matches_window_likelihood_and_analytic_joint_moments(self):
        times = np.array([-80., -60., -40., 0., 40.])
        codes = np.zeros((34, len(times)), dtype=np.int32); codes[:, :2] = [2, -1]
        signal = np.zeros(codes.shape); signal[:, 2:] = [2e-6, 1e-5, 3e-5]
        original = window.prepare_window(codes, times, quadrature_log_tolerance=1e-9)
        full = context.ConditionalContext(codes, times, quadrature_log_tolerance=1e-9)
        old_probability = original.log_likelihood(signal); new_probability = full.log_likelihood(signal)
        self.assertEqual(new_probability['status'], 'completed')
        self.assertEqual(old_probability['status'], 'completed')
        np.testing.assert_allclose([r['log_probability'] for r in new_probability['per_contact']],
                                   old_probability['per_contact_log_probability'], rtol=0., atol=2e-8)
        self.assertAlmostEqual(new_probability['log_probability'], old_probability['log_probability'], places=7)
        moments = predictive.conditional_moments(original, signal)
        draws = full.draw(signal, count=10000, seed=2026120501, batch_size=256)
        residual = draws['analog_V'][:, 0]-moments['mean_analog_V'][0]
        covariance = moments['cov_analog_V2']
        self.assertTrue(np.all(np.abs(residual.mean(axis=0)) < 6*np.sqrt(np.diag(covariance)/len(residual))))
        products = residual[:, :, None]*residual[:, None, :]
        self.assertTrue(np.all(np.abs(products.mean(axis=0)-covariance) <
            6*np.sqrt(products.var(axis=0, ddof=1)/len(products))+1e-22))
        state = draws['pre_means_V'][:, 0]-moments['mean_pre_means_V'][0]
        products = state[:, :, None]*state[:, None, :]
        self.assertTrue(np.all(np.abs(products.mean(axis=0)-moments['cov_pre_means_V2']) <
            6*np.sqrt(products.var(axis=0, ddof=1)/len(products))+1e-22))

    def test_three_pre_conditional_ratio_and_frequency_match_independent_adaptive_integrals(self):
        times = np.array([-80., -60., -50., -40.])
        codes = np.broadcast_to([3, -2, 1, 2], (34, 4)).copy().astype(np.int32)
        model = context.ConditionalContext(codes, times, quadrature_log_tolerance=1e-9)
        signal = np.zeros(codes.shape); signal[:, -1] = .7*window.digital._LSB_V
        basis = physical_basis(times)
        np.testing.assert_allclose(model.basis, basis, rtol=1e-12, atol=1e-13)
        sigma, step = window.kernel.SIGMA_V, window.digital._LSB_V
        center = codes[0, :2]*step
        def integral(include_post):
            def outer(x):
                def inner(y):
                    z = center+sigma*np.array([x, y])
                    probabilities = bin_probabilities(codes[0], basis@z+signal[0])
                    return float(np.prod(probabilities if include_post else probabilities[:3]))
                return quad(inner, -12., 12., epsabs=1e-11, epsrel=1e-10)[0]
            return quad(outer, -12., 12., epsabs=1e-11, epsrel=1e-10)[0]
        probability = integral(True)/integral(False)
        result = model.log_likelihood(signal)
        self.assertEqual(result['status'], 'completed')
        self.assertAlmostEqual(result['per_contact'][0]['log_probability'], math.log(probability), places=8)
        count = 12000
        draws = model.draw(signal, count=count, seed=2026120502, batch_size=256)
        frequency = float(np.mean(draws['codes'][:, 0, -1] == codes[0, -1]))
        self.assertLess(abs(frequency-probability), 6*math.sqrt(probability*(1-probability)/count)+1/count)
        self.assertEqual(draws['pre_means_V'].shape, (count, 34, 2))
        np.testing.assert_array_equal(draws['codes'][:, :, model.pre], np.broadcast_to(codes[:, model.pre], (count, 34, 3)))
        # Extra pre code=1 lies above the first-two-only extrapolation. It must
        # update Z2 away from its old conditional mean of -2 LSB.
        changed = draws['pre_means_V'][:, 0, 1]-center[1]
        self.assertGreater(float(changed.mean()), 6*float(changed.std(ddof=1))/math.sqrt(count))
        for row in draws['sampler_diagnostics']['per_contact']:
            self.assertEqual(row['accepted'], count)
            self.assertGreaterEqual(row['attempts'], count)

    def test_gaussian_envelope_bounds_independent_exact_pre_bin_target_at_declared_points(self):
        times = np.array([-100., -80., -60., -50., -40.])
        codes = np.broadcast_to([2, -1, 0, 2, 1], (34, 5)).copy().astype(np.int32)
        model = context.ConditionalContext(codes, times)
        basis = physical_basis(times)[model.pre]
        envelope = model._envelopes[0]
        transform = np.linalg.cholesky(envelope['covariance'])
        for x in (-6., -3., 0., 3., 6.):
            for y in (-6., -3., 0., 3., 6.):
                z = envelope['anchor']+transform@np.array([x, y])
                target = math.fsum(math.log(p) for p in bin_probabilities(codes[0, model.pre], basis@z))
                delta = z-envelope['anchor']
                upper = (envelope['log_density_at_anchor']+envelope['gradient']@delta-
                         .5*delta@envelope['precision']@delta)
                self.assertLessEqual(target, float(upper)+1e-10, (x, y, target, upper))

    def test_digitizer_rails_reproducibility_and_all34_contact_isolation(self):
        times = np.array([-80., -60., -50., -40., 0.])
        codes = np.zeros((34, len(times)), dtype=np.int32); codes[:, :3] = [3, -2, 1]
        signal = np.zeros(codes.shape); signal[:17, 3:] = -1.; signal[17:, 3:] = 1.
        model = context.ConditionalContext(codes, times)
        a = model.draw(signal, count=40, seed=2**64-1, batch_size=32)
        b = model.draw(signal, count=40, seed=2**64-1, batch_size=32)
        digital = window.digital
        for name in ('codes', 'analog_V', 'pre_means_V'):
            np.testing.assert_array_equal(a[name], b[name])
        np.testing.assert_array_equal(a['codes'], digital._digitize(a['analog_V'])[0])
        np.testing.assert_array_equal(a['codes'][:, :, :3], np.broadcast_to(codes[:, :3], (40, 34, 3)))
        self.assertTrue(np.all(a['codes'][:, :17, 3:] == digital._ADC_MIN))
        self.assertTrue(np.all(a['codes'][:, 17:, 3:] == digital._ADC_MAX))
        changed_codes = codes.copy(); changed_codes[0, :3] += 3
        other = context.ConditionalContext(changed_codes, times).draw(signal, count=40, seed=2**64-1, batch_size=32)
        for name in ('codes', 'analog_V', 'pre_means_V'):
            np.testing.assert_array_equal(a[name][:, 1:], other[name][:, 1:])
        self.assertFalse(np.array_equal(a['pre_means_V'][:, 0], a['pre_means_V'][:, 1]))

    def test_signal_is_zero_at_every_pre_and_all_conditioning_codes_are_nonrail(self):
        times = np.array([-80., -60., -50., -40.]); codes = np.zeros((34, 4), dtype=np.int32)
        model = context.ConditionalContext(codes, times)
        signal = np.zeros(codes.shape); signal[0, 2] = 1e-20
        with self.assertRaisesRegex(ValueError, 'all strictly pre'):
            model.log_likelihood(signal)
        with self.assertRaisesRegex(ValueError, 'all strictly pre'):
            model.draw(signal, count=1, seed=0)
        with self.assertRaisesRegex(ValueError, 'all34'):
            model.draw(signal[:33], count=1, seed=0)
        for rail in (window.digital._ADC_MIN, window.digital._ADC_MAX):
            bad = codes.copy(); bad[33, 2] = rail
            with self.assertRaisesRegex(ValueError, 'nonrail'):
                context.ConditionalContext(bad, times)
        with self.assertRaisesRegex(ValueError, 'positive'):
            model.draw(np.zeros(codes.shape), count=0, seed=0)
        with self.assertRaisesRegex(ValueError, '64-bit'):
            model.draw(np.zeros(codes.shape), count=1, seed=-1)


if __name__ == '__main__':
    unittest.main()
