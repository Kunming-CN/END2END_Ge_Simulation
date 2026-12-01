"""Exact disjoint-bank merge; synthetic templates only, no native worker."""
import copy
from pathlib import Path
import tempfile
import unittest

import numpy as np

import gegi_merge_center_calibration as M
from test_gegi_streaming_acquisition import GEOMETRY
from gegi_joint_two_site import Template


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='center-merge-',dir=M.W.ROOT/'.local')
        self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.identity={'model_sha256':'a'*64,'field_cache_sha256':'b'*64,'field_precision_bits':32,
            'digital_profile_sha256':M.calibration.digital.PROFILE_SHA256,
            'digital_timing_sha256':M.calibration.digital.TIMING_SHA256}
        self.native={'kind':'gegi_native_response_identity_v1',**{k:self.identity[k] for k in M.calibration.FIELD_KEYS},
                     'drift_precision_bits':64,'analytic_semiconductor_boundary':True}

    def bank(self,name,cells,*,missing=(),native=None):
        centers={c['id']:c['strip_center_mm'] for c in GEOMETRY}
        templates={cell:Template(cell,tuple(centers[i] for i in cell),1.,
            np.full(M.calibration.TEMPLATE_SHAPE,float(cell[0]*100+cell[1]))) for cell in cells if cell not in missing}
        path=self.root/name
        M.calibration.save(path,identity=self.identity,channels=GEOMETRY,scales={'fast':1.,'centered_cfd':2.,'pair_cfd':3.},
            requested=cells,templates=templates,provenance={'scope':'synthetic software test'},
            native_response_identity=self.native if native is None else native)
        return path,templates

    def test_disjoint_merge_preserves_exact_templates_and_unknown_cells(self):
        first,a=self.bank('a.npz',[(3,29)])
        second,b=self.bank('b.npz',[(4,29),(10,23)],missing=((10,23),))
        hashes=[M.W.sha(path) for path in (first,second)]
        result=M.merge([first,second],self.root/'merged.npz')
        manifest,restored,_,_=M.calibration.load(self.root/'merged.npz')
        self.assertEqual(result['missing_cells'],[[10,23]])
        self.assertEqual(manifest['native_response_identity'],self.native)
        for cell,template in {**a,**b}.items():
            self.assertEqual(restored[cell].center_v_per_keV.tobytes(),template.center_v_per_keV.tobytes())
        self.assertEqual([M.W.sha(path) for path in (first,second)],hashes)

    def test_overlapping_cell_or_different_arithmetic_is_rejected(self):
        first,_=self.bank('a.npz',[(3,29)])
        duplicate,_=self.bank('duplicate.npz',[(3,29)])
        wrong=copy.deepcopy(self.native);wrong['drift_precision_bits']=32
        changed,_=self.bank('changed.npz',[(4,29)],native=wrong)
        for other,message in ((duplicate,'overlap'),(changed,'differ in native')):
            output=self.root/'refused.npz'
            with self.assertRaisesRegex(M.W.ControlError,message):M.merge([first,other],output)
            self.assertFalse(output.exists())


if __name__=='__main__':unittest.main()
