"""Read-only full34 response and conditional ADC context for one declared chain.

The native read path imports no chain-density/preparation or SciPy module.
Native internal photon-flight offsets already belong to the sealed group.
Only the explicit first-interaction absolute onset is applied when sampling.
The optional conditional ADC context lazily composes the existing known-history
engine with an identically zero extra trial, including known chain means on pre
frames. No parent library, source weights, chain-length/order/onset priors or
physical density factors are fabricated or implicitly applied.
"""
from __future__ import annotations

from copy import deepcopy
import json
import math
from pathlib import Path
import sqlite3

import numpy as np

import gegi_calibration_admission as admission
import gegi_digital_readout as digital
import gegi_event_store as storage
import gegi_pulse_stream as pulse
import scenario_workflow as W

KIND = 'gegi_declared_photon_chain_response_v1'
MEASUREMENT_KIND = 'gegi_all_pre_codes_declared_photon_chain_adc_target_v1'
NATIVE_KIND = 'gegi_ordered_photon_chain_native_v1'
PREPARED_KIND = 'gegi_ordered_photon_chain_preparation_v1'
PASSIVE_NATIVE_KIND = 'gegi_declared_passive_photon_chain_native_v1'
PREPARED_KINDS = {NATIVE_KIND: PREPARED_KIND,
                  PASSIVE_NATIVE_KIND: 'gegi_declared_passive_photon_chain_preparation_v1'}
SCOPE = ('One independently declared ordered single-photon chain, with its exact sealed native '
    'group and all34 channels, sampled on the original absolute ADC clock. The chain mean '
    'covers all original pre/post samples; only residual homogeneous poles are marginalized. '
    'This is neither a nuclear parent library nor external-background generation. Density, '
    'first-onset, N/order/source priors, population weights, selector normalization and source '
    'inference are not included. Missing or failed native input is unknown, never a zero waveform.')


class ChainResponseUnavailable(ValueError):
    """The bound complete chain response cannot be supplied."""


def _need(condition, message):
    if not condition:
        raise ChainResponseUnavailable(message)


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _array_sha(value):
    return storage.sha(np.asarray(value, dtype='<f8', order='C'))


def _sources():
    return {'tools/'+Path(module.__file__).name: W.sha(module.__file__)
        for module in (admission, digital, storage, pulse, W)} | {'tools/'+Path(__file__).name: W.sha(__file__)}


class ChainResponseReader:
    """Read one sealed chain, reusing its prepared pulse per explicit lifetime."""
    def __init__(self, root, complete_binding, native_response_identity, channels):
        self.root = Path(root).resolve(); self.complete_binding = deepcopy(complete_binding)
        self.native_identity = deepcopy(native_response_identity); self.channels = deepcopy(channels)
        W.require([row['id'] for row in self.channels] == list(digital.CONTACT_IDS),
            'Supply the exact expected original all34 channel metadata in native order.')
        self.files = {}; self.documents = {}; self.store = None; self._pulse = None
        self._unavailable = None; self.complete = self.plan = self.prepared = None; self._group_receipt = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        if self.store is not None:
            self.store.close(); self.store = None

    def _bound(self, item):
        _need(type(item) is dict and set(item) == {'ref', 'sha256'}, 'Bind original chain inputs by exact ref/SHA256.')
        ref = item['ref']; path = W.safe_path(self.root, ref)
        if ref not in self.files:
            _need(path.is_file() and W.sha(path) == item['sha256'], 'A bound chain input is absent or changed: '+ref)
            self.files[ref] = deepcopy(item)
        else:
            _need(self.files[ref] == item, 'One chain input has conflicting hashes.')
        return path

    def _read(self, item):
        path = self._bound(item)
        if item['ref'] not in self.documents:
            self.documents[item['ref']] = W.read(path)
        return self.documents[item['ref']]

    def _load_group(self):
        if self._pulse is not None:
            return self._pulse
        complete = self._read(self.complete_binding); self.complete = complete
        native_kind = complete['kind']
        _need(native_kind in PREPARED_KINDS, 'Use the sealed active or passive/active one-chain native completion.')
        plan = self._read(complete['plan']); self.plan = plan
        prepared = self._read(complete['prepared']); self.prepared = prepared
        _need(plan['kind'] == native_kind+'_plan' and prepared['kind'] == PREPARED_KINDS[native_kind] and
            plan['prepared'] == complete['prepared'] and plan['geometry'] == prepared['geometry'] and
            plan['native_model'] == prepared['native_model'] and plan['native_request'] == prepared['native_request'] and
            complete['native_request'] == plan['local_native_request'] and
            complete['physical_status'] == plan['physical_status'] == prepared['status'] and
            plan['group'] == prepared['native_input']['group'],
            'Retain the exact prepared chain, group, native request, geometry and independent physical status.')
        folder = W.safe_path(self.root, self.complete_binding['ref']).parent
        for name, digest in complete['artifacts'].items():
            path = folder/name
            _need(path.resolve().is_relative_to(folder.resolve()), 'Keep native artifacts in their declared completion directory.')
            self._bound({'ref': path.relative_to(self.root).as_posix(), 'sha256': digest})
        request = self._read(complete['native_request']); original_request = self._read(plan['native_request'])
        _need(request == original_request and complete['native_request']['sha256'] == plan['native_request']['sha256'] and
            prepared['native_model'] == {'ref': request['model_ref'], 'sha256': request['model_sha256']} and
            request['field_cache']['model_sha256'] == request['model_sha256'] and
            request['numerics']['field_policy'] == 'reuse-only' and request['response_mode'] == 'native_signals_only_v1',
            'The saved chain must retain its actual model, fields and signals-only request.')
        group = plan['group']; record = complete['record']
        _need(group is not None and complete['native_ready'] is not None,
            'No native group was prepared; physical zero/unsupported input is not a positive-prior zero source atom.')
        input_sha = storage.sha(storage.encoded(group)); history = prepared['history']
        coordinates = prepared['native_input']['coordinate_evidence']
        _need(plan['input_sha256'] == record['input_sha256'] == input_sha and
            group['physical_history_sha256'] == storage.sha(storage.encoded(history)) and
            group['steps'] == history['native_steps_transport_world_mm'] and
            history['clock']['interaction_offsets_ns'][-1] <= group['horizon_ns'] == prepared['horizon_ns'] and
            coordinates['status'] == 'verified_exact_identity' and coordinates['geometry'] == plan['geometry'] and
            coordinates['native_model_sha256'] == request['model_sha256'] and
            coordinates['positions_copied_without_transform'] is True,
            'Retain every original chain deposit, internal flight clock and proven coordinate group.')
        ready = self._read(complete['native_ready'])
        actual = admission.native_response_identity(request, field_precision_bits=ready['fields']['precision_bits'])
        _need(actual == complete['native_response_identity'] == self.native_identity and
            ready['channels'] == complete['native_channels'] == self.channels and
            ready['request_sha256'] == complete['native_request']['sha256'] and
            ready['new_field_solve'] is False and complete['new_field_solve'] is False and
            ready['field_cache_sha256'] == actual['field_cache_sha256'] and
            ready['fields']['drift_precision_bits'] == actual['drift_precision_bits'] and
            ready['native_boundary_policy']['analytic_semiconductor_boundary'] == actual['analytic_semiconductor_boundary'] and
            all(ready['source_code_sha256'].get(key) == digest for key, digest in actual['source_sha256'].items()),
            'The saved response must match the expected model/field/arithmetic and every original native channel.')
        path = self._bound(complete['native_store'])
        _need(path.parent == folder and complete['artifacts'].get(path.name) == complete['native_store']['sha256'],
            'Bind the sealed native event store named by the chain completion.')
        store = object.__new__(storage.Store); store.path = path
        store.db = sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True); self.store = store
        identity = store.db.execute('SELECT body FROM identity WHERE singleton=1').fetchone()
        seal = store.db.execute('SELECT body FROM completion WHERE singleton=1').fetchone()
        _need(identity is not None and seal is not None, 'Read only the original sealed native store.')
        identity = json.loads(identity[0])['identity']; seal = json.loads(seal[0])
        _need(identity == {'plan_sha256': complete['plan']['sha256'], 'request_sha256': plan['native_request']['sha256'],
            'prepared_sha256': complete['prepared']['sha256']} and
            seal == {'plan': complete['plan'], 'prepared': complete['prepared'], 'record': record},
            'The store seal/identity must bind the exact original chain plan, request and completion.')
        event_id, group_id = group['event_id'], group['group_id']
        _need(list(store.keys()) == [(event_id, group_id)] and store.has(event_id, group_id, input_sha),
            'Keep exactly the one declared native chain group, including saved failures.')
        event, signals = store.read(event_id, group_id, with_signals=True)
        _need(event['event_id'] == record['event_id'] == event_id and record['group_id'] == group_id and
            event['input_group'] == group and event['input_event_sha256'] == input_sha and
            record['native_qualified'] is True and record['terminal_contacts_complete'] is True and
            digital.terminal_contacts_complete(event) and signals is not None,
            'Missing/failed native channels leave the whole chain response unknown, never zero-filled.')
        self._pulse = pulse.prepare_native(signals, self.channels, terminal_complete=True)
        self._group_receipt = {'native_store': deepcopy(complete['native_store']),
            'native_request': deepcopy(complete['native_request']), 'native_ready': deepcopy(complete['native_ready']),
            'event_id': event_id, 'group_id': group_id, 'input_sha256': input_sha,
            'native_status': event['status'], 'terminal_contacts_complete': True,
            'signed_native_waveforms_sha256': storage.sha(storage.encoded(signals)),
            'native_last_knot_ns': float(self._pulse.time_ns[-1]), 'coordinate_evidence': deepcopy(coordinates)}
        return self._pulse

    def sample(self, times_from_trigger_ns, *, trigger_time_ns, first_interaction_onset_absolute_ns):
        """Return (receipt, full34-by-T volts or None) without starting native work."""
        times = np.asarray(times_from_trigger_ns, dtype=float)
        W.require(times.ndim == 1 and len(times) >= 3 and np.isfinite(times).all() and
            np.all(np.diff(times) > 0.) and _finite(trigger_time_ns) and _finite(first_interaction_onset_absolute_ns),
            'Supply the complete original increasing ADC times and explicit absolute first-interaction onset.')
        absolute = times+trigger_time_ns
        W.require(np.isfinite(absolute).all(), 'The original absolute ADC clock must remain finite.')
        mean = None; unavailable = []
        if self._unavailable is None:
            try:
                prepared = self._load_group(); mean = np.zeros((34, len(times)))
                active = absolute >= first_interaction_onset_absolute_ns
                mean[:, active] = pulse._sample_pulse(prepared, absolute[active]-first_interaction_onset_absolute_ns)
                _need(np.isfinite(mean).all(), 'The complete sampled chain voltage is nonfinite.')
                mean.setflags(write=False)
            except (ChainResponseUnavailable, OSError, sqlite3.Error, ValueError, W.ControlError) as error:
                self._unavailable = {'status': 'unknown_chain_native_response', 'reason': str(error)}; mean = None
        if self._unavailable is not None:
            unavailable.append(deepcopy(self._unavailable))
        history = None if self.prepared is None else self.prepared['history']
        identity = {'kind': KIND, 'complete': deepcopy(self.complete_binding),
            'plan': None if self.complete is None else deepcopy(self.complete['plan']),
            'prepared': None if self.complete is None else deepcopy(self.complete['prepared']),
            'physical_preparation_kind': None if self.prepared is None else self.prepared['kind'],
            'physical_model': None if self.prepared is None else self.prepared['source_model'],
            'chain': None if history is None else {key: deepcopy(history[key]) for key in
                ('history_id', 'source_id', 'branch', 'vertex_count', 'incident_keV', 'source_mm', 'status', 'coordinate_frame', 'clock')},
            'first_interaction_onset_absolute_ns': float(first_interaction_onset_absolute_ns),
            'trigger_time_ns': float(trigger_time_ns), 'sample_times_from_trigger_ns': times.tolist(),
            'sample_times_from_trigger_ns_sha256': _array_sha(times),
            'absolute_sample_times_ns_sha256': _array_sha(absolute), 'full_shape': [34, len(times)],
            'native_response_identity': deepcopy(self.native_identity), 'channels': deepcopy(self.channels),
            'group': deepcopy(self._group_receipt), 'unavailable_components': unavailable,
            'role': 'one_declared_ordered_single_photon_chain', 'clock': 'acquisition_absolute_ns',
            'mean_V_sha256': None if mean is None else _array_sha(mean),
            'onset_rule': 'Add first_interaction_onset_absolute_ns once at the first active Ge interaction. All active-vertex relative L/c is already in the sealed native group; preceding source/passive flight is not added again.'}
        receipt = {'kind': KIND, 'status': 'unknown_chain_response' if mean is None else 'available_chain_response',
            'identity': identity, 'physical_status': None if self.complete is None else self.complete['physical_status'],
            'unavailable_components': unavailable, 'source_sha256': _sources(),
            'input_bindings': list(self.files.values()), 'new_field_solve': False,
            'new_transport': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'scope': SCOPE}
        return receipt, mean


def pre_evidence(response):
    """Extract already-computed all34 pre integrals; no new quadrature call."""
    contacts = response.get('per_contact')
    base = {'status': 'unknown_pre_evidence', 'log_scaled_evidence': None,
        'scale': 'D_scaled=D_raw/LSB^(2*34), in the same first-two-pre-mean residual coordinates.',
        'scope': 'Saved deterministic pre-quadrature evidence for the declared chain target; not Monte Carlo variance or a confidence bound.'}
    if not contacts or [row['contact_id'] for row in contacts] != list(range(1, 35)):
        return {**base, 'reason': 'The declared chain has no saved complete all34 pre-integral records.'}
    integrals = [row['pre_signal_integral'] for row in contacts]
    if not all(row['status'] == 'completed' and _finite(row.get('log_probability')) for row in integrals):
        return {**base, 'reason': 'At least one original pre integral is unresolved.', 'contact_integrals': deepcopy(integrals)}
    values = [row['log_probability'] for row in integrals]
    return {**base, 'status': 'available_saved_pre_evidence', 'log_scaled_evidence': math.fsum(values),
        'contact_log_integrals': values, 'contact_integrals': deepcopy(integrals)}


class ChainHistoryContext:
    """Lazy composition of the existing exact ADC engine with zero extra trial."""
    def __init__(self, receipt, mean_V, context_metadata, *, onset_support_ns,
                 quadrature_orders=(12, 24, 48), quadrature_log_tolerance=1.e-6):
        import gegi_known_history_context as known
        import gegi_conditional_adc_selector as selector
        W.require(receipt.get('kind') == KIND, 'Use the authenticated complete declared-chain response.')
        identity = receipt['identity']; self.receipt = deepcopy(receipt); self.metadata = deepcopy(context_metadata)
        self.channels = deepcopy(identity['channels']); self.trigger_time_ns = identity['trigger_time_ns']
        times = (np.arange(context_metadata['first_sample_index'], context_metadata['stop_sample_index'])*
            context_metadata['sample_period_ns']+context_metadata['adc_phase_ns']-self.trigger_time_ns)
        W.require(times.tolist() == identity['sample_times_from_trigger_ns'] and
            _array_sha(times) == identity['sample_times_from_trigger_ns_sha256'],
            'Keep every original pre/post ADC sample and its exact original clock.')
        selector.ConditionalSelector(context_metadata, self.channels)
        available = receipt['status'] == 'available_chain_response'
        W.require(available or receipt['status'] == 'unknown_chain_response', 'Keep explicit complete-chain response availability.')
        W.require((mean_V is not None) == available and (not available or _array_sha(mean_V) == identity['mean_V_sha256']),
            'The complete known chain mean must match its hash; missing native input is unknown.')
        engine_identity = deepcopy(identity)
        engine_identity['status'] = 'available_known_native_history' if available else 'unknown_native_history'
        fixed = known.KnownNativeHistory(mean_V, engine_identity['status'], engine_identity)
        self._engine = known.KnownHistoryContext(context_metadata['adc_codes'], times,
            trigger_time_ns=self.trigger_time_ns, onset_support_ns=onset_support_ns, known_history=fixed,
            quadrature_orders=quadrature_orders, quadrature_log_tolerance=quadrature_log_tolerance)
        self._zero = np.zeros(self._engine.codes.shape); self._zero.setflags(write=False)
        self.contract = deepcopy(self._engine.contract); self.contract.pop('same_declared_background_contract')
        self.contract.update(kind=MEASUREMENT_KIND, chain_response_identity=deepcopy(identity),
            chain_input_role='One declared ordered single-photon chain offset, including original pre frames; the extra trial mean is identically zero.',
            conditional_integral='Integral L(all original codes | same declared chain + residual poles) / integral L(pre codes | same declared chain + residual poles).',
            residual_state_measure='The existing flat two-pole residual measure in first-two-pre-time coordinates; the known chain is not absorbed into or added twice to those coefficients.',
            partition_rule='onset_support_ns declares the original residual-engine pre/post partition only; no chain onset prior is integrated or applied here.',
            prior_rule='No physical chain density, onset, N/order/source prior or population/parent-library weight is applied; callers must declare and combine such measures separately.',
            implementation_contract_sha256=W.digest(self._engine.contract), scope=SCOPE)

    def log_likelihood(self):
        response = self._engine.log_likelihood(self._zero)
        response.pop('same_declared_background_contract', None)
        response.update(kind=KIND+'_conditional_probability', conditioning=deepcopy(self.contract), scope=SCOPE)
        if response['status'] == 'unknown_native_history':
            response['status'] = 'unknown_chain_response'
        response['pre_evidence'] = pre_evidence(response)
        return response

    def draw(self, *, count, seed, batch_size=256):
        result = self._engine.draw(self._zero, count=count, seed=seed, batch_size=batch_size)
        result.pop('same_declared_background_contract', None)
        result.update(kind=KIND+'_conditional_draws', conditioning=deepcopy(self.contract), scope=SCOPE)
        result['pre_means_role'] = 'Residual homogeneous contribution at the first two pre-times; excludes the complete declared chain input.'
        if result['status'] == 'unknown_native_history':
            result['status'] = 'unknown_chain_response'
        return result
