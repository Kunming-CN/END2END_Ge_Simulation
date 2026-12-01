"""All-mode likelihood merging and known unavailable-point bookkeeping."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import gegi_native_local_fit as L


def mode(index,*,offset=0.,cost=100.,unavailable=False,cells=None):
    cells=cells or [[3,29]];n=len(cells);point=[v for _ in cells for v in (offset,0.,0.,200.)]+[0.]
    alternative={'cells':cells,'parameters':point,'positions_mm':[[offset,0.,0.]]*n,'energies_keV':[200.]*n,
        'objective_chi2':cost,'model_compatible':True,'joint_covariance':np.eye(len(point)).tolist()}
    return {'observation_id':27,'initial_mode_index':index,'original_status':'unknown_model_incompatible',
        'status':'unknown_native_response' if unavailable else 'fitted','alternatives':[] if unavailable else [alternative],
        'initial_alternative':{'initial_mode_index':index},'source_adc_identity':{'file_binding':{'ref':'ADC','sha256':'a'*64}},
        'optimization_status':'stopped_native_unavailable' if unavailable else 'stopped_max_steps','stop_reason':'test',
        'mode_cluster_scales':[v for _ in cells for v in (2.,2.,5.,400.)]+[20.]}


class NativeModeManifestTests(unittest.TestCase):
    def test_same_frozen_normalized_distance_rule_keeps_all_origins(self):
        rows=[mode(0),mode(1,offset=.001),mode(2,offset=.003)]
        result=L.merge_observation_modes(rows,100.)
        self.assertEqual(len(result['alternatives']),2)
        self.assertEqual(result['alternatives'][0]['merged_initial_mode_indices'],[0,1])
        self.assertEqual(result['initial_mode_count'],3);self.assertEqual(len(result['mode_outcomes']),3)

    def test_same_cells_and_same_site_order_are_required_for_clustering(self):
        rows=[mode(0,cells=[[3,29],[4,29]]),mode(1,cells=[[4,29],[3,29]])]
        self.assertEqual(len(L.merge_observation_modes(rows,100.)['alternatives']),2)

    def test_likelihood_cut_and_weights_do_not_delete_excluded_initial_mode(self):
        rows=[mode(0),mode(1,offset=.1,cost=104.),mode(2,offset=.2,cost=130.)]
        result=L.merge_observation_modes(rows,10.)
        self.assertEqual(len(result['alternatives']),2);self.assertEqual(len(result['mode_outcomes']),3)
        self.assertFalse(result['mode_clusters'][2]['retained'])
        self.assertAlmostEqual(result['alternatives'][1]['weight']/result['alternatives'][0]['weight'],np.exp(-2.))

    def test_unavailable_mode_does_not_become_zero_unknown_support(self):
        result=L.merge_observation_modes([mode(0),mode(1,unavailable=True)],10.)
        self.assertEqual(result['status'],'unknown_incomplete_support')
        self.assertEqual(result['unavailable_initial_mode_indices'],[1]);self.assertEqual(len(result['alternatives']),1)
        self.assertEqual(result['mode_coverage_status'],'incomplete_native_support')

    def test_known_native_failure_consumes_its_ID_and_is_not_recomputed(self):
        class Store:
            def has(self,*args):return False
            def read(self,*args,**kwargs):return {},{}
        class Worker:
            def __init__(self):self.groups=[]
            def process_group(self,group,store):self.groups.append(group);return {}
        class Monitor:
            def sample(self):pass
        with tempfile.TemporaryDirectory(dir=L.W.ROOT/'.local') as root:
            worker=Worker();fresh=L.F.NativeResponse(worker,Store(),[],Path(root),Monitor())
            with patch.object(L.F.native.center,'qualify_cell',side_effect=[False,True]), \
                 patch.object(L.F.pulse,'prepare_native',return_value=object()), \
                 patch.object(L.F.pulse,'_sample_pulse',side_effect=lambda pulse,t:np.ones((34,len(t)))):
                with self.assertRaises(L.F.NativePointUnavailable):fresh([0.,0.,0.],[3,29],0.)
                fresh([.1,0.,0.],[3,29],0.)
                with self.assertRaises(L.F.NativePointUnavailable):fresh([0.,0.,0.],[3,29],0.)
            self.assertEqual([g['event_id'] for g in worker.groups],[0,1])
            self.assertEqual([r['qualified'] for r in fresh.records],[False,True])
            self.assertEqual(len(fresh.unavailable),1)


if __name__=='__main__':unittest.main()
