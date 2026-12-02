"""Re-detect normal activity and candidate cards in a finite all-contact context.

Only the saved clock, support and acquisition baseline are reused. Observed
activity groups never determine new groups. No samples outside the supplied
ADC support are fabricated, and a received-prefix watermark is not a final
acquisition boundary.
"""
from __future__ import annotations

import math

import numpy as np

import gegi_candidate_storage as storage
import gegi_digital_readout as digital
import gegi_dual_source as dual
import gegi_exposure_stream as stream
from gegi_imaging import MIN_COLLECTED_KEV
import gegi_pulse_stream as pulse

KIND = 'gegi_finite_conditional_adc_selector_v1'
SCOPE = ('Finite ADC DSP/card policy on the declared local activity-search support. '
         'No quiet samples or observed trigger groups are supplied outside that support. '
         'This is not whole-acquisition retention or a full-selector source normalizer.')


class ConditionalSelector:
    """Apply the unchanged normal selector to new codes on one original clock."""
    def __init__(self, context_metadata, channels, *, trigger_profile='standard', missing_history=None):
        if (context_metadata.get('sample_period_ns') != stream.SAMPLE_PERIOD_NS or
                context_metadata.get('volts_per_code') != digital._LSB_V or
                context_metadata.get('contact_ids') != list(digital.CONTACT_IDS) or
                context_metadata.get('digital_profile_sha256') != digital.PROFILE_SHA256 or
                context_metadata.get('digital_timing_sha256') != digital.TIMING_SHA256 or
                context_metadata.get('readout_source_sha256') != stream._CONTEXT_SOURCES):
            raise ValueError('Saved ADC context uses a different channel, sample period, quantizer or implementation identity.')
        self.first = context_metadata['first_sample_index']
        self.stop = context_metadata['stop_sample_index']
        live = context_metadata['acquisition_live_samples']; phase = context_metadata['adc_phase_ns']
        self.baseline = np.asarray(context_metadata['acquisition_baseline_v'], dtype=float).copy()
        if (any(type(value) is not int for value in (self.first, self.stop, live)) or
                not -stream.PREAMBLE_SAMPLES <= self.first < self.stop <= live or live <= 0 or
                self.stop-self.first < 3 or type(phase) not in (int, float) or
                not math.isfinite(phase) or not 0 <= phase < stream.SAMPLE_PERIOD_NS or
                self.baseline.shape != (34,) or not np.isfinite(self.baseline).all()):
            raise ValueError('Use the original finite ADC support, acquisition baseline and sample clock.')
        if sorted(row['id'] for row in channels) != list(digital.CONTACT_IDS):
            raise ValueError('Supply the original all34 channel geometry.')
        if missing_history is not None and not callable(getattr(missing_history, 'contains', None)):
            raise ValueError('Supply the original MissingHistory object or leave external history unevaluated.')
        self.clock = stream._SavedClock(live, float(phase))
        self.channels = channels; self.neighbors = dual._strip_neighbors(channels)
        self.threshold = pulse.trigger_threshold(trigger_profile)
        self.missing_history = missing_history
        self.recording_length_scope = context_metadata.get('recording_length_scope', 'not_supplied')
        self.history_qualification = 'not_evaluated' if missing_history is None else 'supplied_missing_history_mask'
        self.scope = SCOPE+(' External acquisition/native-history qualification is not evaluated.'
            if missing_history is None else ' The explicitly supplied external acquisition/native-history mask is applied.')

    def _checked_codes(self, codes, *, batched=False):
        codes = np.asarray(codes)
        shape = (34, self.stop-self.first)
        valid_shape = codes.ndim == 3 and len(codes) > 0 and codes.shape[1:] == shape if batched else codes.shape == shape
        if (not valid_shape or codes.dtype.kind not in 'iu' or
                np.any(codes < digital._ADC_MIN) or np.any(codes > digital._ADC_MAX)):
            raise ValueError('Supply original-range integer all34 ADC codes on the complete declared support.')
        return codes

    def evaluate(self, codes):
        """Return every re-detected coincident trigger and its local decision."""
        return self._evaluate(self._checked_codes(codes))

    def _evaluate(self, code):
        face_baseline = np.array([self.baseline[face].sum() for face in pulse._FACES])[:, None]
        face = stream._face_voltages(code)-face_baseline
        increments = face[:, 1:]-stream._ALPHA*face[:, :-1]
        change = (increments[:, 1:]+increments[:, :-1])/(pulse._FAST_SAMPLES*pulse._SLOW_GAIN)
        groups = []
        stream._register_groups(groups, self.first+2, change, self.threshold)
        open_groups = {}; unknown_reasons = []
        if groups and groups[0][0]-self.first <= pulse._QUIET_SAMPLES:
            open_groups.setdefault(0, []).append('left_activity_boundary_unclosed')
        if groups and self.stop-1-groups[-1][1] <= pulse._QUIET_SAMPLES:
            open_groups.setdefault(len(groups)-1, []).append('right_activity_boundary_unclosed')
        for reasons in open_groups.values():
            for reason in reasons:
                if reason not in unknown_reasons:
                    unknown_reasons.append(reason)
        triggers = []
        contexts = stream._contexts(self.clock, groups)
        slow_start, slow_stop = (value//stream.SAMPLE_PERIOD_NS for value in pulse._SLOW_NS)
        for trigger_id, context in enumerate(contexts, 1):
            start, end, _ = groups[context.pivot]
            # Check the unclipped supports too: a prefix/final clock may clip
            # _contexts, but it does not supply the missing ADC samples.
            required_lo = min(start+slow_start-pulse._SLOW_LOOKBACK-1,
                groups[context.neighboring.start][0]-(pulse._QUIET_SAMPLES+pulse._FAST_SAMPLES+2))
            required_hi = max(start+slow_stop,
                groups[context.neighboring.stop-1][1]+2*pulse._QUIET_SAMPLES)+1
            row = {'trigger_id': trigger_id, 'activity_group_index': context.pivot,
                'trigger_start_index': start, 'trigger_time_ns': float(self.clock.sample_time_ns(start)),
                'rise_end_ns': float(self.clock.sample_time_ns(end)), 'decision': 'unknown', 'reason': None,
                'context_bounds': [context.lo, context.hi], 'required_sample_bounds': [required_lo, required_hi],
                'readout': None, 'card': None, 'context': None}
            if (required_lo < self.first or required_hi > self.stop or
                    context.lo < self.first or context.hi > self.stop):
                row['reason'] = 'insufficient_adc_context_support'
            elif any(index in open_groups for index in context.neighboring):
                row['reason'] = 'unclosed_activity_group'
            else:
                context.codes = code[:, context.lo-self.first:context.hi-self.first]
                event = stream._context_readout(context, self.clock, groups, self.baseline)
                steps = event['face_step_keV']
                reason = ('no_persistent_coincident_charge_step'
                    if steps is not None and min(steps) < MIN_COLLECTED_KEV else None)
                card = dual._trigger_card(event, self.neighbors, geometry=self.channels)
                history_unknown = self.missing_history is not None and self.missing_history.contains(
                    event['rise_end_ns'], trigger_time_ns=event['trigger_time_ns'])
                keep, decision_reason = storage.candidate_decision(card,
                    rejection_reason='unknown_native_history' if history_unknown else reason)
                saved = stream.readout_context(context, self.clock, groups, self.baseline,
                    trigger_id=trigger_id, rejection_reason=reason)
                row.update(trigger_time_ns=event['trigger_time_ns'], rise_end_ns=event['rise_end_ns'],
                    decision='unknown' if history_unknown else 'candidate' if keep else 'rejected',
                    reason=decision_reason, readout_rejection_reason=reason, readout=event, card=card,
                    context={key: value for key, value in saved.items() if key != 'adc_codes'})
            if row['decision'] == 'unknown' and row['reason'] not in unknown_reasons:
                unknown_reasons.append(row['reason'])
            triggers.append(row)
        retained = (True if any(row['decision'] == 'candidate' for row in triggers) else
                    None if unknown_reasons else False)
        return {'kind': KIND, 'execution_status': 'completed',
            'activity_groups': [list(group) for group in groups], 'triggers': triggers,
            'observed_trigger_count': len(triggers),
            'unconfirmed_activity_count': sum(not group[2] for group in groups),
            'unknown_activity_group_indices': sorted(open_groups), 'unknown_reasons': unknown_reasons,
            'retained_at_least_one': retained,
            'trigger_outcome': 'no_trigger' if not triggers else 'single_trigger' if len(triggers) == 1 else 'multiple_triggers',
            'search_sample_bounds': [self.first+1, self.stop-1],
            'activity_change_sample_bounds': [self.first+2, self.stop],
            'sample_bound_convention': 'Half-open absolute ADC sample indices; trigger starts are one sample before change indices.',
            'provided_sample_bounds': [self.first, self.stop],
            'recording_length_scope': self.recording_length_scope,
            'history_qualification': self.history_qualification, 'scope': self.scope}

    def evaluate_draws(self, codes):
        """Retain every declared draw and bound local retention with unknowns."""
        codes = self._checked_codes(codes, batched=True)
        rows = [{'draw_index': index, **self._evaluate(code)} for index, code in enumerate(codes)]
        count = len(rows)
        kept = sum(row['retained_at_least_one'] is True for row in rows)
        rejected = sum(row['retained_at_least_one'] is False for row in rows)
        unknown = count-kept-rejected
        return {'kind': KIND+'_draws', 'rows': rows, 'declared_draws': count,
            'retained_draws': kept, 'rejected_draws': rejected, 'unknown_draws': unknown,
            'conditional_retention_fraction': kept/count if not unknown else None,
            'conditional_retention_fraction_bounds': [kept/count, (kept+unknown)/count],
            'history_qualification': self.history_qualification, 'scope': self.scope}
