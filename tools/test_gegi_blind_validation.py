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
    def declared_six_cell_spec(self,root):
        center=root/'center.npz';center.write_bytes(b'center binding')
        grid=root/'direct.npz';grid.write_bytes(b'direct binding')
        cells=[[2,25],[3,25],[7,21],[10,21],[14,23],[15,23]]
        points=[{'role':'holdout','cell':cell,'coordinates':[.123,-.217,1.37+i/10]} for i,cell in enumerate(cells)]
        cases=[{'case_class':'single','sites':[{'point_index':i,'energy_keV':280.+25*i}]} for i in range(6)]
        for label,indices in [('ordinary_two_site',(0,2)),('shared_y',(0,1)),('shared_y',(2,3)),('shared_y',(4,5))]:
            cases.append({'case_class':label,'sites':[{'point_index':i,'energy_keV':energy} for i,energy in zip(indices,(190.,370.),strict=True)]})
        spec={'kind':'gegi_fresh_independent_position_spec_v1','cells':cells,'points':points,'physical_cases':cases,
              'frozen_banks':{p.relative_to(validation.W.ROOT).as_posix():validation.W.sha(p) for p in (center,grid)},
              'frozen_source_sha256':{'tools/gegi_blind_position.py':validation.W.sha(Path(validation.__file__).with_name('gegi_blind_position.py'))},
              'ADC_phases_ns':[3.7,11.9],'ADC_onset_ns':173.7,'ADC_noise_seed_base':202612038000}
        return spec,center,grid

    def prepare_six_cell_fixture(self,root,spec,center,grid):
        import gegi_direct_position_calibration as direct
        spec_path=root/'positions.json';spec_path.write_text(json.dumps(spec),encoding='utf-8')
        def request(output,count,**kwargs):
            self.assertEqual(count,6);self.assertEqual(kwargs,{'response_mode':'native_signals_only_v1','drift_cap_ns':1000.,'corrected_native':True})
            path=output/'native-request.json';path.write_text('{}',encoding='utf-8');return path
        with patch.object(direct,'load',return_value=({'native_response_identity':{'test':'fixed'}},{},{'cells':[[2,25],[3,25],[7,21],[10,21],[14,23],[15,23]]})) as loader,\
             patch.object(native.mixed,'native_request',side_effect=request):
            result=validation.prepare(root/'controls',positions_json=spec_path,center_calibration=center,direct_grid=grid)
        loader.assert_called_once_with(center,grid)
        return result,validation.W.read(root/'controls/plan.json')

    def test_explicit_portable_banks_preserve_six_points_ten_cases_twenty_observations(self):
        with tempfile.TemporaryDirectory(dir=validation.W.ROOT/'.local') as directory:
            root=Path(directory);spec,center,grid=self.declared_six_cell_spec(root)
            before={p:(validation.W.sha(p),p.stat().st_mtime_ns) for p in (center,grid)}
            result,plan=self.prepare_six_cell_fixture(root,spec,center,grid)
            self.assertEqual((result['independent_positions'],result['physical_cases'],result['ADC_observations']),(6,10,20))
            self.assertEqual(plan['points'],spec['points']);self.assertEqual(plan['cases'],spec['physical_cases'])
            self.assertEqual(plan['phases_ns'],spec['ADC_phases_ns']);self.assertEqual(plan['noise_seed_base'],spec['ADC_noise_seed_base'])
            self.assertEqual(plan['supported_cells'],spec['cells']);self.assertEqual(plan['calibration_loader'],'portable_direct_v1')
            self.assertEqual(plan['support_domain'],{'xy_pitch':[-.4,.4],'depth_mm':[-5.,5.]})
            self.assertNotIn('development_fit_sha256',plan)
            self.assertIn('gegi_direct_position_calibration.py',plan['source_sha256'])
            self.assertEqual(before,{p:(validation.W.sha(p),p.stat().st_mtime_ns) for p in (center,grid)})

    def test_explicit_spec_rejects_changed_bank_source_and_unsupported_cell_before_request(self):
        for changed in ('bank','source','cell'):
            with self.subTest(changed=changed),tempfile.TemporaryDirectory(dir=validation.W.ROOT/'.local') as directory:
                root=Path(directory);spec,center,grid=self.declared_six_cell_spec(root)
                if changed=='bank':spec['frozen_banks'][grid.relative_to(validation.W.ROOT).as_posix()]='0'*64
                elif changed=='source':spec['frozen_source_sha256']['tools/gegi_blind_position.py']='0'*64
                else:spec['cells'][0]=[1,18];spec['points'][0]['cell']=[1,18]
                with self.assertRaises(validation.W.ControlError):self.prepare_six_cell_fixture(root,spec,center,grid)
                self.assertFalse((root/'controls/native-request.json').exists())

    def test_declared_cases_reject_changed_original_point_energy_and_topology(self):
        with tempfile.TemporaryDirectory(dir=validation.W.ROOT/'.local') as directory:
            spec,_,_=self.declared_six_cell_spec(Path(directory))
            self.assertEqual(validation.checked_cases(spec,spec['points']),spec['physical_cases'])
            for change in ('point','energy','topology'):
                bad=copy.deepcopy(spec)
                if change=='point':bad['physical_cases'][0]['sites'][0]['point_index']=6
                elif change=='energy':bad['physical_cases'][0]['sites'][0]['energy_keV']=0.
                else:bad['physical_cases'][-1]['case_class']='ordinary_two_site'
                with self.subTest(change=change),self.assertRaises(validation.W.ControlError):validation.checked_cases(bad,bad['points'])

    def test_portable_blind_fit_uses_only_adc_and_bound_archives_retaining_unknown(self):
        import gegi_direct_position_calibration as direct
        with tempfile.TemporaryDirectory(dir=validation.W.ROOT/'.local') as directory:
            root=Path(directory);spec,center,grid=self.declared_six_cell_spec(root)
            observed={'observations':[{'observation_id':3,'status':'unknown_native_response'},
                                      {'observation_id':17,'status':'measured','measured_collectors':[]}],
                'native_response_identity':{'test':'fixed'},'calibration_loader':'portable_direct_v1',
                'center_calibration':{'ref':center.relative_to(validation.W.ROOT).as_posix(),'sha256':validation.W.sha(center)},
                'direct_grid':{'ref':grid.relative_to(validation.W.ROOT).as_posix(),'sha256':validation.W.sha(grid)},
                'calibration_root':root.relative_to(validation.W.ROOT).as_posix(),'generation_plan_sha256':'a'*64,
                'frozen_algorithm_sha256':validation.W.sha(Path(validation.__file__).with_name('gegi_blind_position.py')),
                'supported_cells':spec['cells'],'support_domain':{'xy_pitch':[-.4,.4],'depth_mm':[-5.,5.]}}
            with gzip.open(root/'observations.json.gz','wt') as stream:json.dump(observed,stream)
            with (root/'adc-windows.npz').open('wb') as stream:np.savez_compressed(stream,**{'17':np.zeros((34,29),dtype='<i4')})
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
                fit_observation=lambda *args:{'status':'unknown_incomplete_topology_support','alternatives':[]},
                load_bank=lambda *args:(_ for _ in ()).throw(AssertionError('Legacy calibration must not be used')),
                digital=SimpleNamespace(_LSB_V=1.),KIND='test')
            with patch.dict(sys.modules,{'gegi_blind_position':fake}),\
                 patch.object(direct,'load',return_value=({'native_response_identity':{'test':'fixed'}},{},{})) as loader,\
                 patch.object(validation,'checked',side_effect=AssertionError('Truth plan must not be opened')):
                result=validation.fit(root,root)
            loader.assert_called_once_with(center,grid)
            self.assertEqual(result['status_counts'],{'unknown_native_response':1,'unknown_incomplete_topology_support':1})
            fits=json.load(gzip.open(root/'frozen-blind-fits.json.gz','rt'))
            self.assertEqual([row['observation_id'] for row in fits['fits']],[3,17])
            self.assertEqual(fits['center_calibration'],observed['center_calibration'])
            self.assertFalse((root/'plan.json').exists());self.assertFalse((root/'truth-score-only.json').exists())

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
