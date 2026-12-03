"""Selected measured maps: event identity, covariance and nominal-mass accounting."""
import copy
from contextlib import closing
import unittest
from unittest.mock import patch

import numpy as np

import gegi_candidate_records as R
import gegi_candidate_storage as S
import test_gegi_candidate_imaging as fixtures


class SelectedRecordTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.CandidateImagingTests()
        pairing_card = fixtures.pairing_card
        def card(*args, **kwargs):
            row = pairing_card(*args, **kwargs)
            for pair in row['two_strip_pairings']['pairings']:
                for site in pair['sites']:
                    site['x_minus_y_energy_keV'] = 0.
            return row
        with patch.object(fixtures, 'pairing_card', side_effect=card):
            self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.saved = self.fixture.run_analysis()
        self.archive = self.fixture.database

    def selected(self, ids, fits=None):
        return R.selected_map(self.saved, self.archive, ids, fits, z_mm=40., extent_mm=40., step_mm=4.)

    def interaction(self, tid=9, unknown=False):
        with closing(S._open_readonly(self.archive)) as db:
            record, adc, scalar = R._archive_record(db, tid)
        covariance = np.eye(6)*.01
        covariance[0, 3] = covariance[3, 0] = .006
        alt = dict(weight=1., positions_mm=[[-5., 0., -1.], [5., 0., 1.]], energies_keV=[300., 300.],
                   position_covariance_mm2=covariance.tolist(), cells=[[3, 24], [11, 29]])
        return dict(original_trigger_id=tid, method='native_refined', status='unknown_native_response' if unknown else 'fitted',
            input_sha256=dict(acquisition=self.saved['input_sha256']['acquisition'],
                candidate_archive=self.saved['input_sha256']['candidate_store'],
                center_calibration=self.saved['input_sha256']['calibration']),
            observation=dict(original_trigger_id=tid, archive_adc_sha256=adc, archive_record_sha256=scalar,
                trigger_time_ns=record['trigger_time_ns'], measured_energy_keV=record['card']['energy_keV'],
                adc_window_status='captured'),
            fit=dict(status='unknown_native_response' if unknown else 'fitted', alternatives=[] if unknown else [alt]))

    def test_combined_equals_individual_and_keeps_full_census(self):
        before = copy.deepcopy(self.saved)
        combined = self.selected([12, 9])
        np.testing.assert_allclose(combined['layers']['all']['mass'], self.saved['layers']['all']['mass'], atol=1e-15)
        np.testing.assert_allclose(combined['layers']['all']['mass'],
            np.asarray(self.selected([9])['layers']['all']['mass']) + self.selected([12])['layers']['all']['mass'], atol=1e-15)
        one = self.selected([12])
        self.assertEqual(one['selection']['selected_triggers'], 1)
        self.assertEqual(one['selection']['qualified_triggers'], 5)
        self.assertEqual(one['selection']['two_strip_triggers'], 2)
        self.assertEqual(one['candidate_analysis']['selected_original_trigger_ids'], [12])
        self.assertEqual(self.saved, before)

    def test_reopen_original_identity_and_peak_contributions(self):
        selected = self.selected([9, 12])
        events, _ = R.events_from_saved(selected, self.archive, require_full_scope=False)
        self.assertEqual([e.identity for e in events], [(9, 0), (12, 0)])
        support = R.peak_cell_contributors(selected, self.archive, 'all')
        self.assertAlmostEqual(sum(r['peak_cell_mass'] for r in support['contributors']), support['peak']['mass'])
        with self.assertRaisesRegex(ValueError, 'full acquisition'):
            R.events_from_saved(selected, self.archive)

    def test_native_replaces_one_event_and_preserves_joint_covariance(self):
        fitted = self.interaction()
        result = self.selected([9, 12], {9: fitted})
        self.assertEqual(len(result['triggers']), 2)
        self.assertAlmostEqual(result['layers']['all']['projected_mass'], 2.)
        measure = result['triggers'][0]['position_measure']
        samples = np.array([n['positions_mm'] for n in measure['nodes']]).reshape(-1, 6)
        weights = np.array([n['weight'] for n in measure['nodes']])
        mean = weights @ samples
        covariance = (samples-mean).T @ (weights[:, None]*(samples-mean))
        np.testing.assert_allclose(covariance, fitted['fit']['alternatives'][0]['position_covariance_mm2'], atol=1e-14)
        raw = result['selected_event_records'][0]
        self.assertEqual(len(raw['candidates']), len(measure['nodes'])*2)
        self.assertTrue(all(np.count_nonzero(c['position_covariance_mm2']) == 0 for c in raw['candidates']))
        R.peak_cell_contributors(result, self.archive, 'all')

    def test_unknown_replaces_old_geometry_without_renormalizing(self):
        result = self.selected([9, 12], {9: self.interaction(unknown=True)})
        layer = result['layers']['all']
        self.assertEqual((layer['triggers'], layer['projected_mass'], layer['unresolved_mass']), (2, 1., 1.))
        self.assertEqual(result['triggers'][0]['pairings'], [])
        np.testing.assert_allclose(layer['mass'], self.selected([12])['layers']['all']['mass'], atol=1e-15)

    def test_native_candidate_outside_legacy_two_strip_scope(self):
        result = self.selected([20], {20: self.interaction(20, unknown=True)})
        self.assertEqual(result['candidate_analysis']['selected_original_trigger_ids'], [20])
        self.assertEqual(result['layers']['all']['unresolved_mass'], 1.)
        self.assertEqual(result['selection']['source_population'], self.saved['selection'])

    def test_duplicate_and_mismatched_input_rejected(self):
        with self.assertRaisesRegex(ValueError, 'distinct'):
            self.selected([9, 9])
        with self.assertRaisesRegex(ValueError, 'needs a saved'):
            self.selected([20])
        for where, key in [('input_sha256', 'center_calibration'), ('observation', 'archive_adc_sha256')]:
            result = self.interaction(); result[where][key] = '0'*64
            with self.assertRaisesRegex(ValueError, 'different acquisition'):
                self.selected([9], {9: result})

    def sealed_selected(self,ids,fits):
        report=fixtures.A.W.read(self.fixture.report)
        return R.selected_map(None,self.archive,ids,fits,source_report=report,
            source_input_sha256=self.saved['input_sha256'],z_mm=40.,extent_mm=40.,step_mm=4.)

    def test_sealed_only_map_adds_real_events_without_a_source_map_and_keeps_unknown(self):
        fits={9:self.interaction(9),12:self.interaction(12,unknown=True),20:self.interaction(20)}
        result=self.sealed_selected([20,12,9],fits)
        self.assertEqual(result['candidate_analysis']['source_mode'],'sealed_interactions_only')
        self.assertEqual(result['candidate_analysis']['selected_original_trigger_ids'],[9,12,20])
        self.assertEqual(result['candidate_analysis']['source_census'],self.saved['candidate_analysis']['source_census'])
        self.assertEqual(result['candidate_analysis']['storage_counts'],self.saved['candidate_analysis']['storage_counts'])
        self.assertEqual(result['candidate_analysis']['source_two_strip_candidates'],2)
        self.assertEqual(result['selection']['qualified_triggers'],5)
        self.assertEqual(result['selection']['source_population']['two_strip_triggers'],2)
        self.assertEqual((result['layers']['all']['triggers'],result['layers']['all']['projected_mass'],
                          result['layers']['all']['unresolved_mass']),(3,2.,1.))
        separate=[self.sealed_selected([tid],{tid:fits[tid]}) for tid in (9,12,20)]
        np.testing.assert_allclose(result['layers']['all']['mass'],
                                   sum(np.asarray(row['layers']['all']['mass']) for row in separate),atol=1e-15)
        for row in (result['triggers'][0],result['triggers'][2]):
            self.assertTrue(all([order['order'] for order in pair['orders']]==[(0,1),(1,0)] for pair in row['pairings']))
        self.assertEqual(result['triggers'][1]['unresolved_mass'],1.)
        events,_=R.events_from_saved(result,self.archive,require_full_scope=False)
        self.assertEqual([event.identity for event in events],[(9,0),(12,0),(20,0)])
        R.peak_cell_contributors(result,self.archive,'all')

    def test_sealed_only_requires_every_id_and_exact_acquisition_adc_and_center(self):
        with self.assertRaisesRegex(ValueError,'original IDs: 12'):
            self.sealed_selected([9,12],{9:self.interaction(9)})
        for section,key in [('input_sha256','acquisition'),('input_sha256','candidate_archive'),
                            ('input_sha256','center_calibration'),('observation','archive_adc_sha256'),
                            ('observation','archive_record_sha256'),('observation','original_trigger_id')]:
            bad=self.interaction();bad[section][key]='wrong'
            with self.subTest(section=section,key=key),self.assertRaisesRegex(ValueError,'different acquisition'):
                self.sealed_selected([9],{9:bad})


if __name__ == '__main__':
    unittest.main()
