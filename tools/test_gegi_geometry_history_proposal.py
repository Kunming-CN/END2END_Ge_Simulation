"""Analytic box-and-ray normalization and unchanged physical target bookkeeping."""
import itertools
import math
import unittest
from unittest.mock import patch

import numpy as np

import gegi_geometry_history_proposal as proposal


def crystal_box(center=(0., 0., 0.), half=(1., 2., 3.), angle=0.):
    c, s = math.cos(angle), math.sin(angle)
    axes = np.array([[c, s, 0.], [-s, c, 0.], [0., 0., 1.]])
    center = np.asarray(center)
    half = np.asarray(half)
    return (np.vstack((axes, -axes)), np.r_[half + axes @ center, half - axes @ center])


def analytic_exit(box, first, direction):
    """Axis-plane intersections, independent of the production photon helper."""
    return min((bound - value) / component
               for lower, upper, value, component in zip(box['lower_mm'], box['upper_mm'], first, direction)
               if component != 0. for bound in [upper if component > 0. else lower])


def expected_logq(model, value):
    first, second = np.asarray(value[:3]), np.asarray(value[3:6])
    distance = float(np.linalg.norm(second - first))
    length = analytic_exit(model['box'], first, (second - first) / distance)
    result = -math.log(model['box']['volume_mm3'] * 4 * math.pi * length * distance**2 * 60.)
    return result - math.log(model['incident_keV']) if model['branch'] == 'escape' else result


def experiment_fixture():
    return {'original_trigger_id': 4, 'source_mm': [60., 14., -24.],
        'incident_lines_keV': [1173.228, 1332.492], 'line_masses': [.3, .7],
        'branches': ['absorption', 'escape'], 'samples_per_stratum': 6,
        'seeds': [2026122200, 2026122201, 2026122202, 2026122203],
        'proposal': {'kind': proposal.KIND, 'component_counts': [6]}, 'azimuth_samples': 8}


def physical_value(*, known=None, upper=0., unbounded=False):
    return {'status': 'synthetic_physical_density', 'density_per_emitted_photon': known,
        'log_density_per_emitted_photon': math.log(known) if known else None,
        'unknown_density_upper_bound': None if unbounded else upper,
        'log_unknown_density_upper_bound': math.log(upper) if upper else None}


class DeclaredDensity:
    def __init__(self):
        self.atom_calls = 0

    def first_compton_state(self, source, first, second, incident):
        return {'first_scatter_cosine': 0.}

    def conditional_atoms(self, *args, **kwargs):
        self.atom_calls += 1
        return {'status': 'available', 'angular_density_per_sr': .1, 'conditional_mass': 1.,
            'atoms': [{'atom_index': index, 'intermediate_keV': 500.,
                       'first_deposit_keV': args[1] - 500., 'conditional_atom_mass': mass}
                      for index, mass in ((11, .25), (12, .75))]}

    def evaluate(self, **kwargs):
        slot = int(kwargs['first_mm'][0]); mass = {11: .25, 12: .75}[kwargs['atom_index']]
        if slot == 3:
            absorption = escape = physical_value(upper=5. * mass)
        elif slot == 4:
            absorption = escape = physical_value(unbounded=True)
        elif slot == 5:
            absorption = escape = physical_value(known=0.)
        else:
            absorption = physical_value(known=2. * mass)
            escape = (physical_value(known=0.) if kwargs['second_deposit_keV'] is not None
                      and kwargs['second_deposit_keV'] > 500. else physical_value(known=4. * mass))
        return {'absorption': absorption, 'escape': escape}


def declared_samples(original_sampler, model, count, seed, **settings):
    # Start from the real sampler's census, identities and component metadata.
    result = original_sampler(model, count, seed, **settings)
    for i, row in enumerate(result['samples']):
        first = [9., 9., 0.] if i == 1 else [float(i), 0., 0.]
        second = [first[0] + 1., first[1], first[2]]
        energy = 700. if i == 2 else 200.
        value = first + second + ([energy] if model['branch'] == 'escape' else []) + [-3.]
        row.update(r1_mm=first, r2_mm=second, latent_parameters=value, onset_ns=-3.,
            onset_relative_to_trigger_ns=-3., atom_uniform=.1 if i % 2 == 0 else .8,
            second_deposit_keV=energy if model['branch'] == 'escape' else None,
            logq_continuous=proposal.logq(model, value))
    return result


class GeometryHistoryProposalTests(unittest.TestCase):
    def test_exact_bounds_cover_translated_and_rotated_analytic_boxes(self):
        center = np.array([13., -7., 4.]); half = np.array([1., 2., 3.])
        for angle in (0., math.pi / 4):
            with self.subTest(angle=angle):
                box = proposal.covering_box(crystal_box(center, half, angle))
                extent = np.array([abs(math.cos(angle)) * half[0] + abs(math.sin(angle)) * half[1],
                    abs(math.sin(angle)) * half[0] + abs(math.cos(angle)) * half[1], half[2]])
                np.testing.assert_allclose(box['lower_mm'], center - extent, rtol=0., atol=5e-14)
                np.testing.assert_allclose(box['upper_mm'], center + extent, rtol=0., atol=5e-14)
                self.assertAlmostEqual(box['volume_mm3'], float(np.prod(2 * extent)), places=11)
                c, s = math.cos(angle), math.sin(angle)
                rotation = np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])
                vertices = np.array([center + rotation @ (half * sign)
                                     for sign in itertools.product((-1, 1), repeat=3)])
                self.assertTrue(np.all(vertices >= np.asarray(box['lower_mm']) - 1e-14))
                self.assertTrue(np.all(vertices <= np.asarray(box['upper_mm']) + 1e-14))

    def test_actual_density_integrates_with_spherical_volume_jacobian(self):
        model = proposal.proposal_model(crystal_box(), 'absorption', 1200.)
        cosine, weight = np.polynomial.legendre.leggauss(4)
        radius, radial_weight = np.polynomial.legendre.leggauss(2)
        for first in (np.array([0., 0., 0.]), np.array([.3, -.4, 1.])):
            integral = 0.
            for mu, angular_weight in zip(cosine, weight):
                for phi in (np.arange(8) + .5) * 2 * math.pi / 8:
                    direction = np.array([math.sqrt(1 - mu**2) * math.cos(phi),
                                          math.sqrt(1 - mu**2) * math.sin(phi), mu])
                    length = analytic_exit(model['box'], first, direction)
                    for node, rw in zip(radius, radial_weight):
                        distance = (node + 1) * length / 2
                        value = [*first, *(first + direction * distance), -3.]
                        density = math.exp(proposal.logq(model, value))
                        integral += density * distance**2 * rw * length / 2 * angular_weight * 2 * math.pi / 8
            # Conditional r2 mass after integrating onset, and removing uniform r1.
            self.assertAlmostEqual(integral * 60. * model['box']['volume_mm3'], 1., places=13)

    def test_density_units_energy_onset_and_spatial_support(self):
        model = proposal.proposal_model(crystal_box(), 'absorption', 1200.)
        value = [0., 0., 0., .5, 0., 0., -3.]
        self.assertAlmostEqual(proposal.logq(model, value), expected_logq(model, value), places=14)
        escape = proposal.proposal_model(crystal_box(), 'escape', 1200., box=model['box'])
        self.assertAlmostEqual(proposal.logq(escape, value[:-1] + [200., value[-1]]),
                               proposal.logq(model, value) - math.log(1200.), places=14)
        scaled = proposal.proposal_model(crystal_box(half=(2., 4., 6.)), 'absorption', 1200.)
        self.assertAlmostEqual(proposal.logq(scaled, (np.asarray(value[:-1]) * 2).tolist() + [-3.]),
                               proposal.logq(model, value) - 6 * math.log(2), places=13)
        for invalid in ([0., 0., 0., .5, 0., 0., -40.1], [0., 0., 0., .5, 0., 0., 20.1],
                        [0., 0., 0., 2., 0., 0., -3.], [0., 0., 0., 0., 0., 0., -3.]):
            self.assertEqual(proposal.logq(model, invalid), -math.inf)
        self.assertEqual(proposal.logq(escape, value[:-1] + [1200., -3.]), -math.inf)

    def test_seeded_draws_keep_fixed_N_and_actual_outside_crystal_samples(self):
        crystal = crystal_box(angle=math.pi / 4)
        normals, offsets = crystal
        for branch in ('absorption', 'escape'):
            model = proposal.proposal_model(crystal, branch, 1173.228)
            settings = dict(incident_keV=1173.228, line_mass=.3, source_mm=[60., 14., -24.])
            result = proposal.sample_stratum(model, 64, 2026122200, **settings)
            self.assertEqual(result, proposal.sample_stratum(model, 64, 2026122200, **settings))
            self.assertNotEqual(result['samples'], proposal.sample_stratum(model, 64, 2026122201, **settings)['samples'])
            self.assertFalse(result['native_started']); self.assertEqual(len(result['samples']), 64)
            self.assertEqual(result['stratum']['component_counts'], [64])
            self.assertEqual(result['stratum']['component_masses'], [1.])
            self.assertEqual([row['sample_index'] for row in result['samples']], list(range(64)))
            outside = 0
            for row in result['samples']:
                for point in (row['r1_mm'], row['r2_mm']):
                    self.assertTrue(np.all(np.asarray(point) >= model['box']['lower_mm']))
                    self.assertTrue(np.all(np.asarray(point) <= model['box']['upper_mm']))
                    outside += bool(np.any(normals @ point > offsets + 1e-9))
                self.assertTrue(-40. < row['onset_ns'] < 20.)
                if branch == 'escape':
                    self.assertTrue(0. < row['second_deposit_keV'] < 1173.228)
                self.assertAlmostEqual(row['logq_continuous'], expected_logq(model, row['latent_parameters']), places=12)
                self.assertEqual(row['sampled_component_index'], 0)
                self.assertEqual(row['allocation_importance_factor'], 1.)
            self.assertGreater(outside, 0)

    def test_all_zero_unknown_rows_and_exact_line_onset_atom_ratios_survive(self):
        normals, offsets = crystal_box(half=(10., 10., 10.))
        crystal = (np.vstack((normals, [1., 1., 0.])), np.r_[offsets, 10.])
        density = DeclaredDensity()
        context = {'crystal': crystal, 'density': density, 'kernel': {},
            'angular_models': {1173.228: None, 1332.492: None}, 'rate_at': None,
            'outgoing_total': None, 'coefficient_support_keV': (1., 2000.), 'source_model': None}
        original = proposal.sample_stratum
        def samples(model, count, seed, **settings):
            return declared_samples(original, model, count, seed, **settings)
        with patch.object(proposal, 'sample_stratum', side_effect=samples):
            histories, strata, models = proposal.build_histories(experiment_fixture(), context)
        self.assertEqual(len(histories), 24)
        self.assertEqual(len({row['history_id'] for row in histories}), 24)
        self.assertEqual([row['ordinal'] for row in histories], list(range(24)))
        self.assertEqual(density.atom_calls, 20)  # Outside-Ge zeros never need an atom table.
        self.assertEqual([row['stratum_id'] for row in strata],
                         ['line-0:absorption', 'line-0:escape', 'line-1:absorption', 'line-1:escape'])
        for stratum in strata:
            self.assertEqual(stratum['proposal_count'], 6)
            self.assertEqual(stratum['component_counts'], [6])
            rows = [row for row in histories if row['stratum_id'] == stratum['stratum_id']]
            self.assertEqual([row['draw_index'] for row in rows], list(range(6)))
            self.assertEqual(rows[1]['status'], 'physical_zero')
            self.assertEqual(rows[1]['physical_geometry_status'], 'first_vertex_outside_ge')
            self.assertIsNone(rows[1]['atom']); self.assertFalse(rows[1]['native_requestable'])
            self.assertEqual(rows[5]['status'], 'physical_zero'); self.assertFalse(rows[5]['native_requestable'])
            self.assertTrue(rows[3]['physical_unknown']); self.assertTrue(rows[4]['physical_unknown'])
            self.assertIsNone(rows[4]['log_unknown_importance_upper_bound_before_draw_average'])
            for i in (0, 3):
                row = rows[i]; model = models[stratum['stratum_id']]
                mass = .25 if i % 2 == 0 else .75
                self.assertEqual(row['q_atom_mass'], mass)
                self.assertEqual(row['atom']['atom_index'], 11 if i % 2 == 0 else 12)
                self.assertAlmostEqual(row['logq_atom'], math.log(mass), places=14)
                multiplier = 5. if i == 3 else 2. if row['branch'] == 'absorption' else 4.
                expected = (math.log(multiplier * mass) - expected_logq(model, row['latent_parameters'])
                            - math.log(mass) + math.log(stratum['line_mass']) + math.log(1 / 60.))
                field = ('log_unknown_importance_upper_bound_before_draw_average' if i == 3
                         else 'log_importance_weight_before_draw_average')
                self.assertAlmostEqual(row[field], expected, places=12)
            if stratum['branch'] == 'escape':
                self.assertEqual(rows[2]['status'], 'physical_zero')
                self.assertFalse(rows[2]['native_requestable'])


if __name__ == '__main__':
    unittest.main()
