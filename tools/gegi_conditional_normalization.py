"""Read saved numerator/selection lanes under one verified finite-context target.

Pool only identical proposals within each lane. The two lanes may use different
importance proposals for the same physical measure. The resulting log N-log Z
and first-order independent-MC error are diagnostics, not confidence intervals,
experimental calibration, convergence evidence or a source likelihood ratio.
No likelihood, native response or noise draw is recomputed.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np

import gegi_candidate_latent_integral as integral
import gegi_candidate_storage as candidates
from gegi_conditional_adc_context import ConditionalContext
from gegi_conditional_adc_selector import ConditionalSelector
import gegi_finite_context_integral as finite_integral
import gegi_finite_context_selection as finite_selection
import gegi_full_context_integral as full
import gegi_full_context_selection_mass as selection
import gegi_latent_integral_stability as stability
import gegi_physical_history_native as bridge
import scenario_workflow as W
from gegi_source_comparison import physical_target_signature, EXECUTION_PRODUCER

KIND = 'gegi_finite_conditional_normalization_diagnostic_v1'
COMMON_PRODUCERS = {f'tools/{name}.py' for name in (
    'gegi_photon_vertex_density', 'gegi_first_compton_arrival', 'gegi_empirical_compton_joint',
    'gegi_passive_source', 'gegi_physical_history_native', 'gegi_pulse_stream',
    'gegi_calibration_admission', 'gegi_digital_readout', 'gegi_adc_measurement_kernel',
    'gegi_photon_continuation', 'gegi_candidate_adc_window', 'gegi_conditional_adc_context',
    'gegi_full_context_integral', 'gegi_event_store', 'gegi_exposure_stream')}
SCOPE = ('Saved finite-context conditional-code diagnostic under the common declared physical measure, '
         'all-pre-code state measure and fixed-anchor selection event. Proposal lanes are pooled separately. '
         'MC error is conditional on fixed physical inputs and observed codes; shared model or experimental '
         'uncertainty is not estimated. First-order delta MCSE is asymptotic, not a confidence interval, '
         'calibration or evidence of convergence. Unknown contributions remain explicit.')


def observation_signature(observation):
    """Compare only authenticated M1 adapter copies by their complete bytes."""
    signature = deepcopy(observation)
    binding = signature.get('bindings', {}).get('plan')
    if binding is not None:
        document = W.read(bridge.selection._bound(binding))
        if document.get('kind') == 'gegi_candidate_latent_observation_binding_v1':
            signature['bindings']['plan'] = {'kind': document['kind'], 'sha256': binding['sha256']}
    return signature


def lane_signature(plan, experiment):
    """Keep the complete proposal/observation content; remove energy RNG seeds."""
    signature = deepcopy(stability.target_signature(plan, experiment))
    signature['observation'] = observation_signature(plan['observation'])
    signature['proposal_configuration'].pop('energy_seeds', None)
    return signature


def common_signature(plan, experiment, prepared, codes, times, conditional_contract):
    """Physical target and measured law, independent of each lane's proposal q."""
    sources = {**plan['source_sha256'], **prepared['source_sha256']}
    W.require(COMMON_PRODUCERS <= sources.keys(), 'Bind every common physical and ADC producer.')
    W.require(prepared['measurement_contract']['kind'] == full.MEASUREMENT_KIND and
              list(codes.shape) == prepared['measurement_contract']['full_shape'] and
              times.tolist() == prepared['sample_time_from_trigger_ns'] and
              conditional_contract['pre_signal_indices'] == prepared['measurement_contract']['pre_signal_indices'] and
              conditional_contract['pre_signal_times_ns'] == times[conditional_contract['pre_signal_indices']].tolist() and
              conditional_contract['onset_support_ns'] == plan['onset_support_ns'],
              'Keep the actual full observation and all-pre-code conditioning contract.')
    fit_identity = {name: plan['fit'][name] for name in
                    ('kind', 'original_trigger_id', 'bindings', 'source_adc_identity', 'position_frame')}
    return {**{name: plan[name] for name in ('source_mm', 'original_trigger_id', 'physical_inputs', 'physical_context',
        'native_response_identity', 'native_channels', 'sample_time_from_trigger_ns', 'onset_support_ns')},
        **{name: experiment[name] for name in ('incident_lines_keV', 'line_masses', 'branches', 'azimuth_samples',
                                              'first_interaction_onset_prior')},
        'observation': observation_signature(plan['observation']),
        'fit_observation_identity': fit_identity, 'measurement_contract': prepared['measurement_contract'],
        'conditional_state_measure': conditional_contract,
        'full_sample_time_from_trigger_ns': times.tolist(),
        'observed_codes_sha256': finite_selection._array_sha(codes, '<i2'),
        'physical_and_adc_producers': {name: sources[name] for name in sorted(COMMON_PRODUCERS)},
        'finite_response_operator': {'kind': 'same_causal_two_pole_native_window_v1',
            'sources': {name: W.sha(W.ROOT/name) for name in ('tools/gegi_native_finite_context.py',
                'tools/gegi_pulse_stream.py', 'tools/gegi_full_context_integral.py',
                'tools/gegi_conditional_adc_context.py', 'tools/gegi_conditional_adc_selector.py')},
            'rule': 'Complete responses use original prepare_native/sample_pulse. Partial responses use the same causal recurrence through authenticated right interpolation knots; no future charge, quiet padding or terminal promotion.'}}


def verify_observed_anchor(codes, metadata, channels, selection_event, *, trigger_time_ns):
    """Evaluate the actual saved codes, rather than trusting a declared pass flag."""
    W.require(selection_event['kind'] == 'fixed_original_trigger_anchor' and
              selection_event['original_observed_passes'] is True and np.array_equal(codes, metadata['adc_codes']),
              'Use the original observed ADC and fixed-anchor event declaration.')
    selector = ConditionalSelector(metadata, channels); anchor = selection_event['anchor_index']
    W.require(float(selector.clock.sample_time_ns(anchor)) == trigger_time_ns and
              selection.anchor_event(selector.evaluate(codes), anchor) is True,
              'The actual observed codes must satisfy the identical fixed-anchor candidate event.')
    keys = ('first_sample_index', 'stop_sample_index', 'acquisition_live_samples', 'sample_period_ns', 'adc_phase_ns',
            'acquisition_baseline_v', 'contact_ids', 'volts_per_code', 'digital_profile_sha256',
            'digital_timing_sha256', 'readout_source_sha256')
    return {'selection_event': selection_event, 'observed_passes_actual_selector': True,
            'metadata': {name: metadata[name] for name in keys}, 'selector_scope': selector.scope}


def _streams(plan, experiment, rows=None):
    W.require([s['seed'] for s in plan['strata']] == experiment['seeds'], 'Keep original declared physical RNG seeds.')
    result = [{'role': 'physical', 'seed': row['seed'], 'rng': row['rng']} for row in plan['strata']]
    energy = experiment['proposal'].get('energy_seeds', [])
    if energy:
        W.require(len(energy) == len(plan['strata']) and [s['energy_seed'] for s in plan['strata']] == energy,
                  'Keep all separately declared conditional-energy RNG seeds.')
        result += [{'role': 'energy', 'seed': seed, 'rng': 'NumPy PCG64'} for seed in energy]
    if rows is not None:
        result += [{'role': 'noise', 'seed': row['noise_seed'], 'rng': 'NumPy PCG64 per-contact'} for row in rows]
    W.require(all(type(item['seed']) is int and 0 <= item['seed'] < 2**64 for item in result),
              'Every declared physical, energy and noise stream needs its original uint64 seed.')
    return result


def _batch(full_output, prepared, prefix, plan, result, bindings, *, rows_with_noise=False):
    experiment = W.read(bridge.selection._bound(plan['experiment']))
    with np.load(full_output/'observed-context.npz', allow_pickle=False) as saved:
        codes = saved['codes'].copy(); times = saved['times_ns'].copy()
    context = ConditionalContext(codes, times, onset_support_ns=prepared['onset_support_ns'])
    for row in result['rows']:
        if row['response'] is not None and row['response'].get('kind') == 'gegi_conditional_two_pole_adc_context_v1':
            W.require(row['response']['conditioning'] == context.contract, 'Saved likelihood changed its all-pre state measure.')
    bindings = dict(bindings)
    observation_plan = plan['observation'].get('bindings', {}).get('plan')
    if observation_plan is not None:
        bindings['observation_plan'] = deepcopy(observation_plan)
    return {'plan': plan, 'score': result, 'signature': lane_signature(plan, experiment),
        'common': common_signature(plan, experiment, prepared, codes, times, context.contract), 'bindings': bindings,
        'source_sha256': {**plan['source_sha256'], **prepared['source_sha256']},
        'seed_streams': _streams(plan, experiment, result['rows'] if rows_with_noise else None),
        'full_output': full_output, 'prepared': prepared, 'codes': codes, 'times': times}


def load_numerator(path):
    full_output, prepared, prefix, plan, _, result = finite_integral._checked_base(path)
    return _batch(full_output, prepared, prefix, plan, result,
        {'plan': bridge.binding(prefix/'plan.json'), 'prepared': bridge.binding(full_output/'prepared.json'),
         'score': bridge.binding(full_output/'score.json'), 'experiment': plan['experiment']})


def load_selection(path):
    path = Path(path).resolve(); finite_path = path/'finite-selection-mass.json'
    if finite_path.exists():
        declaration = W.read(path/'aggregate-plan.json')
        full._check_bindings(declaration['input_bindings'], declaration['source_sha256'])
        base = W.safe_path(W.ROOT, declaration['base_selection_ref'])
    else:
        base = path
    state = finite_selection._checked_base(base)
    base, selected, full_output, prepared, prefix, plan, native, original = state
    result = original
    result_path = base/'selection-mass.json'
    if finite_path.exists():
        result = W.read(finite_path); result_path = finite_path
        W.require(result['kind'] == finite_selection.KIND and result['bindings'] ==
                  {'aggregate_plan_sha256': W.sha(path/'aggregate-plan.json')} and
                  result['control_bindings'] == declaration['control_bindings'] and result['base_selection'] == bridge.binding(base/'selection-mass.json'),
                  'Finite selection must retain its completed base and exact control declarations.')
        rows = list(original['rows']); ordinals = set(); controls = []
        for record in result['replacement_records']:
            directory = bridge.selection._bound(record['control_plan']).parent
            row, expected = finite_selection._checked_control(directory, *state)
            ordinal = record['ordinal']
            W.require(record == expected and ordinal not in ordinals, 'Keep each authentic finite replacement exactly once.')
            rows[ordinal] = row; ordinals.add(ordinal)
            controls.append({name: record[name] for name in ('control_plan', 'control_complete', 'draws')})
        summary = selection._summary(plan, rows); summary['scope'] = finite_selection.SCOPE
        W.require(result['rows'] == rows and result['summary'] == summary and controls == result['control_bindings'] and
                  sorted(ordinals) == declaration['replaced_ordinals'] and result['same_original_physical_prefix'] is True,
                  'Completed finite selection changed its original census, rows, controls or summary.')
    batch = _batch(full_output, prepared, prefix, plan, result,
        {'plan': bridge.binding(prefix/'plan.json'), 'prepared': bridge.binding(full_output/'prepared.json'),
         'score': bridge.binding(result_path), 'selection_plan': bridge.binding(base/'selection-plan.json'),
         'experiment': plan['experiment']}, rows_with_noise=True)
    batch['source_sha256'].update(selected['source_sha256'])
    if finite_path.exists():
        batch['source_sha256'].update(declaration['source_sha256'])
    archives = [bridge.selection._bound(item) for item in selected['input_bindings'] if item['ref'].endswith('.sqlite')]
    W.require(len(archives) == 1, 'Keep the single original archive for fixed-anchor selection.')
    observed = candidates.load_candidate(archives[0], prepared['original_trigger_id'])
    batch['observed_selection'] = verify_observed_anchor(batch['codes'], observed['context'], plan['native_channels'],
        selected['selection_event'], trigger_time_ns=observed['trigger_time_ns'])
    return batch


def _concentration(batches):
    values = []
    for batch in batches:
        for history, row in zip(batch['plan']['histories'], batch['score']['rows'], strict=True):
            term = row['log_known_numerator_term_before_draw_average']
            if term is None:
                continue
            key = history['stratum_id']
            strata = [next(s for s in other['plan']['strata'] if s['stratum_id'] == key) for other in batches]
            count = sum(s['proposal_count'] for s in strata)
            if strata[0].get('sampling_design') == 'iid_mixture':
                # target/q already uses the complete normalized mixture. Mode
                # and order labels are random auxiliaries, not allocations.
                values.append(term-math.log(count))
                continue
            j = history['sampled_component_index']
            component = sum(s['component_counts'][j] for s in strata)
            factor = count*strata[0]['component_masses'][j]/component
            values.append(term+math.log(factor)-history.get('log_allocation_importance_factor',
                math.log(history['allocation_importance_factor']))-math.log(count))
    if not values:
        return {'positive_terms': 0, 'effective_sample_size': 0., 'largest_fraction': None, 'top_two_fraction': None, 'top_ten_fraction': None}
    scale = max(values); weights = sorted((math.exp(value-scale) for value in values), reverse=True)
    total = math.fsum(weights); shares = [weight/total for weight in weights]
    return {'positive_terms': len(values), 'effective_sample_size': 1./math.fsum(value*value for value in shares),
        'largest_fraction': shares[0], 'top_two_fraction': math.fsum(shares[:2]), 'top_ten_fraction': math.fsum(shares[:10])}


def pool_lane(batches):
    W.require(bool(batches), 'Supply completed batches in each estimator lane.')
    plans = set(); seeds = set()
    for batch in batches:
        digest = batch['bindings']['plan']['sha256']
        W.require(digest not in plans and batch['signature'] == batches[0]['signature'] and batch['common'] == batches[0]['common'],
                  'Pool only distinct original prefixes with the same complete proposal and common target.')
        plans.add(digest)
        for stream in batch['seed_streams']:
            W.require(stream['seed'] not in seeds, 'Independent MC lanes require distinct seeds across every declared stream and role.')
            seeds.add(stream['seed'])
    summary, count = stability.pooled_summary(batches)
    return {'summary': stability.compact_summary(summary), 'physical_histories': count,
            'concentration': _concentration(batches), 'declared_seed_streams': sum(len(b['seed_streams']) for b in batches),
            'proposal_sha256': W.digest(batches[0]['signature']),
            'batches': [{'bindings': b['bindings'], 'physical_histories': len(b['plan']['histories']),
                         'summary': stability.compact_summary(b['score']['summary'])} for b in batches]}


def ratio_diagnostic(numerator_summary, selection_summary):
    n = numerator_summary['log_known_mc_numerator']; z = selection_summary['log_known_mc_numerator']
    logratio = n-z if n is not None and z is not None else None
    rse = [summary['known_mc_relative_standard_error'] for summary in (numerator_summary, selection_summary)]
    delta = math.hypot(*rse) if logratio is not None and all(value is not None and math.isfinite(value) and value >= 0. for value in rse) else None
    upper = [None if summary['unknown_bound_unavailable_rows'] else integral._logsum([value for value in
             (summary['log_known_mc_numerator'], summary['log_finite_unknown_upper_terms_mc_estimate']) if value is not None])
             for summary in (numerator_summary, selection_summary)]
    unknowns = {name: {key: summary[key] for key in ('unknown_rows', 'unknown_bound_unavailable_rows',
                  'log_finite_unknown_upper_terms_mc_estimate')} for name, summary in
                  (('numerator', numerator_summary), ('selection', selection_summary))}
    estimate = math.exp(logratio) if logratio is not None and logratio <= math.log(np.finfo(float).max) else None
    return {'log_conditional_estimate': logratio, 'conditional_estimate': estimate,
        'raw_representation': 'unavailable' if logratio is None else 'overflow' if estimate is None else 'underflow' if estimate == 0. else 'represented',
        'first_order_relative_mcse': delta, 'first_order_log_ratio_mcse': delta,
        'log_mc_envelope_lower': n-upper[1] if n is not None and upper[1] is not None else None,
        'log_mc_envelope_upper': upper[0]-z if upper[0] is not None and z is not None else None,
        'unknowns': unknowns, 'unknown_contributions_present': any(summary['unknown_rows'] for summary in (numerator_summary, selection_summary)),
        'mc_envelope_scope': 'Algebraic envelopes of finite-MC known and unknown-upper estimates; not global bounds or confidence intervals. None means no finite logarithmic endpoint is available.',
        'error_method': 'Independent-lane first-order delta approximation: sqrt(rN^2+rZ^2); conditional on the frozen model and observation, asymptotic only.',
        'scope': SCOPE}


def _selection_from_diagnostic(path):
    """Authenticate completed selection records without executing old producers."""
    path=Path(path).resolve();raw=path.read_bytes()
    binding={'ref':path.relative_to(W.ROOT).as_posix(),'sha256':sha256(raw).hexdigest()}
    saved=json.loads(raw);common=saved['common_target'];lane=saved['lanes']['selection']
    W.require(saved['kind']==KIND and saved['common_target_sha256']==W.digest(common) and lane['batches'],
              'Reuse a completed finite-context diagnostic with its full selection lane and target.')
    documents={};verified={}
    def read(item):
        ref=item['ref'];prior=verified.get(ref)
        W.require(prior is None or prior==item['sha256'],'One reused selection record has conflicting hashes.')
        if ref not in documents:
            body=W.safe_path(W.ROOT,ref).read_bytes()
            W.require(sha256(body).hexdigest()==item['sha256'],'A sealed selection record changed: '+ref)
            documents[ref]=json.loads(body);verified[ref]=item['sha256']
        return documents[ref]
    streams=[];histories=0;plans=set()
    observed=saved['observed_selection']
    W.require(observed['observed_passes_actual_selector'] is True,'The sealed diagnostic must retain the actual observed fixed-anchor pass.')
    for batch in lane['batches']:
        bindings=batch['bindings'];records={role:read(item) for role,item in bindings.items()}
        plan,prepared,score,experiment,selection_plan=(records[key] for key in ('plan','prepared','score','experiment','selection_plan'))
        W.require(bindings['plan']['sha256'] not in plans and plan['experiment']==bindings['experiment'] and
                  score['kind']==selection.KIND and score['bindings']=={'selection_plan_sha256':bindings['selection_plan']['sha256']} and
                  score['selection_event']==selection_plan['selection_event']==observed['selection_event'] and
                  selection_plan['original_trigger_id']==prepared['original_trigger_id']==common['original_trigger_id'],
                  'Reuse distinct completed original selection batches and the same fixed-anchor event.')
        plans.add(bindings['plan']['sha256'])
        W.require(plan['original_trigger_id']==common['original_trigger_id'] and plan['source_mm']==common['source_mm'] and
                  plan['physical_inputs']==common['physical_inputs'],
                  'The reused selection records differ from their sealed original candidate or physical source target.')
        W.require(batch['summary']==stability.compact_summary(score['summary']) and
                  batch['physical_histories']==len(plan['histories'])==len(score['rows']) and
                  all(row['history_id']==history['history_id'] and row['ordinal']==ordinal
                      for ordinal,(row,history) in enumerate(zip(score['rows'],plan['histories'],strict=True))),
                  'The sealed selection summary or original history census differs from its bound records.')
        histories+=batch['physical_histories'];streams.extend(_streams(plan,experiment,score['rows']))
    W.require(histories==lane['physical_histories'] and len(streams)==lane['declared_seed_streams'],
              'Keep the original pooled selection denominator and declared stream count.')
    return saved,binding,streams


def analyze(numerator_outputs, selection_outputs, *, selection_diagnostic=None):
    numerators = [load_numerator(path) for path in numerator_outputs]
    W.require(selection_diagnostic is None or not selection_outputs,'Choose saved selection outputs or one sealed selection diagnostic, not both.')
    selections = [] if selection_diagnostic is not None else [load_selection(path) for path in selection_outputs]
    W.require(bool(numerators) and (bool(selections) or selection_diagnostic is not None), 'Supply saved numerator and selection estimators.')
    batches = numerators+selections; common = numerators[0]['common']
    W.require(all(physical_target_signature(batch['common']) == physical_target_signature(common) for batch in batches),
              'Numerator and selection must share the exact physical, observed-code, conditioning and finite-window target.')
    seeds = [stream['seed'] for batch in batches for stream in batch['seed_streams']]
    reuse=None
    if selection_diagnostic is None:
        observed = selections[0]['observed_selection']
        W.require(all(batch['observed_selection'] == observed for batch in selections), 'Selection batches must use the same actual fixed-anchor event.')
        selection_lane=None
    else:
        original,reuse,streams=_selection_from_diagnostic(selection_diagnostic)
        W.require(physical_target_signature(original['common_target'])==physical_target_signature(common),
                  'The reused selection and new numerators must share the exact physical/ADC target and observed codes.')
        observed=deepcopy(original['observed_selection']);selection_lane=deepcopy(original['lanes']['selection'])
        seeds.extend(stream['seed'] for stream in streams)
    W.require(len(set(seeds)) == len(seeds), 'Independent numerator/selection MC requires distinct declared seeds across lanes and roles.')
    lanes = {'numerator': pool_lane(numerators), 'selection': pool_lane(selections) if reuse is None else selection_lane}
    sources = {Path(__file__).resolve().relative_to(W.ROOT).as_posix(): W.sha(__file__)}
    for batch in batches:
        sources.update(batch.get('source_sha256', {}))
    for module in (finite_integral, finite_selection, stability, full, selection):
        path = Path(module.__file__).resolve(); sources[path.relative_to(W.ROOT).as_posix()] = W.sha(path)
    result={'kind': KIND, 'common_target': common, 'common_target_sha256': W.digest(common),
        'lanes': lanes, 'observed_selection': observed,
        'conditional_diagnostic': ratio_diagnostic(lanes['numerator']['summary'], lanes['selection']['summary']),
        'independence': {'declared_seed_streams_checked': len(seeds), 'status': 'all_seeds_unique_across_lanes_batches_and_roles',
            'scope': 'Conditional MC sampling independence; not independent physical-model calibration or experimental events.'},
        'source_sha256': sources, 'native_started': False, 'noise_drawn': False, 'likelihood_recomputed': False, 'scope': SCOPE}
    if reuse is not None:
        result['selection_diagnostic_binding']=reuse
        result['selection_target_equivalence'] = dict(
            physical_target_signature_sha256=W.digest(physical_target_signature(common)),
            original_common_target_sha256=W.digest(original['common_target']),
            new_common_target_sha256=W.digest(common),
            execution_provenance_outside_target_identity=[EXECUTION_PRODUCER],
            scope='Physical/ADC operators, models, observed codes, clocks and conditioning match exactly. '
                  'Execution wrapper hashes remain in both original targets and bound artifacts.')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--numerator', type=Path, action='append', required=True)
    lane=parser.add_mutually_exclusive_group(required=True)
    lane.add_argument('--selection', type=Path, action='append')
    lane.add_argument('--selection-diagnostic',type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); output = args.output.resolve()
    W.require(output.is_relative_to(W.ROOT/'.local'), 'Keep the diagnostic project-local.')
    result = analyze(args.numerator, args.selection or [],selection_diagnostic=args.selection_diagnostic)
    if output.exists():
        W.require(W.read(output) == result, 'Existing normalization diagnostic changed its saved inputs or contracts.')
    else:
        output.parent.mkdir(parents=True, exist_ok=True); integral.write_new(output, result)
    print(json.dumps({'artifact': bridge.binding(output), **result['conditional_diagnostic']}, allow_nan=False))


if __name__ == '__main__':
    main()
