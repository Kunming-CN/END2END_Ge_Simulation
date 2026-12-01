"""Saved ADC identity and exact direct-bank admission, without native execution."""
from contextlib import nullcontext
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import gegi_candidate_blind_fit as candidate
import gegi_direct_position_calibration as direct
import gegi_joint_calibration as calibration
import gegi_joint_two_site as joint
from test_gegi_candidate_imaging import channels, context


class DirectCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cell = (3, 29); cls.channel_rows = channels()
        cls.base = joint.Template(cls.cell, (10., 55.), 5., np.zeros(calibration.TEMPLATE_SHAPE, dtype='<f8'))
        cls.values = np.zeros((1, 5, 5, 11, 34, len(joint.VOLTAGE_NS)), dtype='<f8')
        # Actual direct lateral response, with exact retained center samples.
        for i, x in enumerate(direct.FRACTIONS):
            cls.values[0, i, :, :, 1] = x * 1e-5
        cls.manifest = {'identity': {'field_cache_sha256': 'c' * 64},
                        'native_response_identity': {'kind': 'native-test', 'drift_precision_bits': 64},
                        'channels': cls.channel_rows}
        inputs = []
        for ordinal, point in enumerate(direct.recipe([cls.cell])):
            inputs.append({'event_id': ordinal, 'cell': point['cell'], 'coordinates': point['coordinates'],
                           'input_sha256': direct.native.storage.sha(direct.native.storage.encoded(
                               direct.native.injection_group(point, ordinal, cls.channel_rows))),
                           'qualified': True, 'status': 'completed'})
        cls.bank = {'kind': direct.KIND, 'axes': [list(direct.FRACTIONS)] * 2 + [list(direct.DEPTHS)],
                    'cells': [list(cls.cell)], 'center_calibration': {'archive_sha256': 'a' * 64, 'content_sha256': 'b' * 64},
                    'identity': cls.manifest['identity'], 'native_response_identity': cls.manifest['native_response_identity'],
                    'values_sha256': direct.native.storage.sha(cls.values), 'training_inputs': inputs,
                    'training_inputs_sha256': direct.native.storage.sha(direct.native.storage.encoded(inputs)),
                    'injection_energy_keV': direct.native.ENERGY_KEV}

    def loaded(self, bank=None, values=None):
        archive = {'manifest_utf8': np.frombuffer(direct.native.storage.encoded(bank or self.bank), dtype=np.uint8),
                   'direct_v_per_keV': self.values if values is None else values}
        with patch.object(calibration, 'load', return_value=(self.manifest, {self.cell: self.base}, 'b' * 64, 'a' * 64)), \
                patch.object(direct.np, 'load', return_value=nullcontext(archive)):
            return direct.load(Path('center.npz'), Path('direct.npz'))

    def test_selected_cells_use_528_noncenter_nodes_and_22_existing_centers(self):
        points = direct.recipe([(15, 30), (15, 29), (15, 29)])
        self.assertEqual(len(points), 528)
        self.assertEqual({tuple(p['cell']) for p in points}, {(15, 29), (15, 30)})
        self.assertTrue(all(tuple(p['coordinates'][:2]) != (0., 0.) for p in points))
        self.assertTrue(all(p['role'] == 'training' for p in points))

    def test_loaded_direct_bank_retains_center_and_real_lateral_response(self):
        _, templates, _ = self.loaded()
        fitted = templates[self.cell]
        self.assertEqual(fitted.direct_interpolation, 'cubic_tensor')
        np.testing.assert_array_equal(fitted.center_v_per_keV, self.base.center_v_per_keV)
        np.testing.assert_array_equal(fitted.lateral_correction_v_per_keV[1, 1], 0.)
        self.assertNotEqual(float(np.max(np.abs(fitted.lateral_correction_v_per_keV))), 0.)
        self.assertEqual(fitted.direct_v_per_keV.shape, self.values.shape[1:])

    def test_different_native_or_center_or_training_identity_is_rejected(self):
        for change in ('center', 'native', 'input'):
            bank = copy.deepcopy(self.bank)
            if change == 'center': bank['center_calibration']['archive_sha256'] = 'd' * 64
            elif change == 'native': bank['native_response_identity']['drift_precision_bits'] = 32
            else:
                bank['training_inputs'][0]['input_sha256'] = 'e' * 64
                bank['training_inputs_sha256'] = direct.native.storage.sha(direct.native.storage.encoded(bank['training_inputs']))
            with self.subTest(change=change), self.assertRaises(candidate.W.ControlError): self.loaded(bank)

    def test_changed_center_samples_are_rejected_even_with_new_grid_hash(self):
        values = self.values.copy(); values[0, 2, 2, 0, 0, 0] = 1e-9
        bank = copy.deepcopy(self.bank); bank['values_sha256'] = direct.native.storage.sha(values)
        with self.assertRaisesRegex(candidate.W.ControlError, 'retained center'): self.loaded(bank, values)


class SavedObservationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=candidate.W.ROOT / '.local'); self.addCleanup(temp.cleanup)
        self.run = Path(temp.name); self.database = self.run / candidate.storage.ARCHIVE_NAME
        self.identity = {'test_saved_acquisition': True}; self.channels = channels()
        card = {'trigger_time_ns': 1607., 'energy_keV': 600., 'single_pixel_energy_keV': None,
                'additional_multi_strip_energy_keV': 600., 'x_collecting_strips': [3], 'y_collecting_strips': [24, 29],
                'guard_contact_ids': [], 'flags': ['unresolved_strip_multiplicity'], 'event_energy_flags': []}
        rows = [{'contact_id': cid, 'slow_energy_keV': {3: 600., 24: 200., 29: 400.}.get(cid),
                 'flags': [], 'fast_signal_keV_equiv': 0., 'preamp_cfd50_ns': None} for cid in range(1, 35)]
        readout = {'channels': rows, 'flags': ['unresolved_strip_multiplicity']}
        with candidate.storage.CandidateStore(self.database, self.identity) as store:
            store.observe(card, context(4), event=readout, identities=[8, 17])
            store.save_checkpoint({'channels': self.channels})
            completed = store.finalize(acquisition_statistics={})
        self.report = {'kind': 'gegi_candidate_acquisition_v1', 'status': 'completed', 'identity': self.identity,
                       'verification': {'status': 'verified_exact'}, 'source': {'initial_parents': 20}, 'counts': {},
                       'storage_counts': {key: completed[key] for key in ('observed_coincident_rises', 'saved_candidates',
                                                                      'rejected_rises', 'selection_reason_counts')},
                       'artifacts': {candidate.storage.ARCHIVE_NAME: {'sha256': candidate.W.sha(self.database)}},
                       'excluded_intervals_ns': []}
        candidate.W.write(self.run / 'candidate-acquisition.json', self.report)

    def observed(self):
        with patch.object(candidate.imaging, '_request_chain', return_value=({}, {'saved': True})), \
                patch.object(candidate.imaging, '_admit_calibration', return_value={'exact': True}):
            return candidate.observation(self.run, 4, {})

    def test_original_all34_adc_and_measured_collectors_pass_without_truth(self):
        observed, volts, provenance = self.observed()
        self.assertEqual(observed['original_trigger_id'], 4)
        self.assertEqual(observed['status'], 'measured')
        self.assertEqual([r['contact_id'] for r in observed['measured_collectors']], [3, 24, 29])
        self.assertEqual([r['slow_energy_keV'] for r in observed['measured_collectors']], [600., 200., 400.])
        self.assertEqual(observed['diagnostic_input_group_ordinals'], [8, 17])
        self.assertEqual(volts.shape, (34, len(joint.SAMPLE_NS)))
        self.assertEqual(provenance['source_census']['initial_parents'], 20)
        codes = context(4)['adc_codes'][:, 26:26 + len(joint.SAMPLE_NS)]
        np.testing.assert_array_equal(volts, codes * joint.digital._LSB_V)

    def test_masked_history_retains_unknown_status_without_adc_fit(self):
        self.report['excluded_intervals_ns'] = [[1600., 1610.]]
        candidate.W.write(self.run / 'candidate-acquisition.json', self.report)
        observed, volts, _ = self.observed()
        self.assertEqual(observed['status'], 'unknown_excluded_history')
        self.assertIsNone(volts)

    def test_changed_saved_archive_is_rejected(self):
        self.report['artifacts'][candidate.storage.ARCHIVE_NAME]['sha256'] = '0' * 64
        candidate.W.write(self.run / 'candidate-acquisition.json', self.report)
        with self.assertRaisesRegex(candidate.W.ControlError, 'archive changed'): self.observed()


if __name__ == '__main__':
    unittest.main()
