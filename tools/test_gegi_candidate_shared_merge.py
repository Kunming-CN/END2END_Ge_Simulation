"""Merge saved topology views without changing the accepted ordinary result."""

from copy import deepcopy
import gzip
import json
import unittest

import gegi_candidate_shared_imaging as shared
import test_gegi_candidate_imaging as fixtures


class SharedSavedMergeTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.CandidateImagingTests('test_immutable_store_original_ids_counts_joins_and_ambiguous_orders')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.root = fixture.root
        self.baseline = fixture.run_analysis()
        # The newly computed companion legitimately has only one ordinary fit.
        # The merge must retain the previous full ordinary result, including the
        # second original ID and its two equally weighted ambiguous orders.
        self.companion = fixture.run_analysis(trigger_ids=[9])
        self.companion['shared_strip_plane'] = dict(
            kind=shared.KIND,scope='all_shared_strip_candidates',omitted_original_trigger_count=0,
            population=dict(shared_strip_candidates=2),fit_status_counts=dict(scored=1,missing_center_template=1),
            layers={'all':dict(mass=[[.25,.75],[0.,0.]],projected_mass=1.,unresolved_mass=1.)},
            triggers=[dict(original_trigger_id=101,fit_status='scored',projected_mass=1.,unresolved_mass=0.,
                           pairings=[dict(nominal_mass=1.,orders=[dict(order=[0,1],nominal_mass=.5),
                                                                 dict(order=[1,0],nominal_mass=.5)])]),
                      dict(original_trigger_id=103,fit_status='missing_center_template',projected_mass=0.,
                           unresolved_mass=1.,pairings=[])])
        self.baseline_file = self.root/'ordinary.json.gz'
        self.shared_file = self.root/'companion.json'
        self.baseline_file.write_bytes(gzip.compress(shared.W.encoded(self.baseline),mtime=0))
        self.shared_file.write_bytes(shared.W.encoded(self.companion))

    def test_complete_shared_merge_preserves_every_ordinary_layer_fit_weight_and_identity(self):
        inputs = {p:p.read_bytes() for p in (self.baseline_file,self.shared_file)}
        output = self.root/'combined.json.gz'
        receipt = shared.merge_saved(self.baseline_file,self.shared_file,output)
        combined = json.loads(gzip.decompress(output.read_bytes()))
        self.assertEqual(receipt['two_strip_candidates'],2)
        self.assertEqual(receipt['shared_strip_candidates'],2)
        self.assertEqual(receipt['output_sha256'],shared.W.sha(output))
        self.assertEqual(combined['shared_strip_plane'],self.companion['shared_strip_plane'])
        self.assertEqual([r['original_trigger_id'] for r in combined['triggers']],[9,12])
        self.assertEqual(combined['layers']['all']['projected_mass'],2.)
        self.assertNotEqual(self.companion['layers'],self.baseline['layers'])
        provenance = combined.pop('shared_strip_provenance')
        self.assertEqual(provenance['two_strip_document_sha256'],shared.W.sha(self.baseline_file))
        self.assertEqual(provenance['shared_document_sha256'],shared.W.sha(self.shared_file))
        self.assertEqual(provenance['shared_source_sha256'],self.companion['candidate_analysis']['source_sha256'])
        combined.pop('shared_strip_plane')
        self.assertTrue(combined['candidate_analysis'].pop('include_shared_strip'))
        # Exact serialization checks all original values, including retained
        # unknowns, half-weights, fit arrays, layer cells and provenance fields.
        self.assertEqual(shared.W.encoded(combined),shared.W.encoded(self.baseline))
        self.assertEqual(inputs,{p:p.read_bytes() for p in inputs})

    def test_changed_input_identity_or_overlapping_original_ids_cannot_write_a_merge(self):
        baseline_bytes = self.baseline_file.read_bytes()
        for name in ('acquisition','candidate_store','calibration','overlap'):
            with self.subTest(mismatch=name):
                altered = deepcopy(self.companion)
                if name=='overlap':
                    altered['shared_strip_plane']['triggers'][0]['original_trigger_id']=9
                    message='distinct original identities'
                else:
                    digest = altered['input_sha256'][name]
                    altered['input_sha256'][name]=('0' if digest[0]!='0' else '1')+digest[1:]
                    message='same acquisition, calibration and plane model'
                self.shared_file.write_bytes(shared.W.encoded(altered))
                companion_bytes = self.shared_file.read_bytes()
                output = self.root/(name+'.json.gz')
                with self.assertRaisesRegex(shared.W.ControlError,message):
                    shared.merge_saved(self.baseline_file,self.shared_file,output)
                self.assertFalse(output.exists())
                self.assertEqual(self.baseline_file.read_bytes(),baseline_bytes)
                self.assertEqual(self.shared_file.read_bytes(),companion_bytes)


if __name__ == '__main__':
    unittest.main()
