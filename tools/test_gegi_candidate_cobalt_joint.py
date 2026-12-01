"""Independent discrete-mixture checks for emission-before-selection cobalt weights."""

import math
import unittest

import numpy as np

import gegi_candidate_cobalt_joint as joint


class JointCobaltTests(unittest.TestCase):
    def test_emission_mixture_conditions_on_the_combined_topology_mass(self):
        weights = joint.emission_weights([1.,1.])
        # Two disjoint observed outcomes integrate to different efficiencies
        # for the two emitted lines: Z1=.1, Z2=.8.
        densities = np.array([[.09,.01],[.02,.78]])
        masses = densities.sum(axis=1)
        numerator = np.exp(joint.log_line_mixture(np.log(densities),weights))
        probability = numerator/(weights@masses)
        np.testing.assert_allclose(probability,[11/90,79/90],rtol=0,atol=1e-15)
        self.assertAlmostEqual(probability.sum(),1.)
        conditioned = joint.conditional_line_weights(weights,masses)
        np.testing.assert_allclose(conditioned,[1/9,8/9],rtol=0,atol=1e-15)
        np.testing.assert_allclose(conditioned@(densities/masses[:,None]),probability,rtol=0,atol=1e-15)
        self.assertGreater(abs((weights@(densities/masses[:,None]))[0]-probability[0]),.3)

    def test_unknown_line_is_marginalized_per_event_not_once_for_the_cohort(self):
        weights = joint.emission_weights([.5,.5])
        lines = np.log([[.9,.1],[.1,.9]])
        self.assertAlmostEqual(float(joint.log_line_mixture(lines,weights).sum()),math.log(.25))
        self.assertNotAlmostEqual(float(joint.log_line_mixture(lines,weights).sum()),math.log(.09))

    def test_unavailable_positive_weight_line_is_not_renormalized_away(self):
        self.assertTrue(np.isnan(joint.log_line_mixture(np.array([[0.],[np.nan]]),np.array([.5,.5]))[0]))
        np.testing.assert_array_equal(joint.log_line_mixture(np.array([[0.],[np.nan]]),np.array([1.,0.])),[0.])


if __name__ == '__main__':
    unittest.main()
