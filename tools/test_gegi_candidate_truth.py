"""Primary/descendant truth clocks after native initial-decay-time reset."""
import copy
from contextlib import closing
import sqlite3
import unittest

import gegi_candidate_truth as truth


class CandidateTruthClockTests(unittest.TestCase):
    def setUp(self):
        self.clock = 371956.90297980467
        self.event = {
            'event_id': 79, 'transport_event_id': 29, 'block_index': 1, 'acquisition_id': 'saved-clock-fixture',
            'source_id': 'co60_point_decay_v1', 'parent_decay_id': 79, 'new_parent_decay_id': 79,
            'absolute_parent_time_ns': self.clock, 'source_position_global_mm': [40., 0., 40.],
            'decay_photons': [{'track_id': 13, 'parent_track_id': 2, 'time_ns': 0.,
                               'absolute_time_ns': self.clock, 'energy_keV': 1173.226668821682}],
            'steps': [{'raw_row_index': 18, 'deposit_id': ['saved-clock-fixture', 79, 0], 'energy_keV': .10975,
                       'position_mm': [33., 19., 3.8], 'pre_position_mm': [33., 18., 5.5],
                       'post_position_mm': [33., 19., 3.8], 'absolute_time_ns': self.clock+.13190937139096592,
                       'parent_relative_time_ns': .13190937139096592, 'track_id': 13, 'parent_track_id': 2, 'pdg': 22}],
            'candidate_photon_truth': {
                'ge_gamma_steps': [{'raw_row_index': 18, 'track_id': 13, 'parent_track_id': 2,
                                    'time_ns': .13190937139096592, 'edep_keV': .10975,
                                    'pre_position_mm': [33., 18., 5.5], 'post_position_mm': [33., 19., 3.8]}],
                'track_births': [{'track_id': 1, 'parent_track_id': 0, 'pdg': 1000270600,
                                  'birth_time_ns': self.clock, 'birth_process': None},
                                 {'track_id': 13, 'parent_track_id': 2, 'pdg': 22,
                                  'birth_time_ns': 0., 'birth_process': 'RadioactiveDecay'},
                                 {'track_id': 14, 'parent_track_id': 13, 'pdg': 11,
                                  'birth_time_ns': .13838625624661363, 'birth_process': 'compt'}]}}
        self.manifest = {'block_index': 1, 'source_lh5_sha256': 'a'*64, 'events_sha256': 'b'*64}

    def exported(self, event=None):
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute("ATTACH DATABASE ':memory:' AS candidate_truth")
            db.execute('CREATE TABLE candidate_truth.events(driver INTEGER,block_index INTEGER,body BLOB,digest TEXT)')
            truth.store_event(db, self.event if event is None else event, self.manifest, 'c'*64)
            return truth._decode(*db.execute('SELECT body,digest FROM candidate_truth.events').fetchone())

    def test_absolute_primary_birth_is_not_offset_twice_and_raw_value_is_retained(self):
        before = copy.deepcopy(self.event)
        primary = self.exported()['track_births'][0]
        self.assertEqual(primary['birth_time_ns'], 0.)
        self.assertEqual(primary['absolute_birth_time_ns'], self.clock)
        self.assertNotEqual(primary['absolute_birth_time_ns'], 2*self.clock)
        self.assertEqual(primary['raw_birth_time_ns'], self.clock)
        self.assertEqual(primary['raw_birth_time_reference'], 'transport_primary_vertex')
        self.assertEqual(self.event, before)

    def test_prompt_and_charged_secondary_clocks_are_unchanged(self):
        result = self.exported()
        for original, actual in zip(self.event['candidate_photon_truth']['track_births'][1:], result['track_births'][1:], strict=True):
            self.assertEqual(actual, {**original, 'absolute_birth_time_ns': self.clock+original['birth_time_ns']})
        self.assertEqual(result['decay_photons'], self.event['decay_photons'])
        self.assertEqual(result['positive_ge_deposits'], self.event['steps'])
        self.assertEqual(result['ge_gamma_steps'][0]['absolute_time_ns'], self.clock+.13190937139096592)

    def test_delayed_secondary_retains_its_physical_delay(self):
        event = copy.deepcopy(self.event); delay = 56102374086.75044
        event['candidate_photon_truth']['track_births'][1]['birth_time_ns'] = delay
        gamma = self.exported(event)['track_births'][1]
        self.assertEqual(gamma['birth_time_ns'], delay)
        self.assertEqual(gamma['absolute_birth_time_ns'], self.clock+delay)

    def test_zero_origin_and_primary_gamma_keep_the_same_absolute_clock(self):
        for clock, pdg in ((0., 1000270600), (self.clock, 22)):
            event = copy.deepcopy(self.event); event['absolute_parent_time_ns'] = clock
            event['candidate_photon_truth']['track_births'][0].update(birth_time_ns=clock, pdg=pdg)
            primary = self.exported(event)['track_births'][0]
            self.assertEqual(primary['birth_time_ns'], 0.)
            self.assertEqual(primary['absolute_birth_time_ns'], clock)
            self.assertEqual(primary['raw_birth_time_ns'], clock)

    def test_inconsistent_primary_clock_is_rejected(self):
        event = copy.deepcopy(self.event); event['candidate_photon_truth']['track_births'][0]['birth_time_ns'] += 1.
        with self.assertRaisesRegex(ValueError, 'scheduled absolute parent time'):
            self.exported(event)


if __name__ == '__main__':
    unittest.main()
