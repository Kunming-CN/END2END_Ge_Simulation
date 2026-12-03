"""Independent density/weight arithmetic and preservation of saved identities."""
import copy
from contextlib import redirect_stdout
from io import StringIO
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import gegi_source_weight_diagnostic as D


class WeightDiagnosticTests(unittest.TestCase):
    def weighted_row(self):
        stratum = {'stratum_id': 'line-0:escape', 'proposal_count': 12, 'line_mass': .4,
            'sampling_design': 'fixed_component_counts', 'component_counts': [3, 9], 'component_masses': [.4, .6]}
        history = {'history_id': 'saved-original-7', 'ordinal': 7, 'stratum_id': stratum['stratum_id'],
            'physical_branch_density': {'log_density_per_emitted_photon': math.log(.02)-5.},
            'line_mass': .4, 'onset_target_prior_density_per_ns': 1./60., 'sampled_component_index': 0,
            'logq_continuous': 2., 'logq_atom': math.log(.6), 'log_allocation_importance_factor': math.log(1.6)}
        importance = math.log(.02)-5.+math.log(.4/60.)-2.-math.log(.6)+math.log(1.6)
        history['log_importance_weight_before_draw_average'] = importance
        row = {'history_id': history['history_id'], 'ordinal': 7, 'stratum_id': history['stratum_id'],
            D.KNOWN: importance-34., 'log_importance_weight_before_draw_average': importance,
            'response': {'status': 'completed', 'log_probability': -34.,
                        'per_contact': [{'contact_id': i, 'log_probability': -1.} for i in range(1, 35)]}}
        return history, row, stratum

    def test_physical_atomic_mass_and_original_component_average_each_appear_once(self):
        history, row, stratum = self.weighted_row()
        factors = D.row_factors(history, row, stratum)
        # p_atom/q_atom is retained; pi_component/n_component = .4/3 is applied once.
        expected = math.log(.02/.6)-5.+math.log(.4/60.)-2.+math.log(.4/3.)-34.
        self.assertAlmostEqual(math.fsum(factors.values()), expected, places=12)
        self.assertEqual(factors['original_stratum_average'], -math.log(12.))
        stratum['component_counts'] = [4, 8]
        with self.assertRaisesRegex(D.W.ControlError, 'allocation'):
            D.row_factors(history, row, stratum)

    def test_score_identity_and_all34_contacts_are_required(self):
        history, row, stratum = self.weighted_row()
        changed = copy.deepcopy(row); changed['ordinal'] = 8
        with self.assertRaisesRegex(D.W.ControlError, 'history identity'):
            D.row_factors(history, changed, stratum)
        changed = copy.deepcopy(row); changed['response']['per_contact'][-1]['contact_id'] = 33
        with self.assertRaisesRegex(D.W.ControlError, '34 scored contacts'):
            D.row_factors(history, changed, stratum)
        changed = copy.deepcopy(row); changed['response']['log_probability'] += 1.
        with self.assertRaisesRegex(D.W.ControlError, 'all34 ADC'):
            D.row_factors(history, changed, stratum)

    def test_student_t_correlated_block_factorization_matches_direct_density(self):
        scale = np.eye(8); scale[0, 6] = scale[6, 0] = .6; scale[1, 7] = scale[7, 1] = -.4
        point = np.asarray([.5, -.4, .3, .1, -.2, .7, 1.2, -.6]); df = 5.
        components = [{'mean': [0.]*8, 'mass': .4, 'site_permutation': [0, 1], 'student_t_scale_matrix': scale.tolist()},
                      {'mean': [2.]*8, 'mass': .6, 'site_permutation': [1, 0], 'student_t_scale_matrix': scale.tolist()}]
        direct = []
        for c in components:
            delta = point-c['mean']; radius = float(delta@np.linalg.solve(scale, delta))
            determinant = float(np.linalg.det(scale))
            direct.append(math.log(c['mass'])+math.lgamma(6.5)-math.lgamma(2.5)-4*math.log(5*math.pi)
                          -.5*math.log(determinant)-6.5*math.log1p(radius/5.))
        expected = math.log(math.exp(direct[0])+math.exp(direct[1]))
        history = {'branch': 'escape', 'latent_parameters': point.tolist(), 'logq_continuous': expected}
        model = {'df': df, 'components': components, 'latent_order': ['x']*6+['second_deposit_keV', 'onset_ns']}
        result = D.continuous_factors(model, history)
        self.assertAlmostEqual(result['logq_reconstruction_error'], 0., places=12)
        for row in result['components']:
            self.assertAlmostEqual(row['log_component_pdf'], row['log_position_marginal_pdf']+row['log_conditional_tail_pdf'], places=12)
            self.assertAlmostEqual(row['mahalanobis_squared'], row['position_mahalanobis_squared']+row['conditional_tail_mahalanobis_squared'], places=12)
        self.assertNotEqual(result['components'][0]['conditional_tail_mean'], [0., 0.])

    def test_full_zero_unknown_census_and_byte_binding_are_not_replaced_by_positive_subset(self):
        histories = [{'ordinal': i, 'history_id': f'original-{i}', 'stratum_id': 's', 'sampled_component_index': i//2} for i in range(4)]
        native = {'records': [dict(h, native_qualified=i != 0, status='physical_zero' if i == 0 else 'native_qualified') for i, h in enumerate(histories)]}
        prepared = {'rows': [dict(h, native_qualified=i != 0) for i, h in enumerate(histories)]}
        score = {'rows': [dict(h, native_status=native['records'][i]['status']) for i, h in enumerate(histories)]}
        plan = {'histories': histories, 'strata': [{'stratum_id': 's', 'proposal_count': 4,
            'sampling_design': 'fixed_component_counts', 'component_counts': [2, 2]}]}
        self.assertEqual(D.verify_rows(plan, score, prepared, native)['s']['proposal_count'], 4)
        score['rows'] = score['rows'][1:]
        with self.assertRaisesRegex(D.W.ControlError, 'all original histories'):
            D.verify_rows(plan, score, prepared, native)
        with tempfile.TemporaryDirectory(dir=D.W.ROOT/'.local') as directory:
            root = Path(directory); path = root/'saved.json'; path.write_bytes(b'{"original":true}')
            binding = {'ref': 'saved.json', 'sha256': D.W.sha(path)}
            self.assertEqual(D.bound(root, binding), path)
            path.write_bytes(b'{"changed":true}')
            with self.assertRaisesRegex(D.W.ControlError, 'input changed'):
                D.bound(root, binding)

    def test_cli_relative_output_reports_complete_artifact_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory(dir=D.W.ROOT/'.local') as directory:
            path = Path(directory)/'diagnostic.json'; relative = path.relative_to(D.W.ROOT)
            result = {'rows': [], 'likelihood_recomputed': False}
            argv = ['diagnostic', '--run-complete', str(relative.parent/'input.json'),
                    '--focus-ordinal', '124', '--output', str(relative)]
            with patch.object(D, 'analyze', return_value=result), patch('sys.argv', argv), redirect_stdout(StringIO()) as display:
                D.main()
            self.assertEqual(D.W.read(path), result)
            self.assertIn(relative.as_posix(), display.getvalue())
            before = path.read_bytes()
            with patch.object(D, 'analyze', return_value=result), patch('sys.argv', argv), self.assertRaises(FileExistsError):
                D.main()
            self.assertEqual(path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
