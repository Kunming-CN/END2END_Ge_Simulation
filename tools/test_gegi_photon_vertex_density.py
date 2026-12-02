"""Physical units, empirical atoms and inverse proposal Jacobians at fixed rows."""
import math
import unittest
from unittest.mock import Mock

import numpy as np
from scipy.integrate import quad

import gegi_photon_vertex_density as density
import gegi_empirical_topology_normalization as empirical
import gegi_cached_empirical_normalization as normalization
from gegi_empirical_atom_sampling import sample_conditional_atom


class FixedPassive:
    def admissible(self, source):
        return True

    def log_transmission(self, source, first, energy):
        return math.log(.7)

    def ray_transmission(self, ray, energy):
        return np.full(len(ray['indices']), .7)


class PhotonVertexDensityTests(unittest.TestCase):
    def setUp(self):
        self.crystal = np.r_[np.eye(3), -np.eye(3)], np.full(6, 2.)
        self.line = 1173.228
        self.source, self.first, self.second = [0., 0., 5.], [0., 0., 0.], [1., 0., 0.]
        self.kernel = dict(incident_energies_keV=[self.line], cosine_bin_centers=[-.5, .5],
            native_metadata=dict(native_electron_rest_keV=510.99891), incident_groups=[dict(livermore_bins=[
                dict(development_angular_mass=.25, development_residual_atoms=[-.3]),
                dict(development_angular_mass=.75, development_residual_atoms=[-.1, 0., .5])])])
        self.rate = density.photon.PhotonRates(.1, .02, .06)
        self.passive = FixedPassive()

    def evaluate(self, **kwargs):
        return density.evaluate(**(dict(crystal=self.crystal, source_mm=self.source, first_mm=self.first,
            second_mm=self.second, incident_keV=self.line, kernel=self.kernel, atom_index=0,
            rate_at=lambda _: self.rate, outgoing_total=lambda _: 0., coefficient_support_keV=(1., 1400.),
            source_model=self.passive, azimuth_samples=64) | kwargs))

    def test_atoms_keep_original_indices_empirical_energy_and_normalized_mass(self):
        result = density.conditional_atoms(self.kernel, self.line, .25)
        original = density.joint.joint_nodes(self.kernel, self.line, .25)
        self.assertEqual([a['atom_index'] for a in result['atoms']], list(range(4)))
        np.testing.assert_array_equal([a['intermediate_keV'] for a in result['atoms']], original['outgoing_energies_keV'])
        np.testing.assert_array_equal([a['conditional_atom_mass'] for a in result['atoms']], original['weights'])
        self.assertAlmostEqual(result['conditional_mass'], 1., places=15)
        self.assertAlmostEqual(result['angular_density_per_sr'], .625/(2*math.pi), places=15)
        self.assertNotEqual(result['atoms'][0]['intermediate_keV'], original['free_outgoing_keV'])
        for atom in result['atoms']:
            self.assertAlmostEqual(atom['first_deposit_keV']+atom['intermediate_keV'], self.line, places=12)

    def test_elementary_box_density_and_independent_kn_jacobian(self):
        result = self.evaluate()
        atom = result['conditional_atom_mass']
        angle = 1/(4*math.pi)  # Linear hats at cosine=0: density in dcos is .5.
        first_density = .7*.06*math.exp(-.1*2)/(4*math.pi*5**2)
        expected = first_density*angle*atom*math.exp(-.1*1)*.02/1**2
        self.assertAlmostEqual(result['absorption']['density_per_emitted_photon']/expected, 1., places=14)
        self.assertEqual(result['absorption_second_deposit_keV'], result['intermediate_keV'])
        self.assertEqual(result['escape']['status'], 'not_requested')
        intermediate = result['intermediate_keV']
        mass = density.photon.ELECTRON_REST_KEV
        cosine = .3
        outgoing = intermediate/(1+intermediate*(1-cosine)/mass)
        deposit = intermediate-outgoing
        result = self.evaluate(second_deposit_keV=deposit)
        def shape(c):
            k = 1/(1+intermediate*(1-c)/mass)
            return k*k*(k+1/k-(1-c*c))
        kn_cos = shape(cosine)/quad(shape, -1., 1., epsabs=1e-12)[0]
        energy_density = kn_cos*mass/outgoing**2
        expected_escape = expected/.02*.06*energy_density
        self.assertAlmostEqual(result['escape']['density_per_emitted_photon']/expected_escape, 1., places=13)
        step = 1e-4
        cos_at = lambda e2: 1-mass*(1/(intermediate-e2)-1/intermediate)
        derivative = abs((cos_at(deposit+step)-cos_at(deposit-step))/(2*step))
        self.assertAlmostEqual(result['second_angle_energy_jacobian_per_keV']/derivative, 1., places=8)

    def forward_rows(self, exit_rate=0., azimuths=None):
        shared, ideal = empirical.ideal_shared, empirical.ideal_shared.ideal
        u = empirical.sobol_draws(417, 4)
        if azimuths is not None:
            # Same declared first eight and ninth coordinates; only integrate phi2.
            ray = shared.first_rays(self.crystal, self.source, u)
            u = np.repeat(u[ray['indices'][:1]], azimuths, axis=0)
            u[:, 7] = np.arange(azimuths)/azimuths
        factors, trace = empirical.empirical_factors(u, self.kernel, self.line, lambda _: self.rate,
                                                    lambda _: exit_rate, (1., 1400.))
        ray = shared.first_rays(self.crystal, self.source, u)
        weights, _ = normalization.transmitted_weights(self.crystal, ray, factors, self.line, self.passive)
        uv, idx = ray['uniforms'], ray['indices']
        first_hit = -np.expm1(-self.rate.total_per_mm*ray['first_chord'])
        _, t1 = ideal.competing_ray(self.rate.total_per_mm, self.rate.compton_per_mm, ray['first_chord'], uv[:, 2])
        first = np.asarray(self.source)+(ray['entry']+t1)[:, None]*ray['directions']
        axis = ideal.directions(ray['directions'], 2*uv[:, 3], 2*math.pi*uv[:, 4])
        _, remaining = ideal.ray_intervals(self.crystal, first, axis)
        second_hit = -np.expm1(-self.rate.total_per_mm*remaining)
        rows = []
        for branch, rate in (('absorption', self.rate.photoelectric_per_mm), ('escape', self.rate.compton_per_mm)):
            _, t2 = ideal.competing_ray(self.rate.total_per_mm, rate, remaining, uv[:, 5])
            second = first+t2[:, None]*axis
            for slot, original in enumerate(idx):
                q1 = self.rate.total_per_mm*math.exp(-self.rate.total_per_mm*t1[slot])/first_hit[slot]
                q2 = self.rate.total_per_mm*math.exp(-self.rate.total_per_mm*t2[slot])/second_hit[slot]
                radius2 = math.dist(self.source, first[slot])**2
                q_vertices = q1/(4*math.pi*ray['fraction']*radius2)*q2/(4*math.pi*t2[slot]**2)
                atom = sample_conditional_atom(self.kernel, self.line, 1-2*u[original, 3], u[original, 8])
                q = q_vertices*atom['conditional_atom_mass']
                eout = trace['second_outgoing_keV'][original]
                deposit = trace['intermediate_keV'][original]-eout
                if branch == 'escape':
                    q *= density.photon.ELECTRON_REST_KEV/(2*eout**2)
                actual = self.evaluate(first_mm=first[slot], second_mm=second[slot], atom_index=atom['atom_index'],
                                       second_deposit_keV=deposit, outgoing_total=lambda _: exit_rate)
                rows.append((branch, int(original), actual[branch]['density_per_emitted_photon']/q,
                             weights[original, 1 if branch == 'absorption' else 2]))
        return rows

    def test_inverse_jacobian_matches_empirical_sobol_rows_including_atom_proposal(self):
        rows = self.forward_rows()
        self.assertGreater(len(rows), 0)
        for branch, index, ratio, weight in rows:
            self.assertAlmostEqual(ratio/weight, 1., places=12, msg=f'{branch} Sobol row {index}')

    def test_azimuth_marginal_matches_same_forward_rows_with_exit_attenuation(self):
        rows = self.forward_rows(exit_rate=.4, azimuths=64)
        for branch in ('absorption', 'escape'):
            selected = [r for r in rows if r[0] == branch]
            self.assertEqual(len(selected), 64)
            self.assertAlmostEqual(selected[0][2]/np.mean([r[3] for r in selected]), 1., places=12)
        escape = [r[3] for r in rows if r[0] == 'escape']
        self.assertGreater(max(escape)-min(escape), 0.)

    def test_unknown_exit_has_explicit_bound_without_rate_clamping_or_renormalization(self):
        initial = self.evaluate(atom_index=3)
        intermediate = initial['intermediate_keV']
        deposit = intermediate-intermediate/(1+intermediate/density.photon.ELECTRON_REST_KEV)
        known = self.evaluate(atom_index=3, second_deposit_keV=deposit)
        lower = (known['escape_outgoing_keV']+intermediate)/2
        unavailable_lookup = Mock(side_effect=AssertionError('Do not extrapolate outgoing rate'))
        unknown = self.evaluate(atom_index=3, second_deposit_keV=deposit,
                                coefficient_support_keV=(lower, 1400.), outgoing_total=unavailable_lookup)
        unavailable_lookup.assert_not_called()
        self.assertEqual(unknown['escape']['status'], 'unknown_exit_rate')
        self.assertIsNone(unknown['escape']['density_per_emitted_photon'])
        self.assertEqual(unknown['escape']['unknown_density_upper_bound'], known['escape']['density_per_emitted_photon'])
        self.assertEqual(unknown['conditional_atom_mass'], known['conditional_atom_mass'])
        self.assertEqual(unknown['absorption'], known['absorption'])

    def test_zero_support_unknown_empirical_and_invalid_fixed_source_are_distinct(self):
        no_query = Mock(side_effect=AssertionError('Outside Ge has zero density'))
        outside = self.evaluate(second_mm=[3., 0., 0.], second_deposit_keV=100., rate_at=no_query)
        no_query.assert_not_called()
        for branch in ('absorption', 'escape'):
            self.assertEqual(outside[branch]['density_per_emitted_photon'], 0.)
            self.assertEqual(outside[branch]['unknown_density_upper_bound'], 0.)
        unknown = self.evaluate(incident_keV=661.657, second_deposit_keV=100.)
        self.assertEqual(unknown['absorption']['status'], 'incident_energy_unrepresented')
        self.assertIsNone(unknown['absorption']['unknown_density_upper_bound'])
        invalid_energy = self.evaluate(second_deposit_keV=-1.)
        self.assertEqual(invalid_energy['escape']['density_per_emitted_photon'], 0.)
        with self.assertRaisesRegex(ValueError, 'exterior source'):
            self.evaluate(source_mm=[0., 1., 0.])
        with self.assertRaisesRegex(ValueError, 'distinct interaction'):
            self.evaluate(second_mm=self.first)


if __name__ == '__main__':
    unittest.main()
