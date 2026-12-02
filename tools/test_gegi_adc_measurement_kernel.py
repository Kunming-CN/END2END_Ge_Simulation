"""Quantized Gaussian bins, paired ADC recovery and finite-support selection math."""
import copy
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from scipy.special import log_ndtr, ndtr

import gegi_adc_measurement_kernel as kernel
from test_gegi_adc_selection_response import CHANNEL_GEOMETRY, component, evaluate, trials


class QuantizedLikelihoodTests(unittest.TestCase):
    def test_interior_bins_and_clipped_rails_have_exact_gaussian_mass(self):
        d = kernel.digital; sigma = kernel.SIGMA_V; step = d._LSB_V
        codes = np.array([0, 1, -3], dtype=np.int16); mean = .21*step
        expected = ndtr(((codes+.5)*step-mean)/sigma)-ndtr(((codes-.5)*step-mean)/sigma)
        np.testing.assert_allclose(np.exp(kernel.adc_log_probabilities(codes, mean)), expected, rtol=2e-14)
        for code, mean in ((d._ADC_MIN, d._ADC_MIN*step-3*sigma), (d._ADC_MAX, d._ADC_MAX*step+3*sigma)):
            actual = float(kernel.adc_log_probabilities(np.int16(code), mean))
            boundary = ((code+.5)*step-mean)/sigma if code == d._ADC_MIN else (mean-(code-.5)*step)/sigma
            self.assertAlmostEqual(actual, float(log_ndtr(boundary)), places=14)
            self.assertGreater(math.exp(actual), .99)

    def test_all_bins_partition_probability_one_even_near_clipping(self):
        d = kernel.digital; codes = np.arange(d._ADC_MIN, d._ADC_MAX+1, dtype=np.int32)
        for mean in (0., d._ADC_MIN*d._LSB_V, d._ADC_MAX*d._LSB_V+2*kernel.SIGMA_V):
            self.assertAlmostEqual(float(np.exp(kernel.adc_log_probabilities(codes, mean)).sum()), 1., places=12)

    def test_log_cdf_differences_stay_finite_in_both_extreme_tails(self):
        codes = np.array([0, 0], dtype=np.int16)
        actual = kernel.adc_log_probabilities(codes, np.array([-1000., 1000.])*kernel.SIGMA_V)
        self.assertTrue(np.isfinite(actual).all())
        self.assertTrue((actual < -400000.).all())
        self.assertAlmostEqual(float(actual[0]), float(actual[1]), places=7)

    def test_unquantized_mean_is_not_noiseless_digitized_samples(self):
        components = [component('a', (3, 24), 180.)]
        mean = kernel.analog_mean(components, live_time_ns=16000., adc_phase_ns=.7)
        np.testing.assert_array_equal(mean[:, :kernel.exposure.PREAMBLE_SAMPLES], 0.)
        quantized = kernel.digital._digitize(mean)[1]
        self.assertGreater(float(np.max(np.abs(mean-quantized))), 0.)
        self.assertEqual(kernel.SIGMA_V, 15e-6)

    def test_full_record_uses_all34_and_preamble_samples(self):
        mean = kernel.analog_mean([], live_time_ns=400., adc_phase_ns=.7)
        codes = np.zeros(mean.shape, dtype='<i2')
        original = kernel.record_log_likelihood(codes, [], live_time_ns=400., adc_phase_ns=.7)
        codes[33, 0] = 2
        changed = kernel.record_log_likelihood(codes, [], live_time_ns=400., adc_phase_ns=.7)
        expected_change = float(kernel.adc_log_probabilities(np.int16(2), 0.)-kernel.adc_log_probabilities(np.int16(0), 0.))
        self.assertAlmostEqual(changed['log_probability']-original['log_probability'], expected_change, places=10)
        self.assertAlmostEqual(changed['preamble_log_probability']-original['preamble_log_probability'], expected_change, places=10)
        self.assertEqual(changed['live_log_probability'], original['live_log_probability'])
        self.assertEqual(changed['sample_codes'], 34*(kernel.exposure.PREAMBLE_SAMPLES+20))
        with self.assertRaisesRegex(ValueError, 'complete all34'):
            kernel.record_log_likelihood(codes[:, kernel.exposure.PREAMBLE_SAMPLES:], [], live_time_ns=400., adc_phase_ns=.7)

    def test_invalid_adc_codes_and_means_are_rejected(self):
        for codes, mean in (([.2], 0.), ([32768], 0.), ([0], np.nan)):
            with self.assertRaises(ValueError): kernel.adc_log_probabilities(codes, mean)


class MatchedMixtureTests(unittest.TestCase):
    @staticmethod
    def mass(value): return {'estimate': value, 'bounds': [value, value]}

    def test_numerator_does_not_multiply_selection_twice(self):
        result = kernel.finite_mixture(np.log([.2, .4]), [.25, .75], [self.mass(.1), self.mass(.9)], observation_selected=True)
        self.assertAlmostEqual(math.exp(result['selected_numerator_log_probability']), .35)
        self.assertAlmostEqual(result['matched_selected_mass_estimate'], .7)
        self.assertAlmostEqual(math.exp(result['conditional_selected_log_probability']), .5)
        rejected = kernel.finite_mixture(np.log([.2, .4]), [.25, .75], [self.mass(.1), self.mass(.9)], observation_selected=False)
        self.assertIsNone(rejected['selected_numerator_log_probability'])
        self.assertEqual(rejected['selected_numerator_status'], 'zero_by_observed_selection')

    def test_exact_toy_selection_sum_uses_the_matched_mass(self):
        # Two selected outcomes in a three-outcome finite experiment. This checks
        # the algebra with known masses; actual ADC masses remain MC estimates.
        probabilities = np.array([[.5, .2, .3], [.2, .5, .3]])
        masses = [self.mass(.5), self.mass(.8)]; weights = [.4, .6]
        selected = [kernel.finite_mixture(np.log(probabilities[:, i]), weights, masses, observation_selected=True) for i in (1, 2)]
        self.assertAlmostEqual(sum(math.exp(r['selected_numerator_log_probability']) for r in selected), .68)
        self.assertAlmostEqual(sum(math.exp(r['conditional_selected_log_probability']) for r in selected), 1.)

    def test_failed_trials_keep_identification_bounds_separate_from_wilson(self):
        result = {'trials': [{'trial_id': 'a', 'adc_phase_ns': .7, 'retained_at_least_one': True},
                             {'trial_id': 'b', 'adc_phase_ns': .7, 'retained_at_least_one': None}]}
        mass = kernel.measured_selected_mass(result, .7)
        self.assertEqual(mass['declared_trials'], 2); self.assertIsNone(mass['estimate'])
        self.assertEqual(mass['bounds'], [.5, 1.])
        mixed = kernel.finite_mixture(np.log([.2, .4]), [.5, .5], [mass, self.mass(.25)], observation_selected=True)
        self.assertIsNone(mixed['matched_selected_mass_estimate'])
        self.assertEqual(mixed['matched_selected_mass_unknown_trial_identification_bounds'], [.375, .625])
        self.assertEqual(mixed['conditional_status'], 'unknown_selected_mass')
        with self.assertRaisesRegex(ValueError, 'no original'): kernel.measured_selected_mass(result, 13.1)

    def test_zero_count_is_not_known_zero_physical_probability(self):
        original = evaluate([], trials(2))
        mass = kernel.measured_selected_mass(original, .7)
        self.assertEqual(mass['estimate'], 0.)
        self.assertEqual(mass['bounds'], [0., 0.])
        self.assertGreater(mass['original_phase_sampling_uncertainty']['wilson95_noise_interval'][1], 0.)
        result = kernel.finite_mixture([math.log(.2)], [1.], [mass], observation_selected=True)
        self.assertEqual(result['conditional_status'], 'undefined_zero_empirical_mass')

    def test_preselection_weights_are_never_silently_reweighted(self):
        for weights in ([1., 1.], [-.1, 1.1], [0., 0.]):
            with self.assertRaises(ValueError):
                kernel.finite_mixture(np.log([.2, .4]), weights, [self.mass(.5)]*2, observation_selected=True)


class ReplayAndStagesTests(unittest.TestCase):
    def setUp(self):
        self.components = [component('a', (3, 24), 180.), component('b', (11, 26), 420.)]
        self.declared = trials(2)
        self.old = evaluate(self.components, self.declared)
        self.support = {'document': {'history_id': 'synthetic-interface', 'live_time_ns': 16000.,
                                    'electronics_initial_state': kernel.selection.QUIET_START},
                        'components': self.components, 'declared': self.declared, 'selection': self.old,
                        'channels': CHANNEL_GEOMETRY, 'provenance': {}}

    def test_optional_sink_replays_exact_original_trial_and_all_codes(self):
        codes, actual, proof = kernel.replay_trial(self.support, self.declared[0]['trial_id'])
        self.assertEqual(actual, self.old['trials'][0])
        self.assertEqual(codes.shape, (34, 816))
        self.assertTrue(proof['full_record_chain_exact'])
        source = kernel.exposure.ADCExposure([(c['native'], c['onset_ns'], c['scale']) for c in self.components],
            live_time_ns=16000., phase_ns=.7, noise_seed=self.declared[0]['noise_seed'])
        reference = np.concatenate([code for _,code in source.blocks()], axis=1)
        np.testing.assert_array_equal(codes, reference)

    def test_changed_original_feature_is_reported_without_tolerance_relaxation(self):
        self.support['selection'] = copy.deepcopy(self.old)
        self.support['selection']['trials'][0]['triggers'][0]['card']['energy_keV'] += 1e-10
        with self.assertRaisesRegex(ValueError, 'Full ADC chain is exact.*card.energy_keV'):
            kernel.replay_trial(self.support, self.declared[0]['trial_id'])

    def test_capture_then_score_does_not_replay_noise_in_scoring_stage(self):
        temporary = tempfile.TemporaryDirectory(dir=kernel.W.ROOT/'.local'); self.addCleanup(temporary.cleanup)
        root = Path(temporary.name); data = root/'bound.txt'; data.write_text('synthetic provenance')
        binding = {'ref': data.relative_to(kernel.W.ROOT).as_posix(), 'sha256': kernel.W.sha(data)}
        item = {'history_id': 'synthetic-interface', 'preselection_weight': 1.,
                'history': binding, 'trials': binding, 'selection': binding}
        plan = root/'plan.json'; kernel.W.write(plan, {'kind': kernel.PLAN_KIND, 'adc_phase_ns': .7, 'histories': [item]})
        self.support.update(item=item, selected_mass=kernel.measured_selected_mass(self.old, .7))
        self.support['document'].update(native_store=binding, native_ready=binding, native_complete=binding)
        with patch.object(kernel, '_load_support', return_value=[self.support]):
            capture = kernel.capture(plan, 'synthetic-interface', self.declared[0]['trial_id'], root/'capture')
            with patch.object(kernel, 'replay_trial', side_effect=AssertionError('Scoring must not draw noise')):
                result = kernel.score_capture(plan, capture, root/'score')
        self.assertTrue((root/'capture/adc-record.npz').is_file())
        self.assertTrue((root/'score/measurement-kernel.json').is_file())
        self.assertTrue(result['replay_proof']['original_trial_exactly_reproduced'])
        self.assertEqual(result['mixture']['matched_selected_mass_estimate'], 1.)


if __name__ == '__main__':
    unittest.main()
