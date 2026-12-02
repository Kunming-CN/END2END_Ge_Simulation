"""Conditional measured-ADC numerator on a declared latent-history proposal.

Prepare in the existing SciPy environment, collect with one cached-field Windows
native worker, and score in SciPy. Every fixed-N draw, zero and unknown remains
in its original stratum. This is not a selected source likelihood: no quiet-start
selector denominator, source search, branch prior or extra site-order factor is
applied. The proposal already includes both orders. Unknown upper contributions
use P(post codes | pre codes, history)<=1 and are finite-sample MC estimates,
not global physical bounds or confidence bounds.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import time

import numpy as np

import gegi_physical_history_native as bridge
import scenario_workflow as W

KIND = 'gegi_candidate_latent_integral_v1'


def write_new(path, value):
    with Path(path).open('xb') as stream:
        stream.write(bridge.storage.encoded(value)+b'\n')


def prepare(output, experiment_path):
    # Preparation and the ADC-window helper use SciPy; collection imports neither.
    import gegi_candidate_latent_prepare as preparation
    return preparation.prepare(output, experiment_path)


def stratum_census(plan):
    """Enforce the declared denominator and complete, unique draw census."""
    strata = {row['stratum_id']: row for row in plan['strata']}
    histories = plan['histories']
    W.require(len(strata) == len(plan['strata']) and bool(strata) and
              len({h['history_id'] for h in histories}) == len(histories),
              'Keep unique declared strata and every original history ID.')
    for key, stratum in strata.items():
        count = stratum['proposal_count']
        selected = [h for h in histories if h['stratum_id'] == key]
        W.require(type(count) is int and count > 0 and len(selected) == count and
                  sorted(h['draw_index'] for h in selected) == list(range(count)),
                  'Keep every stratum draw, including physical zeros and unavailable responses.')
        design = stratum.get('sampling_design')
        W.require(design in (None, 'iid_mixture', 'fixed_component_counts'), 'Unknown latent sampling design.')
        if design == 'fixed_component_counts':
            counts, masses = stratum['component_counts'], stratum['component_masses']
            W.require(len(counts) == len(masses) and bool(counts) and
                      all(type(n) is int and n > 0 for n in counts) and sum(counts) == count and
                      all(type(m) in (int, float) and math.isfinite(m) and m > 0 for m in masses) and
                      math.isclose(math.fsum(masses), 1., rel_tol=0., abs_tol=1e-12),
                      'Keep the positive fixed component allocations and original mixture masses.')
            W.require(all(type(h.get('sampled_component_index')) is int and
                          0 <= h['sampled_component_index'] < len(counts) for h in selected),
                      'Every fixed-allocation row needs its original component identity.')
            for j, (n, mass) in enumerate(zip(counts, masses, strict=True)):
                component = [h for h in selected if h['sampled_component_index'] == j]
                factor = count*mass/n
                W.require(len(component) == n and sorted(h['component_draw_index'] for h in component) == list(range(n)) and
                          all(math.isclose(h['allocation_importance_factor'], factor, rel_tol=1e-12, abs_tol=0.) and
                              ('log_allocation_importance_factor' not in h or math.isclose(
                                  h['log_allocation_importance_factor'], math.log(factor), rel_tol=1e-12, abs_tol=1e-12))
                              for h in component),
                          'Keep every component draw, zero/unknown row and the already-applied allocation factor.')
    W.require(all(h['stratum_id'] in strata and h['ordinal'] == i for i, h in enumerate(histories)),
              'History ordinal and stratum identity must remain unchanged.')
    return strata


def checked(output):
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local',
              'Use a declared project-local latent integration directory.')
    plan = W.read(output/'plan.json')
    W.require(plan['kind'] == KIND, 'Use the prepared latent integration plan.')
    for item in plan['input_bindings']:
        bridge.selection._bound(item)
    for ref, digest in plan['source_sha256'].items():
        path = W.safe_path(W.ROOT, ref)
        W.require(W.sha(path) == digest, 'Prepared latent producer changed: '+ref)
    stratum_census(plan)
    return output, plan


def _records(plan, records):
    W.require(len(records) == len(plan['histories']) and all(
        r['history_id'] == h['history_id'] and r['ordinal'] == i and type(r['native_qualified']) is bool
        for i, (h, r) in enumerate(zip(plan['histories'], records, strict=True))),
        'Retain every native ordinal and history ID, including zeros and failures.')


def checked_complete(output, plan):
    complete = W.read(output/'native-complete.json')
    W.require(complete['kind'] == KIND and complete['plan_sha256'] == W.sha(output/'plan.json') and
              complete['new_field_solve'] is False and
              complete['native_response_identity'] == plan['native_response_identity'] and
              all(W.sha(output/ref) == digest for ref, digest in complete['artifacts'].items()),
              'Completed native integral artifacts or identity changed.')
    _records(plan, complete['records'])
    return complete


def collect(output):
    """Retain the WIP's one-worker, exact-input event-store resume contract."""
    output, plan = checked(output)
    if (output/'native-complete.json').exists():
        return checked_complete(output, plan)
    request_path = output/'native-request.json'
    if not request_path.exists():
        bridge.native.mixed.native_request(output, max(1, len(plan['histories'])),
            response_mode='native_signals_only_v1', event_id_policy=bridge.native.mixed.STREAMING_EVENT_ID_POLICY,
            drift_cap_ns=1000., corrected_native=True)
    request = W.read(request_path)
    W.require(request['selection']['threads'] == 1 and request['response_mode'] == 'native_signals_only_v1' and
              request['numerics']['field_policy'] == 'reuse-only' and request['numerics']['drift_cap_ns'] == 1000. and
              request['numerics']['analytic_semiconductor_boundary'] is True and
              request['numerics']['cached_drift_precision_bits'] == 64,
              'Keep the declared corrected single native worker and cached fields.')
    coordinates = bridge.coordinate_evidence({'bindings': plan['physical_inputs']}, request)
    monitor = bridge.Monitor(output)
    monitor.data['available_memory_before_worker_bytes'] = bridge.available_memory()
    worker = bridge.native.response.ResidentWorker(request_path, output/'native-spool')
    store = None; rows = []; means = {}; begun = time.perf_counter()
    try:
        with monitor:
            loading = time.perf_counter(); ready = worker.start(); load_seconds = time.perf_counter()-loading
            monitor.pids['native'] = worker.process.pid; monitor.sample()
            identity = bridge.admission.native_response_identity(request, field_precision_bits=ready['fields']['precision_bits'])
            W.require(identity == plan['native_response_identity'] and ready['new_field_solve'] is False and
                      ready['field_cache_sha256'] == request['field_cache']['sha256'] and
                      ready['channels'] == plan['native_channels'] and
                      [c['id'] for c in ready['channels']] == list(bridge.digital.CONTACT_IDS),
                      'Use the candidate\'s exact all34 native response, cached fields and channel metadata.')
            W.write(output/'native-ready.json', ready)
            path = output/'native.sqlite'
            store = bridge.storage.Store(path, {'plan_sha256': W.sha(output/'plan.json'),
                'request_sha256': W.sha(request_path)}, create=not path.exists())
            keys = []
            for ordinal, history in enumerate(plan['histories']):
                row = {'history_id': history['history_id'], 'ordinal': ordinal,
                       'status': history['status'], 'native_qualified': False}
                if history['native_requestable']:
                    group = bridge.injection_group(history, ordinal)
                    digest = bridge.storage.sha(bridge.storage.encoded(group))
                    reused = store.has(ordinal, 0, digest); started = time.perf_counter()
                    saved = worker.process_group(group, store)
                    saved_again, signals = store.read(ordinal, 0, with_signals=True)
                    W.require(saved['input_event_sha256'] == saved_again['input_event_sha256'] == digest,
                              'Native group identity changed.')
                    complete = bridge.digital.terminal_contacts_complete(saved)
                    qualified = complete and signals is not None
                    row.update(status='native_qualified' if qualified else 'unknown_native',
                        native_status=saved['status'], native_qualified=qualified, input_sha256=digest,
                        terminal_contacts_complete=complete, reused_saved_group=reused,
                        elapsed_seconds=time.perf_counter()-started)
                    if qualified:
                        pulse = bridge.pulse.prepare_native(signals, ready['channels'], terminal_complete=True)
                        relative = np.asarray(plan['sample_time_from_trigger_ns'])-history['onset_ns']
                        signal = np.zeros((34, len(relative)))
                        active = relative >= 0.
                        # Both actual deposition clocks are already in this combined pulse.
                        signal[:, active] = bridge.pulse._sample_pulse(pulse, relative[active])
                        means[str(ordinal)] = signal
                    keys.append((ordinal, 0))
                rows.append(row); monitor.sample()
                W.write(output/'native-progress.json', {'records': rows, 'declared_rows': len(plan['histories'])})
            W.require(list(store.keys()) == keys, 'Keep original requested native ordinals, including failures.')
            if store.db.execute('SELECT 1 FROM completion').fetchone() is None:
                store.seal({'plan_sha256': W.sha(output/'plan.json'), 'records': rows})
            store.close(); store = None
            mean_path = output/'signal-means.npz'
            if mean_path.exists():
                with np.load(mean_path, allow_pickle=False) as previous:
                    W.require(set(previous.files) == set(means) and all(np.array_equal(previous[k], v) for k, v in means.items()),
                              'Keep existing native means; resumed means differ from retained evidence.')
            else:
                with mean_path.open('xb') as stream:
                    np.savez_compressed(stream, **means)
        result = {'kind': KIND, 'status': 'completed_native', 'plan_sha256': W.sha(output/'plan.json'), 'records': rows,
            'new_field_solve': False, 'native_response_identity': identity, 'coordinate_evidence': coordinates,
            'worker_load_seconds': load_seconds, 'elapsed_seconds': time.perf_counter()-begun,
            'artifacts': {name: W.sha(output/name) for name in
                ('native-request.json', 'native-ready.json', 'native.sqlite', 'signal-means.npz')}}
        _records(plan, rows)
        write_new(output/'native-complete.json', result)
        return result
    except BaseException as error:
        with (output/'native-failures.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'type': type(error).__name__, 'error': str(error), 'completed_rows': len(rows)})+'\n')
        raise
    finally:
        if store is not None:
            store.close()
        worker.close(); W.write(output/'resources.json', monitor.data)


def _logsum(values):
    if not values:
        return None
    largest = max(values)
    return largest+math.log(math.fsum(math.exp(value-largest) for value in values))


def summarize_terms(log_terms, count):
    """Stable fixed-N mean and concentration diagnostics, including zero draws."""
    values = np.asarray(log_terms, dtype=float)
    W.require(type(count) is int and count > 0 and len(values) <= count and np.isfinite(values).all(),
              'Use finite known log terms and the original stratum count.')
    if not len(values):
        return {'log_estimate': None, 'positive_terms': 0, 'proposal_count': count,
                'effective_sample_size': 0., 'largest_fraction': None, 'relative_standard_error': None}
    scaled = np.exp(values-float(max(values)))
    normalizer = math.fsum(scaled)
    total = float(max(values))+math.log(normalizer)
    probabilities = scaled/normalizer
    squares = float(probabilities@probabilities)
    return {'log_estimate': total-math.log(count), 'positive_terms': len(values), 'proposal_count': count,
            'effective_sample_size': 1/squares, 'largest_fraction': float(max(probabilities)),
            'relative_standard_error': math.sqrt(max(0., (count*squares-1)/(count-1))) if count > 1 else None,
            'uncertainty_scope': 'IID Monte Carlo diagnostic conditional on the fitted proposal; few concentrated terms do not establish convergence.'}


def _component_variance(log_values, components, counts, divisor):
    """Variance of sum(z)/divisor for fixed, independent component allocations.

    z already includes N*alpha_j/n_j. None is a zero of the *known-part*
    estimator, not a claim that an unknown physical contribution is zero.
    Compute each component's centered squares on its own log scale so a weak
    component's nonzero variance survives beside a strong constant component.
    """
    common = {'variance_method': 'sum_j n_j * sample_variance_j(z) / divisor^2; sample variance uses n_j-1',
              'uncertainty_scope': 'Fixed component allocation: sample variance of the supplied contribution terms, conditional on this proposal. Unrepresented physical/response contributions remain separate. Zero sample variance does not establish convergence.',
              'concentration_scope': 'ESS and largest fraction describe concentration only; they are not the stratified MC standard error.'}
    if any(n == 1 for n in counts):
        return dict(common, variance_estimate=None, log_variance_estimate=None, standard_error=None,
                    log_standard_error=None, relative_standard_error=None, log_relative_standard_error=None,
                    variance_status='unestimable_singleton_component')
    positive = [x for x in log_values if x is not None]
    pieces = []
    for j, n in enumerate(counts):
        local = [value for value, component in zip(log_values, components, strict=True) if component == j]
        W.require(len(local) == n, 'Use the full fixed component count in the variance estimator.')
        local_positive = [x for x in local if x is not None]
        if not local_positive:
            continue
        largest = max(local_positive)
        scaled = [0. if x is None else math.exp(x-largest) for x in local]
        mean = math.fsum(scaled)/n
        variance = math.fsum((x-mean)**2 for x in scaled)/(n-1)
        if variance:
            pieces.append((largest, math.log(n*variance)))
    if not pieces:
        return dict(common, variance_estimate=0., log_variance_estimate=None, standard_error=0.,
                    log_standard_error=None, relative_standard_error=0. if positive else None,
                    log_relative_standard_error=None, variance_status='zero_within_component_sample_variance')
    log_variance = _logsum([2*largest+log_square-2*math.log(divisor) for largest, log_square in pieces])
    # RSE^2 = sum_j n_j*s_j(z)^2 / sum(z)^2: divisor cancels.
    largest = max(positive)
    log_scaled_total = math.log(math.fsum(math.exp(x-largest) for x in positive))
    log_rse = .5*_logsum([2*(scale-largest)+log_square-2*log_scaled_total for scale, log_square in pieces])
    def raw(log_value):
        return math.exp(log_value) if log_value <= math.log(np.finfo(float).max) else None
    variance = raw(log_variance)
    return dict(common, variance_estimate=variance, log_variance_estimate=log_variance,
                standard_error=raw(log_variance/2), log_standard_error=log_variance/2,
                relative_standard_error=raw(log_rse), log_relative_standard_error=log_rse,
                variance_status=('positive_raw_overflow' if variance is None else
                                 'positive_raw_underflow' if variance == 0. else 'positive'))


def _fixed_summary(rows, field, stratum):
    values = [row[field] for row in rows]
    result = summarize_terms([x for x in values if x is not None], stratum['proposal_count'])
    result.update(_component_variance(values, [row['sampled_component_index'] for row in rows],
                                     stratum['component_counts'], stratum['proposal_count']))
    return result


def score_history(history, record, signal_mean, window):
    """Score a complete row; an unknown never receives accepted-subset weights."""
    known = history['log_importance_weight_before_draw_average']
    physical_unknown = history['physical_unknown']
    physical_bound = history['log_unknown_importance_upper_bound_before_draw_average']
    W.require(type(physical_unknown) is bool and all(x is None or math.isfinite(x) for x in (known, physical_bound)) and
              (physical_unknown or physical_bound is None), 'Keep finite log weights and explicit unknown support.')
    row = {name: history[name] for name in ('history_id', 'ordinal', 'stratum_id', 'draw_index', 'incident_keV', 'branch')}
    row.update({name: history[name] for name in ('sampled_component_index', 'component_draw_index',
        'allocation_importance_factor', 'log_allocation_importance_factor') if name in history})
    row.update(physical_status=history['status'], native_status=record['status'],
               log_importance_weight_before_draw_average=known, physical_unknown=physical_unknown,
               log_known_numerator_term_before_draw_average=None, has_unknown=physical_unknown,
               unknown_bound_unavailable=physical_unknown and physical_bound is None, response=None)
    bounds = []
    response = None
    if record['native_qualified'] and (known is not None or physical_bound is not None):
        W.require(signal_mean is not None, 'A qualified native history must retain its all34 window mean.')
        response = window.log_likelihood(signal_mean)
        row['response'] = response
    if response is not None and response['status'] == 'completed':
        logp = response['log_probability']
        W.require(type(logp) in (int, float) and math.isfinite(logp) and logp <= 0.,
                  'Completed conditional ADC code probability must lie in (0,1].')
        if known is not None:
            row['log_known_numerator_term_before_draw_average'] = known+logp
        if physical_bound is not None:
            bounds.append(physical_bound+logp)
        row['status'] = 'known_response_with_physical_unknown' if physical_unknown else 'computed'
    else:
        if known is not None:
            bounds.append(known)  # The exact conditional code probability is at most one.
            row['has_unknown'] = True
        if physical_bound is not None:
            bounds.append(physical_bound)
        row['status'] = ('unknown_quadrature' if response is not None else
                         'unknown_native' if known is not None or physical_bound is not None else
                         'unknown_physical' if physical_unknown else 'known_physical_zero')
    row['log_unknown_numerator_upper_term_before_draw_average'] = _logsum(bounds)
    return row


def summarize_rows(plan, rows):
    strata = stratum_census(plan)
    W.require(len(rows) == len(plan['histories']) and all(r['history_id'] == h['history_id'] and r['ordinal'] == i
        for i, (r, h) in enumerate(zip(rows, plan['histories'], strict=True))), 'Keep every scored history identity.')
    summaries = []
    for key, stratum in strata.items():
        selected = [r for r in rows if r['stratum_id'] == key]
        known = [r['log_known_numerator_term_before_draw_average'] for r in selected
                 if r['log_known_numerator_term_before_draw_average'] is not None]
        bound = [r['log_unknown_numerator_upper_term_before_draw_average'] for r in selected
                 if r['log_unknown_numerator_upper_term_before_draw_average'] is not None]
        summary = dict(stratum, status_counts=dict(Counter(r['status'] for r in selected)),
            known=summarize_terms(known, stratum['proposal_count']),
            finite_unknown_upper_terms=summarize_terms(bound, stratum['proposal_count']),
            unknown_rows=sum(r['has_unknown'] for r in selected),
            unknown_bound_unavailable_rows=sum(r['unknown_bound_unavailable'] for r in selected))
        if stratum.get('sampling_design') == 'fixed_component_counts':
            for history, row in zip(plan['histories'], rows, strict=True):
                if history['stratum_id'] == key:
                    W.require(all(row.get(name) == history.get(name) for name in ('sampled_component_index',
                        'component_draw_index', 'allocation_importance_factor', 'log_allocation_importance_factor')),
                        'Scoring must preserve original component allocation metadata.')
            summary['known'] = _fixed_summary(selected, 'log_known_numerator_term_before_draw_average', stratum)
            summary['finite_unknown_upper_terms'] = _fixed_summary(selected,
                'log_unknown_numerator_upper_term_before_draw_average', stratum)
            summary['component_census'] = [dict(sampled_component_index=j, proposal_count=n,
                rows=sum(r['sampled_component_index'] == j for r in selected),
                known_positive_terms=sum(r['sampled_component_index'] == j and
                    r['log_known_numerator_term_before_draw_average'] is not None for r in selected),
                unknown_upper_positive_terms=sum(r['sampled_component_index'] == j and
                    r['log_unknown_numerator_upper_term_before_draw_average'] is not None for r in selected),
                unknown_rows=sum(r['sampled_component_index'] == j and r['has_unknown'] for r in selected),
                unknown_bound_unavailable_rows=sum(r['sampled_component_index'] == j and r['unknown_bound_unavailable'] for r in selected))
                for j, n in enumerate(stratum['component_counts'])]
        summaries.append(summary)
    known_logs = [s['known']['log_estimate'] for s in summaries if s['known']['log_estimate'] is not None]
    unknown_logs = [s['finite_unknown_upper_terms']['log_estimate'] for s in summaries
                    if s['finite_unknown_upper_terms']['log_estimate'] is not None]
    total = _logsum(known_logs)
    unavailable = sum(r['unknown_bound_unavailable'] for r in rows)
    rse = None
    positive = [s['known'] for s in summaries if s['known']['log_estimate'] is not None]
    if positive and all(s['relative_standard_error'] is not None for s in positive):
        largest = max(known_logs)
        relative = [math.exp(s['log_estimate']-largest) for s in positive]
        divisor = math.fsum(relative)
        rse = math.sqrt(math.fsum((weight/divisor*summary['relative_standard_error'])**2
                                 for weight, summary in zip(relative, positive, strict=True)))
    result = {'strata': summaries, 'log_known_mc_numerator': total,
            'log_estimated_unknown_numerator_upper_bound': None if unavailable else _logsum(unknown_logs),
            'log_finite_unknown_upper_terms_mc_estimate': _logsum(unknown_logs),
            'unknown_rows': sum(r['has_unknown'] for r in rows), 'unknown_bound_unavailable_rows': unavailable,
            'known_mc_relative_standard_error': rse, 'status_counts': dict(Counter(r['status'] for r in rows)),
            'denominator_rule': 'Each stratum uses its original fixed proposal_count exactly once. Line mass and onset prior are already in target/q. Both physical branches are summed; site permutations are already in q.',
            'unknown_bound_scope': 'MC estimates for these declared proposal draws using P(post|pre,h)<=1; not global physical bounds, confidence bounds, or accepted-subset normalization.'}
    if any(s.get('sampling_design') == 'fixed_component_counts' for s in summaries):
        values = []; components = []; counts = []
        for key, stratum in strata.items():
            selected = [r for r in rows if r['stratum_id'] == key]
            fixed = stratum.get('sampling_design') == 'fixed_component_counts'
            offset = len(counts)
            counts.extend(stratum['component_counts'] if fixed else [stratum['proposal_count']])
            for row in selected:
                log_value = row['log_known_numerator_term_before_draw_average']
                values.append(log_value-math.log(stratum['proposal_count']) if log_value is not None else None)
                components.append(offset+row['sampled_component_index'] if fixed else offset)
        combined = _component_variance(values, components, counts, 1)
        result.update(known_mc_relative_standard_error=combined['relative_standard_error'],
            known_mc_log_relative_standard_error=combined['log_relative_standard_error'],
            known_mc_variance_estimate=combined['variance_estimate'], known_mc_log_variance_estimate=combined['log_variance_estimate'],
            known_mc_standard_error=combined['standard_error'], known_mc_log_standard_error=combined['log_standard_error'],
            known_mc_variance_status=combined['variance_status'], known_mc_uncertainty_scope=combined['uncertainty_scope'])
    return result


def score(output):
    output, plan = checked(output)
    complete = checked_complete(output, plan)
    basis = {'plan_sha256': W.sha(output/'plan.json'), 'native_complete_sha256': W.sha(output/'native-complete.json')}
    if (output/'score.json').exists():
        old = W.read(output/'score.json')
        W.require(old['bindings'] == basis, 'Existing score belongs to different sealed latent/native inputs.')
        return old
    import gegi_candidate_adc_window as adc_window
    observed = plan['observation']
    loaded = adc_window.load_observation(bridge.selection._bound(observed['document']),
        adc_windows=bridge.selection._bound(observed['codes_file']),
        plan=bridge.selection._bound(observed['bindings']['plan']))
    W.require(loaded['times_ns'].tolist() == plan['sample_time_from_trigger_ns'] and
              loaded['bindings'] == observed['bindings'] and
              loaded['bindings']['original_trigger_id'] == observed['original_trigger_id'],
              'Original complete candidate ADC observation or flags changed.')
    window = adc_window.prepare_window(loaded['codes'], loaded['times_ns'], onset_support_ns=plan['onset_support_ns'])
    previous = W.read(output/'score-progress.json') if (output/'score-progress.json').exists() else {'bindings': basis, 'rows': []}
    W.require(previous['bindings'] == basis, 'Retained score progress belongs to different inputs.')
    rows = previous['rows']; started = time.perf_counter()
    W.require(len(rows) <= len(plan['histories']) and all(r['history_id'] == plan['histories'][i]['history_id'] and
              r['ordinal'] == i for i, r in enumerate(rows)), 'Retained score progress changed original row identity.')
    try:
        with np.load(output/'signal-means.npz', allow_pickle=False) as means:
            expected = {str(i) for i, record in enumerate(complete['records']) if record['native_qualified']}
            W.require(set(means.files) == expected, 'All qualified native window means must remain available.')
            for i in range(len(rows), len(plan['histories'])):
                record = complete['records'][i]
                row = score_history(plan['histories'][i], record, means[str(i)] if record['native_qualified'] else None, window)
                rows.append(row)
                W.write(output/'score-progress.json', {'bindings': basis, 'rows': rows})
        result = {'kind': KIND, 'status': 'completed_with_unknown_contributions' if any(r['has_unknown'] for r in rows)
            else 'completed_known_conditional_numerator', 'bindings': basis, 'observation': loaded['bindings'],
            'source_mm': plan['source_mm'], 'source_choice': plan['source_choice'], 'rows': rows,
            'summary': summarize_rows(plan, rows), 'current_score_elapsed_seconds': time.perf_counter()-started,
            'native_elapsed_seconds': complete['elapsed_seconds'],
            'scope': 'Conditional trigger-aligned ADC-window numerator at the declared source and onset prior. No quiet-record normalizer, selected-source likelihood, source optimization or convergence/confidence claim.'}
        write_new(output/'score.json', result)
        return result
    except BaseException as error:
        with (output/'score-failures.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'type': type(error).__name__, 'error': str(error), 'completed_rows': len(rows)})+'\n')
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'collect', 'score'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--experiment', type=Path)
    args = parser.parse_args()
    if args.stage == 'prepare':
        W.require(args.experiment is not None, 'Supply the unchanged declared experiment for preparation.')
        result = prepare(args.output, args.experiment)
    else:
        result = {'collect': collect, 'score': score}[args.stage](args.output)
    summary = result.get('summary', {})
    print(json.dumps({'stage': args.stage, 'output': str(args.output), 'status': result.get('status', 'prepared'),
        'rows': result.get('histories', len(result.get('rows', result.get('records', [])))),
        'requested_native_groups': result.get('requested_native_groups'),
        'summary': {key: summary[key] for key in ('log_known_mc_numerator',
            'log_estimated_unknown_numerator_upper_bound', 'unknown_rows', 'unknown_bound_unavailable_rows',
            'status_counts') if key in summary}, 'native_started': result.get('native_started')}, allow_nan=False))


if __name__ == '__main__':
    main()
