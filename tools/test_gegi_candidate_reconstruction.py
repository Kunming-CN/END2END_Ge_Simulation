"""Original-ID derivatives, sealed saved-fit reuse and Control stage lifecycle."""
import copy
import gzip
from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
from urllib.parse import urlencode
import unittest
from unittest.mock import patch

import numpy as np

import gegi_candidate_control as C
import gegi_candidate_reconstruction as R
import gegi_candidate_storage as storage
import local_ui as U
import local_ui_workflow_jobs as J
import scenario_workflow as W


class ReconstructionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=W.ROOT/'.local'); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name); (self.root/'tools').mkdir()
        for name in ('gegi_candidate_reconstruction.py', 'gegi_candidate_blind_fit.py',
                     'gegi_native_local_fit.py', 'gegi_direct_position_calibration.py',
                     'gegi_campaign_response.py'):
            (self.root/'tools'/name).write_text('# synthetic producer identity\n')
        self.run = self.root/'.local/input-acquisition'; self.run.mkdir(parents=True)
        identity = {'kind': 'synthetic_rejected_rise_only'}
        self.card = {'trigger_time_ns': 500., 'energy_keV': None, 'x_collecting_strips': [],
                     'y_collecting_strips': [], 'guard_contact_ids': [33], 'flags': ['guard_collection'],
                     'event_energy_flags': []}
        with storage.CandidateStore(self.run/storage.ARCHIVE_NAME, identity) as sink:
            sink.observe(self.card, {}, trigger_id=17)
            completion = sink.finalize(acquisition_statistics={'initial_parents': 2})
        archive = self.run/storage.ARCHIVE_NAME
        W.write(self.run/C.REPORT_NAME, {'kind': C.REPORT_KIND, 'status': 'completed',
            'verification': {'status': 'verified_exact'}, 'identity': identity, 'counts': {'qualified_triggers': 1},
            'source': {'initial_parents': 2},
            'storage_counts': {key: completion[key] for key in ('saved_candidates', 'rejected_rises')},
            'artifacts': {storage.ARCHIVE_NAME: {'sha256': W.sha(archive), 'bytes': archive.stat().st_size}}})
        center = self.root/'.local/gegi-corrected-center-calibration.npz'
        np.savez(center, manifest_utf8=np.frombuffer(b'{}', dtype=np.uint8))
        self.direct_ref = '.local/gegi-saved-inputs/direct-calibrations/direct.npz'
        direct = self.root/self.direct_ref; direct.parent.mkdir(parents=True)
        manifest = {'kind': 'gegi_direct_position_calibration_v1', 'cells': [[3, 24]],
                    'center_calibration': {'archive_sha256': W.sha(center)}}
        np.savez(direct, manifest_utf8=np.frombuffer(json.dumps(manifest).encode(), dtype=np.uint8))
        self.workflow = J.WorkflowController(self.root); self.control = self.workflow.gegi_candidates()
        self.server = SimpleNamespace(origin='http://127.0.0.1:8765', token='reconstruction-token',
                                      workflow_controller=self.workflow)
        self.control.register('imported', '.local/input-acquisition')
        self.digest = W.sha(self.run/C.REPORT_NAME)
        self.calibration_id = self.control.options()['reconstruction_calibrations'][0]['id']
        self.request_data = dict(name='imported', report_sha256=self.digest, trigger_id=17,
                                 calibration_id=self.calibration_id)
        self.addCleanup(self.wait)

    def wait(self):
        until = time.monotonic()+5
        while self.workflow._active and time.monotonic() < until:
            time.sleep(.01)
        self.assertIsNone(self.workflow._active)

    def request(self, route, data=None, token=None):
        handler = object.__new__(U.Handler); handler.server = self.server
        handler.path = '/api/workflow/gegi-candidates/'+route
        headers = {'Host': '127.0.0.1:8765', 'X-Control-Token': token or self.server.token}
        if data is not None:
            raw = json.dumps(data).encode(); handler.rfile = BytesIO(raw)
            headers.update(Origin=self.server.origin, **{'Content-Type': 'application/json', 'Content-Length': str(len(raw))})
        handler.headers = headers; reply = []
        handler.send_data = lambda status, value: reply.append((status, value))
        handler.do_GET() if data is None else handler.do_POST()
        self.assertEqual(len(reply), 1); return reply[0]

    def test_registered_rejected_original_id_is_saved_reopened_without_adc_or_native(self):
        original = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.run.iterdir()}
        self.assertFalse(self.control.state('imported')['can_delete'])
        with self.assertRaisesRegex(W.ControlError, 'Registered acquisitions'):
            self.workflow.run_trash().move('candidate', 'imported')
        calls = []
        def runner(argv, **kwargs):
            calls.append(argv)
            self.assertIn('prepare', argv)
            output = self.root/argv[-1][3:]
            R.prepare(output)
            return {'exit_code': 0}
        self.control.analysis_runner = runner
        with patch.object(W, 'ROOT', self.root):
            self.assertEqual(self.request('reconstruct', self.request_data, token='wrong')[0], 403)
            status, job = self.request('reconstruct', self.request_data)
            self.assertEqual((status, job['status'], job['original_trigger_id']), (200, 'running', 17))
            self.wait()
        status, opened = self.request('reconstruction?'+urlencode(self.request_data))
        self.assertEqual((status, opened['status']), (200, 'completed'), opened)
        result = opened['result']
        self.assertEqual(result['status'], 'not_retained_rejected_rise')
        self.assertEqual(result['observation']['retention_reason'], 'guard_only_collection')
        self.assertEqual(result['fit']['alternatives'], [])
        self.assertEqual(result['position_interface']['cases'][0]['conditional_unknown_mass'], 1.)
        self.assertIsNone(result['observation']['adc_window_volts_sha256'])
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.control.reconstruct(**self.request_data)['status'], 'completed')
        self.assertEqual(J.WorkflowController(self.root).gegi_candidates().reconstruction(**self.request_data)['result'], result)
        self.assertEqual(original, {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.run.iterdir()})
        for changes in ({'trigger_id': 18}, {'trigger_id': True}, {'report_sha256': '0'*64}, {'calibration_id': 'absent'}):
            self.assertEqual(self.request('reconstruct', self.request_data | changes)[0], 400)
        self.assertEqual(self.request('register', {'name': 'escape', 'run_ref': '.local/../input-acquisition'})[0], 400)

    def test_stop_after_stage_and_resume_saved_request(self):
        entered, release = threading.Event(), threading.Event(); calls = []
        def runner(argv, **kwargs):
            calls.append(argv)
            if len(calls) == 1:
                entered.set(); release.wait(5)
            else:
                R.prepare(self.root/argv[-1][3:])
            return {'exit_code': 0}
        self.control.analysis_runner = runner
        with patch.object(W, 'ROOT', self.root):
            self.control.reconstruct(**self.request_data); self.assertTrue(entered.wait(2))
            stopped = self.control.reconstruction_stop('imported')
            self.assertTrue(stopped['stop_requested'])
            release.set(); self.wait()
            self.assertEqual(self.control.reconstruction(**self.request_data)['status'], 'stopped')
            self.control.reconstruct(**self.request_data); self.wait()
        self.assertEqual(self.control.reconstruction(**self.request_data)['status'], 'completed', self.control.jobs)
        self.assertEqual(len(calls), 2)

    def test_reader_reuses_bank_hashes_and_rehashes_changed_bank(self):
        self.control._reconstruction_hashes.clear()
        counts = []
        real = W.sha
        def checked(path):
            counts.append(Path(path)); return real(path)
        with patch.object(W, 'sha', side_effect=checked):
            self.control.reconstruction(**self.request_data)
            self.control.reconstruction(**self.request_data)
            center = self.root/'.local/gegi-corrected-center-calibration.npz'
            self.assertEqual(counts.count(center), 1)
            self.assertEqual(counts.count(self.root/self.direct_ref), 1)

    def test_native_adapter_change_creates_new_derivative_without_rewriting_old_request(self):
        recipe, old_ref = self.control._reconstruction_request(**self.request_data)
        adapter = self.root/'tools/gegi_campaign_response.py'
        self.assertEqual(recipe['source_sha256']['gegi_campaign_response.py'], W.sha(adapter))
        old_request = self.root/old_ref/'request.json';W.write(old_request, recipe)
        original = (old_request.read_bytes(), old_request.stat().st_mtime_ns)
        adapter.write_text('# corrected Windows spool access producer\n')
        updated, new_ref = self.control._reconstruction_request(**self.request_data)
        self.assertNotEqual(new_ref, old_ref)
        self.assertNotEqual(updated['source_sha256']['gegi_campaign_response.py'],
                            recipe['source_sha256']['gegi_campaign_response.py'])
        self.assertEqual(updated['input_sha256'], recipe['input_sha256'])
        self.assertEqual((old_request.read_bytes(), old_request.stat().st_mtime_ns), original)

    def test_reader_reopens_old_producer_seal_with_exact_four_inputs_and_keeps_unknown(self):
        recipe,output_ref=self.control._reconstruction_request(**self.request_data)
        output=self.root/output_ref;W.write(output/'request.json',recipe)
        with patch.object(W,'ROOT',self.root):R.prepare(output)
        originals={path:(path.read_bytes(),path.stat().st_mtime_ns) for path in output.iterdir()}
        (self.root/'tools/gegi_native_local_fit.py').write_text('# new adapter; old sealed result remains valid\n')
        updated,new_ref=self.control._reconstruction_request(**self.request_data)
        self.assertNotEqual(new_ref,output_ref)
        status,opened=self.request('reconstruction?'+urlencode(self.request_data))
        self.assertEqual((status,opened['status'],opened['output']),(200,'completed',output_ref))
        self.assertTrue(opened['reused_saved_result'])
        self.assertEqual(opened['saved_source_sha256'],recipe['source_sha256'])
        self.assertNotEqual(opened['saved_source_sha256'],updated['source_sha256'])
        self.assertEqual(opened['result']['status'],'not_retained_rejected_rise')
        self.assertEqual(opened['result']['position_interface']['cases'][0]['conditional_unknown_mass'],1.)
        self.assertEqual(J.WorkflowController(self.root).gegi_candidates().reconstruction(**self.request_data)['result'],opened['result'])
        self.assertFalse((self.root/new_ref).exists())
        self.assertEqual(originals,{path:(path.read_bytes(),path.stat().st_mtime_ns) for path in originals})

    def test_reader_does_not_reuse_old_seal_when_any_scientific_input_changes(self):
        recipe,output_ref=self.control._reconstruction_request(**self.request_data)
        output=self.root/output_ref;W.write(output/'request.json',recipe)
        with patch.object(W,'ROOT',self.root):R.prepare(output)
        for key in ('acquisition','candidate_archive','center_calibration','direct_grid'):
            updated=copy.deepcopy(recipe);updated['input_sha256'][key]='changed'
            with self.subTest(key=key),patch.object(self.control,'_reconstruction_request',return_value=(updated,output_ref+'-new')):
                self.assertEqual(self.control.reconstruction(**self.request_data)['status'],'not_started')

    def test_platform_stage_commands_reuse_existing_python_and_transport(self):
        output = '.local/gegi-candidate-reconstruction/imported/recipe'
        with patch.object(C.sys, 'platform', 'darwin'), patch.object(C.sys, 'executable', '/usr/bin/python3'):
            native = self.control._reconstruction_arguments('native', output)
            self.assertEqual(native[:2], ['/usr/bin/python3', '-B'])
            self.assertNotIn('--no-mpi', native)
            preparation = self.control._reconstruction_arguments('prepare', output)
            self.assertEqual(preparation[:2], ['/bin/bash', '-c'])
            self.assertIn('transport', preparation)
            self.assertEqual(preparation[-1], '../'+output)
        with patch.object(C.sys, 'executable', 'pvpython.exe'):
            self.assertEqual(self.control._reconstruction_arguments('native', output)[:4],
                             ['pvpython.exe', '--no-mpi', '--disable-registry', '-B'])

    def test_saved_native_requires_exact_original_id_adc_and_four_input_bindings(self):
        observed = {'original_trigger_id': 17, 'archive_adc_sha256': 'adc', 'adc_window_volts_sha256': 'volts'}
        recipe = {'trigger_id': 17, 'input_sha256': {key: key+'-hash' for key in
                  ('acquisition', 'candidate_archive', 'center_calibration', 'direct_grid')}}
        initial = {'kind': 'gegi_saved_candidate_blind_position_fit_v1', 'observation': observed,
                   'input_sha256': recipe['input_sha256']}
        blind = self.root/'.local/blind.json.gz'
        with gzip.open(blind, 'wt') as stream: json.dump(initial, stream)
        native = self.root/'.local/native'; native.mkdir()
        W.write(native/'plan.json', {'synthetic': 'plan'}); W.write(native/'RUN_COMPLETE.json', {'synthetic': 'run'})
        binding = {key: {'sha256': value} for key, value in recipe['input_sha256'].items()}
        binding['initial_candidate_fit'] = {'sha256': W.sha(blind)}
        fit = {'original_trigger_id': 17, 'source_adc_identity': {'input_binding': binding,
               'archive_adc_sha256': 'adc', 'voltage_window_sha256': 'volts'}}
        payload = {'fits': [fit], 'plan_sha256': W.sha(native/'plan.json'),
                   'native_run_sha256': W.sha(native/'RUN_COMPLETE.json')}
        with gzip.open(native/'native-local-fits.json.gz', 'wt') as stream: json.dump(payload, stream)
        W.write(native/'COMPLETE.json', {'fits_sha256': W.sha(native/'native-local-fits.json.gz'),
                'plan_sha256': payload['plan_sha256'], 'native_run_sha256': payload['native_run_sha256']})
        W.write(self.root/R.SOURCES, {'kind': R.SOURCE_KIND, 'sources': [{'blind_fit_ref': '.local/blind.json.gz',
                                                                        'native_root_ref': '.local/native'}]})
        self.assertEqual(R._saved(self.root, recipe, observed)[1]['fit'], fit)
        self.assertEqual(R._saved(self.root, recipe | {'trigger_id': 18}, observed), (None, None))
        with self.assertRaisesRegex(W.ControlError, 'observation'):
            R._saved(self.root, recipe, observed | {'archive_adc_sha256': 'changed'})
        changed = copy.deepcopy(payload); changed['fits'][0]['source_adc_identity']['archive_adc_sha256'] = 'different'
        with gzip.open(native/'native-local-fits.json.gz', 'wt') as stream: json.dump(changed, stream)
        seal = W.read(native/'COMPLETE.json'); seal['fits_sha256'] = W.sha(native/'native-local-fits.json.gz')
        W.write(native/'COMPLETE.json', seal)
        with self.assertRaisesRegex(W.ControlError, 'different acquisition'):
            R._saved(self.root, recipe, observed)


if __name__ == '__main__':
    unittest.main()
