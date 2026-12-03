"""Analytic gradients and unchanged empirical rosters; no native calculation."""
import copy
import math
import unittest

import numpy as np

import gegi_empirical_atom_anchors as anchors
import gegi_photon_vertex_density as physical


def identity(row):
    return row['incident_keV'], row['angular_bin_index'], row['residual_index']


class EmpiricalAtomAnchorTests(unittest.TestCase):
    def setUp(self):
        self.energy = 800.
        self.kernel = {'incident_energies_keV': [self.energy], 'cosine_bin_centers': [-.6, 0., .6],
            'native_metadata': {'native_electron_rest_keV': 510.99891},
            'incident_groups': [{'livermore_bins': [
                {'development_angular_mass': .1, 'development_residual_atoms': [-.3, 0., 0.]},
                {'development_angular_mass': .3, 'development_residual_atoms': [0., .25, .25]},
                {'development_angular_mass': .6, 'development_residual_atoms': [.1, -.1, .1]}]}]}
        self.source = np.array([-3.2, 4.1, -6.])
        self.point = np.array([1.2, -.3, 2.4, -1., 1.3, 3.7])

    def evaluate(self, point=None):
        point = self.point if point is None else point
        return anchors.atom_anchors(self.kernel, self.energy, self.source, point[:3], point[3:])

    def at_cosine(self, cosine, kernel=None):
        return anchors.atom_anchors(self.kernel if kernel is None else kernel, self.energy,
            [0., 0., 0.], [1., 0., 0.], [1.+cosine, math.sqrt(1.-cosine**2), 0.])

    def test_cartesian_cosine_and_positive_negative_residual_energy_gradients(self):
        result = self.evaluate(); lookup = {identity(row): row for row in result['anchors']}
        numerical_cosine = []; numerical_energy = {key: [] for key in lookup}
        step = 1e-5
        for axis in range(6):
            offset = np.eye(6)[axis]*step
            high, low = self.evaluate(self.point+offset), self.evaluate(self.point-offset)
            numerical_cosine.append((high['cosine']-low['cosine'])/(2.*step))
            high_rows = {identity(row): row for row in high['anchors']}
            low_rows = {identity(row): row for row in low['anchors']}
            for key in lookup:
                numerical_energy[key].append((high_rows[key]['first_energy_keV']-low_rows[key]['first_energy_keV'])/(2.*step))
        np.testing.assert_allclose(result['cosine_gradient6_per_mm'], numerical_cosine, rtol=2e-8, atol=2e-10)
        for key, row in lookup.items():
            np.testing.assert_allclose(row['first_energy_gradient6_per_mm'], numerical_energy[key], rtol=2e-8, atol=2e-8)
        self.assertTrue(any(row['residual_value'] < 0. for row in lookup.values()))
        self.assertTrue(any(row['residual_value'] > 0. for row in lookup.values()))

    def test_physical_conditional_atoms_match_energies_roster_and_joint_weights(self):
        result = self.at_cosine(-.3)
        reference = physical.conditional_atoms(self.kernel, self.energy, result['cosine'])
        baseline = anchors.energy.conditional_nodes(self.kernel, self.energy, result['cosine'])
        rows = result['anchors']
        np.testing.assert_array_equal([row['first_energy_keV'] for row in rows],
                                      [row['first_deposit_keV'] for row in reference['atoms']])
        np.testing.assert_array_equal([row['conditional_atom_mass'] for row in rows],
                                      [row['conditional_atom_mass'] for row in reference['atoms']])
        np.testing.assert_allclose([row['conditional_atom_mass'] for row in rows], [2./27]*3+[7./27]*3, atol=2e-16)
        self.assertFalse(np.array_equal([row['conditional_atom_mass'] for row in rows], baseline['weights']))
        self.assertEqual([identity(row) for row in rows], [(800., j, i) for j in (0, 1) for i in range(3)])

    def test_bin_center_boundary_keeps_original_residual_identity(self):
        below, exactly, above = [self.at_cosine(c)['anchors'] for c in (-1e-7, 0., 1e-7)]
        self.assertEqual({row['angular_bin_index'] for row in below}, {0, 1})
        self.assertEqual({row['angular_bin_index'] for row in exactly}, {1})
        self.assertEqual({row['angular_bin_index'] for row in above}, {1, 2})
        for rows in (below, exactly, above):
            self.assertEqual([identity(row) for row in rows if row['angular_bin_index'] == 1],
                             [(800., 1, i) for i in range(3)])
            self.assertTrue(all('atom_index' not in row for row in rows))

    def test_duplicate_energies_and_zero_mass_atoms_are_not_merged_or_trimmed(self):
        kernel = copy.deepcopy(self.kernel)
        kernel['incident_groups'][0]['livermore_bins'][0]['development_angular_mass'] = 0.
        kernel['incident_groups'][0]['livermore_bins'][1]['development_angular_mass'] = .4
        result = self.at_cosine(-.3, kernel)
        rows = result['anchors']
        self.assertEqual(len(rows), 6)
        self.assertEqual(len({identity(row) for row in rows}), 6)
        self.assertEqual(sum(row['conditional_atom_mass'] == 0. for row in rows), 3)
        self.assertLess(len({row['first_energy_keV'] for row in rows}), len(rows))
        self.assertAlmostEqual(math.fsum(row['conditional_atom_mass'] for row in rows), 1.)
        reference = physical.conditional_atoms(kernel, self.energy, result['cosine'])
        np.testing.assert_array_equal([row['conditional_atom_mass'] for row in rows],
                                      [row['conditional_atom_mass'] for row in reference['atoms']])

    def test_unknown_support_and_degenerate_geometry_have_explicit_errors(self):
        with self.assertRaisesRegex(ValueError, 'incident_energy_unrepresented'):
            anchors.atom_anchors(self.kernel, 661.657, self.source, self.point[:3], self.point[3:])
        kernel = copy.deepcopy(self.kernel)
        kernel['incident_groups'][0]['livermore_bins'][0]['development_residual_atoms'] = []
        with self.assertRaisesRegex(ValueError, 'missing_angular_bin'):
            self.at_cosine(-.3, kernel)
        for source, first, second in (([0.]*3, [0.]*3, [1.]*3), ([0.]*3, [1.]*3, [1.]*3)):
            with self.assertRaisesRegex(ValueError, 'nondegenerate'):
                anchors.atom_anchors(self.kernel, self.energy, source, first, second)

    def test_known_zero_angular_density_is_distinct_from_unknown_support(self):
        kernel = copy.deepcopy(self.kernel)
        bins = kernel['incident_groups'][0]['livermore_bins']
        for row, mass in zip(bins, [0., 0., 1.]):
            row['development_angular_mass'] = mass
        result = self.at_cosine(-.3, kernel)
        self.assertEqual(result['status'], 'zero_empirical_angular_density')
        self.assertEqual(result['angular_density_per_sr'], 0.)
        self.assertEqual(result['anchors'], [])


if __name__ == '__main__':
    unittest.main()
