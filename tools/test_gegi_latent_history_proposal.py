"""Exact proposal marginals/densities and measured-only artifact eligibility."""
import copy
import gzip
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import gegi_latent_history_proposal as proposal


def fit_fixture():
    matrix = np.random.Generator(np.random.PCG64(42)).normal(size=(9, 9))
    covariance = matrix@matrix.T+np.eye(9)
    return {'mean': [1., 2., 3., 100., 4., 5., 6., 500., -3.], 'joint_metric': covariance.tolist(),
            'covariance_eligibility': {'eligible': True}, 'case_id': 'trigger4', 'original_trigger_id': 4}


class ProposalMathTests(unittest.TestCase):
    def test_both_ordered_marginals_preserve_position_energy_onset_correlations(self):
        fit = fit_fixture(); full = np.asarray(fit['joint_metric'])
        for branch, expected in (('absorption', [[0, 1, 2, 4, 5, 6, 8], [4, 5, 6, 0, 1, 2, 8]]),
                                 ('escape', [[0, 1, 2, 4, 5, 6, 7, 8], [4, 5, 6, 0, 1, 2, 3, 8]])):
            model = proposal.proposal_model(fit, branch)
            self.assertEqual([c['mass'] for c in model['components']], [.5, .5])
            for component, indices in zip(model['components'], expected, strict=True):
                self.assertEqual(component['marginal_indices'], indices)
                np.testing.assert_array_equal(component['mean'], np.asarray(fit['mean'])[indices])
                np.testing.assert_array_equal(component['student_t_scale_matrix'], full[np.ix_(indices, indices)])
                self.assertNotEqual(component['student_t_scale_matrix'][0][-1], 0.)

    def test_student_density_matches_cauchy_and_has_the_required_affine_jacobian(self):
        for x in (-100., -2., 0., .7, 10.):
            self.assertAlmostEqual(proposal.student_t_logpdf([x], [0.], [[1.]], 1.), -math.log(math.pi*(1+x*x)))
            self.assertAlmostEqual(proposal.student_t_logpdf([2*x+3], [3.], [[4.]], 1.),
                                   -math.log(math.pi*(1+x*x))-math.log(2.))

    def test_full_mixture_density_uses_both_masses_with_no_factor_two(self):
        model = proposal.proposal_model(fit_fixture(), 'escape')
        point = np.asarray(model['components'][0]['mean'])
        densities = [math.exp(proposal.student_t_logpdf(point, c['mean'], c['student_t_scale_matrix'], model['df']))
                     for c in model['components']]
        self.assertAlmostEqual(proposal.logq(model, point), math.log(.5*densities[0]+.5*densities[1]))
        model['components'][1] = copy.deepcopy(model['components'][0])
        self.assertAlmostEqual(proposal.logq(model, point), math.log(densities[0]))
        self.assertTrue(math.isfinite(proposal.logq(model, np.full(8, 1e100))))

    def test_fixed_seed_draws_keep_all_zero_target_onset_rows_without_resampling(self):
        fit = fit_fixture(); fit['mean'][-1] = 10000.
        model = proposal.proposal_model(fit, 'absorption')
        settings = dict(incident_keV=1173.228, line_mass=.5, source_mm=[64., 0., 442.])
        first = proposal.sample_stratum(model, 8, 2026120260, **settings)
        second = proposal.sample_stratum(model, 8, 2026120260, **settings)
        self.assertEqual(first, second)
        self.assertEqual(len(first['samples']), 8)
        self.assertEqual([r['sample_index'] for r in first['samples']], list(range(8)))
        self.assertTrue(all(r['target_support_status'] == 'zero_target_outside_onset_prior' for r in first['samples']))
        self.assertTrue(all(r['onset_target_prior_density_per_ns'] == 0. and math.isfinite(r['logq_continuous'])
                            for r in first['samples']))
        self.assertFalse(first['native_started'])

    def test_default_iid_samples_match_the_recorded_original_seed_bytes(self):
        expected = {'absorption': '75d4aedc8884b15adb40e0b8083e2dcd66fd139cd10059e456fa36e8b149c1ca',
                    'escape': 'e1fb723f6193e97b72355b6a880c76d1e7d7450a3cca18c2e5255f5181a08d25'}
        for branch, digest in expected.items():
            result = proposal.sample_stratum(proposal.proposal_model(fit_fixture(), branch), 8, 2026120260,
                incident_keV=1173.228, line_mass=.5, source_mm=[64., 0., 442.])
            self.assertEqual(proposal.storage.sha(proposal.storage.encoded(result['samples'])), digest)
            self.assertNotIn('sampling_design', result['stratum'])
            self.assertTrue(all('allocation_importance_factor' not in row and 'component_draw_index' not in row
                                for row in result['samples']))

    def test_fixed_allocation_covers_both_full_support_components_without_rejecting_zero_rows(self):
        fit = fit_fixture(); fit['mean'][-1] = 10000.
        model = proposal.proposal_model(fit, 'absorption')
        settings = dict(incident_keV=1173.228, line_mass=.5, source_mm=[64., 0., 442.], component_counts=[4, 4])
        result = proposal.sample_stratum(model, 8, 2026120280, **settings)
        self.assertEqual(result, proposal.sample_stratum(model, 8, 2026120280, **settings))
        self.assertEqual(result['stratum']['sampling_design'], 'fixed_component_counts')
        self.assertEqual(result['stratum']['component_counts'], [4, 4])
        self.assertEqual(result['stratum']['component_masses'], [.5, .5])
        self.assertEqual(result['stratum']['declared_samples'], 8)
        self.assertEqual([r['sample_index'] for r in result['samples']], list(range(8)))
        self.assertEqual([r['sampled_component_index'] for r in result['samples']], [0]*4+[1]*4)
        self.assertEqual([r['component_draw_index'] for r in result['samples']], list(range(4))*2)
        for row in result['samples']:
            self.assertEqual(row['target_support_status'], 'zero_target_outside_onset_prior')
            self.assertEqual(row['allocation_importance_factor'], 1.)
            self.assertEqual(row['log_allocation_importance_factor'], 0.)
            self.assertEqual(row['logq_continuous'], proposal.logq(model, row['latent_parameters']))
        for component in model['components']:
            for point in (model['components'][0]['mean'], model['components'][1]['mean'], np.full(7, 1e100)):
                self.assertTrue(math.isfinite(proposal.student_t_logpdf(point, component['mean'],
                    component['student_t_scale_matrix'], model['df'])))

    def test_unequal_allocation_weights_give_exact_unbiased_overlapping_toy_integral(self):
        model = proposal.proposal_model(fit_fixture(), 'escape')
        result = proposal.sample_stratum(model, 8, 2026120281, incident_keV=1173.228,
            line_mass=.5, source_mm=[64., 0., 442.], component_counts=[2, 6])
        self.assertEqual([component['mass'] for component in model['components']], [.5, .5])
        self.assertEqual([row['component_draw_index'] for row in result['samples']], [0, 1]+list(range(6)))
        self.assertEqual([row['allocation_importance_factor'] for row in result['samples']], [2.]*2+[2./3.]*6)
        for row in result['samples']:
            self.assertEqual(row['logq_continuous'], proposal.logq(model, row['latent_parameters']))
            self.assertEqual(row['log_allocation_importance_factor'], math.log(row['allocation_importance_factor']))
        # Both normalized proposals overlap at every toy atom; enumerate the expectation exactly.
        component_probabilities = ([.6, .3, .1], [.2, .4, .4]); target_mass = [2., 3., 4.]
        mixture = [.5*(first+second) for first, second in zip(*component_probabilities, strict=True)]
        expected = math.fsum(row['allocation_importance_factor']*math.fsum(
            probability*target/q for probability, target, q in zip(
                component_probabilities[row['sampled_component_index']], target_mass, mixture, strict=True))
            for row in result['samples'])/8
        self.assertAlmostEqual(expected, math.fsum(target_mass), places=14)

    def test_fixed_allocation_requires_positive_integer_counts_and_original_total(self):
        model = proposal.proposal_model(fit_fixture(), 'absorption')
        for counts in ([0, 8], [2, 5], [True, 7], [1., 7], [1, 1, 6], '4,4'):
            with self.subTest(counts=counts), self.assertRaisesRegex(proposal.W.ControlError, 'positive integer count'):
                proposal.sample_stratum(model, 8, 2026120280, incident_keV=1173.228,
                    line_mass=.5, source_mm=[64., 0., 442.], component_counts=counts)
    def test_atom_selection_keeps_duplicate_energy_atoms_and_exact_physical_masses(self):
        table = {'atoms': [{'atom_index': 9, 'intermediate_keV': 500., 'conditional_atom_mass': .25},
                           {'atom_index': 10, 'intermediate_keV': 500., 'conditional_atom_mass': .75}]}
        first = proposal.select_physical_atom(table, .1); second = proposal.select_physical_atom(table, .5)
        self.assertEqual(first['atom_index'], 9); self.assertEqual(second['atom_index'], 10)
        self.assertEqual(first['q_atom_mass'], .25); self.assertEqual(second['logq_atom'], math.log(.75))
        table['atoms'][0]['conditional_atom_mass'] = 0.
        with self.assertRaises(proposal.W.ControlError): proposal.select_physical_atom(table, .1)


class MeasuredInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=proposal.W.ROOT/'.local')
        self.addCleanup(temporary.cleanup); self.root = Path(temporary.name)

    def seal(self, *, covariance='saved', bad_adc_window=False, rank_deficient=False):
        self.fit = fit_fixture(); adc = self.root/'measured-adc.npz'
        codes = np.arange(34*29, dtype=np.int16).reshape(34, 29); np.savez(adc, **{'4': codes})
        window_hash = proposal.storage.sha(np.asarray(codes*proposal.digital._LSB_V, dtype='<f8', order='C').tobytes())
        identity = {'file_binding': proposal.binding(adc), 'voltage_window_sha256': '0'*64 if bad_adc_window else window_hash,
                    'archive_adc_sha256': 'a'*64}
        self.adc_identity = identity
        alternative = {'parameter_names': proposal.PARAMETERS, 'parameters': self.fit['mean'],
                       'joint_covariance': self.fit['joint_metric'] if covariance == 'saved' else None,
                       'local_covariance_status': 'local_linearized', 'covariance_scope': 'unqualified local covariance'}
        row = {'case_id': 'trigger4', 'original_trigger_id': 4, 'observation_id': 4, 'parameter_order': proposal.PARAMETERS,
               'parameters': self.fit['mean'], 'cells': [[15, 29], [15, 30]], 'alternatives': [alternative],
               'source_adc_identity': identity, 'original_status': 'unknown_model_incompatible', 'status': 'fitted'}
        plan = {'cases': [{'case_id': 'trigger4', 'observation_id': 4, 'source_adc': identity['file_binding']}]}
        proposal.W.write(self.root/'plan.json', plan)
        jacobian = np.ones((9, 9)) if rank_deficient else np.diag(np.arange(1., 10.))
        arrays = self.root/'final-direct-arrays.npz'; np.savez(arrays, trigger4_jacobian=jacobian)
        proposal.W.write(self.root/'RUN_COMPLETE.json', {'artifacts': {arrays.name: proposal.W.sha(arrays)}})
        fitted = {'fits': [row], 'plan_sha256': proposal.W.sha(self.root/'plan.json'),
                  'native_run_sha256': proposal.W.sha(self.root/'RUN_COMPLETE.json')}
        path = self.root/'native-local-fits.json.gz'
        with gzip.open(path, 'wt', encoding='utf-8') as stream: json.dump(fitted, stream)
        proposal.W.write(self.root/'COMPLETE.json', {**{k: fitted[k] for k in ('plan_sha256', 'native_run_sha256')},
                                                   'fits_sha256': proposal.W.sha(path)})

    def test_loader_uses_only_sealed_measured_artifacts_and_checks_full_adc_identity(self):
        self.seal(); original = proposal.W.read; opened = []
        def read(path):
            opened.append(str(path)); self.assertNotIn('truth', str(path).lower())
            return original(path)
        with patch.object(proposal.W, 'read', side_effect=read): fit = proposal.load_fit(self.root)
        self.assertTrue(fit['covariance_eligibility']['eligible'])
        self.assertEqual(fit['mean'], self.fit['mean'])
        self.assertEqual(fit['source_adc_identity'], self.adc_identity)
        self.assertEqual(fit['covariance_eligibility']['metric_source'], 'saved_final_joint_covariance')
        self.seal(bad_adc_window=True)
        with self.assertRaisesRegex(proposal.W.ControlError, 'ADC voltage-window identity'):
            proposal.load_fit(self.root)

    def test_missing_full_covariance_uses_saved_final_jacobian_as_metric_only(self):
        self.seal(covariance='absent'); fit = proposal.load_fit(self.root)
        self.assertEqual(fit['covariance_eligibility']['metric_source'], 'final_direct_JtJ_inverse_proposal_metric_only')
        np.testing.assert_allclose(fit['joint_metric'], np.diag(1./np.arange(1., 10.)**2), rtol=1e-12, atol=1e-12)
        self.assertIn('final_direct_arrays', fit['bindings'])

    def test_rank_deficient_final_metric_is_reported_without_manufactured_covariance(self):
        self.seal(covariance='absent', rank_deficient=True); fit = proposal.load_fit(self.root)
        self.assertFalse(fit['covariance_eligibility']['eligible']); self.assertIsNone(fit['joint_metric'])
        with self.assertRaisesRegex(proposal.W.ControlError, 'do not manufacture'):
            proposal.proposal_model(fit, 'escape')


if __name__ == '__main__':
    unittest.main()
