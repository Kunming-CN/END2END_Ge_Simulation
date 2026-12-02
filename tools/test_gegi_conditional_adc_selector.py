"""Finite ADC redetection, normal DSP/card parity and explicit unknown support."""
from copy import deepcopy
import math
import unittest

import numpy as np

import gegi_conditional_adc_selector as selector
import gegi_candidate_storage as storage
import gegi_digital_readout as digital
import gegi_dual_source as dual
import gegi_exposure_stream as stream
import gegi_missing_history as missing
import gegi_pulse_stream as pulse_stream
from test_gegi_digital_readout import CHANNELS
from test_gegi_pulse_stream import pulse, prepare

GEOMETRY = [{**row, 'family': 'X' if row['id'] <= 17 else 'Y', 'guard': row['id'] in (17, 34),
             'strip_center_mm': 5.*((row['id']-1) % 17)} for row in CHANNELS]


class SavedCodes:
    """Test clock containing the actual complete generated ADC sample array."""
    def __init__(self, codes, live_samples, phase_ns):
        self.codes = codes; self.first = -stream.PREAMBLE_SAMPLES
        self.live_samples = live_samples; self.phase_ns = phase_ns

    def sample_time_ns(self, index):
        return np.asarray(index)*stream.SAMPLE_PERIOD_NS+self.phase_ns

    def blocks(self, block_samples):
        pre = stream.PREAMBLE_SAMPLES
        yield -pre, self.codes[:, :pre]
        for start in range(0, self.live_samples, block_samples):
            yield start, self.codes[:, pre+start:pre+min(start+block_samples, self.live_samples)]


def fixture(kind='multi', onset=8117.3):
    components = []
    if kind in ('single', 'multi'):
        components.append((prepare(pulse((3, 24), 180.)), onset, 1.))
    if kind == 'multi':
        components.append((prepare(pulse((11, 26), 420.)), onset, 1.))
    if kind == 'one_face':
        components.append((prepare(pulse((3,), 240.)), onset, 1.))
    original = stream.ADCExposure(components, live_time_ns=20000., phase_ns=.7, noise_seed=None)
    codes = np.concatenate([row for offset, row in original.blocks(256)], axis=1).astype(np.int32)
    baseline_codes = np.arange(34) % 3-1; baseline_codes[16] = 2000; baseline_codes[33] = 1800
    codes = (codes+baseline_codes[:, None]).astype(np.int16)
    clock = SavedCodes(codes, original.live_samples, original.phase_ns)
    baseline = baseline_codes*digital._LSB_V
    metadata = {'first_sample_index': clock.first, 'stop_sample_index': clock.live_samples,
        'acquisition_baseline_v': baseline.tolist(), 'adc_phase_ns': clock.phase_ns,
        'acquisition_live_samples': clock.live_samples, 'sample_period_ns': stream.SAMPLE_PERIOD_NS,
        'volts_per_code': digital._LSB_V, 'contact_ids': list(digital.CONTACT_IDS),
        'digital_profile_sha256': digital.PROFILE_SHA256, 'digital_timing_sha256': digital.TIMING_SHA256,
        'readout_source_sha256': dict(stream._CONTEXT_SOURCES),
        # Deliberately stale observed groups must never drive fresh detection.
        'activity_groups': [[1, 2, True]], 'pivot_activity_index': 0}
    return clock, metadata


def independent_groups(clock, baseline):
    centered = np.array([clock.codes[face].sum(axis=0) for face in pulse_stream._FACES])*digital._LSB_V
    centered -= np.array([baseline[face].sum() for face in pulse_stream._FACES])[:, None]
    delayed = np.pad(centered[:, :-1], ((0, 0), (1, 0)))
    corrected = np.cumsum(centered-math.exp(-stream.SAMPLE_PERIOD_NS/digital._TAU)*delayed, axis=1)
    fast = np.array([digital._moving_average(row, pulse_stream._FAST_SAMPLES) for row in corrected])
    change = np.diff(fast, axis=1)[:, 1:]/pulse_stream._SLOW_GAIN
    groups = []
    stream._register_groups(groups, clock.first+2, change, pulse_stream.trigger_threshold('standard'))
    return groups


class ConditionalADCSelectorTests(unittest.TestCase):
    def test_independent_activity_clock_and_original_full_readout_card_policy_match(self):
        clock, metadata = fixture()
        baseline, old_groups, _, _ = stream._find_activity(clock, 113)
        np.testing.assert_array_equal(baseline, metadata['acquisition_baseline_v'])
        oracle = independent_groups(clock, baseline)
        self.assertEqual(oracle, old_groups)
        result = selector.ConditionalSelector(metadata, GEOMETRY).evaluate(clock.codes)
        self.assertEqual(result['activity_groups'], [list(g) for g in oracle])
        self.assertEqual(result['history_qualification'], 'not_evaluated')
        contexts = stream._contexts(clock, old_groups)
        self.assertEqual(len(result['triggers']), len(contexts))
        self.assertEqual(len(contexts), 1)
        for row, context in zip(result['triggers'], contexts, strict=True):
            context.codes = clock.codes[:, context.lo-clock.first:context.hi-clock.first]
            reference = stream._context_readout(context, clock, old_groups, baseline)
            card = dual._trigger_card(reference, dual._strip_neighbors(GEOMETRY), geometry=GEOMETRY)
            steps = reference['face_step_keV']
            rejection = ('no_persistent_coincident_charge_step' if steps is not None and
                         min(steps) < stream.MIN_COLLECTED_KEV else None)
            keep, reason = storage.candidate_decision(card, rejection_reason=rejection)
            self.assertEqual(row['readout'], reference)
            self.assertEqual(row['card'], card)
            self.assertEqual(row['decision'], 'candidate' if keep else 'rejected')
            self.assertEqual(row['reason'], reason)
            self.assertEqual(row['context_bounds'], [context.lo, context.hi])
            self.assertEqual(row['trigger_time_ns'], float(clock.sample_time_ns(old_groups[context.pivot][0])))
            self.assertGreater(reference['channels'][2]['fast_signal_keV_equiv'], 0.)
            self.assertGreater(reference['channels'][2]['slow_energy_keV'], 0.)
        self.assertIs(result['retained_at_least_one'], True)

    def test_new_codes_redetect_shifted_groups_instead_of_reusing_observed_groups(self):
        clock, metadata = fixture()
        shifted, _ = fixture(onset=8177.3)
        reader = selector.ConditionalSelector(metadata, GEOMETRY)
        original = reader.evaluate(clock.codes); new = reader.evaluate(shifted.codes)
        metadata['activity_groups'] = original['activity_groups']
        new = selector.ConditionalSelector(metadata, GEOMETRY).evaluate(shifted.codes)
        self.assertEqual(new['activity_groups'], [[start+3, end+3, coincident]
            for start, end, coincident in original['activity_groups']])
        self.assertAlmostEqual(new['triggers'][0]['trigger_time_ns']-original['triggers'][0]['trigger_time_ns'], 60., places=9)

    def test_finite_missing_support_and_unclosed_edge_activity_are_unknown(self):
        clock, metadata = fixture(); reference = selector.ConditionalSelector(metadata, GEOMETRY).evaluate(clock.codes)
        lo, hi = reference['triggers'][0]['context_bounds']
        cropped = deepcopy(metadata); cropped.update(first_sample_index=lo+1, stop_sample_index=hi)
        result = selector.ConditionalSelector(cropped, GEOMETRY).evaluate(clock.codes[:, lo+1-clock.first:hi-clock.first])
        self.assertIsNone(result['retained_at_least_one'])
        self.assertEqual(result['triggers'][0]['decision'], 'unknown')
        self.assertIn('insufficient_adc_context_support', result['unknown_reasons'])
        stop = reference['activity_groups'][-1][1]+1
        edge = deepcopy(metadata); edge['stop_sample_index'] = stop
        result = selector.ConditionalSelector(edge, GEOMETRY).evaluate(clock.codes[:, :stop-clock.first])
        self.assertIsNone(result['retained_at_least_one'])
        self.assertTrue(result['unknown_activity_group_indices'])
        self.assertIn('right_activity_boundary_unclosed', result['unknown_reasons'])

    def test_no_coincidence_clean_single_and_multistrip_use_original_policy(self):
        for kind, expected, reason in (('quiet', False, None), ('one_face', False, None),
                ('single', False, 'qualified_single_strip_pair'), ('multi', True, 'multistrip_imaging_candidate')):
            with self.subTest(kind=kind):
                clock, metadata = fixture(kind)
                result = selector.ConditionalSelector(metadata, GEOMETRY).evaluate(clock.codes)
                self.assertIs(result['retained_at_least_one'], expected)
                if reason is None:
                    self.assertEqual(result['observed_trigger_count'], 0)
                else:
                    self.assertEqual(result['triggers'][0]['reason'], reason)

    def test_explicit_missing_history_and_unknown_draws_preserve_original_denominator(self):
        clock, metadata = fixture()
        history = missing.MissingHistory(20000.)
        history.add(8000., 8100., 600.)
        result = selector.ConditionalSelector(metadata, GEOMETRY, missing_history=history).evaluate(clock.codes)
        self.assertIsNone(result['retained_at_least_one'])
        self.assertEqual(result['triggers'][0]['decision'], 'unknown')
        self.assertEqual(result['triggers'][0]['reason'], 'unknown_native_history')
        quiet, _ = fixture('quiet'); edge, _ = fixture(onset=19917.3)
        batch = selector.ConditionalSelector(metadata, GEOMETRY).evaluate_draws(np.stack((clock.codes, quiet.codes, edge.codes)))
        self.assertEqual([r['draw_index'] for r in batch['rows']], [0, 1, 2])
        self.assertEqual((batch['declared_draws'], batch['retained_draws'], batch['rejected_draws'], batch['unknown_draws']), (3, 1, 1, 1))
        self.assertIsNone(batch['conditional_retention_fraction'])
        self.assertEqual(batch['conditional_retention_fraction_bounds'], [1/3, 2/3])

    def test_measurement_period_lsb_and_profile_identity_mismatches_are_rejected(self):
        _, metadata = fixture()
        for field, bad in (('sample_period_ns', 10), ('volts_per_code', 2*digital._LSB_V),
                           ('digital_profile_sha256', '0'*64)):
            with self.subTest(field=field):
                changed = deepcopy(metadata); changed[field] = bad
                with self.assertRaises(ValueError):
                    selector.ConditionalSelector(changed, GEOMETRY)


if __name__ == '__main__':
    unittest.main()
