"""M1 candidate-reader contracts using sealed synthetic metadata, never native work."""
import copy
import gzip
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

import gegi_latent_history_proposal as proposal


class CandidateFitInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=proposal.W.ROOT/'.local')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.tid = 137
        self.case_id = f'trigger-{self.tid}-mode-0'

    def seal(self, *, retained_second=False, change=None):
        codes = np.arange(34*29, dtype=np.int16).reshape(34, 29)
        adc = self.root/'adc-windows.npz'
        np.savez(adc, **{str(self.tid): codes})
        adc_binding = proposal.binding(adc)
        window_hash = proposal.storage.sha(np.asarray(codes*proposal.digital._LSB_V, dtype='<f8', order='C').tobytes())
        observation = self.root/'candidate-observation.json'
        proposal.W.write(observation, {'original_trigger_id': self.tid, 'status': 'measured',
            'adc_window_status': 'captured', 'all_contact_ids': list(range(1, 35)),
            'sample_time_from_trigger_ns': proposal.local.F.SAMPLE_NS.tolist(), 'trigger_time_ns': 1000.,
            'archive_adc_sha256': 'a'*64, 'archive_record_sha256': 'b'*64,
            'adc_window_volts_sha256': window_hash})
        identity = {'file_binding': adc_binding, 'archive_adc_sha256': 'a'*64,
                    'voltage_window_sha256': window_hash,
                    'input_binding': {'adc-windows.npz': adc_binding, 'candidate_observation': proposal.binding(observation)}}
        modes, cases = [], []
        for index, (offset, cost) in enumerate(((0., 100.), (.0001, 101.), (2., 104. if retained_second else 200.))):
            parameters = [.1+offset, -.2, 1., 200., 3., 4., -1., 400., -5.]
            cells = [[15, 29], [15, 30]]
            alternative = {'parameters': parameters, 'parameter_names': proposal.PARAMETERS,
                'cells': cells, 'positions_mm': [parameters[:3], parameters[4:7]],
                'energies_keV': [parameters[3], parameters[7]], 'onset_relative_to_trigger_ns': parameters[8],
                'objective_chi2': cost, 'model_compatible': True, 'joint_covariance': np.eye(9).tolist(),
                'local_covariance_status': 'local_linearized', 'covariance_scope': 'synthetic local proposal control',
                'weight': 1.}
            case_id = f'trigger-{self.tid}-mode-{index}'
            modes.append({'case_id': case_id, 'observation_id': self.tid, 'original_trigger_id': self.tid,
                'initial_mode_index': index, 'initial_alternative': copy.deepcopy(alternative),
                'original_status': 'ambiguous', 'status': 'fitted', 'parameters': parameters,
                'parameter_order': proposal.PARAMETERS, 'cells': cells, 'alternatives': [alternative],
                'source_adc_identity': copy.deepcopy(identity), 'optimization_status': 'numerical_converged',
                'stop_reason': 'synthetic_fixture', 'mode_cluster_scales': [2., 2., 5., 400.]*2+[20.]})
            cases.append({'case_id': case_id, 'initial_mode_index': index,
                'observation_id': self.tid, 'original_trigger_id': self.tid,
                'parameter_order': proposal.PARAMETERS, 'cells': cells,
                'source_adc': adc_binding, 'source_input_binding': identity['input_binding'],
                'source_archive_adc_sha256': identity['archive_adc_sha256'],
                'source_adc_window_volts_sha256': window_hash})
        aggregated = proposal.local.merge_observation_modes(modes, 10.)
        aggregated['initial_fit_state'] = {'status': 'ambiguous', 'missing_hypotheses': []}
        plan = {'candidate_source': True, 'original_trigger_id': self.tid,
                'source_initial_mode_count': len(modes), 'cases': cases,
                'input_binding': {v['ref']: v['sha256'] for v in identity['input_binding'].values()},
                'source_sha256': {'gegi_digital_readout.py': proposal.W.sha(proposal.digital.__file__)}}
        if change:
            change(plan, modes, aggregated)
        proposal.W.write(self.root/'plan.json', plan)
        proposal.W.write(self.root/'RUN_COMPLETE.json', {'cases': [dict(case_id=row['case_id']) for row in modes]})
        payload = {'kind': proposal.local.KIND, 'fits': [aggregated], 'mode_fits': modes,
                   'plan_sha256': proposal.W.sha(self.root/'plan.json'),
                   'native_run_sha256': proposal.W.sha(self.root/'RUN_COMPLETE.json')}
        fit_path = self.root/'native-local-fits.json.gz'
        with gzip.open(fit_path, 'wt', encoding='utf-8') as stream:
            json.dump(payload, stream)
        proposal.W.write(self.root/'COMPLETE.json', {'kind': proposal.local.KIND,
            'status': 'all_candidate_initial_modes_processed', 'original_trigger_id': self.tid,
            'initial_modes': len(modes), 'unavailable_mode_count': 0, 'fit_status': aggregated['status'],
            'fits_sha256': proposal.W.sha(fit_path),
            **{key: payload[key] for key in ('plan_sha256', 'native_run_sha256')}})
        return payload

    def test_other_original_id_loads_unique_representative_without_dropping_initial_modes(self):
        payload = self.seal()
        result = proposal.load_fit(self.root, case_id=self.case_id)
        self.assertEqual(result['case_id'], 'trigger-137-mode-0')
        self.assertEqual(result['original_trigger_id'], 137)
        self.assertEqual(result['mean'], payload['fits'][0]['parameters'])
        self.assertEqual(result['cells'], [[15, 29], [15, 30]])
        self.assertEqual(result['full_parameter_order'], proposal.PARAMETERS)
        self.assertTrue(result['covariance_eligibility']['eligible'])
        ledger = result['candidate_mode_ledger']
        self.assertEqual(ledger['initial_mode_count'], 3)
        self.assertEqual(ledger['mode_fits'], payload['mode_fits'])
        self.assertEqual(ledger['mode_outcomes'], payload['fits'][0]['mode_outcomes'])
        self.assertEqual(ledger['mode_clusters'], payload['fits'][0]['mode_clusters'])
        self.assertEqual(ledger['mode_clusters'][0]['initial_mode_indices'], [0, 1])
        self.assertFalse(ledger['mode_clusters'][1]['retained'])
        self.assertEqual([case['case_id'] for case in ledger['plan_cases']],
                         [f'trigger-137-mode-{index}' for index in range(3)])

    def test_case_id_cannot_choose_a_duplicate_or_excluded_mode(self):
        self.seal()
        for case_id in ('trigger4', 'trigger-137-mode-1', 'trigger-137-mode-2', 'trigger-138-mode-0'):
            with self.subTest(case_id=case_id), self.assertRaisesRegex(proposal.W.ControlError, 'unique retained candidate representative'):
                proposal.load_fit(self.root, case_id=case_id)

    def test_multiple_retained_modes_cannot_be_bypassed_or_erased(self):
        for forged_single in (False, True):
            def change(plan, modes, aggregate):
                if forged_single:
                    aggregate['status'] = 'fitted'
                    aggregate['alternatives'] = aggregate['alternatives'][:1]
            payload = self.seal(retained_second=True, change=change)
            path = self.root/'native-local-fits.json.gz'; before = path.read_bytes()
            with self.assertRaisesRegex(proposal.W.ControlError, 'ambiguity|exactly one retained representative'):
                proposal.load_fit(self.root, case_id=self.case_id)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(len(payload['fits'][0]['mode_outcomes']), 3)
            self.assertEqual(sum(row['retained'] for row in payload['fits'][0]['mode_clusters']), 2)

    def test_unknown_support_and_incomplete_mode_ledger_are_refused(self):
        changes = [lambda plan, modes, aggregate: aggregate.update(status='unknown_incomplete_support'),
                   lambda plan, modes, aggregate: aggregate['mode_outcomes'].pop(),
                   lambda plan, modes, aggregate: aggregate['mode_outcomes'][1].update(completion_sha256='0'*64)]
        for change in changes:
            self.seal(change=change)
            with self.assertRaises(proposal.W.ControlError):
                proposal.load_fit(self.root, case_id=self.case_id)

    def test_wrong_plan_case_or_original_adc_identity_is_refused(self):
        changes = [lambda plan, modes, aggregate: plan['cases'][0].update(case_id='another-case'),
                   lambda plan, modes, aggregate: modes[1].update(original_trigger_id=138),
                   lambda plan, modes, aggregate: plan['cases'][0].update(source_archive_adc_sha256='b'*64),
                   lambda plan, modes, aggregate: modes[1]['source_adc_identity'].update(voltage_window_sha256='c'*64),
                   lambda plan, modes, aggregate: aggregate['parameters'].__setitem__(0, 99.)]
        for change in changes:
            self.seal(change=change)
            with self.assertRaises(proposal.W.ControlError):
                proposal.load_fit(self.root, case_id=self.case_id)


if __name__ == '__main__':
    unittest.main()
