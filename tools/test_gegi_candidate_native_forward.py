"""Saved-candidate native-prefix admission preserves ADCs and unknown status."""
import copy
import unittest
import numpy as np
import gegi_candidate_native_forward as adapter


class CandidateNativeAdmission(unittest.TestCase):
    def setUp(self):
        F=adapter.forward
        self.codes=(np.arange(34*len(F.SAMPLE_NS)).reshape(34,-1)-500).astype('<i4')
        self.volts=self.codes*F.digital._LSB_V
        self.observed={'status':'measured','adc_window_status':'captured','original_trigger_id':4,
            'all_contact_ids':list(F.digital.CONTACT_IDS),'sample_time_from_trigger_ns':F.SAMPLE_NS.tolist(),
            'adc_window_volts_sha256':F.storage.sha(np.asarray(self.volts,dtype='<f8',order='C'))}
        self.initial={'kind':'gegi_saved_candidate_blind_position_fit_v1','status':'unknown_model_incompatible',
            'observation':copy.deepcopy(self.observed),'fit':{'status':'unknown_model_incompatible','alternatives':[
                {'optimizer_success':True,'cells':[[15,29],[15,30]],'positions_mm':[[33.,19.,3.],[33.,21.,-1.]],'energies_keV':[100.,540.]}]}}

    def test_complete_incompatible_fit_can_be_tested_without_changing_status_or_ADC(self):
        before=copy.deepcopy(self.initial)
        best,codes=adapter.admitted_start(self.initial,self.observed,self.volts)
        self.assertEqual(best['cells'],[[15,29],[15,30]])
        np.testing.assert_array_equal(codes,self.codes);self.assertEqual(self.initial,before)
        self.assertEqual(self.initial['status'],'unknown_model_incompatible')

    def test_missing_history_and_multiple_modes_are_not_treated_as_usable_starts(self):
        initial=copy.deepcopy(self.initial);observed=copy.deepcopy(self.observed)
        observed.update(status='unknown_excluded_history',adc_window_status='excluded_history')
        initial['observation']=copy.deepcopy(observed)
        with self.assertRaises(adapter.W.ControlError):adapter.admitted_start(initial,observed,None)
        initial=copy.deepcopy(self.initial);initial['fit']['alternatives']*=2
        with self.assertRaises(adapter.W.ControlError):adapter.admitted_start(initial,self.observed,self.volts)

    def test_changed_or_analog_ADC_values_are_rejected(self):
        for fraction in (1.,.2):
            changed=self.volts.copy();changed[0,0]+=fraction*adapter.forward.digital._LSB_V
            with self.assertRaises(adapter.W.ControlError):adapter.admitted_start(self.initial,self.observed,changed)

    def test_changed_time_grid_is_rejected_even_if_the_observation_is_rehashed(self):
        observed=copy.deepcopy(self.observed);observed['sample_time_from_trigger_ns'][-1]+=1
        initial=copy.deepcopy(self.initial);initial['observation']=copy.deepcopy(observed)
        with self.assertRaises(adapter.W.ControlError):adapter.admitted_start(initial,observed,self.volts)


if __name__=='__main__':unittest.main()
