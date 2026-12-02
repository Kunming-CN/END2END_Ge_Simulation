"""Sealed toy files: unequal allocations, complete identities and log-tail pooling."""
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np

import gegi_latent_integral_stability as stability


class ToyWindow:
    def log_likelihood(self, mean):
        return {'status': 'completed', 'log_probability': 0.}


class LatentIntegralStabilityTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(dir=stability.W.ROOT/'.local')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.input = self.root/'same-observation.json'
        stability.integral.write_new(self.input, {'kind': 'toy_shared_ADC_identity', 'original_trigger_id': 4})
        self.shared = stability.binding(self.input)

    def batch(self, name, components, seed, *, log_inputs=False, unknown_indices=(), model='same_model'):
        output = self.root/name; output.mkdir()
        counts = list(map(len, components)); count = sum(counts); masses = [.5, .5]
        observation = {'document': self.shared, 'codes_file': self.shared,
                       'bindings': {'original_trigger_id': 4, 'adc': self.shared}}
        proposal = {'branch': 'escape', 'df': 5, 'components': [{'mass': .5, 'mean': [0., 1.]}, {'mass': .5, 'mean': [1., 0.]}]}
        experiment = {'proposal': {'df': 5, 'permutation_masses': masses, 'component_counts': counts},
            'incident_lines_keV': [1173.228], 'line_masses': [1.], 'branches': ['escape'], 'azimuth_samples': 32,
            'first_interaction_onset_prior': {'bounds_ns': [-40., 20.], 'density_per_ns': 1./60.}}
        stability.integral.write_new(output/'experiment.json', experiment)
        sources = {ref: stability.W.sha(stability.W.ROOT/ref) for ref in stability.CORE_PRODUCERS}
        plan = {'kind': stability.integral.KIND, 'experiment': stability.binding(output/'experiment.json'),
            'input_bindings': [self.shared, stability.binding(output/'experiment.json')], 'source_sha256': sources,
            'source_mm': [10., 0., 10.], 'source_choice': 'toy declaration', 'original_trigger_id': 4,
            'physical_inputs': {'geometry': self.shared}, 'physical_context': {'coefficient_support_keV': [1., 1400.]},
            'native_response_identity': {'model': model, 'field_precision_bits': 32, 'drift_precision_bits': 64},
            'native_channels': [{'id': i} for i in range(1, 35)], 'sample_time_from_trigger_ns': [-80., -60., 0.],
            'observation': observation, 'onset_support_ns': [-40., 20.], 'fit': {'same_ADC': self.shared},
            'proposals': {'escape': proposal}, 'atom_proposal_config': {'physical_mass_fraction': .1},
            'strata': [{'stratum_id': 'line-0:escape', 'branch': 'escape', 'incident_keV': 1173.228, 'line_mass': 1.,
                'source_mm': [10., 0., 10.], 'component_counts': counts, 'component_masses': masses,
                'sampling_design': 'fixed_component_counts', 'proposal_count': count, 'declared_samples': count,
                'proposal_sha256': stability.W.digest(proposal), 'rng': 'NumPy PCG64', 'seed': seed}], 'histories': []}
        rows = []; records = []
        for component, values in enumerate(components):
            factor = count*masses[component]/counts[component]
            for index, value in enumerate(values):
                ordinal = len(rows)
                base = value if log_inputs or value is None else math.log(value)
                weighted = None if base is None else base+math.log(factor)
                unknown = ordinal in unknown_indices
                history = {'history_id': f'original-history-{ordinal}', 'ordinal': ordinal,
                    'stratum_id': 'line-0:escape', 'draw_index': ordinal, 'incident_keV': 1173.228, 'branch': 'escape',
                    'sampled_component_index': component, 'component_draw_index': index,
                    'allocation_importance_factor': factor, 'log_allocation_importance_factor': math.log(factor),
                    'status': 'unknown_physical' if unknown else 'physical_zero' if weighted is None else 'weighted_known_history',
                    'log_importance_weight_before_draw_average': None if unknown else weighted,
                    'physical_unknown': unknown,
                    'log_unknown_importance_upper_bound_before_draw_average': weighted if unknown else None}
                record = {'history_id': history['history_id'], 'ordinal': ordinal,
                    'status': 'unknown_native' if unknown else 'native_qualified' if weighted is not None else 'not_requested',
                    'native_qualified': not unknown and weighted is not None}
                row = stability.integral.score_history(history, record,
                    np.zeros((34, 3)) if record['native_qualified'] else None, ToyWindow())
                plan['histories'].append(history); records.append(record); rows.append(row)
        stability.integral.write_new(output/'plan.json', plan)
        (output/'native.sqlite').write_bytes(b'toy sealed native artifact; no worker ran')
        complete = {'kind': stability.integral.KIND, 'new_field_solve': False,
            'native_response_identity': plan['native_response_identity'], 'plan_sha256': stability.W.sha(output/'plan.json'),
            'records': records, 'artifacts': {'native.sqlite': stability.W.sha(output/'native.sqlite')}}
        stability.integral.write_new(output/'native-complete.json', complete)
        score = {'kind': stability.integral.KIND,
            'status': 'completed_with_unknown_contributions' if any(r['has_unknown'] for r in rows) else 'completed_known_conditional_numerator',
            'bindings': {'plan_sha256': stability.W.sha(output/'plan.json'),
                         'native_complete_sha256': stability.W.sha(output/'native-complete.json')},
            'source_mm': plan['source_mm'], 'observation': observation['bindings'], 'rows': rows,
            'summary': stability.integral.summarize_rows(plan, rows)}
        stability.integral.write_new(output/'score.json', score)
        return output

    def test_unequal_sizes_and_allocations_match_hand_mean_and_variance(self):
        a = self.batch('a', [[1.], [3., 5., 7.]], 101)
        b = self.batch('b', [[2., 4., 6.], [9., 11., 13.]], 102)
        result = stability.analyze([a, b]); pooled = result['pooled_summary']
        # Pooled component means:13/4 and48/6; half each gives45/8.
        # Variance: .25*(59/12)/4 + .25*14/6 =57/64.
        self.assertAlmostEqual(math.exp(pooled['log_known_mc_numerator']), 45./8., places=13)
        self.assertAlmostEqual(pooled['known_mc_variance_estimate'], 57./64., places=13)
        self.assertAlmostEqual(pooled['known_mc_relative_standard_error'], math.sqrt(57.)/45., places=13)
        self.assertEqual(result['pooled_draws'], 10)
        self.assertEqual(pooled['strata'][0]['component_counts'], [4, 6])
        self.assertNotAlmostEqual(math.exp(pooled['log_known_mc_numerator']), (4*3.+6*7.5)/10., places=8)
        self.assertEqual(result['independence']['rng_seed_pairs_checked'], 2)
        self.assertNotIn('rows', result)
        self.assertNotIn('histories', result)

    def test_same_observation_different_N_preserves_old_files_and_namespaces_ids(self):
        a = self.batch('a', [[1., 1.], [3., 3.]], 201)
        b = self.batch('b', [[1., 1., 1., 1.], [3., 3., 3., 3.]], 202)
        paths = [p for root in (a, b) for p in root.iterdir()]
        before = {str(p): stability.W.sha(p) for p in paths}
        result = stability.analyze([a, b])
        self.assertEqual(result['batches'][0]['original_draws'], 4)
        self.assertEqual(result['batches'][1]['original_draws'], 8)
        self.assertAlmostEqual(result['pooled_summary']['log_known_mc_numerator'], math.log(2.), places=14)
        self.assertEqual(result['pooled_summary']['known_mc_variance_estimate'], 0.)
        self.assertEqual(before, {str(p): stability.W.sha(p) for p in paths})

    def test_zero_and_unknown_terms_keep_pooled_counts_and_unbounded_unknown(self):
        a = self.batch('a', [[None, 2.], [None, None]], 301, unknown_indices=(0, 1))
        b = self.batch('b', [[None, None], [4., None]], 302)
        result = stability.analyze([a, b]); summary = result['pooled_summary']
        self.assertEqual(result['pooled_draws'], 8)
        self.assertAlmostEqual(math.exp(summary['log_known_mc_numerator']), .5, places=14)
        self.assertAlmostEqual(math.exp(summary['log_finite_unknown_upper_terms_mc_estimate']), .25, places=14)
        self.assertIsNone(summary['log_estimated_unknown_numerator_upper_bound'])
        self.assertEqual(summary['unknown_bound_unavailable_rows'], 1)
        self.assertEqual(summary['unknown_rows'], 2)
        self.assertEqual([row['rows'] for row in summary['strata'][0]['component_census']], [4, 4])
        self.assertEqual(summary['strata'][0]['known']['proposal_count'], 8)

    def test_duplicate_plan_and_duplicate_rng_seed_are_rejected(self):
        a = self.batch('a', [[1., 2.], [3., 4.]], 401)
        with self.assertRaisesRegex(Exception, 'same sealed plan twice'):
            stability.analyze([a, a])
        b = self.batch('b', [[1., 2., 3.], [4., 5., 6.]], 401)
        with self.assertRaisesRegex(Exception, 'unique RNG/seed'):
            stability.analyze([a, b])

    def test_fixed_model_difference_and_broken_native_artifact_are_rejected(self):
        a = self.batch('a', [[1., 2.], [3., 4.]], 501)
        b = self.batch('b', [[1., 2.], [3., 4.]], 502, model='different_model')
        with self.assertRaisesRegex(Exception, 'same mathematical target'):
            stability.analyze([a, b])
        (a/'native.sqlite').write_bytes(b'changed toy artifact')
        with self.assertRaisesRegex(Exception, 'artifacts or identity changed'):
            stability.load_batch(a)

    def test_log_tails_remain_finite_with_raw_underflow(self):
        a = self.batch('a', [[-10000., -10001.], [-10002., -10003.]], 601, log_inputs=True)
        b = self.batch('b', [[-10004., -10005., -10006.], [-10007., -10008., -10009.]], 602, log_inputs=True)
        result = stability.analyze([a, b]); summary = result['pooled_summary']
        self.assertTrue(math.isfinite(summary['log_known_mc_numerator']))
        self.assertTrue(math.isfinite(summary['known_mc_log_variance_estimate']))
        self.assertGreater(summary['known_mc_relative_standard_error'], 0.)
        self.assertEqual(summary['known_mc_variance_status'], 'positive_raw_underflow')
        self.assertEqual(summary['known_mc_variance_estimate'], 0.)
        self.assertTrue(math.isfinite(result['pairwise_known_mc'][0]['difference_in_estimated_standard_errors']))


if __name__ == '__main__':
    unittest.main()
