"""Common measure, separate proposals and fixed-N conditional MC diagnostics."""
from copy import deepcopy
import math
import unittest
from unittest.mock import patch

import numpy as np

import gegi_conditional_normalization as normalization
import gegi_conditional_adc_context as context
import gegi_conditional_adc_selector as selector
import gegi_full_context_integral as full
import gegi_latent_integral_stability as stability
import test_gegi_latent_integral_stability as fixtures
import test_gegi_conditional_adc_selector as adc_fixtures


def summary(log_value, relative_error=.3, *, finite_unknown=None, unknown_rows=0, unbounded=0):
    return {'log_known_mc_numerator': log_value, 'known_mc_relative_standard_error': relative_error,
        'unknown_rows': unknown_rows, 'unknown_bound_unavailable_rows': unbounded,
        'log_finite_unknown_upper_terms_mc_estimate': finite_unknown,
        'log_estimated_unknown_numerator_upper_bound': None if unbounded else finite_unknown}


class ConditionalNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.LatentIntegralStabilityTests()
        self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        self.codes = np.zeros((34, 81), dtype=np.int16); self.times = np.arange(-620., 981., 20.)
        self.conditioning = context.ConditionalContext(self.codes, self.times, onset_support_ns=[-40., 20.]).contract
        self.prepared = {'measurement_contract': {'kind': full.MEASUREMENT_KIND,
            'pre_signal_indices': list(range(29)), 'conditioned_codes': 986,
            'predicted_codes': 1768, 'full_shape': [34, 81]},
            'onset_support_ns': [-40., 20.], 'sample_time_from_trigger_ns': self.times.tolist(),
            'original_trigger_id': 4, 'source_sha256': {name: stability.W.sha(stability.W.ROOT/name)
                for name in normalization.COMMON_PRODUCERS}}

    def batch(self, name, components, seed, *, family='same_proposal'):
        path = self.fixture.batch(name, components, seed)
        batch = stability.load_batch(path)
        experiment = stability.W.read(path/'experiment.json')
        batch['plan']['fit'] = {'kind': 'declared_fit_identity', 'original_trigger_id': 4,
            'bindings': self.fixture.shared, 'source_adc_identity': self.fixture.shared,
            'position_frame': 'detector_xyz_mm', 'first_mm': [0., 0., 0.]}
        batch['plan']['proposals']['escape']['proposal_family'] = family
        experiment['proposal']['kind'] = family
        batch['plan']['source_sha256'].update(full._source_hashes())
        batch['signature'] = normalization.lane_signature(batch['plan'], experiment)
        batch['common'] = normalization.common_signature(batch['plan'], experiment, self.prepared,
            self.codes, self.times, self.conditioning)
        batch['seed_streams'] = [{'role': 'physical', 'seed': seed, 'rng': 'NumPy PCG64'}]
        batch['observed_selection'] = {'kind': 'declared_actual_anchor_verification', 'anchor_index': 31}
        batch['experiment'] = experiment
        batch['source_sha256'] = dict(batch['plan']['source_sha256'])
        if family == 'conditional_kn':
            ref = 'tools/gegi_kn_history_proposal.py'
            batch['source_sha256'][ref] = stability.W.sha(stability.W.ROOT/ref)
        return batch

    @staticmethod
    def analyze(numerator, selection):
        with patch.object(normalization, 'load_numerator', return_value=numerator), \
                patch.object(normalization, 'load_selection', return_value=selection):
            return normalization.analyze(['numerator'], ['selection'])

    def adapted_batch(self, name, seed, document):
        batch = self.batch(name, [[1., 2.], [3., 4.]], seed)
        directory = self.fixture.root/name
        path = directory/'observation-plan.json'
        stability.integral.write_new(path, document)
        batch['plan']['observation']['bindings']['plan'] = stability.binding(path)
        experiment_path = directory/'experiment.json'
        experiment = {**batch['experiment'], 'seeds': [seed]}
        stability.W.write(experiment_path, experiment)
        batch['plan']['experiment'] = stability.binding(experiment_path)
        batch['bindings']['experiment'] = batch['plan']['experiment']
        np.savez(directory/'observed-context.npz', codes=self.codes, times_ns=self.times)
        return normalization._batch(directory, self.prepared, directory, batch['plan'],
                                    batch['score'], batch['bindings'])

    def test_identical_adapter_copies_share_target_and_pool_without_losing_original_refs(self):
        document = {'kind': 'gegi_candidate_latent_observation_binding_v1', 'original_trigger_id': 4}
        left = self.adapted_batch('adapter-a', 301, document)
        right = self.adapted_batch('adapter-b', 302, document)
        original = deepcopy([batch['plan']['observation'] for batch in (left, right)])
        bindings = [value['bindings']['plan'] for value in original]
        self.assertEqual(bindings[0]['sha256'], bindings[1]['sha256'])
        self.assertNotEqual(bindings[0]['ref'], bindings[1]['ref'])
        self.assertEqual(left['common'], right['common'])
        self.assertEqual(left['signature'], right['signature'])
        pooled = normalization.pool_lane([left, right])
        self.assertEqual(pooled['physical_histories'], 8)
        self.assertEqual([batch['bindings']['observation_plan'] for batch in pooled['batches']], bindings)
        self.assertEqual([batch['plan']['observation'] for batch in (left, right)], original)

    def test_different_adapter_content_cannot_share_the_common_target(self):
        document = {'kind': 'gegi_candidate_latent_observation_binding_v1', 'original_trigger_id': 4}
        left = self.adapted_batch('adapter-original', 303, document)
        right = self.adapted_batch('adapter-changed', 304, {**document, 'scope': 'different metadata bytes'})
        self.assertNotEqual(left['common'], right['common'])
        self.assertNotEqual(left['signature'], right['signature'])
        with self.assertRaises(Exception):
            self.analyze(left, right)

    def test_adapter_copy_still_requires_its_exact_bound_hash(self):
        batch = self.adapted_batch('adapter-tampered', 305,
            {'kind': 'gegi_candidate_latent_observation_binding_v1', 'original_trigger_id': 4})
        binding = batch['plan']['observation']['bindings']['plan']
        (stability.W.ROOT/binding['ref']).write_bytes(b'{}')
        with self.assertRaises(Exception):
            normalization.lane_signature(batch['plan'], stability.W.read(self.fixture.root/'adapter-tampered/experiment.json'))

    def test_non_adapter_plan_copies_retain_their_original_reference_identity(self):
        document = {'kind': 'real_numerical_plan', 'original_trigger_id': 4}
        left = self.adapted_batch('real-plan-a', 306, document)
        right = self.adapted_batch('real-plan-b', 307, document)
        self.assertNotEqual(left['common'], right['common'])
        self.assertNotEqual(left['signature'], right['signature'])
        with self.assertRaises(Exception):
            self.analyze(left, right)

    def test_distinct_proposals_share_common_measure_but_cannot_pool_together(self):
        numerator = self.batch('guided', [[1., 2.], [3., 4.]], 101, family='guided_student_t')
        selected = self.batch('kn', [[2., 3.], [4., 5.]], 201, family='conditional_kn')
        self.assertEqual(numerator['common'], selected['common'])
        self.assertNotEqual(numerator['signature'], selected['signature'])
        result = self.analyze(numerator, selected)
        self.assertIn('conditional_diagnostic', result)
        self.assertEqual(result['lanes']['numerator']['physical_histories'], 4)
        self.assertEqual(result['lanes']['selection']['physical_histories'], 4)
        for batch in (numerator, selected):
            for ref, digest in batch['source_sha256'].items():
                self.assertEqual(result['source_sha256'][ref], digest)
        with self.assertRaises(Exception):
            normalization.pool_lane([numerator, selected])

    def test_semantic_model_conditioning_native_and_clock_mismatches_are_rejected(self):
        numerator = self.batch('n', [[1., 2.], [3., 4.]], 102)
        selected = self.batch('z', [[2., 3.], [4., 5.]], 202)
        for field in ('physical_model', 'conditioning', 'native', 'clock', 'adc', 'original_id'):
            with self.subTest(field=field):
                changed = deepcopy(selected); codes = self.codes.copy(); times = self.times.copy()
                conditioning = deepcopy(self.conditioning)
                if field == 'physical_model':
                    changed['plan']['physical_inputs']['different_material_model'] = self.fixture.shared
                elif field == 'conditioning':
                    conditioning['noise_sigma_V'] *= 2.
                elif field == 'native':
                    changed['plan']['native_response_identity']['model'] = 'different_native_model'
                elif field == 'clock':
                    times[-1] += 1.
                elif field == 'adc':
                    codes[0, -1] += 1
                else:
                    changed['plan']['original_trigger_id'] = 26
                with self.assertRaises(Exception):
                    changed['common'] = normalization.common_signature(changed['plan'], changed['experiment'],
                        self.prepared, codes, times, conditioning)
                    self.analyze(numerator, changed)

    def test_same_proposal_pooling_retains_original_N_and_component_allocation(self):
        left = self.batch('a', [[1.], [3., 5., 7.]], 103)
        right = self.batch('b', [[2., 4., 6.], [9., 11., 13.]], 203)
        before = deepcopy((left, right))
        result = normalization.pool_lane([left, right]); pooled = result['summary']
        self.assertEqual(result['physical_histories'], 10)
        self.assertAlmostEqual(math.exp(pooled['log_known_mc_numerator']), 45./8., places=13)
        self.assertAlmostEqual(pooled['known_mc_variance_estimate'], 57./64., places=13)
        self.assertEqual(pooled['strata'][0]['proposal_count'], 10)
        self.assertEqual(pooled['strata'][0]['component_counts'], [4, 6])
        self.assertEqual([row['rows'] for row in pooled['strata'][0]['component_census']], [4, 6])
        self.assertEqual((left, right), before)

    def test_log_ratio_survives_underflow_and_independent_delta_error_is_explicit(self):
        result = normalization.ratio_diagnostic(summary(-10000., .3), summary(-2., .4))
        self.assertEqual(math.exp(-10000.), 0.)
        self.assertEqual(result['log_conditional_estimate'], -9998.)
        self.assertAlmostEqual(result['first_order_relative_mcse'], .5, places=14)
        self.assertAlmostEqual(result['first_order_log_ratio_mcse'], .5, places=14)
        self.assertFalse(result['unknown_contributions_present'])

    def test_every_seed_role_is_independent_within_lane_and_across_numerator_selection(self):
        numerator = self.batch('n', [[1., 2.], [3., 4.]], 104)
        selected = self.batch('z', [[2., 3.], [4., 5.]], 204)
        selected['seed_streams'].append({'role': 'energy', 'seed': 104, 'rng': 'NumPy PCG64'})
        with self.assertRaises(Exception):
            self.analyze(numerator, selected)
        duplicated = deepcopy(numerator)
        duplicated['seed_streams'].append({'role': 'conditional_noise', 'seed': 104, 'rng': 'NumPy PCG64'})
        with self.assertRaises(Exception):
            normalization.pool_lane([duplicated])

    def test_finite_unknown_support_is_retained_in_ratio_envelopes_and_lane_records(self):
        result = normalization.ratio_diagnostic(
            summary(math.log(2.), finite_unknown=math.log(1.), unknown_rows=1),
            summary(math.log(4.), finite_unknown=math.log(2.), unknown_rows=2))
        self.assertTrue(result['unknown_contributions_present'])
        self.assertAlmostEqual(result['log_mc_envelope_lower'], math.log(1./3.), places=14)
        self.assertAlmostEqual(result['log_mc_envelope_upper'], math.log(.75), places=14)
        self.assertEqual(result['unknowns']['numerator']['unknown_rows'], 1)
        self.assertEqual(result['unknowns']['selection']['unknown_rows'], 2)

    def test_unbounded_unknown_and_missing_known_denominator_do_not_become_zero_or_certainty(self):
        numerator = normalization.ratio_diagnostic(
            summary(math.log(2.), unknown_rows=1, unbounded=1), summary(math.log(4.)))
        self.assertTrue(numerator['unknown_contributions_present'])
        self.assertIsNone(numerator['log_mc_envelope_upper'])
        denominator = normalization.ratio_diagnostic(summary(math.log(2.)),
            summary(math.log(4.), unknown_rows=1, unbounded=1))
        self.assertTrue(denominator['unknown_contributions_present'])
        self.assertIsNone(denominator['log_mc_envelope_lower'])
        zero = normalization.ratio_diagnostic(summary(math.log(2.)), summary(None, None))
        self.assertIsNone(zero['log_conditional_estimate'])
        self.assertIsNone(zero['first_order_relative_mcse'])

    def test_actual_observed_codes_must_pass_the_declared_original_anchor(self):
        clock, metadata = adc_fixtures.fixture()
        original = selector.ConditionalSelector(metadata, adc_fixtures.GEOMETRY).evaluate(clock.codes)
        trigger = original['triggers'][0]; lo, hi = trigger['context_bounds']
        metadata = deepcopy(metadata); metadata.update(first_sample_index=lo, stop_sample_index=hi)
        codes = clock.codes[:, lo-clock.first:hi-clock.first].copy(); metadata['adc_codes'] = codes
        event = {'kind': 'fixed_original_trigger_anchor', 'anchor_index': trigger['trigger_start_index'],
            'original_observed_passes': True}
        receipt = normalization.verify_observed_anchor(codes, metadata, adc_fixtures.GEOMETRY,
            event, trigger_time_ns=trigger['trigger_time_ns'])
        self.assertIsNotNone(receipt)
        changed = dict(event, anchor_index=event['anchor_index']+1)
        with self.assertRaises(Exception):
            normalization.verify_observed_anchor(codes, metadata, adc_fixtures.GEOMETRY,
                changed, trigger_time_ns=trigger['trigger_time_ns'])
        quiet = np.broadcast_to(codes[:, :1], codes.shape).copy()
        metadata['adc_codes'] = quiet
        with self.assertRaises(Exception):
            normalization.verify_observed_anchor(quiet, metadata, adc_fixtures.GEOMETRY,
                event, trigger_time_ns=trigger['trigger_time_ns'])


if __name__ == '__main__':
    unittest.main()
