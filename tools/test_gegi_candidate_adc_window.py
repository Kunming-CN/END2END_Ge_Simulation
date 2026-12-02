"""Focused evidence for the conditional two-pole saved-ADC window adapter."""
import copy
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np
from scipy.integrate import quad

import gegi_candidate_adc_window as window


class ConditionalWindowTests(unittest.TestCase):
    def setUp(self):
        self.times = np.arange(-80., 481., 20.)
        self.codes = np.zeros((34, len(self.times)), dtype=np.int32)

    def test_both_homogeneous_poles_are_preserved_and_denominator_is_analytic(self):
        prepared = window.prepare_window(self.codes, self.times)
        poles = np.exp(-self.times[:, None]/window.POLE_TAUS_NS)
        np.testing.assert_allclose(prepared.basis@poles[:2], poles, rtol=1e-13, atol=1e-13)
        np.testing.assert_allclose(prepared.basis[:2], np.eye(2), atol=3e-16)
        expected = window.digital._LSB_V**2/abs(np.linalg.det(poles[:2]))
        self.assertAlmostEqual(prepared.contract['pole_amplitude_denominator_V2']/expected, 1., places=13)
        self.assertEqual(prepared.contract['pre_signal_indices'], [0, 1])
        self.assertEqual(prepared.contract['pre_signal_times_ns'], [-80., -60.])
        self.assertEqual(prepared.contract['noise_sigma_V'], 15e-6)

    def test_exact_conditional_mass_matches_independent_adaptive_integral(self):
        # Three frames leave one predicted code. The reference directly
        # integrates the normalized pre-code posterior, without the GH proposal.
        times = np.array([-80., -60., -40.]); codes = np.zeros((34, 3), dtype=np.int32)
        codes[:, 0] = 3; codes[:, 1] = -2; codes[:, 2] = 1
        prepared = window.prepare_window(codes, times, quadrature_log_tolerance=1e-9)
        result = prepared.log_likelihood(np.zeros_like(codes, dtype=float))
        self.assertEqual(result['status'], 'completed')
        sigma = window.kernel.SIGMA_V; step = window.digital._LSB_V
        center = codes[0, :2]*step
        def outer(x):
            def inner(y):
                z = center+sigma*np.array([x, y])
                logs = window.kernel.adc_log_probabilities(codes[0], prepared.basis@z)
                return math.exp(float(logs.sum()))*sigma**2/step**2
            return quad(inner, -12., 12., epsabs=1e-11, epsrel=1e-10)[0]
        reference = quad(outer, -12., 12., epsabs=1e-11, epsrel=1e-10)[0]
        self.assertAlmostEqual(result['per_contact_log_probability'][0], math.log(reference), places=9)
        self.assertAlmostEqual(result['log_probability'], 34*math.log(reference), places=8)

    def test_baseline_uncertainty_survives_and_all34_contacts_contribute(self):
        times = np.array([-80., -60., -40.]); codes = np.zeros((34, 3), dtype=np.int32)
        original = window.window_log_likelihood(codes, np.zeros_like(codes, dtype=float), times)
        plug_in = float(window.kernel.adc_log_probabilities(np.int32(0), 0.))
        self.assertLess(original['per_contact_log_probability'][0], plug_in)
        codes[33, -1] = 8
        changed = window.window_log_likelihood(codes, np.zeros_like(codes, dtype=float), times)
        self.assertEqual(changed['status'], 'completed')
        self.assertEqual(changed['per_contact_log_probability'][:33], original['per_contact_log_probability'][:33])
        self.assertNotEqual(changed['per_contact_log_probability'][33], original['per_contact_log_probability'][33])
        self.assertEqual(changed['sample_codes'], 102)
        self.assertEqual(changed['conditioned_codes'], 68)
        self.assertEqual(changed['predicted_codes'], 34)

    def test_large_guard_baselines_and_incompatible_means_remain_finite_in_log_space(self):
        self.codes[16] = np.rint(2750.*np.exp(-self.times/50000.)).astype(np.int32)
        self.codes[33] = np.rint(2640.*np.exp(-self.times/50000.)).astype(np.int32)
        prepared = window.prepare_window(self.codes, self.times)
        mean = np.zeros(self.codes.shape); mean[14, 2:] = .02
        result = prepared.log_likelihood(mean)
        self.assertEqual(result['status'], 'completed')
        self.assertTrue(math.isfinite(result['log_probability']))
        self.assertLess(result['log_probability'], -100000.)
        self.assertEqual(result['conditioning']['pole_taus_ns'], [50000., 20.])

    def test_post_signal_clipping_keeps_infinite_adc_tails(self):
        codes = self.codes.copy(); codes[:, 2:] = window.digital._ADC_MAX
        mean = np.zeros(codes.shape); mean[:, 2:] = .3
        result = window.window_log_likelihood(codes, mean, self.times)
        self.assertEqual(result['status'], 'completed')
        self.assertLessEqual(result['log_probability'], 1e-8)
        self.assertAlmostEqual(result['log_probability'], 0., places=7)

    def test_unresolved_quadrature_keeps_null_point_score_and_evidence(self):
        codes = self.codes.copy(); codes[:, 2:] = 8
        result = window.prepare_window(codes, self.times, quadrature_orders=(1, 2),
                                       quadrature_log_tolerance=1e-15).log_likelihood(np.zeros(codes.shape))
        self.assertEqual(result['status'], 'unknown_quadrature')
        self.assertIsNone(result['log_probability'])
        self.assertEqual(result['unknown_probability_bounds'], [0., 1.])
        self.assertEqual(len(result['quadrature']['channels'][0]['orders']), 2)

    def test_signal_and_conditioning_stage_boundaries_are_checked(self):
        prepared = window.prepare_window(self.codes, self.times)
        signal = np.zeros(self.codes.shape); signal[0, 1] = 1e-20
        with self.assertRaisesRegex(ValueError, 'exactly zero'):
            prepared.log_likelihood(signal)
        with self.assertRaisesRegex(ValueError, 'all34'):
            prepared.log_likelihood(np.zeros((33, 29)))
        with self.assertRaisesRegex(ValueError, 'exactly two'):
            window.prepare_window(self.codes, self.times, onset_support_ns=(-20., 20.))
        for rail in (window.digital._ADC_MIN, window.digital._ADC_MAX):
            codes = self.codes.copy(); codes[16, 0] = rail
            with self.assertRaisesRegex(ValueError, 'improper'):
                window.prepare_window(codes, self.times)
        with self.assertRaisesRegex(ValueError, 'integer all34'):
            window.prepare_window(self.codes.astype(float), self.times)


class ObservationBindingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(dir=window.W.ROOT/'.local')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.codes = np.zeros((34, 29), dtype=np.int32)
        self.codes[16, :2] = [2749, 2750]
        self.observation = {'status': 'measured', 'adc_window_status': 'captured',
            'original_trigger_id': 4, 'trigger_time_ns': 371960., 'all_contact_ids': list(range(1, 35)),
            'sample_time_from_trigger_ns': list(range(-80, 481, 20)),
            'archive_adc_sha256': 'original codes', 'archive_record_sha256': 'original record',
            'adc_window_volts_sha256': window.storage.sha(np.asarray(self.codes*window.digital._LSB_V, dtype='<f8'))}
        np.savez_compressed(self.root/'adc-windows.npz', **{'4': self.codes})
        window.W.write(self.root/'candidate-observation.json', self.observation)
        self.plan = {'original_trigger_id': 4, 'sample_time_from_trigger_ns': self.observation['sample_time_from_trigger_ns'],
            'source_sha256': {'gegi_digital_readout.py': window.W.sha(Path(window.digital.__file__))},
            'input_binding': {'candidate_observation': window._binding(self.root/'candidate-observation.json'),
                              'adc-windows.npz': window._binding(self.root/'adc-windows.npz')},
            'original_archive_adc_sha256': 'original codes', 'original_archive_record_sha256': 'original record',
            'original_adc_window_volts_sha256': self.observation['adc_window_volts_sha256']}
        window.W.write(self.root/'plan.json', self.plan)

    def test_loader_preserves_original_codes_timing_and_bindings(self):
        loaded = window.load_observation(self.root/'candidate-observation.json')
        np.testing.assert_array_equal(loaded['codes'], self.codes)
        np.testing.assert_array_equal(loaded['times_ns'], np.arange(-80., 481., 20.))
        self.assertEqual(loaded['bindings']['original_trigger_id'], 4)
        self.assertEqual(loaded['bindings']['original_archive_adc_sha256'], 'original codes')
        self.assertEqual(loaded['bindings']['plan'], window._binding(self.root/'plan.json'))

    def test_changed_binding_or_code_bytes_are_not_admitted(self):
        altered = copy.deepcopy(self.plan); altered['input_binding']['candidate_observation']['sha256'] = 'changed'
        window.W.write(self.root/'plan.json', altered)
        with self.assertRaisesRegex(ValueError, 'binding changed'):
            window.load_observation(self.root/'candidate-observation.json')
        self.codes[0, 0] = 1
        np.savez_compressed(self.root/'adc-windows.npz', **{'4': self.codes})
        self.plan['input_binding']['adc-windows.npz'] = window._binding(self.root/'adc-windows.npz')
        window.W.write(self.root/'plan.json', self.plan)
        with self.assertRaisesRegex(ValueError, 'voltage bytes changed'):
            window.load_observation(self.root/'candidate-observation.json')


if __name__ == '__main__':
    unittest.main()
