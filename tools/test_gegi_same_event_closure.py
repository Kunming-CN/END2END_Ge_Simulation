"""Fixed-line geometry limits and sealed reconstruction identity for same-event scoring."""
import gzip
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import gegi_same_event_closure as closure


class SameEventClosureTests(unittest.TestCase):
    def test_partial_energy_right_angle_and_fixed_reverse_order(self):
        incident = 800.
        outgoing = incident/(1+incident/closure.kinematics.ELECTRON_REST_KEV)
        truth_energy = [incident-outgoing, 50.]
        groups = closure.closure_groups([[0., 0., 0.], [0., 3., 0.]], truth_energy,
            [[0., 0., 0.], [.15, 3., 0.]], [truth_energy[0]+.3, 49.9], [-5., 0., 0.], incident)
        self.assertEqual(len(groups), 4)
        for group in groups:
            self.assertEqual(group['incident_line_keV'], incident)
            self.assertEqual([row['site_index_order'] for row in group['orders']], [[0, 1], [1, 0]])
        baseline = groups[0]['orders'][0]
        self.assertNotAlmostEqual(math.fsum(truth_energy), incident)
        self.assertAlmostEqual(baseline['first_scatter_geometry_angle_deg'], 90., places=12)
        self.assertAlmostEqual(baseline['first_scatter_energy_angle_deg'], 90., places=12)
        self.assertAlmostEqual(baseline['geometry_minus_energy_angle_deg'], 0., places=12)
        for index in (0, 1):
            residuals = [group['orders'][index]['geometry_minus_energy_angle_deg'] for group in groups]
            self.assertAlmostEqual(residuals[3]-residuals[0],
                residuals[1]-residuals[0]+residuals[2]-residuals[0], places=12)
        self.assertGreater(abs(groups[0]['orders'][1]['geometry_minus_energy_angle_deg']), 1.)

    def test_rehashed_correspondence_cannot_change_the_sealed_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            parameters = [0., 0., 0., 100., 1., 2., 3., 200., -2.]
            mode = dict(parameters=parameters, positions_mm=[[0., 0., 0.], [1., 2., 3.]],
                        energies_keV=[100., 200.], cells=[[15, 29], [15, 30]])
            fit = dict(case_id='trigger4', original_trigger_id=4, observation_id=4,
                parameters=parameters, alternatives=[mode],
                source_adc_identity=dict(archive_adc_sha256='adc', voltage_window_sha256='volts'))
            fit_path = root/'fits.json.gz'
            fit_path.write_bytes(gzip.compress(json.dumps(dict(fits=[fit])).encode()))
            digest = closure.W.sha(fit_path)
            event = dict(kind='gegi_same_event_trigger_identity_v1', original_trigger_id=4,
                sealed_fit=dict(case_id='trigger4', parameters=parameters, cells=mode['cells'],
                    binding=dict(ref='fits.json.gz', sha256=digest)), input_sha256={'fits.json.gz': digest},
                original_candidate=dict(archive_adc_sha256='adc', voltage_window_sha256='volts'),
                interactions_in_photon_order=[dict(fit_site_index=i,
                    reconstructed_position_mm=point, reconstructed_energy_keV=energy, native_endpoint_cell=cell)
                    for i, (point, energy, cell) in enumerate(zip(mode['positions_mm'], mode['energies_keV'], mode['cells']))])
            same_event = root/'same-event.json'
            same_event.write_text(json.dumps(event), encoding='utf-8')
            with patch.object(closure.W, 'ROOT', root):
                _, checked, _ = closure.checked_inputs(same_event,
                    expected_sha256=closure.W.sha(same_event), expected_fit_sha256=digest)
                self.assertEqual(checked['parameters'], parameters)
                event['interactions_in_photon_order'][0]['reconstructed_position_mm'] = [9., 0., 0.]
                same_event.write_text(json.dumps(event), encoding='utf-8')
                with self.assertRaises(closure.W.ControlError):
                    closure.checked_inputs(same_event,
                        expected_sha256=closure.W.sha(same_event), expected_fit_sha256=digest)


if __name__ == '__main__':
    unittest.main()
