"""Evaluate only a proven causal prefix of a saved signed native response.

Finite-window qualification never changes global terminal/native qualification.
The partial-path proof is intentionally limited to one unfinished carrier whose
deposit and trajectory must determine the saved exporter grid. SSD can shorten
drift steps: a trajectory's sample count gives an upper, never a lower, time
bound. Original stores and their input/hash checks remain the caller's authority.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math

import numpy as np

import gegi_digital_readout as digital
import gegi_pulse_stream as pulse


KIND = 'gegi_native_finite_context_v1'
# These producers establish the actual grid/endpoint semantics used below.
EXPORTER_SHA256 = {
    'simulation/gegi_response.jl': '612d894651126ea01f53780e7a6a26e747b9089e9bd922f0d57117f50615acfb',
    'simulation/gegi_campaign_response.jl': 'bef13bb900fa52a24ed70fb8da10ce595a629b75548a102e1f9b7589c1e10b49',
    'simulation/replay.jl': '7ed14d7e0c1f8df9862c6c08e64f844388b57c900cf436d982a55eca15f92816',
    'simulation/run.jl': '1749f20bb96afc506b0aba104be339867370832383a0e4c9dde09e8c65f1eadf',
    'simulation/native_boundary_guard.jl': '3698fccd16eeb85679dc7956915855caaab144819f4cae6ec7d0fa6fccb0cb06',
    'simulation/Manifest.toml': '14b1dc8cd127ffa0ec417939ba4abdf6b31fb2258290b6f5d922f4def8ade051',
    'models/GeGI_3D.yaml': '4b6c71c178c81e68bc1fe093d491b59ab99f19aed5adaba5fc61bba74d445c04',
}
UPSTREAM_SHA256 = {
    'src/ChargeDrift/ChargeDrift.jl': '0358c255e37c38f62eee6f1e476c0ed48560708dfcd3d367d2688eaa022232ad',
    'src/SignalGeneration/SignalGeneration.jl': '100d11f3a1faadda5a8c1ba69289e7204ebee35a01a5096a1a45a3a878f122de',
    'src/ChargeTrapping/ChargeTrapping.jl': '04c0ec51938f3aa98cbcb1f70aec48e20cd72aa63187e921eb50f897f21dd988',
    'src/Simulation/Simulation.jl': '382c6abb4d776decd9bbb64ade7111c63c69deef760f5ed8c8c40b23e72a9564',
}


@dataclass(frozen=True)
class FiniteContextResult:
    signal_mean_V: np.ndarray | None
    receipt: dict


class _Unavailable(ValueError):
    pass


def _check(condition, reason):
    if not condition:
        raise _Unavailable(reason)


def _bounded_pulse(signals, channels, times, stop):
    """Construct states from authentic prefix intervals, without a terminal gate.

    This is the same causal two-pole recurrence as prepare_native. Its private
    pulse is sampled only inside this function's proven support, never replayed
    through the generic free-decay acquisition interface.
    """
    charge = []
    for channel in channels:
        q = np.asarray(signals[channel['id']]['signed_induced_keV'][:stop], dtype=float)
        _check(q.shape == (stop,) and q[0] == 0 and np.isfinite(q).all(),
               'invalid_signed_native_prefix')
        charge.append(channel['wiring_factor'] * q)
    times = times[:stop]
    widths = np.diff(times)
    drive = pulse._TAUS * digital._VOLTS_PER_KEV * (np.diff(charge) / widths)
    drive = np.pad(drive, ((0, 0), (0, 0), (0, 1)))
    decay = np.exp(-widths / pulse._TAUS)
    increment = drive[..., :-1] * -np.expm1(-widths / pulse._TAUS)
    knot = np.zeros_like(drive)
    for i in range(len(widths)):
        knot[..., i + 1] = knot[..., i] * decay[..., i] + increment[..., i]
    return pulse.NativePulse(times, drive, knot)


def _partial_support(event, request, times, receipt):
    _check(event.get('status') == 'step_limit', 'unsupported_global_native_status')
    _check(all(request.get('source_sha256', {}).get(key) == value
               for key, value in EXPORTER_SHA256.items()), 'unrecognized_native_exporter')
    numerics = request.get('numerics', {})
    dt = numerics.get('drift_dt_ns')
    _check(type(dt) in (int, float) and math.isfinite(dt) and dt > 0 and
           numerics.get('precision_bits') == 64 and numerics.get('diffusion') is False and
           numerics.get('self_repulsion') is False and
           numerics.get('analytic_semiconductor_boundary') is True,
           'unsupported_drift_numerics')
    _check(np.array_equal(times, np.arange(len(times), dtype=float) * dt),
           'unrecognized_native_export_grid')
    steps = event.get('steps') or []
    _check(bool(steps), 'missing_carrier_endpoints')
    unfinished = []; contacts = []; counts = []; delays = []
    for index, step in enumerate(steps):
        delay = step.get('deposition_delay_ns')
        endpoints = step.get('endpoints') or []
        _check(type(delay) in (int, float) and math.isfinite(delay) and delay >= 0 and
               len(endpoints) == 2 and {e.get('species') for e in endpoints} == {'electron', 'hole'},
               'invalid_deposit_support_metadata')
        delays.append(delay)
        for endpoint in endpoints:
            n = endpoint.get('samples')
            _check(type(n) is int and n >= 2, 'invalid_carrier_sample_count')
            counts.append(n)
            if endpoint.get('status') == 'contact':
                _check(endpoint.get('step_limit_reached') is False and bool(endpoint.get('contact_ids')),
                       'inconsistent_contact_endpoint')
                contacts.append((index, endpoint))
            else:
                _check(endpoint.get('status') == 'step_limit' and endpoint.get('step_limit_reached') is True
                       and endpoint.get('contact_ids') == [] and endpoint.get('inside_semiconductor') is True,
                       'unsupported_carrier_status')
                unfinished.append((index, endpoint))
    _check(len(unfinished) == 1, 'multiple_or_missing_unfinished_carriers')
    # Each shortened step is <= dt. Standard floating-point accumulation bound
    # is used only for an UPPER bound on competing completed trajectories.
    eps = np.finfo(float).eps; nmax = max(counts)
    _check(nmax * eps < .5, 'unresolvable_carrier_time_rounding')
    gamma = nmax * eps / (1 - nmax * eps)
    scale = max(1., times[-1], dt * nmax, max(delays))
    roundoff = 64 * eps * scale + dt * nmax * gamma
    # Native exporter accepts |observed-normalized grid| at rtol 2e-6 or the
    # stated absolute tolerance. Include that entire tolerance conservatively.
    grid_tolerance = max(1e-5, dt * 2e-6, 2e-6 * (times[-1] + dt) / (1 - 2e-6))
    margin = grid_tolerance + roundoff
    group_stop_lower = times[-1] - dt - roundoff
    unknown_step, endpoint = unfinished[0]
    delay = delays[unknown_step]
    carrier_lower = group_stop_lower - delay - dt - margin
    def upper(e):
        return (e['samples'] - 1) * dt * (1 + gamma) + roundoff
    # causal_sum rounds its last component grid UP by at most one group dt;
    # _common_timestamps adds one native dt after its longest actual carrier.
    # Therefore the lower bound is attributable to this unfinished carrier only
    # if no other deposit, nor its completed partner, could explain that stop.
    other_deposit_upper = max((delays[i] + max(upper(e) for e in step['endpoints']) + dt + margin
                               for i, step in enumerate(steps) if i != unknown_step), default=0.)
    partner_upper = max((upper(e) for i, e in contacts if i == unknown_step), default=0.)
    all_possible_stop = max(delays[i] + max(upper(e) for e in step['endpoints']) + dt + margin
                            for i, step in enumerate(steps))
    _check(times[-1] <= all_possible_stop + dt + roundoff,
           'saved_grid_exceeds_possible_carrier_support')
    _check(other_deposit_upper < group_stop_lower and partner_upper < carrier_lower,
           'unfinished_carrier_does_not_uniquely_determine_grid')
    support_lower = delay + carrier_lower
    # causal_sum interpolates a delayed deposit on its LOCAL native grid. The
    # local interpolation right knot can lie after the group knot being emitted.
    # First qualify local knots (including their timestamp representation margin),
    # then shift that support to the group grid; shifting before flooring can
    # falsely admit a right knot for a delay just below one native period.
    local_grid_end = math.floor((carrier_lower - margin) / dt) * dt
    support_end = math.floor((delay + local_grid_end) / dt) * dt
    receipt.update(
        support_method='unique_unfinished_carrier_from_pinned_exporter_grid',
        exporter_sha256=dict(EXPORTER_SHA256),
        upstream={'package': 'SolidStateDetectors', 'version': '0.11.8', 'source_sha256': dict(UPSTREAM_SHA256)},
        request_dt_ns=dt, saved_grid_end_ns=float(times[-1]),
        exporter_grid_tolerance_ns=grid_tolerance, floating_roundoff_allowance_ns=roundoff,
        unfinished_carrier={'step_index': unknown_step, 'species': endpoint['species'],
            'samples': endpoint['samples'], 'deposition_delay_ns': delay,
            'actual_terminal_time_ns': None, 'carrier_time_lower_bound_ns': carrier_lower,
            'qualified_local_native_grid_end_ns': local_grid_end},
        competing_completed_deposit_stop_upper_ns=other_deposit_upper,
        completed_partner_time_upper_ns=partner_upper,
        group_real_support_lower_bound_ns=support_lower,
        conservative_real_support_end_ns=support_end,
        samples_times_dt_is_upper_bound_only=True, readout_horizon_used_for_support=False)
    return support_end


def evaluate_finite_context(saved_event, signals, channels, request, relative_times_ns):
    """Return (34,n) noiseless V means, or an explicit unavailable receipt.

    ``relative_times_ns`` are output times after subtracting the history onset.
    Negative times retain exact causal zeros. Complete events use the existing
    terminal-qualified path byte for byte. Partial events retain their raw false
    terminal flag and require authentic support through the interpolation right
    knot. No future charge values, quiet padding or terminal free-decay are used.
    """
    terminal = digital.terminal_contacts_complete(saved_event)
    receipt = {'kind': KIND, 'finite_window_qualified': False,
               'terminal_contacts_complete': terminal, 'raw_native_status': saved_event.get('status'),
               'native_global_qualification_changed': False}
    try:
        relative = np.asarray(relative_times_ns, dtype=float)
        _check(relative.ndim == 1 and len(relative) > 0 and np.isfinite(relative).all() and
               np.all(np.diff(relative) > 0), 'invalid_requested_time_grid')
        _check(len(channels) == 34 and [c.get('id') for c in channels] == list(digital.CONTACT_IDS) and
               {c['id']: c.get('wiring_factor') for c in channels} == pulse._WIRING,
               'missing_or_changed_native_channels')
        _check(signals is not None and set(signals) == set(digital.CONTACT_IDS),
               'missing_signed_native_channels')
        times = np.asarray(signals[1]['time_ns'], dtype=float)
        _check(times.ndim == 1 and len(times) >= 2 and times[0] == 0 and
               np.isfinite(times).all() and np.all(np.diff(times) > 0), 'invalid_native_time_grid')
        _check(all(np.array_equal(times, signals[cid]['time_ns']) and
                   len(signals[cid]['signed_induced_keV']) == len(times) for cid in digital.CONTACT_IDS),
               'inconsistent_native_grid_or_charge_dimensions')
        active = relative >= 0
        latest = float(np.max(relative[active])) if np.any(active) else None
        receipt['required_native_time_ns'] = latest
        signal = np.zeros((34, len(relative)))
        if terminal:
            native = pulse.prepare_native(signals, channels, terminal_complete=True)
            receipt.update(support_method='original_terminal_complete_replay',
                           required_right_knot_ns=None, conservative_real_support_end_ns=None)
        else:
            support_end = _partial_support(saved_event, request, times, receipt)
            right = int(np.searchsorted(times, latest, side='right')) if latest is not None else 1
            _check(right < len(times), 'missing_native_interpolation_right_knot')
            receipt['required_right_knot_ns'] = float(times[right])
            _check(times[right] <= support_end, 'requested_context_exceeds_real_native_support')
            native = _bounded_pulse(signals, channels, times, right + 1)
        if np.any(active):
            signal[:, active] = pulse._sample_pulse(native, relative[active])
        _check(np.isfinite(signal).all(), 'nonfinite_analog_mean')
        receipt.update(status='finite_window_qualified', finite_window_qualified=True,
                       shape=list(signal.shape), signal_mean_sha256=hashlib.sha256(
                           np.asarray(signal, dtype='<f8', order='C').tobytes()).hexdigest())
        return FiniteContextResult(signal, receipt)
    except _Unavailable as error:
        receipt.update(status='unavailable', reason=str(error))
        return FiniteContextResult(None, receipt)
