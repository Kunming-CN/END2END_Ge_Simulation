"""Regression for a radial control that improves on the initial free source fit."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

import math
import numpy as np

import gegi_candidate_empirical_continuous as candidate
from gegi_photon_continuation import PhotonRates


class CandidateContinuousTests(unittest.TestCase):
    def test_entire_observed_id_outside_selection_is_explicitly_rejected(self):
        data = SimpleNamespace(crystal=None,kernel={},sigma_first=2.,
            rates={100.:PhotonRates(.1,.02,.06),1400.:PhotonRates(.1,.02,.06)},
            energy_selection=candidate.energy_selection.EnergySelection(minimum_site_keV=50.),
            indexed=dict(position_quadrature=True,branch_rows=[],measured_triggers=[dict(original_trigger_id=11,
                pairs=[dict(pair_index=0,original_pair_mass=1.,measured_site_energies_keV=[10.,20.])])]))
        with self.assertRaisesRegex(Exception,'Original trigger 11: outside_declared_energy_selection'):
            candidate.CandidateResponse(data,1173.228,[11])

    def test_changed_response_recomputes_grid_ranks_and_retains_outside_domain_points(self):
        model = SimpleNamespace(admissible=lambda p:p[2] > 1.,describe=lambda:dict(mode='test_domain'))
        resp = SimpleNamespace(crystal=(np.eye(3),np.zeros(3)),source_model=model,energy_selection=None)
        norm = SimpleNamespace(powers=[3,4],original=[1,2])
        data = SimpleNamespace(points=np.array([[20.,0.,0.],[0.,0.,20.],[0.,0.,40.]]))
        with patch.object(candidate,'objective',side_effect=lambda r,n,p,k,s:dict(log_score=-p[2])):
            result = candidate.matched_grid(data,resp,norm)
        self.assertEqual(result['highest_tested_grid_index'],1)
        self.assertEqual(result['point_statuses'],['outside_canonical_source_domain','computed','computed'])
        self.assertEqual(result['grid_scores']['normalized_known_mass_log_score'],[None,-20.,-40.])

    def test_energy_rejected_branch_has_zero_density_and_retains_its_original_weight(self):
        response = candidate.CandidateResponse.__new__(candidate.CandidateResponse)
        response.cache,response.unavailable_evaluations = {},0
        response.unknown_position_mass = {11:0.}
        response.source_model = None
        response.energy_selection = candidate.energy_selection.EnergySelection(minimum_site_keV=50.)
        response.ids,response.line,response.sigma,response.kernel,response.rate_vectors = [11],1173.228,2.,{},None
        response.crystal = np.eye(3),np.ones(3)
        response.rate_at = lambda e:None
        model = dict(first_fitted_mm=[0.,0.,0.],measured_second_site_keV=100.)
        response.branches = {11:[(dict(measured_first_site_keV=200.),.5,model,[]),
                                (dict(measured_first_site_keV=20.),.5,model,[])]}
        with patch.object(candidate.preparation.arrival,'first_compton_arrival',return_value=dict(
                density_status='computed',log_first_compton_per_emitted_photon_mm3=0.)), \
             patch.object(candidate.response,'cosine_at',return_value=(np.array([0.]),1.)), \
             patch.object(candidate.response,'branch_factors',return_value=(np.array([[0.],[-np.inf]]),np.array([0.]))):
            value = response.at([0.,0.,100.])
        self.assertEqual(value,math.log(.5))

    def test_better_radial_witness_is_retained_when_restart_stops(self):
        def point(score, radius):
            return dict(log_score=score, source_mm=[radius,0.,0.], center_distance_mm=radius)
        initial = dict(status='converged', best=point(-62.8751,20.))
        profile = [dict(radius_mm=r, selected=point(s,r), score_drop_from_selected=-62.8751-s)
                   for r,s in ((20.,-59.9198),(447.,-57.4547),(10000.,-57.4077))]
        # A stopped restart is not promoted to convergence or allowed to erase
        # the strongest already computed likelihood value.
        stopped = dict(status='optimizer_stopped', best=point(-58.,5000.))
        cfg = SimpleNamespace(max_evals=190, angular_step=.12)
        norm = SimpleNamespace(powers=[9,12], original=[3100])
        with patch.object(candidate.continuous, 'local_fit', return_value=stopped) as fit:
            result = candidate.refine_profile_best(None,norm,[20.,10000.],initial,profile,cfg)
        self.assertEqual(fit.call_args.args[1], [10000.,0.,0.])
        self.assertEqual(result['selected']['log_score'], -57.4077)
        self.assertEqual(result['fine_fit']['status'], 'optimizer_stopped')
        self.assertTrue(all(row['score_drop_from_selected'] >= 0. for row in result['radial_profile']))
        self.assertTrue(all(row['score_drop_from_selected'] < 0. for row in profile))


if __name__ == '__main__':
    unittest.main()
