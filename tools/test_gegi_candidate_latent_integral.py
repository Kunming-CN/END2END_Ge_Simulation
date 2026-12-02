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

    def fixed_plan(self, counts=(4, 4), masses=(.5, .5)):
        plan = self.plan()
        for stratum in plan['strata']:
            stratum.update(sampling_design='fixed_component_counts', component_counts=list(counts), component_masses=list(masses))
            selected = [h for h in plan['histories'] if h['stratum_id'] == stratum['stratum_id']]
            start = 0
            for j, (count, mass) in enumerate(zip(counts, masses, strict=True)):
                factor = 8*mass/count
                for k, history in enumerate(selected[start:start+count]):
                    history.update(sampled_component_index=j, component_draw_index=k,
                        allocation_importance_factor=factor, log_allocation_importance_factor=math.log(factor))
                start += count
        return plan

    def score_values(self, plan, values, *, qualified=True):
        records = self.records(plan)
        for h, r, value in zip(plan['histories'], records, values):
            if value is not None:
                h['log_importance_weight_before_draw_average'] = value
                r.update(native_qualified=qualified, status='native_qualified' if qualified else 'unknown_native')
        window = Window(*[{'status': 'completed', 'log_probability': 0.} for _ in range(32)])
        rows = self.rows(plan, records, window)
        return rows, integral.summarize_rows(plan, rows)

    def test_fixed_component_constants_have_zero_variance_despite_iid_between_component_spread(self):
        logs = [0.]*4+[math.log(3.)]*4
        plan = self.fixed_plan()
        rows, result = self.score_values(plan, logs)
        known = result['strata'][0]['known']
        self.assertAlmostEqual(known['log_estimate'], math.log(2.), places=14)
        self.assertEqual(known['variance_estimate'], 0.)
        self.assertEqual(known['relative_standard_error'], 0.)
        self.assertEqual(result['known_mc_relative_standard_error'], 0.)
        self.assertGreater(integral.summarize_terms(logs, 8)['relative_standard_error'], 0.)
        self.assertAlmostEqual(known['effective_sample_size'], 6.4, places=14)
        self.assertEqual(known['largest_fraction'], 3./16.)
        self.assertEqual([r['component_draw_index'] for r in rows[:8]], [0, 1, 2, 3]*2)
        self.assertEqual(rows[0]['allocation_importance_factor'], 1.)

    def test_unequal_allocation_uses_already_adjusted_weights_and_same_unknown_denominator(self):
        plan = self.fixed_plan(counts=(2, 6))
        # N*alpha/n=(2,2/3); base weights (1,3) and six 3s yield z=(2,6,2,...,2).
        logs = [math.log(2.), math.log(6.)]+[math.log(2.)]*6
        _, result = self.score_values(plan, logs)
        known = result['strata'][0]['known']
        self.assertAlmostEqual(math.exp(known['log_estimate']), 2.5, places=14)
        self.assertAlmostEqual(known['variance_estimate'], .25, places=14)
        self.assertAlmostEqual(known['relative_standard_error'], .2, places=14)
        self.assertAlmostEqual(result['known_mc_variance_estimate'], .25, places=14)
        self.assertAlmostEqual(result['known_mc_relative_standard_error'], .2, places=14)
        plan = self.fixed_plan(counts=(2, 6))
        _, unknown = self.score_values(plan, logs, qualified=False)
        summary = unknown['strata'][0]
        self.assertIsNone(unknown['log_known_mc_numerator'])
        self.assertAlmostEqual(math.exp(unknown['log_estimated_unknown_numerator_upper_bound']), 2.5, places=14)
        self.assertAlmostEqual(summary['finite_unknown_upper_terms']['variance_estimate'], .25, places=14)
        self.assertEqual([c['rows'] for c in summary['component_census']], [2, 6])
        self.assertEqual([c['unknown_rows'] for c in summary['component_census']], [2, 6])
        self.assertEqual(summary['finite_unknown_upper_terms']['proposal_count'], 8)

    def test_fixed_component_zeros_are_in_variance_and_all_zero_mean_has_no_rse(self):
        plan = self.fixed_plan()
        _, result = self.score_values(plan, [None, math.log(2.), None, math.log(2.)]+[None]*4)
        known = result['strata'][0]['known']
        self.assertAlmostEqual(math.exp(known['log_estimate']), .5, places=14)
        self.assertAlmostEqual(known['variance_estimate'], 1./12., places=14)
        self.assertAlmostEqual(known['relative_standard_error'], 1./math.sqrt(3.), places=14)
        self.assertEqual([c['known_positive_terms'] for c in result['strata'][0]['component_census']], [2, 0])
        empty = self.fixed_plan()
        _, zero = self.score_values(empty, [])
        self.assertIsNone(zero['log_known_mc_numerator'])
        self.assertEqual(zero['known_mc_variance_estimate'], 0.)
        self.assertIsNone(zero['known_mc_relative_standard_error'])
        self.assertTrue(all(s['known']['proposal_count'] == 8 for s in zero['strata']))

    def test_singleton_component_variance_is_unestimable_even_if_observed_zero(self):
        plan = self.fixed_plan(counts=(1, 7))
        _, result = self.score_values(plan, [0.]*8)
        self.assertIsNone(result['strata'][0]['known']['variance_estimate'])
        self.assertIsNone(result['strata'][0]['known']['relative_standard_error'])
        self.assertIsNone(result['known_mc_variance_estimate'])
        self.assertIsNone(result['known_mc_relative_standard_error'])
        self.assertEqual(result['known_mc_variance_status'], 'unestimable_singleton_component')
        _, empty = self.score_values(self.fixed_plan(counts=(1, 7)), [])
        self.assertIsNone(empty['known_mc_variance_estimate'])

    def test_extreme_fixed_logs_retain_weak_component_variance_in_log_space(self):
        plan = self.fixed_plan()
        strong, weak = -1e12, -1e12-1000.
        _, result = self.score_values(plan, [strong]*4+[None]*3+[weak])
        known = result['strata'][0]['known']
        self.assertEqual(known['variance_estimate'], 0.)  # Raw exponentiation underflows.
        self.assertEqual(known['variance_status'], 'positive_raw_underflow')
        self.assertAlmostEqual(known['log_variance_estimate'], 2*weak-math.log(64.), places=3)
        self.assertAlmostEqual(known['log_relative_standard_error'], -1000.-math.log(4.), places=12)
        self.assertTrue(math.isfinite(result['known_mc_log_variance_estimate']))

    def test_fixed_component_census_rejects_changed_allocation_draws_and_score_metadata(self):
        for field, value in (('component_draw_index', 1), ('sampled_component_index', 1),
                             ('allocation_importance_factor', 2.)):
            with self.subTest(field=field):
                plan = self.fixed_plan(); plan['histories'][0][field] = value
                with self.assertRaisesRegex(Exception, 'component draw|component identity'):
                    integral.stratum_census(plan)
        plan = self.fixed_plan()
        rows = self.rows(plan, self.records(plan), Window())
        rows[0]['allocation_importance_factor'] = 9.
        with self.assertRaisesRegex(Exception, 'allocation metadata'):
            integral.summarize_rows(plan, rows)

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
