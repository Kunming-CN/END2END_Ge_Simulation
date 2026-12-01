"""Check that score-only containment retains correlations and unavailable states."""
import unittest
import gegi_blind_uncertainty_score as score


class LocalCovarianceScore(unittest.TestCase):
    def test_joint_correlation_changes_containment_in_the_expected_direction(self):
        covariance=[[1.,.9],[.9,1.]]
        along=score.containment([1.,1.],covariance);across=score.containment([1.,-1.],covariance)
        self.assertTrue(along['inside_nominal_95']);self.assertFalse(across['inside_nominal_95'])
        self.assertAlmostEqual(along['squared_mahalanobis'],2/1.9)
        self.assertAlmostEqual(across['squared_mahalanobis'],20.)

    def test_singular_or_nonpositive_covariance_stays_unavailable(self):
        for matrix in ([[1.,1.],[1.,1.]],[[1.,0.],[0.,-1.]]):
            self.assertEqual(score.containment([0.,0.],matrix)['status'],'unavailable_nonpositive_covariance')


if __name__=='__main__':unittest.main()
