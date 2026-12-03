"""Actual mixture bookkeeping and independent conditional-atom guidance."""
import copy
import math
import unittest
from unittest.mock import patch

import numpy as np

import gegi_candidate_latent_prepare as prepare
import gegi_latent_history_proposal as proposal
import gegi_atom_aware_continuous_proposal as atom_continuous
from test_gegi_candidate_latent_prepare import context_fixture, experiment_fixture, fit_fixture, fixed_samples


def nested_model(base, line, source, *, base_mass_fraction):
    model = copy.deepcopy(base)
    model['atom_aware_continuous'] = {'incident_keV': line, 'source_mm': list(source)}
    for component in model['components']:
        component['subcomponents'] = []
        for offset, mass in ((0., base_mass_fraction), (.2, 1.-base_mass_fraction)):
            center = np.asarray(component['mean']).copy(); center[0] += offset
            component['subcomponents'].append({'kind': 'test_shape', 'mass': mass, 'log_mass': math.log(mass),
                'mean': center.tolist(), 'student_t_scale_matrix': component['student_t_scale_matrix']})
    return model


class AtomAwarePreparationTests(unittest.TestCase):
    def test_complete_mixture_q_and_fixed_order_counts_retain_original_denominator(self):
        base = proposal.proposal_model(fit_fixture(), 'escape')
        model = nested_model(base, 1173.228, [60., 14., -24.], base_mass_fraction=.1)
        settings = dict(incident_keV=1173.228, line_mass=.5, source_mm=[60., 14., -24.], component_counts=[2, 6])
        result = proposal.sample_stratum(model, 8, 1701, **settings)
        self.assertEqual(result, proposal.sample_stratum(model, 8, 1701, **settings))
        self.assertEqual(result['stratum']['declared_samples'], 8)
        self.assertEqual([r['sampled_component_index'] for r in result['samples']], [0]*2+[1]*6)
        for row in result['samples']:
            values = row['latent_parameters']
            terms = [math.log(c['mass'])+s['log_mass']+proposal.student_t_logpdf(
                values, s['mean'], s['student_t_scale_matrix'], model['df'])
                for c in model['components'] for s in c['subcomponents']]
            high = max(terms); exact = high+math.log(math.fsum(math.exp(v-high) for v in terms))
            self.assertAlmostEqual(row['logq_continuous'], exact, places=12)
            self.assertIn(row['sampled_subcomponent_index'], (0, 1))
            expected = 2. if row['sampled_component_index'] == 0 else 2./3.
            self.assertEqual(row['allocation_importance_factor'], expected)
        with self.assertRaisesRegex(prepare.W.ControlError, 'exact declared incident line'):
            proposal.sample_stratum(model, 8, 1701, **{**settings, 'incident_keV': 1332.492})
        with self.assertRaisesRegex(prepare.W.ControlError, 'exact declared incident line'):
            proposal.sample_stratum(model, 8, 1701, **{**settings, 'source_mm': [61., 14., -24.]})

    def test_each_line_has_own_continuous_model_and_base_atom_guidance(self):
        experiment = experiment_fixture()
        experiment['proposal']['component_counts'] = [4, 4]
        experiment['proposal']['continuous_proposal_config'] = {
            'kind': 'atom_aware_cartesian8_mixture_v1', 'base_mass_fraction': .1}
        experiment['proposal']['atom_proposal_config'] = {
            'kind': 'measured_conditional_atom_mixture_v1', 'physical_mass_fraction': .1}
        actual_builder = prepare.measured_atoms.build_distribution
        seen = []
        def checked_guidance(table, model, values, **kwargs):
            self.assertNotIn('atom_aware_continuous', model)
            seen.append(model['branch'])
            return actual_builder(table, model, values, **kwargs)
        with patch.object(atom_continuous, 'build_model', side_effect=lambda base, kernel, line, source, **kw:
                nested_model(base, line, source, **kw)) as builder, \
                patch.object(proposal, 'sample_stratum', side_effect=fixed_samples), \
                patch.object(prepare.measured_atoms, 'build_distribution', side_effect=checked_guidance):
            rows, strata, models = prepare.build_histories(experiment, fit_fixture(), context_fixture())
        self.assertEqual([call.args[2] for call in builder.call_args_list], [1173.228, 1332.492])
        self.assertEqual(set(models), {'line-0:absorption', 'line-0:escape', 'line-1:absorption', 'line-1:escape'})
        self.assertEqual(len(rows), 32); self.assertEqual(len({r['history_id'] for r in rows}), 32)
        self.assertEqual(set(seen), {'absorption', 'escape'})
        self.assertTrue(all(s['proposal_count'] == 8 and s['component_counts'] == [4, 4] for s in strata))
        for row in rows:
            if row['log_importance_weight'] is not None:
                exact = row['physical_branch_density']['log_density_per_emitted_photon']-.7-row['logq_atom']+math.log(.5/60.)
                self.assertAlmostEqual(row['log_importance_weight'], exact, places=12)
        self.assertTrue(any(r['physical_unknown'] for r in rows))
        self.assertTrue(any(r['status'] == 'physical_zero' for r in rows))

    def test_floor_is_explicit_and_strictly_positive(self):
        experiment = experiment_fixture()
        for value in (0., 1., -1., True, float('nan')):
            experiment['proposal']['continuous_proposal_config'] = {
                'kind': 'atom_aware_cartesian8_mixture_v1', 'base_mass_fraction': value}
            with self.subTest(value=value), self.assertRaises(prepare.W.ControlError):
                prepare.continuous_proposal_config(experiment)


if __name__ == '__main__': unittest.main()
