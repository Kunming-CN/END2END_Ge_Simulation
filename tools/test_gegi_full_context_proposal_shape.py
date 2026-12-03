"""An explicit numerical shape changes q, never the sealed measured fit."""
import copy
from pathlib import Path
import tempfile
import unittest

import numpy as np

import gegi_latent_history_proposal as proposal
import gegi_candidate_latent_prepare as prepare
import gegi_measured_conditional_atom_proposal as atoms
from test_gegi_measured_conditional_atom_proposal import fit_fixture, table_fixture


class FullContextShapeTests(unittest.TestCase):
    def test_continuous_and_atom_proposals_share_shape_without_changing_original_fit(self):
        fit = fit_fixture(); original = copy.deepcopy(fit)
        center = np.asarray(fit['mean'])+np.arange(9)/10.
        scale = np.diag([1., 2., 1., 2., 1., 1., 2., 3., 1.])
        metric = scale@np.asarray(fit['joint_metric'])@scale.T
        shape = {'mean': center.tolist(), 'joint_metric': metric.tolist(),
                 'binding': {'ref': 'declared-shape.json', 'sha256': 'a'*64}}
        surrogate = {**fit, 'mean': shape['mean'], 'joint_metric': shape['joint_metric']}
        for branch in ('absorption', 'escape'):
            model = proposal.proposal_model(fit, branch, numerical_shape=shape)
            expected = proposal.proposal_model(surrogate, branch)
            self.assertEqual(model['fit'], original)
            self.assertEqual(model['components'], expected['components'])
            point = np.asarray(model['components'][0]['mean'])+.1
            self.assertEqual(proposal.logq(model, point), proposal.logq(expected, point))
            actual_atoms = atoms.build_distribution(table_fixture(), model, point)
            expected_atoms = atoms.build_distribution(table_fixture(), expected, point)
            np.testing.assert_array_equal([row['q_atom_mass'] for row in actual_atoms['atoms']],
                                          [row['q_atom_mass'] for row in expected_atoms['atoms']])
            self.assertEqual(actual_atoms['diagnostics']['permutation_conditions'],
                             expected_atoms['diagnostics']['permutation_conditions'])
        self.assertEqual(fit, original)

    def test_shape_keeps_fixed_component_counts_and_exact_mixture_q(self):
        fit = fit_fixture()
        shape = {'mean': [x+.1 for x in fit['mean']], 'joint_metric': fit['joint_metric']}
        model = proposal.proposal_model(fit, 'escape', numerical_shape=shape)
        result = proposal.sample_stratum(model, 8, 2026125000, incident_keV=1332.492,
            line_mass=.5, source_mm=[85., 9., -51.], component_counts=[4, 4])
        self.assertEqual(result['stratum']['declared_samples'], 8)
        self.assertEqual(result['stratum']['component_counts'], [4, 4])
        for row in result['samples']:
            self.assertEqual(row['logq_continuous'], proposal.logq(model, row['latent_parameters']))
            self.assertEqual(row['allocation_importance_factor'], 1.)

    def test_invalid_metric_or_center_does_not_fall_back(self):
        fit = fit_fixture()
        for shape in ({'mean': fit['mean'], 'joint_metric': np.zeros((9, 9)).tolist()},
                      {'mean': [float('nan')]*9, 'joint_metric': fit['joint_metric']}):
            with self.assertRaises(proposal.W.ControlError):
                proposal.proposal_model(fit, 'escape', numerical_shape=shape)

    def test_declared_shape_rejects_another_fit_or_modified_bound_observation(self):
        with tempfile.TemporaryDirectory(dir=proposal.W.ROOT/'.local') as temporary:
            root = Path(temporary); observed = root/'observation.json'
            observed.write_text('{}', encoding='utf-8')
            fit = {**fit_fixture(), 'case_id': 'candidate7', 'original_trigger_id': 7,
                'full_parameter_order': proposal.PARAMETERS, 'source_adc_identity': {'adc_hash': 'a'},
                'position_frame': 'canonical_native_detector_local_mm',
                'bindings': {'final_fit': proposal.binding(observed)}}
            record = {'kind': 'gegi_full_context_local_proposal_shape_v1', 'status': 'available',
                'case_id': fit['case_id'], 'original_trigger_id': 7, 'parameter_order': proposal.PARAMETERS,
                'original_fit_mean': fit['mean'], 'original_fit_binding': fit['bindings']['final_fit'],
                'source_adc_identity': fit['source_adc_identity'], 'position_frame': fit['position_frame'],
                'proposal_mean': fit['mean'], 'proposal_metric_matrix': fit['joint_metric'],
                'observation_binding': proposal.binding(observed), 'input_bindings': [proposal.binding(observed)],
                'scope': 'Numerical proposal only.'}
            path = root/'shape.json'; proposal.W.write(path, record)
            config = {'numerical_shape': proposal.binding(path)}
            shape = prepare.load_numerical_shape(config, fit)
            self.assertEqual(shape['binding'], config['numerical_shape'])
            self.assertEqual(shape['mean'], fit['mean'])
            with self.assertRaisesRegex(proposal.W.ControlError, 'exact original fit'):
                prepare.load_numerical_shape(config, {**fit, 'original_trigger_id': 8})
            observed.write_text('{"changed":true}', encoding='utf-8')
            with self.assertRaises(proposal.W.ControlError):
                prepare.load_numerical_shape(config, fit)


if __name__ == '__main__':
    unittest.main()
