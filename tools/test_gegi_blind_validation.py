"""Scientific identity checks for the predeclared frozen-algorithm controls."""
import unittest
import gegi_blind_native as native
import gegi_blind_validation as validation


class FrozenValidationTests(unittest.TestCase):
    def test_positions_are_new_and_off_the_entire_frozen_training_grid(self):
        points=validation.recipe();self.assertEqual(len(points),8)
        self.assertEqual(len({(tuple(p['cell']),tuple(p['coordinates'])) for p in points}),8)
        for point in points:
            x,y,z=point['coordinates']
            self.assertNotIn(tuple(point['coordinates']),native.CONTROL_POINTS)
            self.assertTrue(all(abs(x-node)>1e-12 and abs(y-node)>1e-12 for node in (-.4,-.2,0.,.2,.4)))
            self.assertGreater(x,-.4);self.assertLess(x,.4);self.assertGreater(y,-.4);self.assertLess(y,.4)
            self.assertGreater(z,-5.);self.assertLess(z,5.);self.assertNotEqual(z,round(z))

    def test_original_ids_and_single_ordinary_shared_census_are_predeclared(self):
        cases=validation.cases();self.assertEqual(len(cases),14)
        self.assertEqual({s['point_index'] for case in cases for s in case['sites']},set(range(8)))
        counts={label:sum(case['case_class']==label for case in cases) for label in ('single','ordinary_two_site','shared_x','shared_y')}
        self.assertEqual(counts,{'single':8,'ordinary_two_site':2,'shared_x':2,'shared_y':2})
        self.assertTrue(all(s['energy_keV']>0 for case in cases for s in case['sites']))
        self.assertTrue(all(case['sites'][0]['energy_keV']!=case['sites'][1]['energy_keV'] for case in cases if len(case['sites'])==2))


if __name__=='__main__':unittest.main()
