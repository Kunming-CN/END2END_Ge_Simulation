"""One quiet-start population factor on the union of original ADC variables.

This is a given-population finite-window factor, not a population integral or
whole-acquisition likelihood. Original acquisition baseline vectors are fixed
selector covariates; their estimation process is not reconstructed here.
"""
from __future__ import annotations

from contextlib import closing
from copy import deepcopy
import math
from pathlib import Path

import numpy as np

import gegi_adc_measurement_kernel as kernel
import gegi_candidate_storage as candidates
from gegi_conditional_adc_selector import ConditionalSelector
import gegi_digital_readout as digital
import gegi_event_store as storage
from gegi_full_context_selection_mass import anchor_event
import gegi_known_history_context as known
import scenario_workflow as W

KIND = 'gegi_given_population_joint_adc_factor_v1'
OBSERVATION_KIND = 'gegi_original_adc_union_observation_v1'
MEASUREMENT_KIND = 'gegi_quiet_start_population_union_adc_target_v1'
QUIET_STATE = 'quiet_zero_at_t0'
PARENT_RESPONSE = 'gegi_complete_parent_population_response_v1'
INVENTORY_RESPONSE = 'gegi_inventory_and_parent_population_response_v1'
NOISE_DOMAIN = 0x4A4F494E
SCOPE = ('Given one bound complete population, all selected original ADC windows form one '
    'deduplicated finite-window observation under an explicitly quiet electronic state at t0. '
    'Every original pre frame is observed, with no per-event tail nuisance or D(pre) conditioning. '
    'The selector uses the original acquisition baseline as a fixed known covariate, not a '
    'reconstruction of its whole-acquisition estimation process. Noise is sampled once per '
    'union channel/sample and shared by all original-anchor finite-context decisions. This '
    'factor is a different measurement from flat-tail conditional single-event results. It '
    'is not an integrated source likelihood, whole-acquisition selection, physical-event '
    'independence, stable source-position inference, source accuracy or uncertainty coverage.')


def _bound(root, binding):
    path = W.safe_path(root, binding['ref'])
    W.require(W.sha(path) == binding['sha256'], 'A bound joint-factor input changed: ' + binding['ref'])
    return path


def _read(root, binding):
    return W.read(_bound(root, binding))


def _codes_sha(codes):
    return storage.sha(np.asarray(codes, dtype='<i2', order='C').tobytes())


def _quiet(state):
    W.require(type(state) is dict and state.get('kind') == QUIET_STATE and
        type(state.get('t0_ns')) in (int, float) and math.isfinite(state['t0_ns']),
        'Explicitly declare electronic_initial_state={kind:quiet_zero_at_t0,t0_ns:...}.')
    return deepcopy(state)


def _sources():
    names = ('gegi_population_joint_adc.py', 'gegi_adc_measurement_kernel.py',
        'gegi_candidate_storage.py', 'gegi_conditional_adc_selector.py',
        'gegi_digital_readout.py', 'gegi_full_context_selection_mass.py',
        'gegi_known_history_context.py', 'gegi_event_store.py', 'scenario_workflow.py')
    return {'tools/' + name: W.sha(Path(__file__).with_name(name)) for name in names}


def save_factor(root, output, value):
    """Save a new JSON factor/decision receipt; never replace old science."""
    root = Path(root).resolve(); output = Path(output).resolve()
    W.require(output.is_relative_to(root / '.local') and not output.exists(),
        'Save a new project-local joint-factor receipt without replacing an existing result.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as target:
        target.write(W.encoded(value))
    return {'ref': output.relative_to(root).as_posix(), 'sha256': W.sha(output)}


def load_observations(root, archive_binding, selected_original_trigger_ids, *, electronic_initial_state):
    """Read every selected original window and merge shared integer sample indices.

    Returned arrays stay in memory; ``identity`` is compact JSON provenance.
    Missing/rejected original observations make the complete factor unavailable.
    Overlap disagreement is an input-integrity error, never a second observation.
    """
    root = Path(root).resolve(); state = _quiet(electronic_initial_state)
    ids = selected_original_trigger_ids
    W.require(type(ids) is list and ids and len(set(ids)) == len(ids) and
        all(type(tid) is int and tid > 0 for tid in ids), 'Keep the full distinct original-ID group in its declared order.')
    path = _bound(root, archive_binding); summary = candidates.store_summary(path)
    W.require(summary['status'] == 'completed', 'Use the completed immutable candidate archive.')
    windows, public, common = [], [], None
    shared_keys = ('kind', 'sample_period_ns', 'adc_phase_ns', 'volts_per_code', 'contact_ids',
        'digital_profile_sha256', 'digital_timing_sha256', 'readout_source_sha256')
    with closing(candidates._open_readonly(path)) as db:
        for tid in ids:
            stored = db.execute('SELECT adc_sha256,record_sha256 FROM triggers WHERE trigger_id=?', (tid,)).fetchone()
            if stored is None:
                public.append({'original_trigger_id': tid, 'status': 'unknown_original_id_absent'})
                continue
            record = candidates.load_candidate(path, tid)
            W.require(record['trigger_id'] == tid, 'Keep the original trigger ID.')
            event = {'original_trigger_id': tid, 'original_archive_adc_sha256': stored[0],
                'original_archive_record_sha256': stored[1], 'decision': record['decision']}
            if record['decision'] != 'candidate':
                event.update(status='unavailable_original_adc_not_retained', reason=record['reason'])
                public.append(event); continue
            context = record['context']; codes = np.asarray(context['adc_codes'])
            first, stop = context['first_sample_index'], context['stop_sample_index']
            identity = {key: deepcopy(context[key]) for key in shared_keys}
            W.require(context['readout_trigger_id'] == tid and context['contact_ids'] == list(digital.CONTACT_IDS) and
                type(first) is int and type(stop) is int and first < stop and
                codes.shape == (34, stop-first) and codes.dtype == np.dtype('<i2'),
                'Keep each complete original all34 ADC window and its integer sample support.')
            if common is None:
                common = identity
            W.require(common == identity, 'All windows must share the exact acquisition clock and ADC operator.')
            period, phase = context['sample_period_ns'], context['adc_phase_ns']
            W.require(type(period) in (int, float) and math.isfinite(period) and period > 0 and
                type(phase) in (int, float) and math.isfinite(phase) and math.isfinite(record['trigger_time_ns']),
                'Use the original finite sample clock and trigger times.')
            anchor = int(round((record['trigger_time_ns']-phase)/period))
            W.require(first <= anchor < stop and anchor*period+phase == record['trigger_time_ns'],
                'Keep the exact original integer trigger anchor without shifting samples.')
            metadata = {key: deepcopy(value) for key, value in context.items() if key != 'adc_codes'}
            event.update(status='available_original_full_context', trigger_time_ns=record['trigger_time_ns'],
                anchor_index=anchor, first_sample_index=first, stop_sample_index=stop,
                full_shape=list(codes.shape), context_metadata_sha256=W.digest(metadata),
                selector_covariates={key: deepcopy(context[key]) for key in
                    ('acquisition_baseline_v', 'acquisition_live_samples')})
            public.append(event); windows.append({'event': event, 'metadata': metadata, 'codes': codes})
    indices = (np.unique(np.concatenate([np.arange(row['event']['first_sample_index'], row['event']['stop_sample_index'], dtype=np.int64)
        for row in windows])) if windows else np.asarray([], dtype=np.int64))
    codes = np.zeros((34, len(indices)), dtype='<i2'); assigned = np.zeros(len(indices), dtype=bool)
    for row in windows:
        event = row['event']; columns = np.searchsorted(indices,
            np.arange(event['first_sample_index'], event['stop_sample_index'], dtype=np.int64))
        old = assigned[columns]
        W.require(np.array_equal(codes[:, columns[old]], row['codes'][:, old]),
            'Overlapping original windows disagree on a shared channel/sample ADC variable.')
        codes[:, columns] = row['codes']; assigned[columns] = True
        event['union_columns'] = columns.tolist(); row['union_columns'] = columns
    W.require(assigned.all(), 'Every union sample must be an actual archived observation.')
    times = indices.astype(float) * common['sample_period_ns'] + common['adc_phase_ns'] if common else np.asarray([], dtype=float)
    W.require(np.isfinite(times).all() and np.all(times >= state['t0_ns']),
        'The quiet-start target cannot infer observed samples before its explicitly declared electronic t0.')
    unavailable = [row['original_trigger_id'] for row in public if row['status'] != 'available_original_full_context']
    identity = {'kind': OBSERVATION_KIND, 'archive': deepcopy(archive_binding),
        'selected_original_trigger_ids': deepcopy(ids), 'electronic_initial_state': state,
        'events': public, 'shared_clock_and_adc_operator': common, 'union_sample_indices': indices.tolist(),
        'absolute_sample_times_ns_sha256': known._array_sha(times), 'full_shape': list(codes.shape),
        'union_adc_codes_sha256': _codes_sha(codes), 'union_adc_code_count': int(codes.size),
        'unavailable_original_trigger_ids': unavailable,
        'sample_reuse_rule': 'A shared absolute channel/sample index is observed and noised once, regardless of window membership.',
        'pre_frame_rule': 'All original pre frames are observed bins; none condition a separate tail-state posterior.',
        'selector_baseline_policy': 'Each window retains its original acquisition_baseline_v and acquisition_live_samples received-prefix watermark as fixed selector covariates; neither is shared, averaged or re-estimated. Baseline estimation outside the union is not reconstructed.',
        'status': 'unavailable_original_observation' if unavailable else 'available_original_adc_union'}
    codes.setflags(write=False); times.setflags(write=False); indices.setflags(write=False)
    return {'kind': OBSERVATION_KIND, 'identity': identity, 'codes': codes,
        'absolute_sample_times_ns': times, 'sample_indices': indices, 'windows': windows}


def _check_parent_origins(root, identity, t0):
    roster = _read(root, identity['population_roster']); _bound(root, identity['population_model'])
    W.require(roster['kind'] == 'gegi_saved_complete_parent_population_roster_v1' and
        roster['population_model'] == identity['population_model'] and roster['sources'] == identity['sources'] and
        roster['counts'] == identity['counts'] and len(roster['parents']) == len(identity['parents']),
        'Bind the complete parent roster behind this authenticated population response.')
    W.require(all(source['parent_birth_interval_ns'][0] >= t0 for source in identity['sources']),
        'Every declared new-parent origin interval must begin at or after electronic t0.')
    for entry, receipt in zip(roster['parents'], identity['parents'], strict=True):
        W.require(all(entry[key] == receipt[key] for key in ('population_parent_id', 'source_id',
            'source_draw_ordinal', 'library_parent_id', 'parent_birth_absolute_ns')) and entry['parent_birth_absolute_ns'] >= t0,
            'No source parent may be moved before the declared quiet electronic start.')
        W.require(receipt['parent_response']['identity']['parent_onset_absolute_ns'] == entry['parent_birth_absolute_ns'],
            'The authenticated complete-parent response must retain its declared absolute decay origin.')


def _check_origins(root, receipt, t0):
    identity = receipt['identity']
    if receipt['kind'] == PARENT_RESPONSE:
        W.require(identity['kind'] == PARENT_RESPONSE and receipt['status'] in ('available_population_response',
            'available_zero_population_response', 'unknown_population_response'), 'Retain the explicit complete-parent population response status.')
        _check_parent_origins(root, identity, t0)
        return receipt['status'] in ('available_population_response', 'available_zero_population_response')
    W.require(receipt['kind'] == INVENTORY_RESPONSE,
        'Use an authenticated complete parent-population or inventory-plus-parent population response.')
    W.require(identity['kind'] == INVENTORY_RESPONSE and receipt['status'] in ('available_inventory_population_response',
        'available_zero_inventory_population_response', 'unknown_inventory_population_response'),
        'Retain the explicit complete inventory-plus-parent response status.')
    roster = _read(root, identity['population_roster']); _bound(root, identity['population_model'])
    base = identity['new_parent_response']; _check_parent_origins(root, base, t0)
    W.require(roster['kind'] == 'gegi_saved_inventory_and_parent_population_roster_v1' and
        roster['population_model'] == identity['population_model'] and roster['new_parent_roster'] == base['population_roster'] and
        roster['inventories'] == identity['initial_inventory_sources'] and roster['counts'] == identity['counts'] and
        len(roster['initial_daughters']) == len(identity['initial_daughter_responses']) and
        all(source['initial_time_ns'] >= t0 and source['decay_interval_ns'][0] >= t0 for source in identity['initial_inventory_sources']),
        'Keep separate initial-stock and new-parent origins at or after the explicitly quiet electronic t0.')
    for entry, response in zip(roster['initial_daughters'], identity['initial_daughter_responses'], strict=True):
        W.require(all(entry[key] == response[key] for key in ('population_daughter_id', 'inventory_id',
            'inventory_draw_ordinal', 'decay_absolute_ns')) and entry['initial_time_ns'] >= t0 and
            entry['decay_absolute_ns'] >= t0 and
            response['daughter_response']['identity']['parent_onset_absolute_ns'] == entry['decay_absolute_ns'],
            'Initial daughter deaths remain separate complete families on their original absolute clock.')
    return receipt['status'] in ('available_inventory_population_response', 'available_zero_inventory_population_response')


class JointPopulationADC:
    """Exact union-bin probability and one shared finite-anchor selector draw law."""
    def __init__(self, root, observation, population_response_binding, mean_V, *, electronic_initial_state):
        self.root = Path(root).resolve(); self.observation = observation
        state = _quiet(electronic_initial_state); original = observation['identity']
        W.require(observation.get('kind') == OBSERVATION_KIND and original['electronic_initial_state'] == state and
            _codes_sha(observation['codes']) == original['union_adc_codes_sha256'] and
            known._array_sha(observation['absolute_sample_times_ns']) == original['absolute_sample_times_ns_sha256'],
            'Retain the bound original ADC union and independently declared quiet electronic state.')
        response = _read(self.root, population_response_binding); identity = response['identity']
        available = _check_origins(self.root, response, state['t0_ns'])
        W.require(identity['clock'] == 'acquisition_absolute_ns' and
            identity['absolute_sample_times_ns_sha256'] == original['absolute_sample_times_ns_sha256'] and
            identity['full_shape'] == original['full_shape'] and
            (mean_V is not None) == available,
            'The complete population mean must use exactly the shared original observation sample clock.')
        mean = None if mean_V is None else np.asarray(mean_V, dtype=float).copy()
        W.require(mean is None or (list(mean.shape) == original['full_shape'] and np.isfinite(mean).all() and
            known._array_sha(mean) == identity['mean_V_sha256']), 'Keep the complete authenticated population mean; never substitute a partial sum.')
        if mean is not None:
            mean.setflags(write=False)
        self.mean = mean; self.available = available and not original['unavailable_original_trigger_ids']
        self.selectors = [(row, ConditionalSelector(row['metadata'], identity['channels'])) for row in observation['windows']]
        self.contract = {'kind': MEASUREMENT_KIND, 'observation': deepcopy(original),
            'population_response': deepcopy(population_response_binding),
            'population_response_identity_sha256': W.digest(identity),
            'population_response_summary': {'kind': response['kind'], 'status': response['status'],
                **{key: deepcopy(identity[key]) for key in ('clock', 'full_shape', 'mean_V_sha256',
                    'absolute_sample_times_ns_sha256', 'native_response_identity', 'counts')}},
            'electronic_initial_state': state, 'noise_sigma_V': kernel.SIGMA_V,
            'adc_lsb_V': digital._LSB_V, 'population_response_available': available,
            'selection_event': 'Intersection of each selected original anchor on its original finite context; False dominates, else any unknown remains unknown.',
            'initial_state_measure': 'Deterministic zero electronic pole state at t0, with all declared population currents thereafter; no per-event homogeneous tail nuisance.',
            'old_conditional_result_reuse': 'Unsupported different measurement: no D(pre), single-event ratio, normalizer or old noise reuse.',
            'scope': SCOPE}
        self.target_sha256 = W.digest(self.contract)

    def _base(self):
        return {'kind': KIND, 'measurement_kind': MEASUREMENT_KIND, 'common_target': deepcopy(self.contract),
            'common_target_sha256': self.target_sha256, 'selected_original_trigger_ids':
            deepcopy(self.observation['identity']['selected_original_trigger_ids']), 'source_sha256': _sources(), 'scope': SCOPE}

    def log_likelihood(self):
        """Raw exact probability of all union bins, including every original pre frame."""
        result = {**self._base(), 'kind': KIND + '_numerator', 'new_native': 0, 'new_noise': 0}
        if not self.available:
            return {**result, 'status': 'unknown_complete_joint_factor', 'log_probability': None, 'new_scores': 0}
        values = kernel.adc_log_probabilities(self.observation['codes'], self.mean)
        return {**result, 'status': 'completed_given_population_union_probability', 'log_probability': float(values.sum()),
            'per_contact_log_probability': values.sum(axis=1).tolist(), 'observed_adc_code_count': int(values.size),
            'new_scores': 1, 'factor_rule': 'One exact-bin probability per unique channel/sample; no product of saved event ratios.'}

    def evaluate_selection(self, *, count, seed, batch_size=32):
        """Explicit new shared-noise draws; retain every per-ID decision and joint flag."""
        W.require(type(count) is int and count > 0 and type(batch_size) is int and batch_size > 0 and
            type(seed) is int and 0 <= seed < 2**64, 'Declare positive joint noise count/batch size and an explicit uint64 seed.')
        result = {**self._base(), 'kind': KIND + '_selection', 'declared_draws': count, 'noise_seed': seed,
            'rng_kind': 'numpy.random.PCG64', 'numpy_version': np.__version__, 'noise_domain': NOISE_DOMAIN,
            'noise_rule': 'One independent Gaussian per union contact/sample, with PCG64([seed,contact_id,domain]); overlapping windows reuse that same code.',
            'new_native': 0, 'new_scores': 0}
        if not self.available:
            return {**result, 'status': 'unknown_complete_joint_factor', 'evaluated_draws': 0, 'selected_count': 0,
                'rejected_count': 0, 'unknown_count': count, 'new_noise': 0, 'rows': [],
                'selected_frequency': None, 'selected_frequency_unknown_bounds': [0., 1.]}
        streams = [np.random.Generator(np.random.PCG64([seed, cid, NOISE_DOMAIN])) for cid in digital.CONTACT_IDS]
        before = [deepcopy(rng.bit_generator.state) for rng in streams]; rows = []; selected = unknown = 0
        for start in range(0, count, batch_size):
            size = min(batch_size, count-start); volts = np.broadcast_to(self.mean, (size, *self.mean.shape)).copy()
            for contact, rng in enumerate(streams):
                volts[:, contact] += rng.normal(0., kernel.SIGMA_V, (size, self.mean.shape[1]))
            codes = digital._digitize(volts)[0].astype('<i2')
            for offset, union in enumerate(codes):
                events, flags = [], []
                for window, selector in self.selectors:
                    event = window['event']; decision = selector.evaluate(union[:, window['union_columns']])
                    flag = anchor_event(decision, event['anchor_index']); flags.append(flag)
                    events.append({'original_trigger_id': event['original_trigger_id'], 'anchor_index': event['anchor_index'],
                        'selected_at_original_anchor': flag, 'selection': decision})
                flag = False if any(value is False for value in flags) else None if any(value is None for value in flags) else True
                selected += flag is True; unknown += flag is None
                rows.append({'draw_ordinal': start+offset, 'union_adc_codes_sha256': _codes_sha(union),
                    'selected_at_all_original_anchors': flag, 'events': events})
        p = selected/count
        return {**result, 'status': 'completed_with_unknown_selection' if unknown else 'completed_given_population_joint_selection',
            'evaluated_draws': count, 'selected_count': selected, 'rejected_count': count-selected-unknown,
            'unknown_count': unknown, 'selected_frequency': p, 'selected_frequency_unknown_bounds': [p, (selected+unknown)/count],
            'known_indicator_mcse': math.sqrt(p*(1-p)/(count-1)) if count > 1 else None,
            'frequency_scope': 'Finite shared-noise Monte Carlo frequencies and unknown accounting, not true-zero probabilities, confidence bounds or source accuracy.',
            'rng_states_before': before, 'rng_states_after': [deepcopy(rng.bit_generator.state) for rng in streams],
            'rows': rows, 'new_noise': count}
