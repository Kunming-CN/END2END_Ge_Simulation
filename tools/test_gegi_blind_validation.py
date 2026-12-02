"""Scientific identity checks for the predeclared frozen-algorithm controls."""
import unittest
import copy
import gzip
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import gegi_blind_native as native
import gegi_blind_validation as validation


class FrozenValidationTests(unittest.TestCase):
    def test_explicit_fresh_position_input_preserves_eight_cell_ids_and_excludes_old_nodes(self):
        points=validation.recipe()
        for point in points:point['coordinates']=[point['coordinates'][0]+.0123,point['coordinates'][1]+.004,point['coordinates'][2]+.01]
        self.assertEqual(validation.checked_positions({'points':points}),points)
        for xyz in (list(validation.POINTS[0]),[0.,0.,0.]):
            bad=copy.deepcopy(points);bad[0]['coordinates']=xyz
            with self.assertRaises(validation.W.ControlError):validation.checked_positions({'points':bad})

    def test_blinded_fit_does_not_open_the_generation_plan(self):
        with tempfile.TemporaryDirectory(dir=validation.W.ROOT/'.local') as directory:
            root=Path(directory);calibration=root/'calibration';calibration.mkdir();grid=root/'grid.npz';grid.write_bytes(b'fixed grid binding')
            observation={'kind':'test','observations':[{'observation_id':0,'status':'measured','measured_collectors':[]}],
                'native_response_identity':{'test':'fixed'},'frozen_algorithm_sha256':validation.W.sha(Path(validation.__file__).with_name('gegi_blind_position.py')),
                'generation_plan_sha256':'a'*64,'calibration_root':calibration.relative_to(validation.W.ROOT).as_posix(),
                'direct_grid':{'ref':grid.relative_to(validation.W.ROOT).as_posix(),'sha256':validation.W.sha(grid)}}
            with gzip.open(root/'observations.json.gz','wt') as stream:json.dump(observation,stream)
            with (root/'adc-windows.npz').open('wb') as stream:np.savez_compressed(stream,**{'0':np.zeros((34,29),dtype='<i4')})
            validation.W.write(root/'adc-complete.json',{'generation_plan_sha256':'a'*64,
                'artifacts':{ref:validation.W.sha(root/ref) for ref in ('observations.json.gz','adc-windows.npz')}})
            class Monitor:
                data={}
                def __init__(self,path):pass
                def __enter__(self):return self
                def __exit__(self,*args):pass
            def write_gzip(path,value):
                with gzip.open(path,'wt') as stream:json.dump(value,stream)
            fake=SimpleNamespace(read_gzip=lambda path:json.load(gzip.open(path,'rt')),write_gzip=write_gzip,Monitor=Monitor,
                load_bank=lambda *args:({'native_response_identity':{'test':'fixed'}},{}),
                fit_observation=lambda *args:{'status':'unknown_measured_topology','alternatives':[]},digital=SimpleNamespace(_LSB_V=1.),KIND='test')
            with patch.dict(sys.modules,{'gegi_blind_position':fake}),patch.object(validation,'checked',side_effect=AssertionError('Truth plan must not be opened')):
                result=validation.fit(root,calibration)
            self.assertEqual(result['status_counts'],{'unknown_measured_topology':1})
            self.assertFalse((root/'plan.json').exists())

    def test_positions_are_new_and_off_the_entire_frozen_training_grid(self):
        points=validation.recipe();self.assertEqual(len(points),8)
        self.assertEqual(len({(tuple(p['cell']),tuple(p['coordinates'])) for p in points}),8)
        for point in points:
            x,y,z=point['coordinates']
            self.assertNotIn(tuple(point['coordinates']),native.CONTROL_POINTS)
            self.assertTrue(all(abs(x-node)>1e-12 and abs(y-node)>1e-12 for node in (-.4,-.2,0.,.2,.4)))
            self.assertGreater(x,-.4);self.assertLess(x,.4);self.assertGreater(y,-.4);self.assertLess(y,.4)
            self.assertGreater(z,-5.);self.assertLess(z,5.);self.assertNotEqual(z,round(z))

    def test_original_ids_and_single_ordinary_shared_census_are_predeclared(self):
        cases=validation.cases();self.assertEqual(len(cases),14)
        self.assertEqual({s['point_index'] for case in cases for s in case['sites']},set(range(8)))
        counts={label:sum(case['case_class']==label for case in cases) for label in ('single','ordinary_two_site','shared_x','shared_y')}
        self.assertEqual(counts,{'single':8,'ordinary_two_site':2,'shared_x':2,'shared_y':2})
        self.assertTrue(all(s['energy_keV']>0 for case in cases for s in case['sites']))
        self.assertTrue(all(case['sites'][0]['energy_keV']!=case['sites'][1]['energy_keV'] for case in cases if len(case['sites'])==2))


if __name__=='__main__':unittest.main()
