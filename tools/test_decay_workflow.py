"""Source registry/model/eligibility contracts using public inputs only."""
import copy, unittest
import decay_workflow as D
import scenario_workflow as W
class SourceCoreTests(unittest.TestCase):
    def test_registry_legacy_and_generic_identity_are_distinct(self):
        allp=D.presets();self.assertEqual(len(allp),5)
        self.assertFalse(D.is_source(W.CS));self.assertFalse(D.is_source(W.GAMMA));self.assertFalse(D.is_source('unknown'))
        for p in allp:
            if p['adapter']==D.ADAPTER:self.assertTrue(D.is_source(p['id']))
    def test_anchor_supported_pose_matches_original(self):
        a=D.anchors();original=W.read(W.ROOT/'transport/cryostat_nominal.json')
        self.assertEqual(a['coordinate_transform'],original['coordinate_transform'])
        self.assertEqual(a['capsule']['axis_global'],[0,1,0]);self.assertEqual(a['source_pose']['position_global_mm'],[0,37.073,.290])
    def test_all_five_detector_contracts_retain_signed_bias_and_originals(self):
        for model,signed in [('AK02',500),('SAP22',700),('GeRC02',240),('KMRC01_candidate',-370),(W.SAP18,-380)]:
            with self.subTest(model=model):
                c=D.model_contract(model,'.local/runs/unit/transport/effective-model/GeRC02.yaml' if model=='GeRC02' else None)
                self.assertEqual(c['model_id'],model);self.assertEqual(c['stored_temperature_K'],78)
                self.assertEqual(c['runtime_temperature_K'],77);self.assertEqual(c['contact_potentials_V'],{'1':0,'2':signed})
                self.assertEqual(D.operating(model)['wiring_factor'],1 if signed>0 else -1)
                if model==W.SAP18:self.assertIn('identity unresolved',c['qualification'])
    def test_policy_cannot_be_rehashed_to_change_science(self):
        p=D.preset('am241_point_decay_v1')
        mutations=[('nuclear_policy',dict(D.POLICY,ground_secondary_lifetime_cap_ns=-1)),('generator','GPS_gamma'),
            ('pdg',22),('position_global_mm',[0,42.073,.290]),('kinetic_energy_keV',662),('allowed_light_nuclear_pdgs',[])]
        for key,value in mutations:
            c=copy.deepcopy(p);c[key]=value
            with self.subTest(key=key),self.assertRaises(W.ControlError):D.validate_source(c)
    def test_co60_threshold_counts_and_event_identity(self):
        p=D.preset('co60_point_decay_v1');cap=D.capability(p);a=cap['acceptance']
        self.assertEqual(a['accepted_groups'],8);self.assertEqual(a['readout_rejected'],1)
        self.assertEqual(a['readout_rejection_reasons'],{'below_threshold':1})
        proof=W.read(W.ROOT/a['threshold_evidence_ref']);record=proof['threshold_rejections'][0]
        self.assertEqual((record['event_id'],record['group_id']),(475,0))
        self.assertIsNone(record['reconstructed_energy_keV']);self.assertLess(record['final_induced_keV'],0)
        self.assertEqual(proof['primary_count'],500);self.assertEqual(proof['zero_deposit_primaries'],491)
        self.assertEqual(proof['groups'],proof['accepted_groups']+proof['readout_rejected'])
        for source in ('am241_point_decay_v1','ba133_point_decay_v1'):
            self.assertEqual(D.capability(D.preset(source))['acceptance']['readout_rejected'],0)

if __name__=='__main__':unittest.main()
