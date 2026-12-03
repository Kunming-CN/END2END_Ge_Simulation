"""Normalized proposal mixtures, preserved identities and deterministic draws."""
from copy import deepcopy
import math
import unittest
from unittest.mock import patch

import numpy as np

import gegi_atom_aware_continuous_proposal as atom
import gegi_latent_history_proposal as original


def base_model(*, scale=1., numerical=False):
    fit = dict(mean=[1., 2., 3., 100., 4., 5., 6., 500., -3.],
               joint_metric=np.diag(np.arange(1., 10.)).tolist(),
               covariance_eligibility={'eligible': True}, case_id='fixture', original_trigger_id=7)
    shape = dict(mean=(np.asarray(fit['mean'])+.5).tolist(),
                 joint_metric=np.diag(np.arange(2., 11.)).tolist(),
                 binding={'ref': '.local/fixture-shape.json', 'sha256': 'declared-fixture'})
    return original.proposal_model(fit, 'escape', scale_multiplier=scale,
                                   numerical_shape=shape if numerical else None)


def anchors_fixture(kernel, incident_keV, source, r1, r2):
    return dict(status='empirical_conditional_nodes', cosine=.2,
        cosine_gradient6_per_mm=[0.]*6, angular_density_per_sr=.07,
        anchors=[dict(incident_keV=incident_keV, angular_bin_index=3, residual_index=index,
            residual_value=0., conditional_atom_mass=mass, anchor_cosine=.2,
            first_energy_keV=100., first_energy_gradient6_per_mm=[0.]*6)
            for index, mass in enumerate((.25, .75, 0.))])


def build(base=None, *, epsilon=.1, anchors=anchors_fixture, incident=1173.228, source=(70., 10., -30.)):
    with patch('gegi_empirical_atom_anchors.atom_anchors', side_effect=anchors):
        return atom.build_model(base if base is not None else base_model(), {}, incident, source,
                                base_mass_fraction=epsilon)


def manual_t(point, mean, scale, df):
    difference = np.asarray(point)-mean
    dimension = len(difference)
    _, logdet = np.linalg.slogdet(scale)
    quadratic = float(difference@np.linalg.inv(scale)@difference)
    return (math.lgamma((df+dimension)/2)-math.lgamma(df/2)-.5*dimension*math.log(df*math.pi)
            -.5*logdet-.5*(df+dimension)*math.log1p(quadratic/df))


class AtomAwareContinuousProposalTests(unittest.TestCase):
    def test_normalized_nested_masses_keep_both_orders_duplicates_and_physical_zeros(self):
        base = base_model(); before = original.storage.encoded(base)
        result = build(base)
        self.assertEqual(original.storage.encoded(base), before)
        self.assertEqual(result['df'], base['df'])
        self.assertEqual(result['atom_aware_continuous']['atom_guidance_model_sha256'], original.storage.sha(before))
        for old, new in zip(base['components'], result['components'], strict=True):
            self.assertEqual({key: value for key, value in new.items() if key != 'subcomponents'}, old)
            children = new['subcomponents']
            self.assertEqual(len(children), 4)
            self.assertEqual(children[0]['mass'], .1)
            self.assertAlmostEqual(math.fsum(child['mass'] for child in children), 1., places=14)
            self.assertAlmostEqual(children[1]['mass'], .9*.25, places=14)
            self.assertAlmostEqual(children[2]['mass'], .9*.75, places=14)
            self.assertEqual([child['atom_anchor']['residual_index'] for child in children[1:]], [0, 1, 2])
            self.assertEqual(children[1]['atom_anchor']['first_energy_keV'], children[2]['atom_anchor']['first_energy_keV'])
            self.assertEqual(children[3]['mass'], 0.)
            self.assertIsNone(children[3]['log_mass'])

    def test_full9_numerical_shape_and_scale_squared_are_applied_once(self):
        base = base_model(scale=2., numerical=True)
        result = build(base)
        self.assertEqual(result['fit'], base['fit'])
        self.assertEqual(result['numerical_shape'], base['numerical_shape'])
        full = np.asarray(base['numerical_shape']['joint_metric'])*4.
        mean = np.asarray(base['numerical_shape']['mean'])
        for component in result['components']:
            indices = component['marginal_indices']
            child = component['subcomponents'][1]
            np.testing.assert_allclose(child['mean'], mean[indices], atol=2e-13)
            np.testing.assert_allclose(child['student_t_scale_matrix'], full[np.ix_(indices, indices)], atol=2e-13)
            removed_energy = 4*component['site_permutation'][0]+3
            variance = full[removed_energy, removed_energy]
            expected = -.5*(math.log(2*math.pi*variance)+(100.-mean[removed_energy])**2/variance)
            self.assertAlmostEqual(child['log_normalizer'], expected, places=11)

    def test_large_negative_normalizers_keep_normalized_mass_without_cancellation(self):
        fitted = dict(mean=[0.]*8, covariance=np.eye(8).tolist(), log_normalizer=-1e12,
                      minimum_quadratic=2e12)
        with patch.object(atom, 'affine_gaussian_shape', return_value=fitted):
            result = build()
        for component in result['components']:
            children = component['subcomponents']
            self.assertAlmostEqual(math.fsum(child['mass'] for child in children), 1., places=14)
            self.assertAlmostEqual(children[1]['mass'], .9*.25, places=14)
            self.assertAlmostEqual(children[2]['mass'], .9*.75, places=14)
            self.assertAlmostEqual(math.fsum(math.exp(child['log_mass']) for child in children
                                            if child['log_mass'] is not None), 1., places=14)
            self.assertEqual([child['atom_anchor']['residual_index'] for child in children[1:]], [0, 1, 2])
            self.assertEqual(children[-1]['mass'], 0.)
            self.assertIsNone(children[-1]['log_mass'])

    def test_density_is_the_manual_normalized_sum_without_outer_mass(self):
        result = build(); point = np.asarray([1.4, 1.2, 2.8, 4.1, 5.2, 5.8, 495., -2.])
        for component in result['components']:
            expected = [child['log_mass']+manual_t(point, np.asarray(child['mean']),
                np.asarray(child['student_t_scale_matrix']), result['df'])
                for child in component['subcomponents'] if child['log_mass'] is not None]
            largest = max(expected)
            expected = largest+math.log(math.fsum(math.exp(value-largest) for value in expected))
            self.assertAlmostEqual(atom.log_component_density(component, point, result['df']), expected, places=12)
            changed = deepcopy(component); changed['mass'] = .03
            self.assertEqual(atom.log_component_density(changed, point, result['df']),
                             atom.log_component_density(component, point, result['df']))

    def test_floor_keeps_full_support_and_underflow_log_mass_is_not_dropped(self):
        result = build()
        for component in result['components']:
            for point in (np.full(8, -1000.), np.full(8, 1e50), np.asarray(component['mean'])):
                density = atom.log_component_density(component, point, result['df'])
                floor = component['subcomponents'][0]
                lower = floor['log_mass']+manual_t(point, np.asarray(floor['mean']),
                    np.asarray(floor['student_t_scale_matrix']), result['df'])
                self.assertTrue(math.isfinite(density))
                self.assertGreaterEqual(density+1e-12, lower)
        # A positive mathematical atom mass can underflow in serialized floats;
        # at its distant center its finite log mass must still enter q.
        component = dict(mass=.5, subcomponents=[
            dict(kind='test_shape', mean=[0.]*8, student_t_scale_matrix=np.eye(8).tolist(), mass=1., log_mass=0.),
            dict(kind='test_shape', mean=[1e100]*8, student_t_scale_matrix=np.eye(8).tolist(), mass=0., log_mass=-1000.),
            dict(kind='test_shape', mean=[1e100]*8, student_t_scale_matrix=np.eye(8).tolist(), mass=0., log_mass=None)])
        point = np.full(8, 1e100)
        expected = -1000.+manual_t(point, point, np.eye(8), 5.)
        self.assertAlmostEqual(atom.log_component_density(component, point, 5.), expected, places=12)

    def test_positive_atom_log_weights_survive_build_underflow(self):
        def separated(*args):
            table = anchors_fixture(*args)
            table['anchors'][1]['first_energy_keV'] = 1e6
            return table
        result = build(anchors=separated)
        for component in result['components']:
            tiny, zero = component['subcomponents'][2:]
            self.assertEqual(tiny['mass'], 0.)
            self.assertTrue(math.isfinite(tiny['log_mass']))
            self.assertIsNone(zero['log_mass'])
            self.assertEqual(len(component['subcomponents']), 4)

    def test_fixed_seed_sampling_returns_exact_selected_subcomponent_identity(self):
        result = build(); component = result['components'][0]
        before = original.storage.encoded(component)
        first = np.random.Generator(np.random.PCG64(2026121700))
        repeated = np.random.Generator(np.random.PCG64(2026121700))
        manual = np.random.Generator(np.random.PCG64(2026121700))
        for _ in range(12):
            value, index = atom.sample_component(component, first, result['df'])
            again, repeated_index = atom.sample_component(component, repeated, result['df'])
            np.testing.assert_array_equal(value, again)
            self.assertEqual(index, repeated_index)
            children = component['subcomponents']
            masses = np.asarray([0. if child['log_mass'] is None else math.exp(child['log_mass']) for child in children])
            chosen = int(manual.choice(len(children), p=masses/masses.sum()))
            child = children[chosen]
            expected = np.asarray(child['mean'])+np.linalg.cholesky(np.asarray(child['student_t_scale_matrix']))@manual.standard_normal(8)/math.sqrt(manual.chisquare(result['df'])/result['df'])
            self.assertEqual(index, chosen)
            np.testing.assert_array_equal(value, expected)
            self.assertIsNotNone(children[index]['log_mass'])
        self.assertEqual(original.storage.encoded(component), before)

    def test_line_source_and_order_anchors_are_explicit_and_invalid_modes_raise(self):
        base = base_model(); calls = []
        def recorded(kernel, line, source, r1, r2):
            calls.append((line, source, r1, r2))
            return anchors_fixture(kernel, line, source, r1, r2)
        result = build(base, incident=1332.492, source=(80., 3., -25.), anchors=recorded)
        metadata = result['atom_aware_continuous']
        self.assertEqual(metadata['incident_keV'], 1332.492)
        self.assertEqual(metadata['source_mm'], [80., 3., -25.])
        for call, component in zip(calls, base['components'], strict=True):
            self.assertEqual(call[:2], (1332.492, [80., 3., -25.]))
            self.assertEqual(call[2:], (component['mean'][:3], component['mean'][3:6]))
        for epsilon in (0., 1., -.1, float('nan')):
            with self.assertRaises(ValueError):
                build(base, epsilon=epsilon)
        invalid = deepcopy(base); invalid['branch'] = 'absorption'
        with self.assertRaisesRegex(ValueError, 'escape proposal'):
            build(invalid)
        def unsupported(*args):
            return dict(status='zero_empirical_angular_density', anchors=[])
        with self.assertRaisesRegex(ValueError, 'no empirical angular atom support'):
            build(base, anchors=unsupported)


if __name__ == '__main__':
    unittest.main()
