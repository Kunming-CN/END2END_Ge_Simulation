"""Independent KN energy measure and unchanged fixed-N physical histories."""
from copy import deepcopy
import math
import unittest
from unittest.mock import patch

import numpy as np

import gegi_kn_history_proposal as proposal
import gegi_geometry_history_proposal as geometry
import gegi_latent_integral_stability as stability
import test_gegi_geometry_history_proposal as fixtures


REST_KEV = 510.99895069
NODES, WEIGHTS = np.polynomial.legendre.leggauss(128)


def angle_shape(incident, cosine):
    fraction = 1. / (1. + incident / REST_KEV * (1. - cosine))
    return fraction**2 * (fraction + 1. / fraction - 1. + cosine**2)


def angle_integral(incident, lower=-1., upper=1.):
    cosine = lower+(NODES+1.)*(upper-lower)/2.
    return float(np.dot(WEIGHTS, angle_shape(incident, cosine))*(upper-lower)/2.)


def expected_energy_density(incident, deposit):
    outgoing = incident-deposit
    cosine = 1.-REST_KEV*(1./outgoing-1./incident)
    return float(angle_shape(incident, cosine)/angle_integral(incident)*REST_KEV/outgoing**2)


def experiment_fixture(count=6):
    experiment = fixtures.experiment_fixture()
    experiment.update(samples_per_stratum=count,
        first_interaction_onset_prior={'bounds_ns': [-40., 20.], 'density_per_ns': 1./60.})
    experiment['proposal'] = {'kind': proposal.KIND, 'component_counts': [count],
        'energy_seeds': [2026123300, 2026123301, 2026123302, 2026123303]}
    return experiment


class DeclaredDensity(fixtures.DeclaredDensity):
    def __init__(self):
        super().__init__(); self.evaluations = []

    def evaluate(self, **settings):
        self.evaluations.append(deepcopy(settings))
        return super().evaluate(**settings)


def physical_context(crystal, density):
    return {'crystal': crystal, 'density': density, 'kernel': {},
        'angular_models': {1173.228: None, 1332.492: None}, 'rate_at': None,
        'outgoing_total': None, 'coefficient_support_keV': (1., 2000.), 'source_model': None}


class KNHistoryProposalTests(unittest.TestCase):
    def test_independent_cosine_energy_normalization_jacobian_and_physical_support(self):
        for intermediate in (50., 500., 1173.228, 1332.492):
            with self.subTest(intermediate_keV=intermediate):
                minimum = intermediate/(1.+2.*intermediate/REST_KEV)
                maximum_deposit = intermediate-minimum
                deposits = (NODES+1.)*maximum_deposit/2.
                actual = np.array([math.exp(proposal.energy_logq(intermediate, float(value))) for value in deposits])
                expected = np.array([expected_energy_density(intermediate, value) for value in deposits])
                np.testing.assert_allclose(actual, expected, rtol=3e-12, atol=1e-15)
                self.assertAlmostEqual(float(np.dot(WEIGHTS, actual)*maximum_deposit/2.), 1., places=12)
                for cosine in (-.95, -.2, .4, .97):
                    fraction = 1./(1.+intermediate/REST_KEV*(1.-cosine))
                    deposit = intermediate*(1.-fraction)
                    # q_E2 dE2 = q_mu dmu; |dE2/dmu| has units keV.
                    d_energy_d_cosine = intermediate**2/REST_KEV*fraction**2
                    self.assertAlmostEqual(math.exp(proposal.energy_logq(intermediate, deposit))*d_energy_d_cosine,
                        float(angle_shape(intermediate, cosine)/angle_integral(intermediate)), places=12)
                self.assertTrue(math.isfinite(proposal.energy_logq(intermediate, 0.)))
                self.assertTrue(math.isfinite(proposal.energy_logq(intermediate, maximum_deposit*(1.-1e-10))))
                for outside in (-.01, maximum_deposit*(1.+1e-10), intermediate):
                    self.assertEqual(proposal.energy_logq(intermediate, outside), -math.inf)

    def test_seeded_energy_draws_match_evaluated_density_and_independent_CDF(self):
        intermediate = 1173.228; count = 4096; seed = 2026123200
        rng = np.random.Generator(np.random.PCG64(seed))
        samples = [proposal.sample_energy(intermediate, rng) for _ in range(count)]
        repeated = np.random.Generator(np.random.PCG64(seed))
        self.assertEqual(samples[:16], [proposal.sample_energy(intermediate, repeated) for _ in range(16)])
        cosine = []
        maximum_deposit = intermediate-intermediate/(1.+2.*intermediate/REST_KEV)
        for index, row in enumerate(samples):
            deposit = row['second_deposit_keV']; outgoing = intermediate-deposit
            mu = 1.-REST_KEV*(1./outgoing-1./intermediate)
            self.assertTrue(0. < deposit < maximum_deposit)
            self.assertAlmostEqual(row['outgoing_keV'], outgoing, places=12)
            self.assertAlmostEqual(row['cosine'], mu, places=12)
            self.assertGreaterEqual(row['rejection_trials'], 1)
            cosine.append(mu)
            if index < 64:
                self.assertAlmostEqual(row['logq_energy'], proposal.energy_logq(intermediate, deposit), places=13)
                self.assertAlmostEqual(row['logq_energy'], math.log(expected_energy_density(intermediate, deposit)), places=12)
        self.assertGreater(max(row['rejection_trials'] for row in samples), 1)
        # Dvoretzky-Kiefer-Wolfowitz simultaneous CDF envelope, alpha=1e-4.
        # Seed/count are declared above; no retry, alternate seed or fitted CDF.
        envelope = math.sqrt(math.log(2./1e-4)/(2.*count))
        cosine = np.asarray(cosine); normalizer = angle_integral(intermediate)
        for cut in np.linspace(-.9, .9, 10):
            theoretical = angle_integral(intermediate, upper=float(cut))/normalizer
            self.assertLess(abs(float(np.mean(cosine <= cut))-theoretical), envelope)

    def test_joint_q_keeps_box_ray_onset_units_and_atom_conditional_energy_support(self):
        crystal = fixtures.crystal_box()
        absorption = proposal.proposal_model(crystal, 'absorption', 1173.228)
        escape = proposal.proposal_model(crystal, 'escape', 1173.228, box=absorption['box'])
        old = geometry.proposal_model(crystal, 'absorption', 1173.228, box=absorption['box'])
        value = [0., 0., 0., .5, 0., 0., -3.]
        self.assertEqual(absorption['box'], old['box'])
        self.assertEqual(absorption['onset_support_ns'], [-40., 20.])
        self.assertAlmostEqual(proposal.logq(absorption, value), fixtures.expected_logq(old, value), places=14)
        energy_value = value[:-1]+[100., value[-1]]
        expected = fixtures.expected_logq(old, value)+math.log(expected_energy_density(500., 100.))
        self.assertAlmostEqual(proposal.logq(escape, energy_value, intermediate_keV=500.), expected, places=13)
        scaled = proposal.proposal_model(fixtures.crystal_box(half=(2., 4., 6.)), 'escape', 1173.228)
        scaled_value = (np.asarray(value[:6])*2.).tolist()+[100., -3.]
        self.assertAlmostEqual(proposal.logq(scaled, scaled_value, intermediate_keV=500.), expected-6.*math.log(2.), places=12)
        for invalid in (value[:-1]+[-40.1], value[:-1]+[20.1], [0., 0., 0., 2., 0., 0., -3.]):
            self.assertEqual(proposal.logq(absorption, invalid), -math.inf)
        self.assertEqual(proposal.logq(escape, value[:-1]+[700., -3.], intermediate_keV=500.), -math.inf)
        with self.assertRaises(Exception):
            proposal.logq(escape, energy_value)

    def test_full_atom_q_N_ids_zeros_unknowns_and_exact_importance_factors_survive(self):
        normals, offsets = fixtures.crystal_box(half=(10., 10., 10.))
        crystal = np.vstack((normals, [1., 1., 0.])), np.r_[offsets, 10.]
        density = DeclaredDensity(); context = physical_context(crystal, density)
        original = geometry.sample_stratum
        def samples(model, count, seed, **settings):
            return fixtures.declared_samples(original, model, count, seed, **settings)
        with patch.object(geometry, 'sample_stratum', side_effect=samples):
            histories, strata, models = proposal.build_histories(experiment_fixture(), context)
        self.assertEqual(len(histories), 24)
        self.assertEqual(len({row['history_id'] for row in histories}), 24)
        self.assertEqual([row['ordinal'] for row in histories], list(range(24)))
        self.assertEqual(density.atom_calls, 20)
        self.assertEqual(len(density.evaluations), 20)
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
            for index in (0, 3):
                row = rows[index]; mass = .25 if index % 2 == 0 else .75
                self.assertEqual(row['q_atom_mass'], mass)
                self.assertAlmostEqual(row['logq_atom'], math.log(mass), places=14)
                self.assertEqual(row['allocation_importance_factor'], 1.)
                self.assertEqual(row['log_allocation_importance_factor'], 0.)
                spatial = fixtures.expected_logq(models[stratum['stratum_id']], row['latent_parameters'])
                if row['branch'] == 'escape':
                    spatial += math.log(row['incident_keV'])
                    expected_q = spatial+math.log(expected_energy_density(500., row['second_deposit_keV']))
                    self.assertTrue(0. < row['second_deposit_keV'] < 500.-500./(1.+1000./REST_KEV))
                else:
                    expected_q = spatial
                self.assertAlmostEqual(row['logq_continuous'], expected_q, places=12)
                multiplier = 5. if index == 3 else 2. if row['branch'] == 'absorption' else 4.
                expected_weight = math.log(multiplier*mass)-expected_q-math.log(mass)+math.log(stratum['line_mass'])+math.log(1./60.)
                key = 'log_unknown_importance_upper_bound_before_draw_average' if index == 3 else 'log_importance_weight_before_draw_average'
                self.assertAlmostEqual(row[key], expected_weight, places=12)

    def test_energy_seeds_leave_original_spatial_onset_and_complete_atom_draws_unchanged(self):
        experiment = experiment_fixture(); crystal = fixtures.crystal_box(half=(10., 10., 10.))
        histories, strata, models = proposal.build_histories(experiment, physical_context(crystal, DeclaredDensity()))
        for stratum, seed in zip(strata, experiment['seeds'], strict=True):
            old_model = geometry.proposal_model(crystal, stratum['branch'], stratum['incident_keV'],
                box=models[stratum['stratum_id']]['box'])
            old = geometry.sample_stratum(old_model, 6, seed, incident_keV=stratum['incident_keV'],
                line_mass=stratum['line_mass'], source_mm=experiment['source_mm'])
            rows = [row for row in histories if row['stratum_id'] == stratum['stratum_id']]
            for row, before in zip(rows, old['samples'], strict=True):
                for key in ('r1_mm', 'r2_mm', 'onset_ns', 'atom_uniform', 'ray_direction', 'ray_sampled_distance_mm'):
                    self.assertEqual(row[key], before[key])
                self.assertEqual(row['q_atom_mass'], row['atom']['conditional_atom_mass'])
                self.assertTrue(row['q_atom_mass'] > 0.)
        other = deepcopy(experiment); other['proposal']['energy_seeds'] = [seed+100 for seed in other['proposal']['energy_seeds']]
        changed, _, _ = proposal.build_histories(other, physical_context(crystal, DeclaredDensity()))
        for row, alternate in zip(histories, changed, strict=True):
            for key in ('history_id', 'ordinal', 'r1_mm', 'r2_mm', 'onset_ns', 'atom_uniform', 'q_atom_mass', 'logq_atom'):
                self.assertEqual(row[key], alternate[key])
        self.assertNotEqual([r['second_deposit_keV'] for r in histories if r['branch'] == 'escape'],
            [r['second_deposit_keV'] for r in changed if r['branch'] == 'escape'])

    def test_unavailable_original_atom_table_keeps_unknown_rows_without_fake_energy_q(self):
        density = DeclaredDensity(); context = physical_context(fixtures.crystal_box(half=(10., 10., 10.)), density)
        table = {'status': 'missing_original_atom_table', 'angular_density_per_sr': .1,
            'conditional_mass': 0., 'atoms': []}
        with patch.object(density, 'conditional_atoms', return_value=table), \
                patch.object(proposal, 'sample_energy', side_effect=AssertionError('Sampled energy without an atom')):
            histories, strata, _ = proposal.build_histories(experiment_fixture(count=2), context)
        self.assertEqual(len(histories), 8)
        self.assertEqual([row['ordinal'] for row in histories], list(range(8)))
        self.assertEqual([stratum['proposal_count'] for stratum in strata], [2]*4)
        self.assertEqual(density.evaluations, [])
        for row in histories:
            self.assertEqual(row['status'], 'unknown_physical_density')
            self.assertTrue(row['physical_unknown']); self.assertFalse(row['native_requestable'])
            self.assertIsNone(row['atom']); self.assertIsNone(row['q_atom_mass'])
            self.assertIsNone(row['log_importance_weight_before_draw_average'])
            self.assertIsNone(row['log_unknown_importance_upper_bound_before_draw_average'])
            if row['branch'] == 'escape':
                self.assertIsNone(row['logq_continuous']); self.assertIsNone(row['logq_energy'])
                self.assertEqual(row['energy_proposal_status'], 'not_drawn_without_selected_atom')
                self.assertEqual(row['second_deposit_keV'], row['unused_uniform_second_deposit_keV'])

    def test_changed_energy_proposal_cannot_pool_with_original_geometry_proposal(self):
        crystal = fixtures.crystal_box(); experiment = experiment_fixture()
        old_model = geometry.proposal_model(crystal, 'escape', 1173.228)
        new_model = proposal.proposal_model(crystal, 'escape', 1173.228, box=old_model['box'])
        fields = ('source_mm', 'original_trigger_id', 'physical_inputs', 'physical_context', 'native_response_identity',
            'native_channels', 'sample_time_from_trigger_ns', 'observation', 'onset_support_ns', 'fit', 'source_sha256')
        plan = dict.fromkeys(fields, 'same declared target')
        stratum = {'stratum_id': 'line-0:escape', 'branch': 'escape', 'incident_keV': 1173.228,
            'line_mass': .3, 'source_mm': experiment['source_mm'], 'component_masses': [1.],
            'proposal_sha256': 'old-proposal', 'rng': 'NumPy PCG64', 'seed': 2026122200}
        plan.update(proposals={'line-0:escape': old_model}, strata=[stratum])
        old_experiment = deepcopy(experiment); old_experiment['proposal'] = {'kind': geometry.KIND, 'component_counts': [6]}
        old_signature = stability.target_signature(plan, old_experiment)
        changed = deepcopy(plan); changed['proposals'] = {'line-0:escape': new_model}
        changed['strata'][0]['proposal_sha256'] = 'new-proposal'; changed['strata'][0]['seed'] += 1
        new_signature = stability.target_signature(changed, experiment)
        self.assertNotEqual(old_signature, new_signature)
        batches = [{'plan': target, 'signature': signature, 'bindings': {'plan': {'sha256': digest}}}
            for target, signature, digest in ((plan, old_signature, 'old-plan'), (changed, new_signature, 'new-plan'))]
        with patch.object(stability, 'load_batch', side_effect=batches), \
                patch.object(stability, 'pooled_summary', side_effect=AssertionError('Pooled incompatible proposals')), \
                self.assertRaisesRegex(Exception, 'Pool only the same'):
            stability.analyze(['old', 'new'])


if __name__ == '__main__':
    unittest.main()
