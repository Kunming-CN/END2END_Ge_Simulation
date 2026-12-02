"""Original source weights, branch flights, complete IDs and point-deposit bookkeeping."""
from copy import deepcopy
import math
import unittest
from unittest.mock import patch

import numpy as np

import gegi_physical_history_measure as measure


def expand(intervals):
    return [index for start, stop in intervals for index in range(start, stop)]


class FixedTransmission:
    def ray_transmission(self, ray, incident):
        return np.full(len(ray['indices']), .7)


class PhysicalHistoryMeasureTests(unittest.TestCase):
    def setUp(self):
        self.crystal = np.r_[np.eye(3), -np.eye(3)], np.full(6, 2.)
        self.source = [5., 0., 5.]
        self.incident = 1173.228
        self.seed = 417
        self.draws = measure.empirical.sobol_draws(self.seed, 5)
        self.rate = measure.preparation.photon.PhotonRates(.1, .02, .06)
        self.passive = FixedTransmission()
        self.prepare_factors()

    def prepare_factors(self):
        self.factors = measure.shared.energy_factors(self.draws, [self.incident], lambda _: self.rate,
                                                     lambda _: .1, (50., 1400.))[self.incident]
        intermediate = measure.ideal.outgoing_energy(self.incident, 2*self.draws[:, 3])
        self.trace = dict(intermediate_keV=intermediate,
            second_outgoing_keV=measure.ideal.outgoing_energy(intermediate, 2*self.draws[:, 6]),
            atom_conditional_mass=np.ones(len(self.draws)))

    def sample(self, **overrides):
        return measure.sample_histories(**dict(crystal=self.crystal, source_mm=self.source,
            draws=self.draws, factors=self.factors, energy_trace=self.trace, incident_keV=self.incident,
            seed=self.seed, source_id='test_source', source_model=self.passive) | overrides)

    def test_original_transmitted_weights_energy_geometry_and_timing(self):
        before = self.draws.copy()
        factors_before = deepcopy(self.factors)
        ray = measure.shared.first_rays(self.crystal, np.asarray(self.source), self.draws)
        original, _ = measure.normalization.transmitted_weights(self.crystal, ray, self.factors, self.incident, self.passive)
        result = self.sample()
        self.assertTrue(result['histories'])
        self.assertEqual(len({row['history_id'] for row in result['histories']}), len(result['histories']))
        for history in result['histories']:
            index = history['sobol_row_index']
            column = 1 if history['branch'] == 'absorption' else 2
            self.assertEqual(history['proposal_weight'], original[index, column])
            self.assertEqual(history['per_emitted_photon_weight'], original[index, column]/len(self.draws))
            self.assertAlmostEqual(math.fsum((*history['deposited_energies_keV'], history['outgoing_keV'])), self.incident, places=12)
            for vertex in (history['first_mm'], history['second_mm']):
                self.assertTrue(np.all(np.abs(vertex) <= 2.+1e-12))
            self.assertEqual(history['interaction_offsets_ns'][0], 0.)
            self.assertEqual(history['interaction_offsets_ns'][1], math.dist(history['first_mm'], history['second_mm'])/measure.C_MM_PER_NS)
        summary = result['weight_summary']
        for name, column in (('contained_photoelectric', 1), ('known_compton_and_escape', 2), ('unresolved_escape_sample_mass', 3)):
            self.assertAlmostEqual(summary['exported_per_emitted_photon_mass'][name], original[:, column].mean(), places=15)
        np.testing.assert_array_equal(self.draws, before)
        for key in ('first_angle', 'second_angle', 'second', 'known', 'exit_rate'):
            np.testing.assert_array_equal(self.factors[key], factors_before[key])

    def test_absorption_uses_its_own_competing_ray_flight(self):
        original = measure.ideal.competing_ray
        def branch_specific(total, channel, length, uniform):
            mass, travel = original(total, channel, length, uniform)
            if np.ndim(channel):
                fraction = .2 if np.all(np.asarray(channel) == self.rate.photoelectric_per_mm) else .8
                travel = np.asarray(length)*fraction
            return mass, travel
        with patch.object(measure.ideal, 'competing_ray', side_effect=branch_specific):
            result = self.sample()
        pair = {}
        for history in result['histories']:
            pair.setdefault(history['sobol_row_index'], {})[history['branch']] = history
        both = next(histories for histories in pair.values() if len(histories) == 2)
        a, e = both['absorption'], both['escape']
        self.assertNotEqual(a['second_mm'], e['second_mm'])
        self.assertAlmostEqual(a['second_ge_travel_mm']/e['second_ge_travel_mm'], .25, places=12)
        self.assertAlmostEqual(math.dist(a['first_mm'], a['second_mm']), a['second_ge_travel_mm'], places=12)

    def test_zero_energy_and_unknown_weights_are_retained_without_support_cuts(self):
        ray = measure.shared.first_rays(self.crystal, np.asarray(self.source), self.draws)
        self.assertGreaterEqual(len(ray['indices']), 4)
        unknown_positive, zero_energy, zero_absorption, unknown_zero = ray['indices'][:4]
        self.draws[zero_energy, 3] = 0.
        self.prepare_factors()
        self.factors['known'][unknown_positive] = False
        self.factors['known'][unknown_zero] = False
        self.factors['second'][zero_absorption, 1] = 0.
        self.factors['second'][unknown_zero, 2] = 0.
        result = self.sample()
        zero_rows = [h for h in result['histories'] if h['sobol_row_index'] == zero_energy]
        self.assertTrue(zero_rows)
        self.assertTrue(all(h['deposited_energies_keV'][0] == 0. and h['native_requestable'] for h in zero_rows))
        unknown = next(h for h in result['histories'] if h['sobol_row_index'] == unknown_positive and h['branch'] == 'escape')
        self.assertEqual(unknown['status'], 'unknown_exit_rate')
        self.assertEqual(unknown['per_emitted_photon_weight'], 0.)
        self.assertGreater(unknown['per_emitted_photon_unknown_weight'], 0.)
        self.assertIn(int(unknown_zero), expand(result['census']['branch_rows']['escape']['unknown_zero_weight_hit_rows']))
        for branch in ('absorption', 'escape'):
            accounted = expand(result['census']['missed_sobol_rows'])
            for intervals in result['census']['branch_rows'][branch].values():
                accounted += expand(intervals)
            self.assertEqual(sorted(accounted), list(range(len(self.draws))))

    def test_partial_export_keeps_original_ids_and_full_proposal_denominator(self):
        factors = {key: value[:8] if isinstance(value, np.ndarray) else value for key, value in self.factors.items()}
        trace = {key: value[:8] for key, value in self.trace.items()}
        result = self.sample(draws=self.draws[:8], factors=factors, energy_trace=trace,
                             proposal_count=32, sobol_row_indices=np.arange(8))
        self.assertEqual(result['census']['unprocessed_sobol_rows'], [[8, 32]])
        self.assertFalse(result['weight_summary']['complete_proposal_set'])
        for history in result['histories']:
            self.assertLess(history['sobol_row_index'], 8)
            self.assertEqual(history['per_emitted_photon_weight'], history['proposal_weight']/32)


if __name__ == '__main__':
    unittest.main()
