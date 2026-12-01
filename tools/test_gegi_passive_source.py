"""Exact geometry limits and matched numerator/normalizer passive transmission."""

import math
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import gegi_cached_empirical_normalization as cached
import gegi_first_compton_arrival as arrival
import gegi_passive_source as passive
from gegi_photon_continuation import PhotonRates


class PassiveSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.asset,cls.layout = passive.canonical_geometry()

    def model(self, al=.02, air=.00001):
        return passive.SourceModel(self.asset,self.layout,{'G4_Al':{1000.:al},'G4_AIR':{1000.:air}})

    def test_domain_matches_canonical_source_screen_including_twenty_mm_front(self):
        import gegi_geometry
        model = self.model()
        for point in ([0.,0.,20.],[20.,0.,0.],[0.,0.,-20.],[61.,0.,0.],[0.,0.,-67.],
                      [0.,0.,13.6],[0.,0.,13.600002],[2498.,0.,20.],[2499.,0.,20.],[0.,0.,10000.]):
            try:
                gegi_geometry.source_screen(point,self.asset)
                expected = True
            except ValueError:
                expected = False
            self.assertEqual(model.admissible(point),expected,point)

    def test_front_side_and_rear_known_layer_paths(self):
        model = self.model()
        for source,air,expected in (([0.,0.,100.],86.4,{'outer_front':1.6,'inner_front':.8}),
            ([100.,0.,0.],40.,{'outer_side':1.6,'inner_side':.8}),
            ([0.,0.,-100.],33.6,{'outer_rear':1.6,'inner_rear':1.})):
            paths = model.paths_mm(source,[0.,0.,0.])
            self.assertAlmostEqual(float(paths['G4_AIR']),air,places=11)
            for part in self.layout['parts']:
                self.assertAlmostEqual(float(paths[part['name']]),expected.get(part['name'],0.),places=11)
            self.assertAlmostEqual(float(model.log_transmission(source,[0.,0.,0.],1000.)),
                -.02*sum(expected.values())-.00001*air,places=13)

    def test_zero_thickness_and_zero_coefficients(self):
        part = dict(rmin_mm=3.,rmax_mm=3.,zmin_mm=-2.,zmax_mm=2.)
        self.assertEqual(float(passive.tube_path_mm([-10.,0.,0.],[10.,0.,0.],part)),0.)
        part.update(rmin_mm=0.,rmax_mm=3.,zmin_mm=2.,zmax_mm=2.)
        self.assertEqual(float(passive.tube_path_mm([0.,0.,10.],[0.,0.,-10.],part)),0.)
        self.assertEqual(float(self.model(0.,0.).log_transmission([0.,0.,100.],[1.,2.,3.],1000.)),0.)

    def test_segment_subdivision_and_independent_midpoint_integration(self):
        rng = np.random.default_rng(20261201)
        starts = rng.uniform(-150.,150.,(12,3))
        ends = rng.uniform(-4.,4.,(12,3))
        mid = starts*.37+ends*.63
        for part in self.layout['parts']:
            whole = passive.tube_path_mm(starts,ends,part)
            split = passive.tube_path_mm(starts,mid,part)+passive.tube_path_mm(mid,ends,part)
            np.testing.assert_allclose(whole,split,rtol=0.,atol=3e-11)
            # An independent indicator integral, without the clipping formula.
            fractions = (np.arange(60000)+.5)/60000
            sampled = starts[:,None,:]+fractions[None,:,None]*(ends-starts)[:,None,:]
            radii = np.linalg.norm(sampled[...,:2],axis=-1)
            inside = ((radii >= part['rmin_mm']) & (radii <= part['rmax_mm']) &
                (sampled[...,2] >= part['zmin_mm']) & (sampled[...,2] <= part['zmax_mm']))
            numerical = inside.mean(axis=1)*np.linalg.norm(ends-starts,axis=-1)
            np.testing.assert_allclose(whole,numerical,rtol=0.,atol=.008)

    def test_same_transmission_multiplies_arrival_and_all_normalizer_columns(self):
        model = self.model()
        crystal = np.vstack([np.eye(3),-np.eye(3)]),np.full(6,5.)
        source,first = [0.,0.,100.],[1.,2.,0.]
        original = arrival.first_compton_arrival(crystal,source,first,PhotonRates(.1,.02,.06))
        matched = arrival.first_compton_arrival(crystal,source,first,PhotonRates(.1,.02,.06),
            source_model=model,incident_keV=1000.)
        log_t = float(model.log_transmission(source,first,1000.))
        self.assertAlmostEqual(matched['log_first_compton_per_emitted_photon_mm3']-
            original['log_first_compton_per_emitted_photon_mm3'],log_t,places=13)
        delta = np.asarray(first)-source
        distance = np.linalg.norm(delta)
        ray = dict(source=np.asarray(source),entry=np.array([distance]),directions=np.array([delta/distance]),indices=np.array([1]))
        raw = np.zeros((3,4)); raw[1] = [.1,.02,.03,.01]
        with patch.object(cached.empirical.ideal_shared,'cached_exact_weights',return_value=(raw.copy(),.2)):
            weights,bound = cached.transmitted_weights(crystal,ray,{},1000.,model)
        np.testing.assert_allclose(weights,raw*math.exp(log_t),rtol=1e-15,atol=0.)
        self.assertEqual(bound,.2)

    def test_identity_limit_preserves_legacy_numerical_path(self):
        crystal = np.vstack([np.eye(3),-np.eye(3)]),np.full(6,5.)
        args = crystal,[0.,0.,100.],[0.,0.,0.],PhotonRates(.1,.02,.06)
        old = arrival.first_compton_arrival(*args)
        new = arrival.first_compton_arrival(*args,source_model=self.model(0.,0.),incident_keV=1000.)
        self.assertEqual(old['log_first_compton_per_emitted_photon_mm3'],new['log_first_compton_per_emitted_photon_mm3'])
        self.assertIsNone(passive.from_args(SimpleNamespace(source_response='ideal',passive_rates=None),[]))


if __name__ == '__main__':
    unittest.main()
