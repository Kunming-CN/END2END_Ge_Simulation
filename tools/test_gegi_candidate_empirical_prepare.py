"""Check selected identities, curve coverage and declared empirical line dispatch."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import gegi_candidate_empirical_prepare as prepare
import gegi_empirical_measured_grid as response
from gegi_photon_continuation import PhotonRates
import scenario_workflow as W


class CandidateEmpiricalPrepareTests(unittest.TestCase):
    def test_new_declared_grid_preserves_original_coefficient_identity(self):
        original = dict(original_rates_sha256='r0', prior_extension_rates_sha256='r1',
                        measured_extension={'rates_sha256': 'r2'}, geometry_sha256='geometry')
        basis = dict(original_rate_basis=original, new_rate_binding={'rates_sha256': 'r3'}, trial_plan_sha256='old-grid')
        recipe = dict(base_rate_basis=basis, rate_extensions=[{'rates_sha256':'r4'}],
                      inputs_sha256={'kernel':'kernel'}, coefficient_support_keV=[50.,54.], trial_grid_sha256='new-grid')
        paths = ['r0','r1','r2','r3','r4']
        with patch.object(W, 'sha', side_effect=lambda path:path), patch.object(prepare.photon, 'rates_from_csv',
                side_effect=lambda path:{50.+int(path[1:]):PhotonRates(.1,.02,.06)}):
            rates, retained = prepare.coefficient_inputs(paths,'geometry','kernel',{'recipe':recipe},'new-grid')
            self.assertEqual(retained, basis)
            self.assertEqual(len(rates), 5)
            with self.assertRaises(W.ControlError):
                prepare.coefficient_inputs(paths,'geometry','kernel',{'recipe':recipe},'old-grid')

    def test_explicit_ids_and_measured_windows_preserve_selection(self):
        rows = {11: {'energy_keV': 472.6}, 13: {'energy_keV': 661.7}, 17: {'energy_keV': None}}
        selected = prepare.selected_cohorts({'c': {'selected_original_trigger_ids': [13, 11]}}, rows)
        self.assertEqual(selected['c']['selected_original_trigger_ids'], [13, 11])
        window = prepare.selected_cohorts({'c': {'energy_window_keV': [650., 670.]}}, rows)
        self.assertEqual(window['c']['selected_original_trigger_ids'], [13])
        whole = prepare.selected_cohorts({'c': {'all_saved_candidates': True}}, rows)
        self.assertEqual(whole['c']['selected_original_trigger_ids'], [11, 13, 17])
        with self.assertRaises(W.ControlError):
            prepare.selected_cohorts({'c': {'selected_original_trigger_ids': [13, 13]}}, rows)

    def test_missing_domains_preserve_existing_intervals_and_internal_gaps(self):
        model = {'geometry': 'unchanged'}
        data = SimpleNamespace(closed={'g': [
            dict(model=model, status=response.tails.VERIFIED, domain_keV=[2., 4.]),
            dict(model=model, status=response.tails.VERIFIED, domain_keV=[3., 5.]),
            dict(model=model, status=response.tails.VERIFIED, domain_keV=[7., 9.]),
            dict(model=model, status='unknown', domain_keV=[1., 10.])]})
        with patch.object(prepare, 'required_escape_domains', return_value={'g': [1., 10.]}):
            missing = prepare.missing_escape_domains(data)
        self.assertEqual([r['domain_keV'] for r in missing.values()], [[1., 2.], [5., 7.], [9., 10.]])
        self.assertTrue(all(r['model'] == model for r in missing.values()))

    def test_exact_line_uses_normalizer_and_does_not_alias_historical_line(self):
        model = dict(first_fitted_mm=[0., 0., 0.], second_fitted_mm=[1., 0., 0.],
                     measured_second_site_keV=300., sigma_second_keV=2.)
        branches = [dict(incident_keV=e, geometry_status='available_geometry', curve_key='g',
                         measured_first_site_keV=200.) for e in (661.657, 662.)]
        data = SimpleNamespace(indexed={'branch_rows': branches}, closed={'g': [dict(model=model, status='unknown')]},
            rates={50.: PhotonRates(.1, .02, .06), 1400.: PhotonRates(.1, .02, .06)},
            normalization={'recipe': {'line_energies_keV': [661.657]}}, kernel={}, sigma_first=2.,
            first_log=np.zeros((2, 1)), points=np.array([[-2., 0., 0.]]))
        with patch.object(response, 'branch_factors', return_value=(np.array([[1.], [2.]]), np.array([0.]))) as evaluated:
            arrays = response.evaluate(data, np.array([0]))
        self.assertEqual(evaluated.call_args.args[1], 661.657)
        self.assertEqual(evaluated.call_count, 1)
        np.testing.assert_array_equal(arrays[response.FIELDS[0]][0], [1.])
        self.assertTrue(np.isnan(arrays[response.FIELDS[0]][1]).all())


if __name__ == '__main__':
    unittest.main()
