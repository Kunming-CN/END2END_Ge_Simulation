"""Fixed-N strata, unknown contributions, stable tails and sealed native identity."""
from copy import deepcopy
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import gegi_candidate_latent_integral as integral


class Window:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = 0

    def log_likelihood(self, mean):
        self.calls += 1
        return next(self.responses)


class CandidateLatentIntegralTests(unittest.TestCase):
    def plan(self):
        strata = []; histories = []
        for line in (1173.228, 1332.492):
            for branch in ('absorption', 'escape'):
                key = f'{line}:{branch}'
                strata.append({'stratum_id': key, 'incident_keV': line, 'branch': branch, 'proposal_count': 8})
                for index in range(8):
                    histories.append({'history_id': f'{key}:{index}', 'ordinal': len(histories), 'stratum_id': key,
                        'draw_index': index, 'incident_keV': line, 'branch': branch, 'status': 'physical_zero',
                        'log_importance_weight_before_draw_average': None, 'physical_unknown': False,
                        'log_unknown_importance_upper_bound_before_draw_average': None})
        return {'kind': integral.KIND, 'strata': strata, 'histories': histories,
                'native_response_identity': {'field_precision_bits': 32, 'drift_precision_bits': 64,
                                             'analytic_semiconductor_boundary': True}}

    def records(self, plan):
        return [{'history_id': h['history_id'], 'ordinal': h['ordinal'], 'status': 'not_requested',
                 'native_qualified': False} for h in plan['histories']]

    def rows(self, plan, records, window):
        return [integral.score_history(h, r, np.zeros((34, 29)) if r['native_qualified'] else None, window)
                for h, r in zip(plan['histories'], records, strict=True)]

    def test_fixed_strata_sum_has_no_extra_branch_or_permutation_factor(self):
        plan = self.plan(); records = self.records(plan)
        for ordinal in (0, 8, 16, 24):
            h = plan['histories'][ordinal]
            # Target/q already has line .5 and onset density 1/60; not /N.
            h['log_importance_weight_before_draw_average'] = math.log(.5/60.)
            records[ordinal].update(native_qualified=True, status='native_qualified')
        window = Window(*[{'status': 'completed', 'log_probability': 0.} for _ in range(4)])
        result = integral.summarize_rows(plan, self.rows(plan, records, window))
        self.assertAlmostEqual(result['log_known_mc_numerator'], math.log(4*.5/60./8), places=14)
        self.assertEqual(window.calls, 4)
        for row in result['strata']:
            self.assertEqual(row['known']['proposal_count'], 8)
            self.assertEqual(row['known']['effective_sample_size'], 1.)
            self.assertEqual(row['known']['relative_standard_error'], 1.)
        self.assertAlmostEqual(result['known_mc_relative_standard_error'], .5, places=14)

    def test_unknown_native_quadrature_and_physics_never_renormalize(self):
        plan = self.plan(); records = self.records(plan); hs = plan['histories']
        for i, weight in ((0, 8.), (2, 16.), (3, 24.)):
            hs[i]['log_importance_weight_before_draw_average'] = math.log(weight)
        hs[4].update(physical_unknown=True, log_unknown_importance_upper_bound_before_draw_average=math.log(40.))
        hs[5].update(physical_unknown=True, log_unknown_importance_upper_bound_before_draw_average=None)
        for i in (0, 3, 4):
            records[i].update(native_qualified=True, status='native_qualified')
        window = Window({'status': 'completed', 'log_probability': math.log(.5)},
                        {'status': 'unknown_quadrature', 'log_probability': None, 'unknown_probability_bounds': [0., 1.]},
                        {'status': 'completed', 'log_probability': math.log(.25)})
        rows = self.rows(plan, records, window)
        result = integral.summarize_rows(plan, rows)
        self.assertAlmostEqual(result['log_known_mc_numerator'], math.log(.5), places=14)
        self.assertAlmostEqual(result['log_finite_unknown_upper_terms_mc_estimate'], math.log((16+24+10)/8), places=14)
        self.assertIsNone(result['log_estimated_unknown_numerator_upper_bound'])
        self.assertEqual(result['unknown_bound_unavailable_rows'], 1)
        self.assertEqual(result['unknown_rows'], 4)
        self.assertEqual(rows[2]['status'], 'unknown_native')
        self.assertEqual(rows[3]['status'], 'unknown_quadrature')
        self.assertEqual(rows[4]['status'], 'known_response_with_physical_unknown')
        self.assertEqual(rows[5]['status'], 'unknown_physical')
        self.assertEqual(len(rows), 32)
        self.assertTrue(all(s['known']['proposal_count'] == 8 for s in result['strata']))

    def test_all_zero_and_all_unavailable_keep_denominators_and_unknown_upper(self):
        plan = self.plan(); records = self.records(plan)
        zero = integral.summarize_rows(plan, self.rows(plan, records, Window()))
        self.assertIsNone(zero['log_known_mc_numerator'])
        self.assertEqual(zero['status_counts'], {'known_physical_zero': 32})
        for h in plan['histories']:
            h['log_importance_weight_before_draw_average'] = math.log(.25)
        unknown = integral.summarize_rows(plan, self.rows(plan, records, Window()))
        self.assertIsNone(unknown['log_known_mc_numerator'])
        self.assertAlmostEqual(unknown['log_estimated_unknown_numerator_upper_bound'], 0., places=14)
        self.assertEqual(unknown['unknown_rows'], 32)
        self.assertTrue(all(s['finite_unknown_upper_terms']['proposal_count'] == 8 for s in unknown['strata']))

    def test_extreme_absorption_mismatch_keeps_finite_logs_and_stable_concentration(self):
        result = integral.summarize_terms([-1e12]*8, 8)
        self.assertEqual(result['log_estimate'], -1e12)
        self.assertEqual(result['effective_sample_size'], 8.)
        self.assertEqual(result['largest_fraction'], .125)
        self.assertEqual(result['relative_standard_error'], 0.)
        plan = self.plan(); record = self.records(plan)[0]; history = plan['histories'][0]
        history['log_importance_weight_before_draw_average'] = -100.
        record.update(native_qualified=True, status='native_qualified')
        scored = integral.score_history(history, record, np.zeros((34, 29)),
            Window({'status': 'completed', 'log_probability': -1e12}))
        self.assertEqual(scored['log_known_numerator_term_before_draw_average'], -1e12-100.)
        self.assertFalse(scored['has_unknown'])

    def test_draw_identity_missing_rows_and_qualified_missing_means_are_rejected(self):
        plan = self.plan()
        lost = deepcopy(plan); lost['histories'].pop(2)
        with self.assertRaisesRegex(Exception, 'every stratum draw'):
            integral.stratum_census(lost)
        records = self.records(plan); records[0]['history_id'] = 'different_original_id'
        with self.assertRaisesRegex(Exception, 'every native ordinal'):
            integral._records(plan, records)
        history = plan['histories'][0]; history['log_importance_weight_before_draw_average'] = 0.
        with self.assertRaisesRegex(Exception, 'all34 window mean'):
            integral.score_history(history, {'status': 'native_qualified', 'native_qualified': True}, None, Window())

    def test_completed_native_resume_checks_hash_and_avoids_worker(self):
        plan = self.plan(); records = self.records(plan)
        with tempfile.TemporaryDirectory(dir=integral.W.ROOT/'.local') as directory:
            root = Path(directory)
            integral.write_new(root/'plan.json', plan)
            (root/'signal-means.npz').write_bytes(b'bound test artifact')
            complete = {'kind': integral.KIND, 'plan_sha256': integral.W.sha(root/'plan.json'),
                'native_response_identity': plan['native_response_identity'], 'new_field_solve': False,
                'records': records, 'artifacts': {'signal-means.npz': integral.W.sha(root/'signal-means.npz')}}
            integral.write_new(root/'native-complete.json', complete)
            with patch.object(integral, 'checked', return_value=(root, plan)), patch.object(
                    integral.bridge.native.response, 'ResidentWorker', side_effect=AssertionError('Do not restart completed native')):
                self.assertEqual(integral.collect(root), complete)
            (root/'signal-means.npz').write_bytes(b'changed artifact')
            with self.assertRaisesRegex(Exception, 'artifacts or identity changed'):
                integral.checked_complete(root, plan)

    def test_import_and_collection_dependencies_do_not_require_scipy(self):
        code = '''import sys
from importlib.abc import MetaPathFinder
class NoScipy(MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "scipy" or fullname.startswith("scipy."):
            raise RuntimeError("Collection imported SciPy")
sys.meta_path.insert(0, NoScipy())
import gegi_candidate_latent_integral
'''
        result = subprocess.run([sys.executable, '-c', code], cwd=integral.W.ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
