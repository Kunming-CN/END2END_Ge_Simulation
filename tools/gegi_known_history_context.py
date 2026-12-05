"""Conditional ADC response with a separately declared known native history.

The fixed background b(t) is sampled on the original absolute clock before
noise/ADC. Trial means contain s(t) only and vanish on conditioning frames.
Both numerator and pre-code denominator use b(t) plus residual homogeneous
two-pole coefficients; the known history is never added to those coefficients.
No transport, worker, field solve or random background generator is started.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
import math
import sqlite3

import numpy as np

import gegi_calibration_admission as admission
import gegi_candidate_adc_window as window
import gegi_event_store as storage
import gegi_pulse_stream as pulse
import scenario_workflow as W

DECLARATION_KIND = 'gegi_declared_known_native_history_v1'
KIND = 'gegi_known_native_history_conditional_adc_context_v1'
MEASUREMENT_KIND = 'gegi_all_pre_codes_known_native_history_adc_target_v1'
BACKGROUND_CONTRACT_KIND = 'gegi_same_declared_known_background_contract_v1'
ROLE = 'fixed_external_history_excludes_trial'
CLOCK = 'acquisition_absolute_ns'
SCOPE = ('Conditional exact-bin ADC response to a trial plus a fixed, explicitly declared '
         'known native history on the same absolute clock. Unknown initial conditions are '
         'residual homogeneous two-pole coefficients, not another copy of the known tail. '
         'This is not stochastic background generation, cascade/overlap inference, source '
         'accuracy, event independence or experimental validation. Unmodeled ongoing '
         'current remains outside this declared model.')


def _array_sha(value):
    return storage.sha(np.asarray(value, dtype='<f8', order='C'))


def _producer_hashes():
    return {Path(module.__file__).name: W.sha(module.__file__)
            for module in (window, window.kernel, window.digital, pulse, storage, admission)} | {
                Path(__file__).name: W.sha(__file__)}


@dataclass(frozen=True)
class KnownNativeHistory:
    """Complete sampled fixed history, or None when any declared native is unknown."""
    mean_V: np.ndarray | None
    status: str
    identity: dict


def load_native_history(root, declaration_binding, times_from_trigger_ns, *,
                        trigger_time_ns, native_response_identity, channels):
    """Read explicitly named sealed native groups and sum their unchanged responses.

    The declaration has kind DECLARATION_KIND, role ROLE, clock CLOCK and a
    nonempty components list. Every component names id, native_store,
    native_request and native_ready bindings, event_id, group_id, input_sha256
    and onset_absolute_ns. No amplitude gain or inferred onset is accepted.
    Internal deposit/flight timing is already in each original native pulse.
    """
    root = Path(root).resolve(); times = np.asarray(times_from_trigger_ns, dtype=float)
    W.require(times.ndim == 1 and len(times) >= 3 and np.isfinite(times).all() and
              np.all(np.diff(times) > 0.) and type(trigger_time_ns) in (int, float) and
              math.isfinite(trigger_time_ns), 'Use the exact finite original sample clock and trigger anchor.')
    absolute = times+trigger_time_ns
    W.require(np.isfinite(absolute).all(), 'Absolute background sample times must be finite.')
    inputs = {}; documents = {}; stores = {}

    def bound(item):
        W.require(type(item) is dict and set(item) == {'ref', 'sha256'},
                  'Bind each known-history input by exact ref and SHA256.')
        path = W.safe_path(root, item['ref'])
        if item['ref'] not in inputs:
            W.require(W.sha(path) == item['sha256'], 'Known-history input changed: '+item['ref'])
            inputs[item['ref']] = deepcopy(item)
        else:
            W.require(inputs[item['ref']] == item, 'Known-history input has conflicting bindings.')
        return path

    def read(item):
        path = bound(item)
        if item['ref'] not in documents:
            documents[item['ref']] = W.read(path)
        return documents[item['ref']]

    declaration = read(declaration_binding)
    components = declaration['components']
    W.require(declaration.get('kind') == DECLARATION_KIND and declaration.get('role') == ROLE and
              declaration.get('clock') == CLOCK and type(components) is list and components and
              len({row['id'] for row in components}) == len(components),
              'Declare a nonempty fixed external history excluding the trial on the absolute acquisition clock.')
    expected_fields = {'id', 'native_store', 'native_request', 'native_ready', 'event_id',
                       'group_id', 'input_sha256', 'onset_absolute_ns'}
    total = np.zeros((34, len(times))); records = []; unavailable = []; used = set()
    try:
        for component in components:
            W.require(set(component) == expected_fields and type(component['id']) is str and component['id'] and
                      all(type(component[key]) is int and component[key] >= 0 for key in ('event_id', 'group_id')) and
                      type(component['onset_absolute_ns']) in (int, float) and
                      math.isfinite(component['onset_absolute_ns']),
                      'Use explicit original native IDs and finite absolute onsets without gains or extra components.')
            request = read(component['native_request']); ready = read(component['native_ready'])
            actual = admission.native_response_identity(request, field_precision_bits=ready['fields']['precision_bits'])
            W.require(actual == native_response_identity and ready['channels'] == channels and
                      ready['request_sha256'] == component['native_request']['sha256'] and
                      ready['field_cache_sha256'] == actual['field_cache_sha256'] and
                      ready['fields']['drift_precision_bits'] == actual['drift_precision_bits'] and
                      ready['native_boundary_policy']['analytic_semiconductor_boundary'] == actual['analytic_semiconductor_boundary'] and
                      all(ready['source_code_sha256'].get(name) == digest for name, digest in actual['source_sha256'].items()),
                      'Known native history differs from the trial channel, field, physics or arithmetic identity.')
            path = bound(component['native_store'])
            key = (component['input_sha256'], component['onset_absolute_ns'])
            W.require(key not in used, 'Do not add the same declared native group at the same onset twice.')
            used.add(key)
            if path not in stores:
                store = object.__new__(storage.Store); store.path = path
                store.db = sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)
                stores[path] = store
                W.require(store.db.execute('SELECT 1 FROM completion').fetchone() is not None,
                          'Use a sealed original native store for the fixed known history.')
            store = stores[path]; event_id = component['event_id']; group_id = component['group_id']
            W.require(store.has(event_id, group_id, component['input_sha256']),
                      'The declared original native group is absent.')
            event, signals = store.read(event_id, group_id, with_signals=True)
            W.require(event['input_event_sha256'] == component['input_sha256'] and
                      storage.sha(storage.encoded(event['input_group'])) == component['input_sha256'],
                      'Known native group input provenance changed.')
            record = {**deepcopy(component), 'native_status': event['status'],
                'terminal_contacts_complete': window.digital.terminal_contacts_complete(event),
                'original_input_group_sha256': component['input_sha256'],
                **({'native_error': deepcopy(event['error'])} if 'error' in event else {})}
            if not record['terminal_contacts_complete'] or signals is None:
                record['status'] = 'unknown_native_history'; unavailable.append(deepcopy(record))
            else:
                native = pulse.prepare_native(signals, channels, terminal_complete=True)
                elapsed = absolute-component['onset_absolute_ns']; active = elapsed >= 0.
                total[:, active] += pulse._sample_pulse(native, elapsed[active])
                record.update(status='available_known_native_group',
                    signed_native_waveforms_sha256=storage.sha(storage.encoded(signals)),
                    native_last_knot_ns=float(native.time_ns[-1]),
                    last_native_knot_absolute_ns=float(component['onset_absolute_ns']+native.time_ns[-1]),
                    original_step_energies_keV=[step['energy_keV'] for step in event['input_group']['steps']])
            records.append(record)
    finally:
        for store in stores.values():store.close()
    for item in inputs.values():
        W.require(W.sha(W.safe_path(root, item['ref'])) == item['sha256'],
                  'A fixed known-history input changed while reading it.')
    W.require(np.isfinite(total).all(), 'Known-history analog superposition is nonfinite.')
    status = 'unknown_native_history' if unavailable else 'available_known_native_history'
    mean = None if unavailable else total
    if mean is not None:mean.setflags(write=False)
    identity = {'kind': DECLARATION_KIND, 'declaration': deepcopy(declaration_binding),
        'role': ROLE, 'clock': CLOCK, 'trigger_time_ns': float(trigger_time_ns),
        'sample_times_from_trigger_ns_sha256': _array_sha(times),
        'absolute_sample_times_ns_sha256': _array_sha(absolute), 'full_shape': [34, len(times)],
        'native_response_identity': deepcopy(native_response_identity), 'channels': deepcopy(channels),
        'components': records, 'status': status, 'unavailable_components': unavailable,
        'mean_V_sha256': None if mean is None else _array_sha(mean),
        'input_bindings': list(inputs.values()), 'source_sha256': _producer_hashes(),
        'composition': 'Sum each original signed native current response once, before noise and ADC, at its declared absolute onset; no gain, charge truncation or free-tail cutoff.',
        'partial_sum_policy': 'Any unavailable component makes the complete known history unavailable; no known-subset or zero replacement.'}
    return KnownNativeHistory(mean, status, identity)


class KnownHistoryContext:
    """Exact conditional bins and posterior draws sharing one fixed background target."""

    def __init__(self, codes, times_from_trigger_ns, *, trigger_time_ns,
                 onset_support_ns, known_history, quadrature_orders=(12, 24, 48),
                 quadrature_log_tolerance=1e-6):
        window._validate_window(codes, times_from_trigger_ns)
        self.codes = np.array(codes, copy=True); self.times_ns = np.asarray(times_from_trigger_ns, dtype=float).copy()
        self.known_history = known_history
        W.require(isinstance(known_history, KnownNativeHistory) and
                  type(trigger_time_ns) in (int, float) and math.isfinite(trigger_time_ns) and
                  known_history.identity['trigger_time_ns'] == float(trigger_time_ns) and
                  known_history.identity['sample_times_from_trigger_ns_sha256'] == _array_sha(self.times_ns) and
                  known_history.identity['absolute_sample_times_ns_sha256'] == _array_sha(self.times_ns+trigger_time_ns) and
                  known_history.identity['full_shape'] == list(self.codes.shape),
                  'Use the same bound known history, original sample times and absolute trigger clock.')
        W.require(known_history.status in ('available_known_native_history', 'unknown_native_history') and
                  (known_history.mean_V is None) == (known_history.status == 'unknown_native_history') and
                  (known_history.mean_V is None or (known_history.mean_V.shape == self.codes.shape and
                   _array_sha(known_history.mean_V) == known_history.identity['mean_V_sha256'])),
                  'Known native history status or complete analog mean identity changed.')
        support = np.asarray(onset_support_ns, dtype=float)
        W.require(support.shape == (2,) and np.isfinite(support).all() and support[0] < support[1],
                  'Declare the complete finite trial onset support.')
        self.pre = np.flatnonzero(self.times_ns < support[0]); self.post = np.flatnonzero(self.times_ns >= support[0])
        W.require(len(self.pre) >= 2 and not np.any((self.codes[:, self.pre] == window.digital._ADC_MIN) |
                  (self.codes[:, self.pre] == window.digital._ADC_MAX)),
                  'Condition on at least two original nonrail pre-trial frames.')
        W.require(len(quadrature_orders) >= 2 and all(type(n) is int and n > 0 for n in quadrature_orders) and
                  all(b > a for a, b in zip(quadrature_orders, quadrature_orders[1:])) and
                  math.isfinite(quadrature_log_tolerance) and quadrature_log_tolerance > 0.,
                  'Declare increasing quadrature orders and positive absolute log tolerance.')
        self.orders = tuple(quadrature_orders); self.tolerance = quadrature_log_tolerance
        poles = np.exp(-self.times_ns[:, None]/np.asarray(window.POLE_TAUS_NS)); coordinate = poles[self.pre[:2]]
        determinant = float(np.linalg.det(coordinate))
        W.require(math.isfinite(determinant) and determinant != 0., 'The residual two-pole basis must have full rank.')
        self.basis = np.linalg.solve(coordinate.T, poles.T).T; self.basis[self.pre[:2]] = np.eye(2)
        step = window.digital._LSB_V; sigma = window.kernel.SIGMA_V
        curvature = 1.-step**2/(4.*sigma**2)
        W.require(curvature > 0., 'The existing exact-bin Gaussian envelope requires LSB squared < 4 sigma squared.')
        self._pre_integral_cache = {}; self._envelopes = []
        self.same_declared_background_contract = {
            'kind': BACKGROUND_CONTRACT_KIND, 'measurement_kind': MEASUREMENT_KIND,
            'known_history': deepcopy(known_history.identity),
            'trial_input_role': 'trial_only_excludes_known_history',
            'trial_pre_signal_rule': 'Exactly zero on every original sample before the trial onset support.',
            'residual_state_measure': 'Flat Lebesgue measure on the two residual homogeneous pole coefficients in first-two-pre-time coordinates; the known history is a fixed offset and is not included again in those coefficients.',
            'composition_rule': 's_trial(t) + b_known(t) + B(t) a_residual; add known history once before independent noise and quantization.',
            'old_selection_or_noise_reuse': 'unsupported_different_background_measurement_target',
            'source_sha256': _producer_hashes()}
        self.contract = {'kind': MEASUREMENT_KIND, 'same_declared_background_contract': deepcopy(self.same_declared_background_contract),
            'pre_signal_indices': self.pre.tolist(), 'pre_signal_times_ns': self.times_ns[self.pre].tolist(),
            'pre_mean_coordinate_indices': self.pre[:2].tolist(),
            'pre_mean_coordinate_times_ns': self.times_ns[self.pre[:2]].tolist(),
            'onset_support_ns': support.tolist(), 'trigger_time_ns': float(trigger_time_ns),
            'pole_taus_ns': list(window.POLE_TAUS_NS), 'noise_sigma_V': sigma, 'lsb_V': step,
            'conditioned_codes': int(34*len(self.pre)), 'predicted_codes': int(34*len(self.post)),
            'observed_codes_sha256': storage.sha(np.asarray(self.codes, dtype='<i2', order='C')),
            'sample_times_ns_sha256': _array_sha(self.times_ns), 'quadrature_orders': list(self.orders),
            'quadrature_log_tolerance': self.tolerance,
            'conditional_integral': 'Integral L(all codes | trial + known + residual poles) divided by integral L(pre codes | known + residual poles), with the same flat residual measure.',
            'posterior_sampler': 'Exact-bin all-pre-code posterior of residual coefficients with the known pre-offset included.',
            'envelope_curvature_factor': curvature, 'scope': SCOPE}
        if known_history.mean_V is not None:
            design = self.basis[self.pre]; precision = curvature/sigma**2*(design.T@design)
            covariance = np.linalg.inv(precision); envelopes = {}
            for row, background in zip(self.codes[:, self.pre], known_history.mean_V[:, self.pre], strict=True):
                key = (row.tobytes(), background.tobytes())
                if key not in envelopes:
                    anchor = np.linalg.lstsq(design, row*step-background, rcond=None)[0]
                    logp, derivatives = window._bin_gradient(row, background+design@anchor)
                    gradient = design.T@derivatives
                    envelopes[key] = {'anchor': anchor, 'gradient': gradient, 'precision': precision,
                        'covariance': covariance, 'center': anchor+covariance@gradient,
                        'log_density_at_anchor': float(logp.sum())}
                self._envelopes.append(envelopes[key])

    def _trial(self, trial_mean_V):
        trial = np.asarray(trial_mean_V, dtype=float)
        W.require(trial.shape == self.codes.shape and np.isfinite(trial).all() and
                  np.all(trial[:, self.pre] == 0.),
                  'Supply trial-only finite all34 means, excluding the known history and exactly zero on pre-trial frames.')
        return trial

    def _unknown(self):
        return {'kind': KIND, 'status': 'unknown_native_history', 'log_probability': None,
            'unknown_probability_bounds': [0., 1.], 'per_contact': None,
            'unavailable_components': deepcopy(self.known_history.identity['unavailable_components']),
            'conditioning': deepcopy(self.contract),
            'same_declared_background_contract': deepcopy(self.same_declared_background_contract), 'scope': SCOPE}

    def log_likelihood(self, trial_mean_V):
        trial = self._trial(trial_mean_V)
        if self.known_history.mean_V is None:return self._unknown()
        signal = trial+self.known_history.mean_V; channels = []; full_cache = {}
        for contact in range(34):
            pre_codes = self.codes[contact, self.pre]; pre_background = self.known_history.mean_V[contact, self.pre]
            pre_key = (pre_codes.tobytes(), pre_background.tobytes())
            if pre_key not in self._pre_integral_cache:
                self._pre_integral_cache[pre_key] = window._channel_integral(pre_codes, pre_background,
                    self.basis[self.pre], self.orders, self.tolerance)
            pre = self._pre_integral_cache[pre_key]
            full_key = (self.codes[contact].tobytes(), signal[contact].tobytes())
            if full_key not in full_cache:
                full_cache[full_key] = window._channel_integral(self.codes[contact], signal[contact],
                    self.basis, self.orders, self.tolerance)
            full = full_cache[full_key]; known = full['status'] == pre['status'] == 'completed'
            log_probability = full['log_probability']-pre['log_probability'] if known else None
            if known and (not math.isfinite(log_probability) or log_probability > 0.):
                known = False
            channels.append({'contact_id': contact+1, 'status': 'completed' if known else 'unknown_quadrature',
                'log_probability': log_probability if known else None,
                'full_window_integral': full, 'pre_signal_integral': pre})
        known = all(row['status'] == 'completed' for row in channels)
        return {'kind': KIND, 'status': 'completed' if known else 'unknown_quadrature',
            'log_probability': math.fsum(row['log_probability'] for row in channels) if known else None,
            'unknown_probability_bounds': None if known else [0., 1.],
            'per_contact': channels, 'conditioning': deepcopy(self.contract),
            'same_declared_background_contract': deepcopy(self.same_declared_background_contract), 'scope': SCOPE}

    def draw(self, trial_mean_V, *, count, seed, batch_size=256):
        """Draw once from this b-conditioned posterior and add noise/ADC once."""
        trial = self._trial(trial_mean_V)
        W.require(type(count) is int and count > 0 and type(batch_size) is int and batch_size > 0 and
                  type(seed) is int and 0 <= seed < 2**64, 'Use positive draw/batch counts and a uint64 seed.')
        if self.known_history.mean_V is None:
            return {**self._unknown(), 'codes': None, 'analog_V': None, 'pre_means_V': None,
                    'sampler_diagnostics': None, 'seed': seed, 'count': count, 'evaluated_draws': 0}
        from scipy.stats import truncnorm
        signal = trial+self.known_history.mean_V
        step = window.digital._LSB_V; sigma = window.kernel.SIGMA_V
        pre_design = self.basis[self.pre]; post_design = self.basis[self.post]
        analog = np.empty((count, 34, len(self.times_ns))); residual_means = np.empty((count, 34, 2)); diagnostics = []
        for contact in range(34):
            rng = np.random.Generator(np.random.PCG64([seed, contact+1])); envelope = self._envelopes[contact]
            pre_background = self.known_history.mean_V[contact, self.pre]
            lower_factor = np.linalg.cholesky(envelope['covariance'])
            accepted = 0; attempts = 0; maximum_log_ratio = -math.inf
            while accepted < count:
                size = min(batch_size, count-accepted)
                proposed = envelope['center']+rng.standard_normal((size, 2))@lower_factor.T
                delta = proposed-envelope['anchor']
                log_envelope = (envelope['log_density_at_anchor']+delta@envelope['gradient']-
                    .5*np.einsum('ni,ij,nj->n', delta, envelope['precision'], delta))
                log_target = window.kernel.adc_log_probabilities(self.codes[contact, self.pre][None, :],
                    pre_background[None, :]+proposed@pre_design.T).sum(axis=1)
                log_ratio = log_target-log_envelope
                maximum_log_ratio = max(maximum_log_ratio, float(log_ratio.max()))
                if maximum_log_ratio > 1e-9:
                    raise RuntimeError(f'Known-history Gaussian envelope failed for contact {contact+1}, seed {seed}, '
                                       f'after {attempts+size} proposals: maximum log ratio {maximum_log_ratio:.17g}.')
                with np.errstate(divide='ignore'):
                    keep = np.log(rng.random(size)) <= log_ratio
                retained = proposed[keep]; number = len(retained)
                residual_means[accepted:accepted+number, contact] = retained
                accepted += number; attempts += size
            centers = self.codes[contact, self.pre]*step
            lower = np.nextafter(centers-step/2, centers); upper = np.nextafter(centers+step/2, centers)
            for start in range(0, count, batch_size):
                stop = min(start+batch_size, count); residual = residual_means[start:stop, contact]
                mean_pre = pre_background[None, :]+residual@pre_design.T
                analog[start:stop, contact, self.pre] = truncnorm.rvs(
                    (lower-mean_pre)/sigma, (upper-mean_pre)/sigma, loc=mean_pre, scale=sigma, random_state=rng)
                analog[start:stop, contact, self.post] = (signal[contact, self.post]+residual@post_design.T+
                    rng.normal(0., sigma, size=(stop-start, len(self.post))))
            diagnostics.append({'contact_id': contact+1, 'attempts': attempts, 'accepted': accepted,
                'acceptance_fraction': accepted/attempts, 'max_log_acceptance_ratio': maximum_log_ratio})
        return {'kind': KIND, 'status': 'completed', 'codes': window.digital._digitize(analog)[0],
            'analog_V': analog, 'pre_means_V': residual_means, 'evaluated_draws': count,
            'pre_means_role': 'Residual homogeneous contribution at the first two pre-times; excludes the known background.',
            'sampler_diagnostics': {'method': 'Continuous exact-bin posterior rejection with known pre-offset; noise and ADC are applied once.',
                'batch_size': batch_size, 'per_contact': diagnostics,
                'total_attempts': sum(row['attempts'] for row in diagnostics),
                'total_accepted': sum(row['accepted'] for row in diagnostics),
                'scope': 'Adaptive accepted-draw stopping; acceptance fractions measure cost, not independent fixed-N validation.'},
            'conditioning': deepcopy(self.contract), 'same_declared_background_contract': deepcopy(self.same_declared_background_contract),
            'seed': seed, 'count': count, 'units': {'codes': 'original signed ADC codes', 'analog_V': 'V', 'pre_means_V': 'V'},
            'scope': SCOPE}
