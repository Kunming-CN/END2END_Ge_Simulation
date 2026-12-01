"""Targeted invariants for ADC-only supported-region position reconstruction."""
import unittest

import numpy as np

import gegi_blind_native as native
import gegi_blind_position as blind
import gegi_joint_two_site as joint


class BlindPositionTests(unittest.TestCase):
    def test_native_training_and_independent_holdouts_are_disjoint(self):
        points=native.recipe();training={(tuple(p['cell']),tuple(p['coordinates'])) for p in points if p['role']=='training'}
        holdout={(tuple(p['cell']),tuple(p['coordinates'])) for p in points if p['role']=='holdout'}
        self.assertEqual(len(training),144);self.assertEqual(len(holdout),8)
        self.assertFalse(training & holdout)
        self.assertTrue(all(x not in native.FRACTIONS and y not in native.FRACTIONS and z not in native.DEPTHS
                            for _,(x,y,z) in holdout))

    def test_measured_four_strips_retain_both_pairings_without_truth(self):
        collectors=[{'contact_id':i,'slow_energy_keV':e} for i,e in ((3,180.),(10,420.),(23,420.),(29,180.))]
        hypotheses=blind.measured_hypotheses(collectors)
        self.assertEqual({cells for cells,_ in hypotheses},{((3,23),(10,29)),((3,29),(10,23))})
        # Measured energy allocations are seeds, never imposed fit constants.
        self.assertTrue(all(np.all(seed>0) for _,seed in hypotheses))

    @staticmethod
    def template():
        t=joint.VOLTAGE_NS;center=np.zeros((len(joint.DEPTH_MM),34,len(t)))
        for i,z in enumerate(joint.DEPTH_MM):
            center[i,2]=1e-5*(1.-np.exp(-t/(55.+4.*z)))*np.exp(-t/50000.)
            center[i,28]=1e-5*(1.-np.exp(-t/(75.-4.*z)))*np.exp(-t/50000.)
        lateral=np.zeros((3,3,3,34,len(t)))
        transient=(1.-np.exp(-t/30.))*np.exp(-t/120.)*1e-5
        for i,x in enumerate(native.FRACTIONS):
            for j,y in enumerate(native.FRACTIONS):
                lateral[i,j,:,1]=x*transient
                lateral[i,j,:,27]=y*transient
        return joint.Template((3,29),(-1.,2.),5.,center,lateral)

    def test_position_energy_and_onset_are_fit_from_all34_adc_only(self):
        template=self.template();models=joint._interpolators([template],slice(None),(True,))
        x,y,z,energy,onset=.13,-.21,1.35,312.,-7.3
        center,lateral=models[0]
        volts=joint.shifted_samples(energy*(center([z])[0]+lateral((x,y,z))),onset)
        # Deliberately biased measured-energy seeds exercise free energy fitting.
        collectors=[{'contact_id':i,'slow_energy_keV':285.} for i in (3,29)]
        fit=blind.fit_observation(volts,collectors,{(3,29):template});best=fit['alternatives'][0]
        self.assertEqual(fit['status'],'fitted')
        np.testing.assert_allclose(best['positions_mm'][0],[-1.+5*x,2.+5*y,z],atol=1e-4)
        self.assertAlmostEqual(best['energies_keV'][0],energy,places=3)
        self.assertAlmostEqual(best['onset_relative_to_trigger_ns'],onset,places=4)
        self.assertEqual(np.asarray(best['joint_covariance']).shape,(5,5))
        self.assertEqual(np.asarray(best['position_covariance_mm2']).shape,(3,3))
        # A large unexplained guard trace remains unknown, with its best fit kept.
        volts[33]=np.sin(joint.SAMPLE_NS/17.)*blind.SIGMA_V*12.
        incompatible=blind.fit_observation(volts,collectors,{(3,29):template})
        self.assertEqual(incompatible['status'],'unknown_model_incompatible')
        self.assertFalse(incompatible['alternatives'][0]['model_compatible'])

    def test_missing_direct_lateral_response_remains_unknown(self):
        volts=np.zeros((34,len(joint.SAMPLE_NS)))
        result=blind.fit_observation(volts,[{'contact_id':i,'slow_energy_keV':200.} for i in (3,29)],{})
        self.assertEqual(result['status'],'unknown_unsupported_topology');self.assertEqual(result['alternatives'],[])

    def test_missing_energy_remains_unknown_and_invalid_energy_is_rejected(self):
        volts=np.zeros((34,len(joint.SAMPLE_NS)))
        self.assertEqual(blind.fit_observation(volts,[],{})['status'],'unknown_measured_topology')
        for rows in ([{'contact_id':3,'slow_energy_keV':float('nan')}],
                     [{'contact_id':3,'slow_energy_keV':200.}]*2):
            with self.assertRaises(ValueError):blind.measured_hypotheses(rows)

    def test_smooth_direct_model_preserves_all_training_samples(self):
        base=self.template();axes=(np.asarray(native.FRACTIONS),np.asarray(native.FRACTIONS),joint.DEPTH_MM)
        values=np.empty((3,3,11,34,len(joint.VOLTAGE_NS)))
        for i,x in enumerate(axes[0]):
            for j,y in enumerate(axes[1]):
                for k,z in enumerate(axes[2]):values[i,j,k]=base.center_v_per_keV[k]*(1+x+2*y+x*y+x*x)
        direct=blind.DirectTemplate(base.cell,base.origin_mm,base.pitch_mm,base.center_v_per_keV,
            base.lateral_correction_v_per_keV,axes,values,'quadratic_xy_cubic_depth')
        model=blind.waveform_model(direct)
        for i,j,k in ((0,0,0),(0,2,7),(1,1,5),(2,0,8),(2,2,10)):
            np.testing.assert_allclose(model((axes[0][i],axes[1][j],axes[2][k])),values[i,j,k],rtol=1e-12,atol=1e-18)

    def test_tensor_cubic_preserves_five_node_lateral_axes_and_cross_terms(self):
        base=self.template();axes=(np.linspace(-.4,.4,5),np.linspace(-.4,.4,5),joint.DEPTH_MM)
        t=joint.VOLTAGE_NS;basis=np.zeros((34,len(t)));basis[1]=np.exp(-t/100.)
        values=np.empty((5,5,11,34,len(t)))
        for i,x in enumerate(axes[0]):
            for j,y in enumerate(axes[1]):
                for k,z in enumerate(axes[2]):values[i,j,k]=(1+x+2*y+x*y+x*x+z**3/1000)*basis
        direct=blind.DirectTemplate(base.cell,base.origin_mm,base.pitch_mm,base.center_v_per_keV,
            base.lateral_correction_v_per_keV,axes,values,'cubic_tensor')
        model=blind.waveform_model(direct)
        for x,y,z in ((-.4,-.4,-5.),(.4,.4,5.),(.17,-.23,-2.3)):
            np.testing.assert_allclose(model((x,y,z)),(1+x+2*y+x*y+x*x+z**3/1000)*basis,rtol=1e-12,atol=1e-15)


if __name__=='__main__':unittest.main()
