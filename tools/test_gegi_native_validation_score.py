"""A score may read truth only after complete mode census and exact ADC identity."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import gegi_native_validation_score as score


class NativeValidationScoreTests(unittest.TestCase):
    def test_fresh_label_binds_declared_positions_and_unchanged_estimator(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'tools').mkdir()
            hashes = {}
            for name in ('gegi_blind_position.py', 'gegi_native_forward_refinement.py', 'gegi_native_local_fit.py'):
                path = root/'tools'/name
                path.write_text('# frozen estimator\n', encoding='utf-8')
                hashes[name] = score.W.sha(path)
            bank = root/'bank.npz'
            bank.write_bytes(b'frozen training data')
            spec = dict(kind='gegi_fresh_independent_position_spec_v1', points=[dict(cell=[3, 29], coordinates=[.1, .2, .3])],
                position_seed=123, ADC_noise_seed_base=456, ADC_phases_ns=[3.7, 11.9], ADC_onset_ns=173.7,
                native_local_config={'max_steps': 3}, frozen_source_sha256={'tools/'+k: v for k, v in hashes.items()},
                frozen_banks={'bank.npz': score.W.sha(bank)})
            score.W.write(root/'positions.json', spec)
            plan = dict(points=spec['points'], noise_seed_base=456, phases_ns=spec['ADC_phases_ns'], onset_ns=173.7,
                position_spec_binding=dict(ref='positions.json', sha256=score.W.sha(root/'positions.json')),
                internal_estimator_sha256=hashes)
            score.W.write(root/'plan.json', plan)
            receipt = dict(generation_plan_sha256=score.W.sha(root/'plan.json'))
            with patch.object(score.W, 'ROOT', root):
                actual = score.dataset_provenance(root, receipt, 'predeclared_holdout')
                self.assertEqual(actual['position_seed'], 123)
                self.assertEqual(actual['origin'], 'predeclared_holdout')
                self.assertFalse((root/'truth-score-only.json').exists())
                (root/'tools'/'gegi_native_local_fit.py').write_text('# changed estimator\n', encoding='utf-8')
                with self.assertRaises(score.W.ControlError):
                    score.dataset_provenance(root, receipt, 'predeclared_holdout')
                self.assertEqual(score.dataset_provenance(root, {}, 'reused_inputs')['origin'], 'reused_inputs')

    def test_only_complete_identity_bound_mode_census_can_reach_scoring(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root/'retained'
            source.mkdir()
            run = root/'native-run'
            run.mkdir()
            B, W = score.B, score.W
            observed = dict(observations=[dict(observation_id=i, status='measured') for i in range(2)])
            baseline = dict(fits=[dict(observation_id=0, status='unknown_model_incompatible', alternatives=[{}]),
                                  dict(observation_id=1, status='ambiguous', alternatives=[{}, {}])])
            B.write_gzip(source/'observations.json.gz', observed)
            B.write_gzip(source/'frozen-blind-fits.json.gz', baseline)
            windows = {str(i): np.zeros((34, 2), dtype='<i4') for i in range(2)}
            with (source/'adc-windows.npz').open('xb') as stream:
                np.savez(stream, **windows)
            binding = dict(ref='retained/adc-windows.npz', sha256=W.sha(source/'adc-windows.npz'))
            voltage_sha = score.storage.sha(np.zeros((34, 2), dtype='<f8'))
            fitted = dict(fits=[dict(observation_id=i, original_status=old['status'], status='fitted', alternatives=[{}],
                source_adc_identity=dict(file_binding=binding, voltage_window_sha256=voltage_sha))
                for i, old in enumerate(baseline['fits'])], status_counts={'fitted': 2})
            modes = [dict(observation_id=oid, initial_mode_index=index, status='unknown_native_unavailable',
                          optimization_status='not_run_native_unavailable', alternatives=[])
                     for oid, index in ((0, 0), (1, 0), (1, 1))]
            W.write(run/'RUN_COMPLETE.json', dict(status='completed'))
            B.write_gzip(run/'mode-local-fits.json.gz', dict(fits=modes, native_run_sha256=W.sha(run/'RUN_COMPLETE.json')))
            fitted.update(mode_results=dict(ref='native-run/mode-local-fits.json.gz', sha256=W.sha(run/'mode-local-fits.json.gz')),
                native_run=dict(ref='native-run/RUN_COMPLETE.json', sha256=W.sha(run/'RUN_COMPLETE.json')),
                input_sha256={name: W.sha(source/name) for name in
                    ('observations.json.gz', 'adc-windows.npz', 'frozen-blind-fits.json.gz')})
            B.write_gzip(source/'direct-native-fits.json.gz', fitted)
            producer = root/'producer.py'
            producer.write_text('# frozen producer\n', encoding='utf-8')
            seal = dict(kind=score.SEAL_KIND, status=score.SEAL_STATUS,
                expected_observation_ids=[0, 1], expected_initial_modes=3, completed_modes=3, aggregated_rows=2,
                unavailable_mode_count=3,
                fits_sha256=W.sha(source/'direct-native-fits.json.gz'),
                input_binding={name: dict(ref='retained/'+name, sha256=W.sha(source/name)) for name in
                    ('observations.json.gz', 'adc-windows.npz', 'frozen-blind-fits.json.gz')},
                mode_results=dict(ref='native-run/mode-local-fits.json.gz', sha256=W.sha(run/'mode-local-fits.json.gz')),
                mode_census=[dict(observation_id=row['observation_id'], initial_mode_index=row['initial_mode_index'],
                    completion_status=row['status'], completion_sha256=score.storage.sha(score.storage.encoded(row))) for row in modes],
                producer_sha256={'producer.py': W.sha(producer)},
                native_run=dict(ref='native-run/RUN_COMPLETE.json', sha256=W.sha(run/'RUN_COMPLETE.json')))
            seal_path = source/'direct-native-fits-COMPLETE.json'
            with patch.object(W, 'ROOT', root), patch.object(B, 'score_controls') as position_score, \
                    patch.object(score.U, 'score') as uncertainty_score:
                W.write(seal_path, seal)
                ready = score.check_seal(source)
                self.assertEqual(ready['expected_modes'], [(0, 0), (1, 0), (1, 1)])
                self.assertFalse((source/'truth-score-only.json').exists())
                with self.subTest('incomplete mode count'):
                    W.write(seal_path, dict(seal, completed_modes=2))
                    with self.assertRaises(W.ControlError):
                        score.run(source)
                W.write(seal_path, seal)
                with self.subTest('rehashed output changed original identity order'):
                    changed = dict(fitted, fits=list(reversed(fitted['fits'])))
                    (source/'direct-native-fits.json.gz').unlink()
                    B.write_gzip(source/'direct-native-fits.json.gz', changed)
                    W.write(seal_path, dict(seal, fits_sha256=W.sha(source/'direct-native-fits.json.gz')))
                    with self.assertRaises(W.ControlError):
                        score.run(source)
                position_score.assert_not_called()
                uncertainty_score.assert_not_called()
                self.assertFalse((source/'direct-native-fits-acceptance.json').exists())


if __name__ == '__main__':
    unittest.main()
