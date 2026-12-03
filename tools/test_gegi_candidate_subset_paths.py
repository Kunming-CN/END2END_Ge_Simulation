"""Actual request/result files under the corrected acquisition's long run path."""
import gzip
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest

import gegi_candidate_control as C
import scenario_workflow as W


class SelectedPathTests(unittest.TestCase):
    def test_long_registered_run_publishes_request_and_reopens_result(self):
        temp = tempfile.TemporaryDirectory(dir=W.ROOT/'.local'); self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        ref = '.local/gegi-reconstruction-v1/normal-entry-integration/normal-entry-corrected-100-dec01'
        directory = root/ref; directory.mkdir(parents=True)
        W.write(directory/C.REPORT_NAME, {'kind': C.REPORT_KIND, 'status': 'completed',
                                         'verification': {'status': 'verified_exact'}})
        center = root/'.local/center.npz'; center.write_bytes(b'synthetic calibration identity only')
        source = directory/'candidate-imaging.json.gz'; source.write_bytes(b'synthetic source identity only')
        c = object.__new__(C.CandidateControl)
        c.root = root; c.jobs = {'long-run': {'name': 'long-run', 'run_ref': ref, 'status': 'completed'}}
        c.workflow = SimpleNamespace(_lock=threading.RLock(), _idle=lambda: None)
        c._calibrations = lambda **kwargs: [{'id': 'center', 'ref': '.local/center.npz'}]
        c._selected_interactions = lambda *args: []
        c._reconstruction_sha = lambda path: 'f'*64
        c._analysis_maps = lambda *args: []
        c._analysis_view = lambda *args: {'analysis_sha256': W.sha(source), 'original_trigger_ids': [4],
            'input_sha256': {'calibration': W.sha(center)},
            'candidate_analysis': {'scope': 'all_two_strip_candidates'}}
        c._launch_analysis = lambda job, key, kind, item: item
        job = c.analyze('long-run', W.sha(directory/C.REPORT_NAME), 'center', 40.,
            selected_original_trigger_ids=[4], source_analysis_id=source.name, source_analysis_sha256=W.sha(source))
        request = directory/(job['analysis_id']+'.request.json')
        self.assertTrue(request.is_file())
        opened = W.read(request)
        self.assertEqual(opened['selected_original_trigger_ids'], [4])
        self.assertEqual(opened['source_analysis_sha256'], W.sha(source))
        self.assertTrue(job['analysis_id'].startswith('candidate-imaging-selected-'))
        # The full scientific identity remains in the saved recipe despite the short basename.
        self.assertEqual(len(opened['source_analysis_sha256']), 64)
        output = directory/job['analysis_id']
        with output.open('xb') as target:
            target.write(gzip.compress(W.encoded({'original_trigger_ids': [4]}), mtime=0))
        with gzip.open(output, 'rt', encoding='utf-8') as stream:
            self.assertEqual(json.load(stream)['original_trigger_ids'], [4])


if __name__ == '__main__':
    unittest.main()
