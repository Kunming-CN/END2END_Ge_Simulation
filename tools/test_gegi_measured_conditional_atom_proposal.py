"""Complete atom support, conditional energy metrics and exact target/q laws."""
import copy
import math
import unittest

import numpy as np

import gegi_latent_history_proposal as proposal
import gegi_measured_conditional_atom_proposal as atoms


def fit_fixture():
    factor = np.eye(9); factor[3, 0] = 2.; factor[7, 3] = .4; factor[7, 8] = .3
    return {'mean': [0., 0., 1., 8., 1., 2., 3., 4., -3.],
            'joint_metric': (factor@factor.T).tolist(), 'covariance_eligibility': {'eligible': True}}


def table_fixture():
    return {'atoms': [{'atom_index': i, 'first_deposit_keV': e, 'intermediate_keV': 12.-e,
                       'conditional_atom_mass': p} for i, e, p in ((0, 11., .1), (4, 8., .2), (9, 8., .7), (12, 2., 0.))]}


class MeasuredAtomProposalTests(unittest.TestCase):
    def distribution(self, branch='escape', **settings):
        model = proposal.proposal_model(fit_fixture(), branch)
        return atoms.build_distribution(table_fixture(), model, model['components'][0]['mean'], **settings)

    def test_all_original_atoms_and_duplicate_energies_keep_indices_and_positive_support(self):
        distribution = self.distribution(); rows = distribution['atoms']; original = table_fixture()['atoms']
        self.assertEqual([r['atom_index'] for r in rows], [0, 4, 9, 12])
        self.assertEqual([r['conditional_atom_mass'] for r in rows], [.1, .2, .7, 0.])
        self.assertEqual(len(rows), len(original))
        self.assertAlmostEqual(math.fsum(r['q_atom_mass'] for r in rows), 1., places=14)
        for row in rows:
            self.assertGreaterEqual(row['q_atom_mass']+1e-16, .1*row['conditional_atom_mass'])
            self.assertEqual(row['logq_atom'] is not None, row['conditional_atom_mass'] > 0.)
        self.assertAlmostEqual(rows[1]['q_atom_mass']/rows[2]['q_atom_mass'], .2/.7, places=14)
        self.assertIn('helper', distribution['bindings'])
        self.assertEqual(distribution['diagnostics']['positive_proposal_atoms_in_log_space'], 3)

    def test_original_physical_mass_does_not_cancel_the_changed_proposal(self):
        distribution = self.distribution(); factors = {0: 2., 4: 3., 9: 5., 12: 7.}
        target = [r['conditional_atom_mass']*factors[r['atom_index']] for r in distribution['atoms']]
        recovered = math.fsum(r['q_atom_mass']*f/r['q_atom_mass'] for r, f in zip(distribution['atoms'], target, strict=True)
                             if r['q_atom_mass'] > 0.)
        incorrectly_cancelled = math.fsum(r['q_atom_mass']*factors[r['atom_index']] for r in distribution['atoms'])
        self.assertAlmostEqual(recovered, math.fsum(target), places=14)
        self.assertNotAlmostEqual(incorrectly_cancelled, math.fsum(target), places=5)
        selected = atoms.select_atom(distribution, .5)
        self.assertNotEqual(selected['q_atom_mass'], selected['conditional_atom_mass'])
        self.assertEqual(selected['atom_proposal_rule'], atoms.KIND)

    def test_each_component_conditions_on_its_own_energy_and_retains_correlations(self):
        fit = fit_fixture(); factor = np.eye(9); factor[3, 0] = 2.
        fit['joint_metric'] = (factor@factor.T).tolist()
        model = proposal.proposal_model(fit, 'escape'); point = np.asarray(model['components'][0]['mean']); point[0] += 1.
        distribution = atoms.build_distribution(table_fixture(), model, point)
        first, reverse = distribution['diagnostics']['permutation_conditions']
        self.assertEqual(first['excluded_energy_indices'], [3])
        self.assertEqual(first['continuous_indices'], [0, 1, 2, 4, 5, 6, 7, 8])
        self.assertAlmostEqual(first['conditional_energy_mean_keV'][0], 10.)
        self.assertAlmostEqual(first['conditional_energy_metric_keV2'][0][0], 1.)
        self.assertEqual(reverse['excluded_energy_indices'], [7])
        self.assertEqual(reverse['continuous_indices'], [4, 5, 6, 0, 1, 2, 3, 8])
        absorption = proposal.proposal_model(fit_fixture(), 'absorption')
        result = atoms.build_distribution(table_fixture(), absorption, absorption['components'][0]['mean'])
        conditions = result['diagnostics']['permutation_conditions']
        self.assertEqual([r['excluded_energy_indices'] for r in conditions], [[3, 7], [7, 3]])
        self.assertNotEqual(conditions[0]['conditional_energy_metric_keV2'][0][1], 0.)

    def test_fit_site_relabeling_swaps_energy_and_position_consistently(self):
        fit = fit_fixture(); permutation = [4, 5, 6, 7, 0, 1, 2, 3, 8]
        swapped = copy.deepcopy(fit)
        swapped['mean'] = np.asarray(fit['mean'])[permutation].tolist()
        swapped['joint_metric'] = np.asarray(fit['joint_metric'])[np.ix_(permutation, permutation)].tolist()
        for branch in ('absorption', 'escape'):
            model = proposal.proposal_model(fit, branch, permutation_masses=(.3, .7))
            other = proposal.proposal_model(swapped, branch, permutation_masses=(.7, .3))
            point = np.asarray(model['components'][0]['mean'])+np.linspace(-.1, .1, len(model['latent_order']))
            first = atoms.build_distribution(table_fixture(), model, point)
            second = atoms.build_distribution(table_fixture(), other, point)
            np.testing.assert_allclose([r['q_atom_mass'] for r in first['atoms']],
                                       [r['q_atom_mass'] for r in second['atoms']], rtol=1e-13, atol=1e-15)

    def test_responsibilities_use_the_full_continuous_student_mixture(self):
        model = proposal.proposal_model(fit_fixture(), 'escape', permutation_masses=(.2, .8))
        point = np.asarray(model['components'][0]['mean'])+.5
        distribution = atoms.build_distribution(table_fixture(), model, point)
        logq = proposal.logq(model, point)
        expected = [math.log(c['mass'])+proposal.student_t_logpdf(point, c['mean'], c['student_t_scale_matrix'], model['df'])-logq
                    for c in model['components']]
        conditions = distribution['diagnostics']['permutation_conditions']
        np.testing.assert_allclose([r['log_responsibility'] for r in conditions], expected, rtol=1e-14, atol=1e-14)
        self.assertAlmostEqual(math.fsum(r['responsibility'] for r in conditions), 1., places=14)

    def test_log_normalization_handles_large_energy_mismatch_without_trimming(self):
        table = table_fixture()
        for i, row in enumerate(table['atoms']):
            row['first_deposit_keV'] += 10000.+100.*i
        model = proposal.proposal_model(fit_fixture(), 'escape')
        distribution = atoms.build_distribution(table, model, model['components'][0]['mean'])
        self.assertLess(distribution['diagnostics']['log_weighted_energy_normalizer'], -1e7)
        self.assertAlmostEqual(math.fsum(r['q_atom_mass'] for r in distribution['atoms']), 1., places=13)
        self.assertTrue(all(r['logq_atom'] is not None for r in distribution['atoms'] if r['conditional_atom_mass'] > 0.))
        self.assertEqual(len(distribution['atoms']), len(table['atoms']))

    def test_metric_scaling_is_explicit_and_no_covariance_is_manufactured(self):
        base_model = proposal.proposal_model(fit_fixture(), 'absorption')
        wide_model = proposal.proposal_model(fit_fixture(), 'absorption', scale_multiplier=2.)
        point = base_model['components'][0]['mean']
        first = atoms.build_distribution(table_fixture(), base_model, point)
        second = atoms.build_distribution(table_fixture(), wide_model, point)
        np.testing.assert_allclose(second['diagnostics']['permutation_conditions'][0]['conditional_energy_metric_keV2'],
                                   np.asarray(first['diagnostics']['permutation_conditions'][0]['conditional_energy_metric_keV2'])*4.)
        invalid = copy.deepcopy(base_model); invalid['fit']['joint_metric'] = np.zeros((9, 9)).tolist()
        with self.assertRaisesRegex(proposal.W.ControlError, 'do not manufacture'):
            atoms.build_distribution(table_fixture(), invalid, point)


if __name__ == '__main__': unittest.main()
