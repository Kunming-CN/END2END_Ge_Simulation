"""Pure numerical prefix checks; these tests never launch a native worker."""
import unittest
import numpy as np
import gegi_native_forward_refinement as F


def synthetic_response(position,cell,onset):
    time=np.maximum(F.SAMPLE_NS-onset,0.);active=F.SAMPLE_NS>=onset
    result=np.zeros((34,len(time)));offset=0 if tuple(cell)==(3,29) else 10
    x,y,z=position
    result[offset]=(1.-np.exp(-time/55.))*np.exp(-time/50000.)*1e-5*active
    result[offset+1]=x*(1.-np.exp(-time/20.))*np.exp(-time/90.)*3e-6*active
    result[offset+2]=y*(1.-np.exp(-time/35.))*np.exp(-time/130.)*3e-6*active
    result[offset+3]=z*(1.-np.exp(-time/80.))*np.exp(-time/170.)*3e-6*active
    return result


class DirectForwardPrefix(unittest.TestCase):
    def setUp(self):
        self.cells=[(3,29),(10,23)]
        self.start=np.array([.13,-.1,1.,250.,-.15,.2,-1.,500.,-5.])
        self.target=self.start+np.array([.04,-.03,.05,5.,-.03,.02,-.04,-5.,.3])
        self.observed=F.predict(self.target,self.cells,synthetic_response)
        self.bounds=([-2.,-2.,-5.,.01]*2+[-40.],[2.,2.,5.,2000.]*2+[20.])

    def test_free_xyz_energy_and_onset_step_decreases_the_same_ADC_objective(self):
        result=F.local_prefix(self.start,self.cells,self.observed,synthetic_response,self.bounds)
        self.assertEqual(result['status'],'native_step_decreased');self.assertEqual(result['local_rank'],9)
        self.assertLess(result['native_weighted_residual_rms'],result['initial_native_weighted_residual_rms']*.05)
        self.assertNotEqual(result['parameters'][3],self.start[3]);self.assertNotEqual(result['parameters'][-1],self.start[-1])

    def test_linear_energy_column_and_shared_onset_column_match_direct_differences(self):
        _,jac=F.linearize(self.start,self.cells,self.observed,synthetic_response)
        for index,delta in ((3,.01),(7,.01),(8,.1)):
            plus=self.start.copy();minus=self.start.copy();plus[index]+=delta;minus[index]-=delta
            expected=F.project_tail((F.predict(plus,self.cells,synthetic_response)-F.predict(minus,self.cells,synthetic_response))/(2*delta))/F.SIGMA_V
            np.testing.assert_allclose(jac[:,index],expected.ravel(),atol=1e-9,rtol=1e-8)

    def test_rank_deficiency_and_outside_start_stay_explicit(self):
        def constant(position,cell,onset):return np.zeros_like(self.observed)
        result=F.local_prefix(self.start,self.cells,self.observed,constant,self.bounds)
        self.assertEqual(result['status'],'unknown_native_local_rank');self.assertEqual(result['parameters'],self.start.tolist())
        outside=self.start.copy();outside[0]=3.
        with self.assertRaises(ValueError):F.local_prefix(outside,self.cells,self.observed,synthetic_response,self.bounds)


if __name__=='__main__':unittest.main()
