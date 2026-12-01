"""Durable candidate-by-candidate resume with unchanged shared-fit results."""

from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import gegi_candidate_shared_fit_cache as cache
import gegi_candidate_shared_topology as shared


def result_row(trigger=11):
    return dict(original_trigger_id=trigger,archive_record_sha256='a'*64,archive_adc_sha256='b'*64,
        conditional_energy_allocation=dict(cells=[(3,19),(8,19)],measured_strip_slow_keV={3:150.,8:150.,19:300.}),
        fit=dict(status='scored',cells=[(3,19),(8,19)],global_adc_rms_codes=.125,
                 fit=dict(site_positions_mm=[[-4.,0.,1.25],[4.,0.,-2.5]],optimizer_success=True),
                 conditional_orders=[dict(site_index_order=(0,1),conditional_cone=None),
                                     dict(site_index_order=(1,0),conditional_cone=dict(axis=[1.,0.,0.]))],
                 sampled_near_ties=[dict(onset_relative_to_trigger_ns=-0.0)]))


class SharedFitCacheTests(unittest.TestCase):
    def test_full_result_roundtrip_retains_tuple_cells_integer_strip_keys_and_float_values(self):
        row = result_row()
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder)/'fits.sqlite'
            with cache.FitCache(file,dict(calibration='one')) as saved:
                self.assertIsNone(saved.get(11,'a'*64,'b'*64))
                saved.put(row)
            with cache.FitCache(file,dict(calibration='one')) as saved:
                loaded = saved.get(11,'a'*64,'b'*64)
                self.assertEqual(loaded,row)
                self.assertEqual(cache.encoded(loaded),cache.encoded(row))
                with self.assertRaisesRegex(ValueError,'original candidate'):
                    saved.get(11,'c'*64,'b'*64)
            self.assertEqual([p.name for p in Path(folder).iterdir()],['fits.sqlite'])

    def test_interrupted_row_is_not_visible_and_previous_commit_remains(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder)/'fits.sqlite'
            with cache.FitCache(file,{}) as saved:
                saved.put(result_row())
                saved.db.execute('INSERT INTO fits VALUES (12,?,?,?,?)',('a'*64,'b'*64,b'incomplete',''))
                # Closing an uncommitted transaction models interruption before commit.
            with cache.FitCache(file,{}) as saved:
                self.assertEqual(saved.get(11,'a'*64,'b'*64),result_row())
                self.assertIsNone(saved.get(12,'a'*64,'b'*64))
                self.assertEqual(saved.db.execute('PRAGMA integrity_check').fetchone(),('ok',))

    def test_mismatched_binding_keeps_existing_progress(self):
        initial = dict(calibration={'archive':'one','content':'two'},source={'fit':'three'},native_request='four')
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder)/'fits.sqlite'
            with cache.FitCache(file,initial) as saved:
                saved.put(result_row())
            original = file.read_bytes()
            for field in initial:
                changed = deepcopy(initial)
                changed[field] = 'different'
                with self.assertRaisesRegex(ValueError,'different acquisition, calibration or fit producers'):
                    cache.FitCache(file,changed)
                self.assertEqual(file.read_bytes(),original)

    def test_run_resumes_committed_fit_and_matches_uncached_results(self):
        report = dict(identity={'native_request_sha256':'f'*64},storage_counts={'saved_candidates':2},excluded_intervals_ns=[])
        completion = dict(saved_candidates=2,records_sha256='e'*64)
        summary = dict(status='completed',metadata={'identity':report['identity']},completion=completion)
        totals = dict(shared_strip_candidates=2,original_record_chain_sha256='e'*64)
        chosen = [(i,'a'*64,'b'*64,'ready','captured') for i in (11,13)]
        card = dict(x_collecting_strips=[3,8],y_collecting_strips=[19],guard_contact_ids=[],
                    x_sum_keV=300.,y_sum_keV=300.,energy_keV=300.,event_energy_flags=[])
        collectors = [dict(contact_id=i,slow_energy_keV=e) for i,e in ((3,150.),(8,150.),(19,300.))]
        archived = dict(card=card,readout={},trigger_time_ns=1000.)
        calibration = dict(calibration_archive_sha256='c'*64,calibration_content_sha256='d'*64)
        with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
            directory = Path(folder)
            database = directory/'candidates.sqlite'
            fit_file = directory/'fits.sqlite'
            replacements = [(shared.storage,'store_summary',summary),(shared.imaging,'_request_chain',({},{'native_request_sha256':['f'*64]})),
                (shared.storage,'_open_readonly',MagicMock()),(shared.imaging,'_checkpoint',{'channels':[]}),
                (shared.imaging,'_admit_calibration',{'status':'admitted'}),(shared.dual,'_strip_neighbors',{}),
                (shared,'census',(totals,chosen)),(shared,'shared_collectors',collectors),
                (shared.imaging,'voltage_window',(None,'captured')),(cache,'producer_identity',{'fit.py':'1'*64})]
            for owner,name,value in replacements:
                stack.enter_context(patch.object(owner,name,return_value=value))
            load = stack.enter_context(patch.object(shared.storage,'load_candidate',return_value=archived))
            fit = stack.enter_context(patch.object(shared,'fit_shared',return_value=result_row()['fit']))
            baseline = shared.run(report,database,{}, {},None)
            fit.side_effect = [result_row()['fit'],RuntimeError('interrupted second candidate')]
            with self.assertRaisesRegex(RuntimeError,'interrupted second candidate'):
                shared.run(report,database,{}, {},None,fit_cache=fit_file,fit_cache_binding=calibration)
            with sqlite3.connect(fit_file) as db:
                self.assertEqual(db.execute('SELECT trigger_id FROM fits').fetchall(),[(11,)])
            fit.reset_mock()
            fit.side_effect = None
            load.reset_mock()
            resumed = shared.run(report,database,{}, {},None,fit_cache=fit_file,fit_cache_binding=calibration)
            self.assertEqual(resumed,baseline)
            self.assertEqual(cache.encoded(resumed),cache.encoded(baseline))
            self.assertEqual(fit.call_count,1)
            load.assert_called_once_with(database,13)
            fit.reset_mock()
            load.reset_mock()
            self.assertEqual(shared.run(report,database,{}, {},None,fit_cache=fit_file,fit_cache_binding=calibration),baseline)
            fit.assert_not_called()
            load.assert_not_called()
            selected_file = directory/'selected.sqlite'
            with patch.object(shared,'census',side_effect=lambda *args:
                    (totals,[row for row in chosen if args[-1] is None or row[0] in args[-1]])):
                subset = shared.run(report,database,{}, {},[11],fit_cache=selected_file,fit_cache_binding=calibration)
                self.assertEqual(subset['analyzed_original_trigger_ids'],[11])
                self.assertEqual(subset['omitted_original_trigger_count'],1)
                fit.reset_mock()
                load.reset_mock()
                expanded = shared.run(report,database,{}, {},None,fit_cache=selected_file,fit_cache_binding=calibration)
                self.assertEqual(expanded,baseline)
                self.assertEqual(cache.encoded(expanded),cache.encoded(baseline))
                self.assertEqual(fit.call_count,1)
                load.assert_called_once_with(database,13)


if __name__ == '__main__':
    unittest.main()
