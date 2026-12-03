"""M1 observation metadata enters the existing source window reader unchanged."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import gegi_candidate_latent_prepare as P
import test_gegi_latent_candidate_fit as candidate_fixture
from test_gegi_candidate_latent_prepare import experiment_fixture


class CandidateObservationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=P.W.ROOT/'.local')
        self.addCleanup(self.temp.cleanup); self.root = Path(self.temp.name)
        self.times = P.proposal.local.F.SAMPLE_NS.copy()
        self.codes = np.arange(34*len(self.times), dtype=np.int16).reshape(34, -1)-400
        self.adc = self.root/'adc-windows.npz'; np.savez(self.adc, **{'19': self.codes})
        self.observed = {'status': 'measured', 'adc_window_status': 'captured',
            'all_contact_ids': list(range(1, 35)), 'original_trigger_id': 19,
            'sample_time_from_trigger_ns': self.times.tolist(), 'trigger_time_ns': 2000.,
            'archive_adc_sha256': 'a'*64, 'archive_record_sha256': 'b'*64,
            'adc_window_volts_sha256': P.bridge.storage.sha(np.asarray(
                self.codes*P.proposal.digital._LSB_V, dtype='<f8', order='C'))}
        self.document = self.root/'candidate-observation.json'
        P.W.write(self.document, self.observed)
        self.named = {'candidate_observation': P.proposal.binding(self.document),
                      'adc-windows.npz': P.proposal.binding(self.adc)}
        self.native = {'candidate_source': True, 'original_trigger_id': 19,
            'input_binding': {v['ref']: v['sha256'] for v in self.named.values()},
            'source_sha256': {'gegi_digital_readout.py': P.W.sha(P.proposal.digital.__file__)}}
        self.native_path = self.root/'native-plan.json'; P.W.write(self.native_path, self.native)
        self.fit = {'original_trigger_id': 19,
            'bindings': {'native_plan': P.proposal.binding(self.native_path)},
            'source_adc_identity': {'input_binding': self.named, 'file_binding': self.named['adc-windows.npz'],
                'archive_adc_sha256': self.observed['archive_adc_sha256'],
                'voltage_window_sha256': self.observed['adc_window_volts_sha256']}}

    def test_actual_m1_schema_preserves_signed_all34_codes_and_original_identity(self):
        before = {p: (P.W.sha(p), p.stat().st_mtime_ns) for p in (self.document, self.adc, self.native_path)}
        declaration = P.candidate_observation_plan(self.fit)
        manifest = self.root/'observation-plan.json'; P.W.write(manifest, declaration)
        observed, times = P.load_measured_observation(self.fit, manifest)
        self.assertEqual(observed['original_trigger_id'], 19)
        self.assertEqual(observed['codes_file'], self.named['adc-windows.npz'])
        self.assertEqual(observed['bindings']['original_archive_adc_sha256'], 'a'*64)
        np.testing.assert_array_equal(times, self.times)
        for path, identity in before.items():
            self.assertEqual((P.W.sha(path), path.stat().st_mtime_ns), identity)

    def test_mismatched_native_candidate_or_window_identity_is_rejected(self):
        for update in ({'original_trigger_id': 20},
                       {'source_adc_identity': {**self.fit['source_adc_identity'], 'archive_adc_sha256': 'c'*64}}):
            with self.assertRaisesRegex(P.W.ControlError, 'identity'):
                P.candidate_observation_plan({**self.fit, **update})
        self.native['input_binding'][self.named['candidate_observation']['ref']] = 'd'*64
        P.W.write(self.native_path, self.native)
        self.fit['bindings']['native_plan'] = P.proposal.binding(self.native_path)
        with self.assertRaisesRegex(P.W.ControlError, 'bindings differ'):
            P.candidate_observation_plan(self.fit)

    def test_positive_original_id_uses_only_the_explicit_sealed_fit(self):
        complete = self.root/'COMPLETE.json'; P.W.write(complete, {'synthetic': True})
        fit = {**self.fit, 'bindings': {**self.fit['bindings'], 'fit_complete': P.proposal.binding(complete)}}
        experiment = experiment_fixture()
        experiment.update(original_trigger_id=19, measured_fit={
            'complete': P.proposal.binding(complete), 'case_id': 'trigger-19-mode-0'})
        path = self.root/'experiment.json'; P.W.write(path, experiment)
        self.assertEqual(P.checked_experiment(path)['original_trigger_id'], 19)
        with patch.object(P.proposal, 'load_fit', return_value=fit) as loader:
            self.assertIs(P.load_declared_fit(experiment), fit)
            loader.assert_called_once_with(self.root, case_id='trigger-19-mode-0')
        with patch.object(P.proposal, 'load_fit') as loader:
            with self.assertRaisesRegex(P.W.ControlError, 'Declare measured_fit'):
                P.load_declared_fit({'original_trigger_id': 19})
            loader.assert_not_called()
        with patch.object(P.proposal, 'load_fit', return_value=fit):
            with self.assertRaisesRegex(P.W.ControlError, 'declaration differ'):
                P.load_declared_fit({**experiment, 'original_trigger_id': 20})
        for value in (True, 0, -1, 19.0):
            P.W.write(path, {**experiment, 'original_trigger_id': value})
            with self.assertRaises(P.W.ControlError): P.checked_experiment(path)

    def test_sealed_m1_fit_reaches_existing_window_reader_for_another_original_id(self):
        fixture = candidate_fixture.CandidateFitInputTests()
        fixture.setUp(); self.addCleanup(fixture.doCleanups)
        fixture.seal()
        fit = P.load_declared_fit({'original_trigger_id': 137, 'measured_fit': {
            'complete': P.proposal.binding(fixture.root/'COMPLETE.json'), 'case_id': fixture.case_id}})
        normalized = P.candidate_observation_plan(fit)
        manifest = fixture.root/'observation-plan.json'; P.W.write(manifest, normalized)
        observed, times = P.load_measured_observation(fit, manifest)
        self.assertEqual(fit['original_trigger_id'], observed['original_trigger_id'])
        self.assertEqual(observed['original_trigger_id'], 137)
        self.assertEqual(len(fit['candidate_mode_ledger']['mode_outcomes']), 3)
        self.assertEqual(len(times), 29)
        self.assertEqual(observed['codes_file'], fit['source_adc_identity']['file_binding'])


if __name__ == '__main__':
    unittest.main()
