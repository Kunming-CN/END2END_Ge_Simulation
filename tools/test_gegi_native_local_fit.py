"""Numerical stopping, final-Jacobian covariance and native-ID reuse checks."""
from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import gegi_native_local_fit as local
from test_gegi_native_forward_refinement import synthetic_response


class NativeLocalFitTests(unittest.TestCase):
    def setUp(self):
        self.cells=[(3,29),(10,23)]
        self.start=np.array([.13,-.1,1.,250.,-.15,.2,-1.,500.,-5.])
        self.target=self.start+np.array([.04,-.03,.05,5.,-.03,.02,-.04,-5.,.3])
        self.observed=local.F.predict(self.target,self.cells,synthetic_response)
        self.bounds=([-2.,-2.,-5.,.01]*2+[-40.],[2.,2.,5.,2000.]*2+[20.])

    def test_budget_exhaustion_is_stopped_even_after_a_decreasing_step(self):
        config=dict(local.DEFAULT_CONFIG,max_steps=1,scaled_gradient_inf_tol=1e-30,relative_chi2_tol=1e-30,scaled_step_tol=1e-30)
        result,_,_=local.solve_case(self.start,self.cells,self.observed,synthetic_response,self.bounds,config)
        self.assertEqual(result['optimization_status'],'stopped_max_steps')
        self.assertEqual(result['accepted_steps'],1)
        self.assertLess(result['iterations'][0]['native_chi2_after'],result['iterations'][0]['native_chi2_before'])

    def test_zero_step_budget_and_actual_zero_gradient_remain_distinct(self):
        observed=local.F.predict(self.start,self.cells,synthetic_response)
        stopped,_,_=local.solve_case(self.start,self.cells,observed,synthetic_response,self.bounds,dict(local.DEFAULT_CONFIG,max_steps=0))
        self.assertEqual(stopped['optimization_status'],'stopped_max_steps')
        with patch.object(local.F,'local_prefix',side_effect=AssertionError('Unnecessary trial')):
            converged,_,_=local.solve_case(self.start,self.cells,observed,synthetic_response,self.bounds,local.DEFAULT_CONFIG)
        self.assertEqual(converged['optimization_status'],'numerical_converged')
        self.assertEqual(converged['stop_reason'],'scaled_gradient_tolerance_met')

    def test_final_direct_covariance_preserves_physical_parameter_scaling(self):
        jac=np.array([[1.,2.],[2.,1.],[0.,1.]])
        result=local.covariance(jac,np.array([2.,3.]))
        np.testing.assert_allclose(result['matrix'],np.linalg.inv(jac.T@jac),rtol=1e-12,atol=1e-12)
        self.assertIsNone(local.covariance(np.ones((3,2)),np.array([2.,3.]))['matrix'])

    def test_old_cache_does_not_offset_new_store_ids_or_match_another_cell(self):
        class Fresh:
            def __init__(self):self.cache={};self.records=[]
            def __call__(self,position,cell,onset):
                key=(tuple(cell),tuple(position))
                if key not in self.cache:
                    self.records.append({'event_id':len(self.cache)});self.cache[key]=True
                return np.zeros((34,len(local.F.SAMPLE_NS)))
        wrapper=local.ReuseResponses.__new__(local.ReuseResponses);wrapper.fresh=Fresh()
        wrapper.old={((3,29),(1.,2.,3.)):{'pulse':object()}};wrapper.hits=Counter();wrapper.active_case='test';wrapper.new_assignments=[]
        with patch.object(local.F.pulse,'_sample_pulse',side_effect=lambda pulse,t:np.ones((34,len(t)))):
            wrapper([1.,2.,3.],[3,29],0.)
        self.assertEqual(len(wrapper.fresh.cache),0)
        wrapper([1.,2.,3.],[4,29],0.)
        self.assertEqual(wrapper.fresh.records,[{'event_id':0}])
        self.assertEqual(wrapper.new_assignments,[{'case_id':'test','new_event_id':0}])

    def test_compute_setting_has_no_artificial_upper_step_ceiling(self):
        self.assertEqual(local.checked_config(dict(local.DEFAULT_CONFIG,max_steps=100000))['max_steps'],100000)

    def test_saved_holdout_accepts_both_exact_center_bindings_and_rejects_mismatch(self):
        for portable in (False, True):
            with self.subTest(portable=portable), tempfile.TemporaryDirectory(dir=local.W.ROOT/'.local') as directory:
                root=Path(directory);source=root/'source';source.mkdir();center=root/'center.npz';grid=root/'direct.npz'
                manifest={'native_response_identity':{'test':'fixed'},'channels':[
                    {'id':1,'strip_center_mm':0.},{'id':2,'strip_center_mm':2.},
                    {'id':25,'strip_center_mm':4.}]}
                def save_manifest(path,value):
                    with path.open('wb') as stream:
                        np.savez(stream,manifest_utf8=np.frombuffer(json.dumps(value).encode(),dtype=np.uint8))
                save_manifest(center,manifest)
                bank={'kind':'gegi_direct_position_calibration_v1' if portable else 'legacy_direct',
                      'native_response_identity':manifest['native_response_identity']}
                if portable:bank['center_calibration']={'archive_sha256':local.W.sha(center)}
                else:bank['center_sha256']=local.W.sha(center)
                save_manifest(grid,bank)
                observed={'native_response_identity':manifest['native_response_identity'],'observations':[
                    {'observation_id':0,'status':'measured','measured_collectors':[{'slow_energy_keV':200.}]}]}
                local._write_new_gzip(source/'observations.json.gz',observed)
                with (source/'adc-windows.npz').open('xb') as stream:np.savez(stream,**{'0':np.zeros((34,29),dtype='<i4')})
                artifacts={name:local.W.sha(source/name) for name in ('observations.json.gz','adc-windows.npz')}
                local.W.write(source/'adc-complete.json',{'requested':1,'artifacts':artifacts})
                initial={'input_sha256':artifacts,'direct_grid':{'ref':grid.relative_to(local.W.ROOT).as_posix(),
                    'sha256':local.W.sha(grid)},'fits':[{'observation_id':0,'status':'fitted','alternatives':[
                        {'cells':[[2,25]],'positions_mm':[[2.,4.,0.]],'energies_keV':[200.],
                         'onset_relative_to_trigger_ns':-5.}]}]}
                local._write_new_gzip(source/'frozen-blind-fits.json.gz',initial)
                def request(output,*args,**kwargs):
                    path=output/'native-request.json';local.W.write(path,{'test':'no worker'});return path
                with patch.object(local.F.native.mixed,'native_request',side_effect=request):
                    result=local.prepare_saved(root/'fit',source,center,dict(local.DEFAULT_CONFIG))
                self.assertEqual((result['observations'],result['initial_modes'],result['native_started']),(1,1,False))
                # Rebind the test input so the admission check, not a stale file hash, rejects it.
                if portable:bank['center_calibration']['archive_sha256']='0'*64
                else:bank['center_sha256']='0'*64
                save_manifest(grid,bank);initial['direct_grid']['sha256']=local.W.sha(grid)
                with patch.object(local.F,'read_gzip',side_effect=[observed,initial]):
                    with self.assertRaisesRegex(local.W.ControlError,'calibration native identity differ'):
                        local.prepare_saved(root/'wrong',source,center,dict(local.DEFAULT_CONFIG))


class CandidateNativeSealTests(unittest.TestCase):
    def test_saved_holdout_keeps_missing_pairing_like_candidate_interface(self):
        from scipy.stats import chi2
        from test_gegi_native_manifest import mode
        with tempfile.TemporaryDirectory(dir=local.W.ROOT/'.local') as directory:
            root=Path(directory);source=root/'source';source.mkdir();output=root/'native';output.mkdir()
            for name in ('observations.json.gz','adc-windows.npz','frozen-blind-fits.json.gz'):
                (source/name).write_bytes(b'bound test input')
            row=mode(0);row['parameters']=[0.,0.,0.,200.,0.]
            missing=[[[2,21],[7,25]]]
            plan={'cases':[{'observation_id':27,'initial_mode_index':0}], 'source_initial_mode_count':1,
                'config':dict(local.DEFAULT_CONFIG),'source_sha256':{},
                'initial_mode_census':[{'observation_id':27,'initial_mode_count':1,'missing_hypotheses':missing}],
                'manifest_source':source.relative_to(local.W.ROOT).as_posix(),
                'canonical_fits_ref':(source/'direct-native-fits.json.gz').relative_to(local.W.ROOT).as_posix(),
                'canonical_seal_ref':(source/'direct-native-fits-COMPLETE.json').relative_to(local.W.ROOT).as_posix()}
            completed={'new_native_groups':0,'elapsed_seconds':0.,'worker_load_seconds':0.}
            local.W.write(output/'plan.json',plan);local.W.write(output/'RUN_COMPLETE.json',completed)
            receipt=local.seal_saved_modes(output,plan,completed,[row],chi2)
            fit=local.F.read_gzip(source/'direct-native-fits.json.gz')['fits'][0]
            self.assertEqual(fit['status'],'unknown_incomplete_topology_support')
            self.assertEqual(fit['missing_hypotheses'],missing)
            self.assertEqual((receipt['observations'],receipt['initial_modes']),(1,1))
            self.assertEqual(len(fit['alternatives']),1)

    def seal(self, *, unavailable=(1,), missing=None, omit=False):
        from scipy.stats import chi2
        from test_gegi_native_manifest import mode
        temp=tempfile.TemporaryDirectory(dir=local.W.ROOT/'.local');self.addCleanup(temp.cleanup)
        output=Path(temp.name);rows=[]
        for index in range(2):
            row=mode(index,offset=index*.1,unavailable=index in unavailable)
            row.update(observation_id=137,original_trigger_id=137,parameters=[0.,0.,0.,200.,0.])
            rows.append(row)
        plan={'original_trigger_id':137,'cases':[{'observation_id':137,'initial_mode_index':i} for i in range(2)],
            'source_initial_mode_count':2,'config':dict(local.DEFAULT_CONFIG),
            'initial_fit_state':{'status':'ambiguous','missing_hypotheses':missing or []}}
        completed={'new_native_groups':0,'elapsed_seconds':0.,'worker_load_seconds':0.}
        local.W.write(output/'plan.json',plan);local.W.write(output/'RUN_COMPLETE.json',completed)
        receipt=local.seal_candidate_modes(output,plan,completed,rows[:1] if omit else rows,chi2)
        return receipt,local.F.read_gzip(output/'native-local-fits.json.gz')

    def test_selected_original_id_and_unavailable_mode_survive_sealing(self):
        receipt,payload=self.seal()
        fit=payload['fits'][0]
        self.assertEqual(receipt['original_trigger_id'],137)
        self.assertEqual(fit['original_trigger_id'],137)
        self.assertEqual(fit['status'],'unknown_incomplete_support')
        self.assertEqual(fit['unavailable_initial_mode_indices'],[1])
        self.assertEqual(len(payload['mode_fits']),2)
        self.assertEqual(receipt['unavailable_mode_count'],1)
        self.assertEqual(fit['optimization_status'],'stopped_max_steps')

    def test_all_unavailable_modes_and_missing_topologies_are_not_promoted(self):
        receipt,payload=self.seal(unavailable=(0,1))
        self.assertEqual(receipt['unavailable_mode_count'],2)
        self.assertEqual(payload['fits'][0]['alternatives'],[])
        self.assertEqual(payload['fits'][0]['status'],'unknown_native_response')
        _,payload=self.seal(unavailable=(),missing=[{'cells':[[5,29]],'reason':'no_training_grid'}])
        self.assertEqual(payload['fits'][0]['status'],'unknown_incomplete_topology_support')
        self.assertEqual(len(payload['fits'][0]['missing_hypotheses']),1)

    def test_partial_mode_processing_cannot_be_sealed(self):
        with self.assertRaisesRegex(local.W.ControlError,'Every original candidate mode'):
            self.seal(omit=True)


if __name__=='__main__':unittest.main()
