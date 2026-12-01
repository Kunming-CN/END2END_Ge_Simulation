"""Numerical stopping, final-Jacobian covariance and native-ID reuse checks."""
from collections import Counter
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


if __name__=='__main__':unittest.main()
