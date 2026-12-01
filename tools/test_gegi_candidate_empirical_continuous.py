"""Regression for a radial control that improves on the initial free source fit."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

import gegi_candidate_empirical_continuous as candidate


class CandidateContinuousTests(unittest.TestCase):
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
