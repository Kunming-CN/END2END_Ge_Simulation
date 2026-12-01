"""Software-only tests for selected-pixel native calibration preparation/export."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import gegi_native_center_calibration as C
import gegi_joint_calibration as calibration
from gegi_joint_two_site import DEPTH_MM, Template
from test_gegi_streaming_acquisition import GEOMETRY


class CenterCalibration(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='native-center-test-',dir=C.W.ROOT/'.local')
        self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.identity={'model_sha256':'a'*64,'field_cache_sha256':'b'*64,'field_precision_bits':32,
            'digital_profile_sha256':C.digital.PROFILE_SHA256,'digital_timing_sha256':C.digital.TIMING_SHA256}
        self.cells=[(3,29),(4,29),(10,23),(10,25)]
        centers={c['id']:c['strip_center_mm'] for c in GEOMETRY}
        self.templates={cell:Template(cell,tuple(centers[i] for i in cell),1.,np.zeros(calibration.TEMPLATE_SHAPE))
                        for cell in self.cells}
        self.scale_source=self.root/'source.npz'
        calibration.save(self.scale_source,identity=self.identity,channels=GEOMETRY,
            scales={'fast':1.,'centered_cfd':2.,'pair_cfd':3.},requested=self.cells,templates=self.templates,
            provenance={'scope':'synthetic software test'})

    def test_prepare_selects_exact_44_independent_positions_without_loading_fields(self):
        cache={'ref':'unused','sha256':'b'*64,'model_sha256':C.mixed.workflow.MODEL_SHA}
        with patch.object(C.mixed,'field_cache',return_value=cache),patch.object(C.response,'ResidentWorker') as worker:
            plan=C.prepare(self.root/'prepared',self.cells,scales_from=self.scale_source)
            worker.assert_not_called()
        request=C.W.read(self.root/'prepared/native-request.json')
        self.assertEqual(request['selection']['primary_count'],44)
        self.assertEqual(request['numerics']['cached_drift_precision_bits'],64)
        self.assertTrue(request['numerics']['analytic_semiconductor_boundary'])
        points=list(C.injection_groups(plan,GEOMETRY))
        self.assertEqual(len(points),44)
        self.assertEqual([group['event_id'] for _,_,group in points],list(range(44)))
        self.assertEqual({cell for cell,_,_ in points},set(self.cells))
        self.assertEqual({depth for _,depth,_ in points},set(DEPTH_MM))
        for cell,depth,group in points:
            self.assertEqual(group['steps'][0]['position_mm'],[GEOMETRY[cell[0]-1]['strip_center_mm'],
                GEOMETRY[cell[1]-1]['strip_center_mm'],depth])
            self.assertEqual(group['steps'][0]['energy_keV'],500.)
        self.assertEqual(plan['feature_scale_source']['sha256'],C.W.sha(self.scale_source))

    def test_only_fully_collected_intended_cells_are_qualified(self):
        cell=(3,29)
        endpoints=[{'species':'hole','contact_ids':[3],'status':'contact','step_limit_reached':False},
                   {'species':'electron','contact_ids':[29],'status':'contact','step_limit_reached':False}]
        event={'status':'completed','steps':[{'endpoints':endpoints}]}
        native={3:{'signed_induced_keV':[0.,500.]},29:{'signed_induced_keV':[0.,-500.]}}
        self.assertTrue(C.qualify_cell(event,native,cell))
        for mutate in (lambda x:x['steps'][0]['endpoints'][0].update(contact_ids=[4]),
                       lambda x:x['steps'][0]['endpoints'][0].update(step_limit_reached=True),
                       lambda x:x.update(status='native_failed')):
            altered=copy.deepcopy(event);mutate(altered)
            self.assertFalse(C.qualify_cell(altered,native,cell))

    def test_portable_archive_retains_native_identity_and_explicit_coverage(self):
        cache={'ref':'unused','sha256':'b'*64,'model_sha256':C.mixed.workflow.MODEL_SHA}
        with patch.object(C.mixed,'field_cache',return_value=cache):
            C.prepare(self.root/'prepared',self.cells,scales_from=self.scale_source)
        request=C.W.read(self.root/'prepared/native-request.json')
        native_identity=C.admission.native_response_identity(request,field_precision_bits=32)
        identity={**self.identity,**{key:native_identity[key] for key in calibration.FIELD_KEYS}}
        destination=self.root/'new.npz'
        calibration.save(destination,identity=identity,channels=GEOMETRY,
            scales={'fast':1.,'centered_cfd':2.,'pair_cfd':3.},requested=self.cells,
            templates={self.cells[0]:self.templates[self.cells[0]]},provenance={'scope':'synthetic test'},
            native_response_identity=native_identity)
        manifest,templates,_,_=calibration.load(destination)
        self.assertEqual(manifest['native_response_identity'],native_identity)
        self.assertEqual(len(templates),1)
        self.assertEqual(manifest['missing_cells'],[list(cell) for cell in self.cells[1:]])
        self.assertEqual(C.admission.admit_center_native(request,manifest,field_precision_bits=32),native_identity)

    def test_collect_and_export_keep_all34_and_resume_without_new_native_work(self):
        cache={'ref':'unused','sha256':'b'*64,'model_sha256':C.mixed.workflow.MODEL_SHA}
        output=self.root/'prepared'
        with patch.object(C.mixed,'field_cache',return_value=cache):
            plan=C.prepare(output,self.cells,scales_from=self.scale_source,holdout_depth_mm=(-2.5,2.5))
        request=C.W.read(output/'native-request.json')
        native_identity=C.admission.native_response_identity(request,field_precision_bits=32)
        cells={group['event_id']:cell for cell,_,group in C.injection_groups(plan,GEOMETRY)}
        calls=[]
        class Worker:
            def __init__(self,*args):pass
            def close(self):pass
            def start(self):
                return {'request_sha256':plan['native_request_sha256'],'new_field_solve':False,
                    'field_cache_sha256':'b'*64,'fields':{'precision_bits':32,'drift_precision_bits':64},
                    'native_boundary_policy':{'analytic_semiconductor_boundary':True},
                    'source_code_sha256':native_identity['source_sha256'],'channels':GEOMETRY}
            def process_group(self,group,store):
                event_id=group['event_id'];calls.append(event_id);cell=cells[event_id]
                native={cid:{'time_ns':[0.,1.,2.],
                    'signed_induced_keV':[0.,250.,500.] if cid==cell[0] else
                        [0.,-250.,-500.] if cid==cell[1] else [0.,1.,0.]} for cid in range(1,35)}
                event={'event_id':event_id,'status':'completed','response_mode':C.storage.NATIVE_SIGNAL_ONLY,
                    'readout_status':'shared_readout_pending','readout_summary':None,
                    'steps':[{'endpoints':[{'species':species,'contact_ids':[cid],'status':'contact','step_limit_reached':False}
                              for species,cid in zip(('hole','electron'),cell)]}],
                    'channels':[{'contact_id':cid,'wiring_factor':1 if cid<=17 else -1,
                        'final_induced_keV':raw['signed_induced_keV'][-1],
                        'final_wired_induced_keV':raw['signed_induced_keV'][-1]*(1 if cid<=17 else -1)} for cid,raw in native.items()]}
                store.append(event_id,0,event,native,C.storage.sha(C.storage.encoded(group)))
                return event
        with patch.object(C.response,'ResidentWorker',Worker):
            collected=C.collect(output)
        self.assertEqual(collected['counts'],{'injections':52,'qualified':52})
        self.assertEqual(request['selection']['primary_count'],52)
        raw_hash=C.W.sha(output/'native.sqlite')
        with patch.object(C.response,'ResidentWorker',side_effect=AssertionError('Native work repeated')):
            self.assertEqual(C.collect(output),collected)
            result=C.export(output)
            self.assertEqual(C.export(output),result)
        self.assertEqual(len(calls),52)
        self.assertEqual(C.W.sha(output/'native.sqlite'),raw_hash)
        self.assertEqual(result['missing_cells'],[])
        self.assertEqual(result['calibrated_cells'],[list(cell) for cell in self.cells])
        self.assertEqual(result['training_injections'],44)
        self.assertEqual(result['holdout_validation']['requested'],8)
        self.assertEqual(result['holdout_validation']['unknown'],8)
        self.assertIsNone(result['holdout_validation']['rms_error_mm'])
        self.assertEqual({r['role'] for r in result['holdout_validation']['records']},{'holdout'})
        manifest,templates,_,_=calibration.load(output/'gegi-center-calibration.npz')
        self.assertEqual(manifest['native_response_identity'],native_identity)
        self.assertTrue(all(template.center_v_per_keV.shape[1]==34 for template in templates.values()))

    def test_holdout_depth_fit_uses_waveform_without_target_coordinate(self):
        cell=self.cells[0];template=self.templates[cell]
        shape=calibration.TEMPLATE_SHAPE
        slopes=np.linspace(.01,.02,shape[1]*shape[2]).reshape(shape[1:])
        values=np.stack([.2+z*slopes for z in DEPTH_MM])
        template=Template(template.cell,template.origin_mm,template.pitch_mm,values)
        result=C.fit_depth(template,.2-2.5*slopes)
        self.assertEqual(result['status'],'fitted')
        self.assertAlmostEqual(result['reconstructed_depth_mm'],-2.5,places=12)
        self.assertLess(result['waveform_rms_V_per_keV'],1e-15)
        self.assertEqual(len(result['interval_minima']),10)

    def test_control_depth_cannot_be_a_training_node(self):
        for depths in ((-5.,),(0.,),(6.,),(float('nan'),)):
            with self.subTest(depths=depths),self.assertRaisesRegex(C.W.ControlError,'differ from its training nodes'):
                C.prepare(self.root/'invalid',self.cells,scales_from=self.scale_source,holdout_depth_mm=depths)


if __name__=='__main__':unittest.main()
