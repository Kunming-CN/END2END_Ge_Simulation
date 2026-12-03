"""Control selected-map lifecycle and sealed-input worker integration."""
import copy
from contextlib import closing
import gzip
from io import BytesIO
import json
from pathlib import Path
import shutil
import time
from types import SimpleNamespace
from urllib.parse import urlencode
import unittest
from unittest.mock import patch

import gegi_candidate_control as C
import gegi_candidate_reconstruction as interaction
import gegi_candidate_records as records
import gegi_candidate_storage as storage
import gegi_candidate_subset as subset
import local_ui as U
import local_ui_workflow_jobs as J
import scenario_workflow as W
import test_gegi_candidate_records as fixtures


class SelectedControlTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.SelectedRecordTests(); self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        saved = copy.deepcopy(self.fixture.saved)  # Existing synthetic mocked-fitter fixture.
        inputs = self.fixture.fixture
        self.root = inputs.root/'project'; (self.root/'tools').mkdir(parents=True)
        for ref in subset.SOURCE_FILES:
            shutil.copyfile(Path(subset.__file__).with_name(ref), self.root/'tools'/ref)
        self.run = self.root/C.OUTPUTS/'subset-unit'; self.run.mkdir(parents=True)
        shutil.copyfile(self.fixture.archive, self.run/storage.ARCHIVE_NAME)
        report = W.read(inputs.report)
        report['artifacts'][storage.ARCHIVE_NAME]['bytes'] = (self.run/storage.ARCHIVE_NAME).stat().st_size
        W.write(self.run/C.REPORT_NAME, report)
        center = self.root/'.local/gegi-center-calibration.npz'
        shutil.copyfile(inputs.calibration, center)
        saved['input_sha256']['acquisition'] = W.sha(self.run/C.REPORT_NAME)
        self.source = self.run/'candidate-imaging-source.json.gz'
        self.source.write_bytes(gzip.compress(W.encoded(saved), mtime=0))
        self.saved = saved
        self.workflow = J.WorkflowController(self.root); self.control = self.workflow.gegi_candidates()
        self.server = SimpleNamespace(origin='http://127.0.0.1:8765', token='subset-token', workflow_controller=self.workflow)
        self.request_data = dict(name='subset-unit', report_sha256=saved['input_sha256']['acquisition'],
            calibration_id=self.control.options()['calibrations'][0]['id'], z_mm=40., extent_mm=40., step_mm=4.,
            sigma_deg=5., plane_prior='uniform-area', selected_original_trigger_ids=[12],
            source_analysis_id=self.source.name, source_analysis_sha256=W.sha(self.source))
        self.calls = []
        def runner(argv, **kwargs):
            self.calls.append(argv)
            self.assertIn('../tools/gegi_candidate_subset.py', argv)
            request_path = self.root/argv[argv.index('--request')+1][3:]
            output = self.root/argv[argv.index('--output')+1][3:]
            subset.run(request_path, output)
            return {'exit_code': 0}
        self.control.analysis_runner = runner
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

    def launch(self, request=None):
        with patch.object(W, 'ROOT', self.root):
            code, job = self.request('analyze', request or self.request_data)
            self.assertEqual((code, job['status']), (200, 'running'), job)
            self.wait()
        state = self.control.state('subset-unit')['analysis']
        self.assertEqual(state['status'], 'completed', state)
        return self.control.analysis_plane('subset-unit', self.request_data['report_sha256'],
                                           state['analysis_id'], state['analysis_sha256'])

    def test_selected_worker_count_source_census_reopen_reuse_and_contributors(self):
        originals = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in
                     (self.source, self.run/C.REPORT_NAME, self.run/storage.ARCHIVE_NAME)}
        self.assertEqual(self.request('analyze', self.request_data, token='wrong')[0], 403)
        view = self.launch()
        self.assertEqual(view['candidate_analysis']['scope'], subset.SCOPE)
        self.assertEqual(view['layers']['all']['triggers'], 1)
        self.assertEqual(view['selection']['selected_triggers'], 1)
        self.assertEqual(view['selection']['source_population'], self.saved['selection'])
        self.assertEqual(view['selection']['qualified_triggers'], 5)
        self.assertEqual(view['candidate_analysis']['two_strip_candidates'], 2)
        self.assertEqual(view['event_contributions'][0]['original_trigger_id'], 12)
        self.assertEqual(view['event_contributions'][0]['reconstruction_method'], 'saved_waveform_fit')
        self.assertNotIn('range_options', view)
        restored = J.WorkflowController(self.root).gegi_candidates()
        reopened = restored.analysis_plane('subset-unit', self.request_data['report_sha256'],
                                            view['analysis_id'], view['analysis_sha256'])
        self.assertEqual(reopened, view)
        code, reused = self.request('analyze', self.request_data)
        self.assertEqual((code, reused['status'], reused['reused']), (200, 'completed', True))
        self.assertEqual(len(self.calls), 1)
        fields = {key: view[key] for key in ('name', 'report_sha256', 'analysis_id', 'analysis_sha256')}
        code, contributors = self.request('contributors?'+urlencode(fields | {'layer': 'all', 'offset': 0}))
        self.assertEqual(code, 200)
        self.assertEqual([row['original_trigger_id'] for row in contributors['items']], [12])
        self.assertEqual(originals, {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in originals})

    def test_original_ids_source_and_center_calibration_are_checked_before_launch(self):
        other = self.root/'.local/gegi-corrected-center-calibration.npz'; other.write_bytes(b'different synthetic bank')
        wrong = next(row['id'] for row in self.control.options()['calibrations'] if row['ref'].endswith('corrected-center-calibration.npz'))
        for changes in ({'selected_original_trigger_ids': []}, {'selected_original_trigger_ids': [9, 9]},
                        {'selected_original_trigger_ids': [True]}, {'selected_original_trigger_ids': [20]},
                        {'selected_original_trigger_ids': [9.5]}, {'source_analysis_id': '../escape'},
                        {'source_analysis_sha256': '0'*64}, {'calibration_id': wrong},
                        {'compatibility': True}, {'include_shared_strip': True}):
            with self.subTest(changes=changes):
                self.assertEqual(self.request('analyze', self.request_data | changes)[0], 400)
        self.assertFalse(self.calls)
        view = self.launch()
        self.assertEqual(self.request('analyze', self.request_data | {'source_analysis_id': view['analysis_id'],
                               'source_analysis_sha256': view['analysis_sha256']})[0], 400)

    def seal_interaction(self,tid=9,unknown=True):
        with closing(storage._open_readonly(self.run/storage.ARCHIVE_NAME)) as db:
            original, adc_sha, record_sha = records._archive_record(db, tid)
        hashes = {'acquisition': self.request_data['report_sha256'],
                  'candidate_archive': self.saved['input_sha256']['candidate_store'],
                  'center_calibration': self.saved['input_sha256']['calibration'], 'direct_grid': 'synthetic-direct'}
        result = self.fixture.interaction(tid,unknown=unknown)
        result.update({'kind': interaction.KIND,
            'method': 'native_refined', 'input_sha256': hashes,
            'observation': {'original_trigger_id': tid, 'archive_adc_sha256': adc_sha,
                'archive_record_sha256': record_sha, 'trigger_time_ns': original['trigger_time_ns'],
                'measured_energy_keV': original['card']['energy_keV'], 'adc_window_status': 'captured'}})
        output = self.root/interaction.OUTPUTS/'earlier-alias'/('original-fit-'+str(tid)); output.mkdir(parents=True)
        W.write(output/'request.json', {'trigger_id': tid, 'input_sha256': hashes})
        W.write(output/interaction.RESULT, result)
        W.write(output/'COMPLETE.json', {'kind': interaction.KIND, 'original_trigger_id': tid,
            'input_sha256': hashes, 'result_sha256': W.sha(output/interaction.RESULT)})
        return output,result

    def test_matching_sealed_m1_from_registered_alias_replaces_event_once(self):
        self.seal_interaction()
        view = self.launch(self.request_data | {'selected_original_trigger_ids': [9, 12]})
        self.assertEqual(view['candidate_analysis']['interaction_original_trigger_ids'], [9])
        self.assertEqual([row['original_trigger_id'] for row in view['event_contributions']], [9, 12])
        self.assertEqual((view['layers']['all']['triggers'], view['layers']['all']['projected_mass'],
                          view['layers']['all']['unresolved_mass']), (2, 1., 1.))
        self.assertEqual(view['event_contributions'][0]['reconstruction_method'], 'native_refined')
        self.assertEqual(len(view['candidate_analysis']['interaction_result_bindings']), 1)

    def test_sealed_only_http_map_reopens_reuses_and_retains_unknown_without_source_map(self):
        for tid in (9,12,20):self.seal_interaction(tid,unknown=tid==12)
        self.source.unlink()
        request=self.request_data | dict(selected_original_trigger_ids=[20,9,12],source_analysis_id=None,source_analysis_sha256=None)
        originals={path:(path.read_bytes(),path.stat().st_mtime_ns) for path in (self.run/C.REPORT_NAME,self.run/storage.ARCHIVE_NAME)}
        view=self.launch(request)
        self.assertEqual(view['candidate_analysis']['source_mode'],'sealed_interactions_only')
        self.assertIsNone(view['candidate_analysis']['source_analysis_id'])
        self.assertIsNone(view['candidate_analysis']['source_analysis_sha256'])
        self.assertEqual(view['candidate_analysis']['source_census'],self.saved['candidate_analysis']['source_census'])
        self.assertEqual(view['candidate_analysis']['storage_counts'],self.saved['candidate_analysis']['storage_counts'])
        self.assertEqual(view['candidate_analysis']['interaction_original_trigger_ids'],[9,12,20])
        self.assertEqual(view['event_contributions'][1]['fit_status'],'unknown_native_response')
        self.assertEqual((view['layers']['all']['triggers'],view['layers']['all']['projected_mass'],
                          view['layers']['all']['unresolved_mass']),(3,2.,1.))
        self.assertEqual(view['selection']['source_population']['qualified_triggers'],5)
        restored=J.WorkflowController(self.root).gegi_candidates()
        self.assertEqual(restored.analysis_plane('subset-unit',request['report_sha256'],view['analysis_id'],view['analysis_sha256']),view)
        code,reused=self.request('analyze',request)
        self.assertEqual((code,reused['status'],reused['reused']),(200,'completed',True))
        self.assertEqual(len(self.calls),1)
        self.assertEqual(originals,{path:(path.read_bytes(),path.stat().st_mtime_ns) for path in originals})

    def test_sealed_only_missing_original_id_and_half_source_binding_rejected_before_launch(self):
        self.seal_interaction(9)
        request=self.request_data | dict(selected_original_trigger_ids=[9,12],source_analysis_id=None,source_analysis_sha256=None)
        code,error=self.request('analyze',request)
        self.assertEqual(code,400);self.assertIn('original IDs: 12',error['error'])
        for changes in ({'source_analysis_id':self.source.name},{'source_analysis_sha256':W.sha(self.source)}):
            self.assertEqual(self.request('analyze',request | changes)[0],400)
        self.assertFalse(self.calls)

    def test_sealed_only_worker_refuses_adc_mismatch_without_publishing(self):
        output,result=self.seal_interaction(9)
        result['observation']['archive_adc_sha256']='0'*64
        W.write(output/interaction.RESULT,result)
        seal=W.read(output/'COMPLETE.json');seal['result_sha256']=W.sha(output/interaction.RESULT);W.write(output/'COMPLETE.json',seal)
        request=self.request_data | dict(selected_original_trigger_ids=[9],source_analysis_id=None,source_analysis_sha256=None)
        with patch.object(W,'ROOT',self.root):
            code,job=self.request('analyze',request);self.assertEqual((code,job['status']),(200,'running'));self.wait()
        state=self.control.jobs['subset-unit']['analysis']
        self.assertEqual(state['status'],'failed');self.assertIn('original ADC',state['error'])
        self.assertFalse((self.run/state['analysis_id']).exists())

    def test_worker_refuses_changed_input_instead_of_publishing_a_new_result(self):
        original_runner = self.control.analysis_runner
        def changed(argv, **kwargs):
            self.source.write_bytes(self.source.read_bytes()+b'changed-after-open')
            return original_runner(argv, **kwargs)
        self.control.analysis_runner = changed
        with patch.object(W, 'ROOT', self.root):
            code, job = self.request('analyze', self.request_data)
            self.assertEqual((code, job['status']), (200, 'running'))
            self.wait()
        state = self.control.jobs['subset-unit']['analysis']
        self.assertEqual(state['status'], 'failed')
        self.assertIn('source map changed', state['error'])
        self.assertFalse((self.run/state['analysis_id']).exists())


if __name__ == '__main__':
    unittest.main()
