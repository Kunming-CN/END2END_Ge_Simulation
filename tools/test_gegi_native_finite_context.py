"""Causal finite-support admission without changing failed native completion."""
import copy
import unittest
from unittest.mock import patch

import numpy as np

import gegi_native_finite_context as finite
import gegi_pulse_stream as pulse
from test_gegi_digital_readout import CHANNELS


def fixture(*, delay=0., samples=21, grid_stop=21):
    request = {'source_sha256': dict(finite.EXPORTER_SHA256),
        'numerics': {'drift_dt_ns': 1., 'precision_bits': 64, 'diffusion': False,
                     'self_repulsion': False, 'analytic_semiconductor_boundary': True},
        'readout': {'horizon_ns': 100000.}}
    event = {'status': 'step_limit', 'steps': [{'deposition_delay_ns': delay, 'endpoints': [
        {'species': 'electron', 'status': 'contact', 'samples': 4,
         'step_limit_reached': False, 'contact_ids': [3]},
        {'species': 'hole', 'status': 'step_limit', 'samples': samples,
         'step_limit_reached': True, 'contact_ids': [], 'inside_semiconductor': True}]}]}
    time = np.arange(grid_stop + 1, dtype=float)
    charge = .2 * time + .01 * time**2
    signals = {channel['id']: {'time_ns': time.tolist(), 'signed_induced_keV': (
        charge * channel['wiring_factor'] if channel['id'] in (3, 24) else
        np.sin(time / 4) if channel['id'] == 4 else np.zeros_like(time)).tolist()}
        for channel in CHANNELS}
    return event, signals, request


def completed(event):
    event = copy.deepcopy(event); event['status'] = 'completed'
    for step in event['steps']:
        for endpoint in step['endpoints']:
            endpoint.update(status='contact', step_limit_reached=False, contact_ids=[3])
    return event


class NativeFiniteContextTests(unittest.TestCase):
    def test_partial_prefix_matches_complete_response_without_claiming_terminal_completion(self):
        event, signals, request = fixture()
        event_before, signals_before = copy.deepcopy(event), copy.deepcopy(signals)
        times = np.array([-5., -.1, 0., 1.1, 10.2])
        with patch.object(pulse, 'prepare_native', side_effect=AssertionError('Failed history used terminal replay')):
            partial = finite.evaluate_finite_context(event, signals, CHANNELS, request, times)
        self.assertTrue(partial.receipt['finite_window_qualified'])
        self.assertFalse(partial.receipt['terminal_contacts_complete'])
        self.assertFalse(partial.receipt['native_global_qualification_changed'])
        self.assertEqual(partial.receipt['raw_native_status'], 'step_limit')
        self.assertEqual(partial.receipt['required_native_time_ns'], 10.2)
        self.assertEqual(partial.receipt['required_right_knot_ns'], 11.)
        native = pulse.prepare_native(signals, CHANNELS, terminal_complete=True)
        expected = np.zeros((34, len(times))); active = times >= 0
        expected[:, active] = pulse._sample_pulse(native, times[active])
        np.testing.assert_array_equal(partial.signal_mean_V, expected)
        self.assertEqual(event, event_before); self.assertEqual(signals, signals_before)
        self.assertEqual(partial.receipt['shape'], [34, 5])

    def test_complete_event_reuses_existing_terminal_replay_even_after_native_last_knot(self):
        event, signals, request = fixture()
        times = np.array([-1., 0., 10.2, 100000.])
        expected = np.zeros((34, len(times)))
        native = pulse.prepare_native(signals, CHANNELS, terminal_complete=True)
        expected[:, 1:] = pulse._sample_pulse(native, times[1:])
        with patch.object(pulse, 'prepare_native', wraps=pulse.prepare_native) as prepare:
            result = finite.evaluate_finite_context(completed(event), signals, CHANNELS, request, times)
        self.assertTrue(result.receipt['terminal_contacts_complete'])
        self.assertTrue(result.receipt['finite_window_qualified'])
        self.assertEqual(prepare.call_args.kwargs, {'terminal_complete': True})
        self.assertEqual(result.receipt['support_method'], 'original_terminal_complete_replay')
        np.testing.assert_array_equal(result.signal_mean_V, expected)

    def test_future_charge_mutation_cannot_change_authenticated_finite_result(self):
        event, signals, request = fixture()
        times = [-5., 0., 10.2]
        baseline = finite.evaluate_finite_context(event, signals, CHANNELS, request, times)
        changed = copy.deepcopy(signals)
        for channel in changed.values():
            channel['signed_induced_keV'][12:] = [float('nan')] * (len(channel['time_ns']) - 12)
        result = finite.evaluate_finite_context(event, changed, CHANNELS, request, times)
        self.assertTrue(result.receipt['finite_window_qualified'])
        np.testing.assert_array_equal(result.signal_mean_V, baseline.signal_mean_V)
        self.assertEqual(result.receipt['signal_mean_sha256'], baseline.receipt['signal_mean_sha256'])

    def test_missing_all34_channels_or_interpolation_right_knot_is_unavailable(self):
        event, signals, request = fixture()
        for native, channels, times, reason in (
            ({k: v for k, v in signals.items() if k != 34}, CHANNELS, [0., 10.2], 'missing_signed_native_channels'),
            (signals, CHANNELS[:-1], [0., 10.2], 'missing_or_changed_native_channels'),
            (signals, CHANNELS, [0., 21.], 'missing_native_interpolation_right_knot')):
            with self.subTest(reason=reason):
                result = finite.evaluate_finite_context(event, native, channels, request, times)
                self.assertIsNone(result.signal_mean_V)
                self.assertFalse(result.receipt['finite_window_qualified'])
                self.assertEqual(result.receipt['reason'], reason)

    def test_actual_support_and_exporter_bindings_limit_partial_replay(self):
        event, signals, request = fixture()
        result = finite.evaluate_finite_context(event, signals, CHANNELS, request, [0., 18.])
        self.assertIsNone(result.signal_mean_V)
        self.assertEqual(result.receipt['reason'], 'requested_context_exceeds_real_native_support')
        self.assertEqual(result.receipt['required_right_knot_ns'], 19.)
        self.assertEqual(result.receipt['conservative_real_support_end_ns'], 18.)
        self.assertFalse(result.receipt['readout_horizon_used_for_support'])
        changed = copy.deepcopy(request)
        changed['source_sha256']['simulation/gegi_response.jl'] = '0' * 64
        result = finite.evaluate_finite_context(event, signals, CHANNELS, changed, [0., 10.2])
        self.assertEqual(result.receipt['reason'], 'unrecognized_native_exporter')
        self.assertIsNone(result.signal_mean_V)
        second_unfinished = copy.deepcopy(event)
        second_unfinished['steps'][0]['endpoints'][0] = dict(event['steps'][0]['endpoints'][1], species='electron')
        result = finite.evaluate_finite_context(second_unfinished, signals, CHANNELS, request, [0., 10.2])
        self.assertEqual(result.receipt['reason'], 'multiple_or_missing_unfinished_carriers')
        self.assertIsNone(result.signal_mean_V)

    def test_fractional_deposit_delay_requires_its_local_interpolation_right_knot(self):
        event, signals, request = fixture(delay=.99999)
        inside = finite.evaluate_finite_context(event, signals, CHANNELS, request, [0., 16.5])
        self.assertTrue(inside.receipt['finite_window_qualified'])
        self.assertEqual(inside.receipt['required_right_knot_ns'], 17.)
        self.assertEqual(inside.receipt['conservative_real_support_end_ns'], 17.)
        outside = finite.evaluate_finite_context(event, signals, CHANNELS, request, [0., 17.5])
        self.assertFalse(outside.receipt['finite_window_qualified'])
        self.assertEqual(outside.receipt['required_right_knot_ns'], 18.)
        self.assertEqual(outside.receipt['reason'], 'requested_context_exceeds_real_native_support')
        self.assertIsNone(outside.signal_mean_V)

    def test_1001_sample_carrier_can_support_985ns_context_but_not_configured_100000ns_tail(self):
        # The saved ordinal7 exporter layout has 1001 carrier samples and a
        # 0..1001 ns aggregate grid. This fixture tests its timing contract only.
        event, signals, request = fixture(delay=.06436584113454877, samples=1001, grid_stop=1001)
        supported = finite.evaluate_finite_context(event, signals, CHANNELS, request, [-620., 0., 985.152535])
        self.assertTrue(supported.receipt['finite_window_qualified'])
        self.assertFalse(supported.receipt['terminal_contacts_complete'])
        self.assertEqual(supported.receipt['required_right_knot_ns'], 986.)
        self.assertEqual(supported.receipt['conservative_real_support_end_ns'], 998.)
        unavailable = finite.evaluate_finite_context(event, signals, CHANNELS, request, [0., 100000.])
        self.assertFalse(unavailable.receipt['finite_window_qualified'])
        self.assertEqual(unavailable.receipt['reason'], 'missing_native_interpolation_right_knot')
        self.assertIsNone(unavailable.signal_mean_V)


if __name__ == '__main__':
    unittest.main()
