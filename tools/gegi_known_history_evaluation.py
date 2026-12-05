"""New paired numerator/selection target conditioned on one fixed native history.

Only saved trial native means are reused. Both observed-code probabilities and
new selector draws use the same KnownHistoryContext, with the same known b(t)
in the full and pre integrals. Old scores, selection draws and normalizations
are not inputs. Each lane retains its original physical histories and weights.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import time

import numpy as np

import gegi_candidate_latent_integral as integral
import gegi_full_context_integral as full
import gegi_full_context_selection_mass as selection
import gegi_known_history_context as known
from gegi_source_comparison import physical_target_signature

W = integral.W
bridge = integral.bridge
KIND = 'gegi_paired_known_history_evaluation_v1'
MEASUREMENT_KIND = known.MEASUREMENT_KIND
SCOPE = ('One fixed, externally declared native history b(t), conditioned on the original all-pre ADC '
    'codes together with residual homogeneous two-pole states. Trial means contain s(t) only; the same '
    'b(t) enters numerator, pre normalization and new selector draws exactly once. This remains the '
    'original supported photon-history measure. Zero physical importance weight is zero contribution; '
    'absent/failed trial or fixed-history waveforms are unknown, never zero waveforms. Background-only '
    'or no-interaction trigger rates, stochastic background generation, full acquisition retention, '
    'cascade/overlap inference, source accuracy and calibrated uncertainty are not supplied.')
SOURCE_NAMES = ('gegi_known_history_evaluation.py', 'gegi_known_history_context.py',
    'gegi_candidate_latent_integral.py', 'gegi_full_context_selection_mass.py',
    'gegi_conditional_adc_selector.py', 'gegi_candidate_adc_window.py', 'gegi_adc_measurement_kernel.py',
    'gegi_pulse_stream.py', 'gegi_digital_readout.py', 'gegi_event_store.py')


def binding(path):
    return bridge.binding(Path(path).resolve())


def _bound(item):
    return bridge.selection._bound(item)


def _new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(bridge.storage.encoded(value) + b'\n')


def _read_full(item):
    """Read sealed old outputs, without demanding today's execution-wrapper hash."""
    path = _bound(item)
    W.require(path.name == 'prepared.json', 'Bind an existing full-context prepared.json with sealed trial native means.')
    prepared = W.read(path)
    W.require(prepared['kind'] == full.KIND and prepared['measurement_contract']['kind'] == full.MEASUREMENT_KIND,
              'Use the existing full-context trial-only native response format.')
    for dependency in prepared['input_bindings']:
        _bound(dependency)
    artifacts = {}
    for name, digest in prepared['artifacts'].items():
        artifacts[name] = {'ref': (path.parent / name).relative_to(W.ROOT).as_posix(), 'sha256': digest}
        _bound(artifacts[name])
    prefix = W.safe_path(W.ROOT, prepared['prefix_ref'])
    complete = W.read(prefix / 'native-complete.json')
    plan_path = _bound({'ref': (prefix / 'plan.json').relative_to(W.ROOT).as_posix(), 'sha256': complete['plan_sha256']})
    plan = W.read(plan_path)
    integral.stratum_census(plan)
    integral._records(plan, complete['records'])
    for name, digest in complete['artifacts'].items():
        _bound({'ref': (prefix / name).relative_to(W.ROOT).as_posix(), 'sha256': digest})
    W.require(complete['kind'] == plan['kind'] == integral.KIND and complete['new_field_solve'] is False and
        prepared['native_response_identity'] == complete['native_response_identity'] == plan['native_response_identity'] and
        prepared['original_histories_sha256'] == bridge.storage.sha(bridge.storage.encoded(plan['histories'])) and
        prepared['original_strata_sha256'] == bridge.storage.sha(bridge.storage.encoded(plan['strata'])),
        'Preserve original histories, native identity, weights, allocations and denominators.')
    # The current actual pulse/ADC operators must match the saved trial means.
    for name in ('gegi_pulse_stream.py', 'gegi_digital_readout.py'):
        ref = 'tools/' + name
        recorded = prepared['source_sha256'].get(ref, plan['source_sha256'].get(ref))
        W.require(recorded == W.sha(Path(__file__).with_name(name)), 'Saved trial response uses a different physical operator: ' + name)
    with np.load(_bound(artifacts['observed-context.npz']), allow_pickle=False) as archive:
        codes, times = archive['codes'].copy(), archive['times_ns'].copy()
    W.require(times.tolist() == prepared['sample_time_from_trigger_ns'] and
        list(codes.shape) == prepared['measurement_contract']['full_shape'], 'Keep the original complete ADC clock and shape.')
    return {'prepared_binding': item, 'prepared': prepared, 'prefix': prefix, 'plan': plan, 'complete': complete,
        'plan_binding': binding(plan_path), 'native_complete_binding': binding(prefix / 'native-complete.json'),
        'artifacts': artifacts, 'codes': codes, 'times': times,
        'experiment': W.read(_bound(plan['experiment']))}


def _noise_streams(plan, experiment):
    W.require([row['seed'] for row in plan['strata']] == experiment['seeds'], 'Keep the original physical seed declarations.')
    seeds = list(experiment['seeds'])
    if experiment['proposal'].get('energy_seeds'):
        energy = experiment['proposal']['energy_seeds']
        W.require([row['energy_seed'] for row in plan['strata']] == energy, 'Keep original proposal-energy seeds.')
        seeds.extend(energy)
    return seeds


def _base_target(lane, contract):
    import gegi_conditional_normalization as normalization
    target = normalization.common_signature(lane['plan'], lane['experiment'], lane['prepared'],
        lane['codes'], lane['times'], contract)
    # Only the existing narrowly defined execution-wrapper provenance is outside
    # the old physical measure. The original prepared artifact retains it.
    target = physical_target_signature(target)
    target['measurement_contract'] = {**target['measurement_contract'], 'kind': MEASUREMENT_KIND,
        'rule': 'Condition all original pre codes on the same fixed known history plus residual homogeneous pole states; predict trial-only s plus that known history.'}
    target['conditional_state_measure'] = deepcopy(contract)
    target['finite_response_operator']['kind'] = 'same_known_native_history_plus_trial_two_pole_window_v1'
    target['finite_response_operator']['sources']['tools/gegi_known_history_context.py'] = W.sha(known.__file__)
    target['physical_and_adc_producers']['tools/gegi_known_history_context.py'] = W.sha(known.__file__)
    return target


def prepare(output, numerator_full_binding, selection_full_binding, archive_binding, known_history_binding,
            *, draws_per_history, seed_base, batch_size=32):
    """Declare the new b-conditioned target; no score, noise or native launch."""
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local' and
        all(not (output / name).exists() for name in ('plan.json', 'known-history-mean.npz', 'numerator.json', 'selection.json', 'result.json')),
        'Use a new project-local known-history evaluation root; existing declarations may remain, existing results cannot be replaced.')
    W.require(type(draws_per_history) is int and draws_per_history > 0 and type(batch_size) is int and batch_size > 0 and
        type(seed_base) is int and 0 <= seed_base < 2**64, 'Declare positive noise draw/batch counts and an explicit uint64 seed base.')
    lanes = {name: _read_full(item) for name, item in
             (('numerator', numerator_full_binding), ('selection', selection_full_binding))}
    n, s = lanes['numerator'], lanes['selection']
    W.require(all(output not in (lane['prefix'], _bound(lane['prepared_binding']).parent) for lane in lanes.values()),
              'Keep the new known-history target separate from every original trial output root.')
    W.require(np.array_equal(n['codes'], s['codes']) and np.array_equal(n['times'], s['times']) and
        seed_base + len(s['plan']['histories']) - 1 < 2**64,
        'Both lanes need the same original ADC/clock and each original ordinal needs one valid new noise seed.')
    observed = full.candidates.load_candidate(_bound(archive_binding), n['prepared']['original_trigger_id'])
    metadata = observed['context']
    W.require(observed['decision'] == 'candidate' and np.array_equal(metadata['adc_codes'], n['codes']),
              'Use the exact original retained candidate and full ADC context.')
    from gegi_conditional_adc_selector import ConditionalSelector
    selector = ConditionalSelector(metadata, n['plan']['native_channels'])
    anchor = int(round((observed['trigger_time_ns'] - metadata['adc_phase_ns']) / metadata['sample_period_ns']))
    W.require(selector.clock.sample_time_ns(anchor) == observed['trigger_time_ns'] and
        selection.anchor_event(selector.evaluate(n['codes']), anchor) is True,
        'Original observed codes must satisfy the same original fixed-anchor selection event.')
    background = known.load_native_history(W.ROOT, known_history_binding, n['times'],
        trigger_time_ns=observed['trigger_time_ns'], native_response_identity=n['plan']['native_response_identity'],
        channels=n['plan']['native_channels'])
    window = known.KnownHistoryContext(n['codes'], n['times'], trigger_time_ns=observed['trigger_time_ns'],
        onset_support_ns=n['plan']['onset_support_ns'], known_history=background)
    targets = {name: _base_target(lane, window.contract) for name, lane in lanes.items()}
    W.require(targets['numerator'] == targets['selection'],
              'New numerator and selector must share the complete same physical/ADC/background target; only proposals may differ.')
    output.mkdir(parents=True, exist_ok=True)
    background_mean = None
    if background.mean_V is not None:
        with (output / 'known-history-mean.npz').open('xb') as stream:
            np.savez_compressed(stream, mean_V=background.mean_V)
        background_mean = binding(output / 'known-history-mean.npz')
    lane_inputs = {name: {'full_prepared': lane['prepared_binding'], 'plan': lane['plan_binding'],
        'native_complete': lane['native_complete_binding'], 'observed': lane['artifacts']['observed-context.npz'],
        'trial_means': lane['artifacts']['signal-means.npz'], 'experiment': lane['plan']['experiment'],
        'physical_histories': len(lane['plan']['histories']),
        'original_histories_sha256': lane['prepared']['original_histories_sha256'],
        'original_strata_sha256': lane['prepared']['original_strata_sha256']} for name, lane in lanes.items()}
    streams = {name: _noise_streams(lane['plan'], lane['experiment']) for name, lane in lanes.items()}
    streams['selection_noise'] = [seed_base + ordinal for ordinal in range(len(s['plan']['histories']))]
    all_streams = [seed for values in streams.values() for seed in values]
    declaration = {'kind': KIND, 'measurement_kind': MEASUREMENT_KIND,
        'original_trigger_id': n['prepared']['original_trigger_id'], 'archive': archive_binding,
        'trigger_time_ns': observed['trigger_time_ns'], 'lanes': lane_inputs,
        'known_history_declaration': known_history_binding, 'known_history_status': background.status,
        'known_history_identity': background.identity, 'known_history_mean': background_mean,
        'same_declared_background_contract': window.same_declared_background_contract,
        'conditional_state_measure': window.contract, 'common_target': targets['numerator'],
        'common_target_sha256': W.digest(targets['numerator']),
        'selection_event': {'kind': 'fixed_original_trigger_anchor', 'anchor_index': anchor,
            'original_observed_passes': True,
            'rule': 'The original fixed absolute ADC trigger anchor is retained by the normal candidate policy.'},
        'noise': {'draws_per_history': draws_per_history, 'seed_base': seed_base, 'batch_size': batch_size},
        'numerical_streams': streams, 'numerical_independence': {'status': 'confirmed_disjoint' if
            len(all_streams) == len(set(all_streams)) else 'shared_streams_covariance_unavailable',
            'declared_stream_count': len(all_streams), 'distinct_stream_count': len(set(all_streams))},
        'input_bindings': [archive_binding, known_history_binding, *background.identity['input_bindings'],
            *[item for row in lane_inputs.values() for item in row.values() if isinstance(item, dict) and set(item) == {'ref', 'sha256'}]],
        'source_sha256': {'tools/' + name: W.sha(Path(__file__).with_name(name)) for name in SOURCE_NAMES},
        'native_started': False, 'old_scores_reused': False, 'old_selection_or_noise_reused': False, 'scope': SCOPE}
    _new(output / 'plan.json', declaration)
    return {'kind': KIND, 'status': 'prepared_new_known_history_target', 'plan': binding(output / 'plan.json'),
        'measurement_kind': MEASUREMENT_KIND, 'known_history_status': background.status,
        'physical_histories': {name: row['physical_histories'] for name, row in lane_inputs.items()},
        'new_native': 0, 'new_scores': 0, 'new_noise': 0}


def _open(output):
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local', 'Use a project-local known-history output.')
    declaration = W.read(output / 'plan.json')
    W.require(declaration['kind'] == KIND and declaration['measurement_kind'] == MEASUREMENT_KIND,
              'Use the newly declared known-history measurement target.')
    for item in declaration['input_bindings']:
        _bound(item)
    for ref, digest in declaration['source_sha256'].items():
        W.require(W.sha(W.safe_path(W.ROOT, ref)) == digest, 'Known-history evaluation producer changed: ' + ref)
    mean = None
    if declaration['known_history_mean'] is not None:
        with np.load(_bound(declaration['known_history_mean']), allow_pickle=False) as archive:
            mean = archive['mean_V'].copy()
        W.require(known._array_sha(mean) == declaration['known_history_identity']['mean_V_sha256'], 'Fixed known history mean changed.')
    background = known.KnownNativeHistory(mean, declaration['known_history_status'], declaration['known_history_identity'])
    with np.load(_bound(declaration['lanes']['numerator']['observed']), allow_pickle=False) as archive:
        codes, times = archive['codes'].copy(), archive['times_ns'].copy()
    window = known.KnownHistoryContext(codes, times, trigger_time_ns=declaration['trigger_time_ns'],
        onset_support_ns=declaration['common_target']['onset_support_ns'], known_history=background)
    W.require(window.same_declared_background_contract == declaration['same_declared_background_contract'] and
        window.contract == declaration['conditional_state_measure'], 'Numerator and selector must retain the same exact b-conditioned posterior.')
    return output, declaration, window


def _lane_source(declaration, name):
    lane = declaration['lanes'][name]
    plan, complete = W.read(_bound(lane['plan'])), W.read(_bound(lane['native_complete']))
    W.require(bridge.storage.sha(bridge.storage.encoded(plan['histories'])) == lane['original_histories_sha256'] and
        bridge.storage.sha(bridge.storage.encoded(plan['strata'])) == lane['original_strata_sha256'],
        'Original physical history/weight/stratum bytes changed.')
    return lane, plan, complete


def evaluate_numerator(output):
    output, declaration, window = _open(output)
    lane, plan, complete = _lane_source(declaration, 'numerator')
    basis = {'plan': binding(output / 'plan.json'), 'lane': 'numerator', 'measurement_kind': MEASUREMENT_KIND}
    path = output / 'numerator.json'
    if path.exists():
        result = W.read(path)
        W.require(result['bindings'] == basis, 'Saved new numerator belongs to another known-history target.')
        return result
    folder = output / 'numerator-rows'
    folder.mkdir(exist_ok=True)
    rows = []
    with np.load(_bound(lane['trial_means']), allow_pickle=False) as means:
        W.require(set(means.files) == {str(i) for i, record in enumerate(complete['records']) if record['native_qualified']},
                  'Keep each qualified trial mean; absent/failed responses are not zero waveforms.')
        for ordinal, (history, record) in enumerate(zip(plan['histories'], complete['records'], strict=True)):
            receipt_path = folder / f'row-{ordinal}.json'
            if receipt_path.exists():
                receipt = W.read(receipt_path)
                W.require(receipt['bindings'] == basis and receipt['row']['history_id'] == history['history_id'] and
                    receipt['row']['ordinal'] == ordinal, 'Saved new numerator row changed its target or original ID.')
                row = receipt['row']
            else:
                row = integral.score_history(history, record, means[str(ordinal)] if record['native_qualified'] else None, window)
                if row['response'] is not None:
                    W.require(row['response']['same_declared_background_contract'] == declaration['same_declared_background_contract'],
                              'Numerator response changed the fixed background posterior.')
                    if row['response']['status'] == 'unknown_native_history':
                        row['status'] = 'unknown_known_history'
                row['known_history_status'] = declaration['known_history_status']
                _new(receipt_path, {'bindings': basis, 'row': row})
            rows.append(row)
            W.write(output / 'numerator-progress.json', {'bindings': basis, 'completed_original_rows': len(rows)})
    result = {'kind': KIND + '_numerator', 'measurement_kind': MEASUREMENT_KIND, 'bindings': basis,
        'same_declared_background_contract': declaration['same_declared_background_contract'],
        'rows': rows, 'summary': integral.summarize_rows(plan, rows), 'new_native': 0,
        'status': 'completed_with_unknown_contributions' if any(row['has_unknown'] for row in rows) else 'completed_known_numerator', 'scope': SCOPE}
    _new(path, result)
    return result


def evaluate_selection(output):
    output, declaration, window = _open(output)
    lane, plan, complete = _lane_source(declaration, 'selection')
    settings = declaration['noise']
    m = settings['draws_per_history']
    basis = {'plan': binding(output / 'plan.json'), 'lane': 'selection', 'measurement_kind': MEASUREMENT_KIND}
    path = output / 'selection.json'
    if path.exists():
        result = W.read(path)
        W.require(result['bindings'] == basis, 'Saved new selector belongs to another known-history target.')
        return result
    from gegi_conditional_adc_selector import ConditionalSelector
    metadata = full.candidates.load_candidate(_bound(declaration['archive']), declaration['original_trigger_id'])['context']
    selector = ConditionalSelector(metadata, plan['native_channels'])
    folder = output / 'selection-rows'
    draws = output / 'selection-draws'
    folder.mkdir(exist_ok=True); draws.mkdir(exist_ok=True)
    rows = []
    with np.load(_bound(lane['trial_means']), allow_pickle=False) as means:
        W.require(set(means.files) == {str(i) for i, record in enumerate(complete['records']) if record['native_qualified']},
                  'Keep every qualified original trial mean and no fabricated unknown waveform.')
        for ordinal, (history, record) in enumerate(zip(plan['histories'], complete['records'], strict=True)):
            seed = settings['seed_base'] + ordinal
            receipt_path = folder / f'row-{ordinal}.json'
            if receipt_path.exists():
                receipt = W.read(receipt_path)
                W.require(receipt['bindings'] == basis and receipt['row']['history_id'] == history['history_id'] and
                    receipt['row']['ordinal'] == ordinal and receipt['row']['noise_seed'] == seed,
                    'Saved new selector row changed its target, original ID or noise stream.')
                if receipt['draws'] is not None:
                    _bound(receipt['draws'])
                row = receipt['row']
            else:
                weight = history['log_importance_weight_before_draw_average']
                bound = history['log_unknown_importance_upper_bound_before_draw_average']
                eligible = record['native_qualified'] and window.known_history.mean_V is not None and (weight is not None or bound is not None)
                selected_count = unknown_count = evaluated = 0
                decisions, draw_binding = [], None
                if eligible:
                    draw_path = draws / f'row-{ordinal}.npz'
                    if not draw_path.exists():
                        sampled = window.draw(means[str(ordinal)], count=m, seed=seed, batch_size=settings['batch_size'])
                        W.require(sampled['status'] == 'completed' and sampled['same_declared_background_contract'] ==
                            declaration['same_declared_background_contract'], 'Selector draws changed the fixed background conditional target.')
                        codes = selector._checked_codes(sampled['codes'], batched=True)
                        with draw_path.open('xb') as stream:
                            np.savez_compressed(stream, codes=np.asarray(codes, dtype='<i2', order='C'),
                                noise_seed=np.asarray(seed, dtype=np.uint64), plan_sha256=np.asarray(basis['plan']['sha256']),
                                background_contract_sha256=np.asarray(W.digest(declaration['same_declared_background_contract'])),
                                sampler_diagnostics_json=np.asarray(json.dumps(sampled['sampler_diagnostics'], allow_nan=False)))
                    with np.load(draw_path, allow_pickle=False) as saved:
                        W.require(int(saved['noise_seed']) == seed and str(saved['plan_sha256']) == basis['plan']['sha256'] and
                            str(saved['background_contract_sha256']) == W.digest(declaration['same_declared_background_contract']) and
                            len(saved['codes']) == m, 'Saved new codes use another target, original ordinal or noise denominator.')
                        generated = saved['codes'].copy()
                    draw_binding = binding(draw_path)
                    evaluated = m
                    for index, trial in enumerate(selector.evaluate_draws(generated)['rows']):
                        kept = selection.anchor_event(trial, declaration['selection_event']['anchor_index'])
                        selected_count += kept is True; unknown_count += kept is None
                        decisions.append({'trial_index': index, 'selected_at_anchor': kept,
                            'unknown_reasons': trial['unknown_reasons'], 'activity_groups': trial['activity_groups'],
                            'triggers': [{key: row[key] for key in ('trigger_start_index', 'trigger_time_ns', 'decision', 'reason')}
                                         for row in trial['triggers']],
                            'adc_sha256': bridge.storage.sha(np.asarray(generated[index], dtype='<i2', order='C'))})
                elif weight is not None or bound is not None or history['physical_unknown']:
                    unknown_count = m
                row = selection.selection_row(history, record, draws_per_history=m, selected_count=selected_count,
                    unknown_count=unknown_count, noise_seed=seed, evaluated_draws=evaluated)
                if window.known_history.mean_V is None and row['status'] != 'known_physical_zero':
                    row['status'] = 'unknown_known_history'
                row['known_history_status'] = declaration['known_history_status']
                row['response']['kind'] = KIND + '_selection_frequency'
                row['response']['same_declared_background_contract'] = declaration['same_declared_background_contract']
                _new(receipt_path, {'bindings': basis, 'row': row, 'draws': draw_binding, 'trial_decisions': decisions})
            rows.append(row)
            W.write(output / 'selection-progress.json', {'bindings': basis, 'completed_original_rows': len(rows)})
    result = {'kind': KIND + '_selection', 'measurement_kind': MEASUREMENT_KIND, 'bindings': basis,
        'same_declared_background_contract': declaration['same_declared_background_contract'],
        'selection_event': declaration['selection_event'], 'rows': rows, 'summary': selection._summary(plan, rows),
        'new_native': 0, 'old_noise_reused': False,
        'status': 'completed_with_unknown_contributions' if any(row['has_unknown'] for row in rows) else 'completed_selection_estimate', 'scope': SCOPE}
    _new(path, result)
    return result


def combine(output):
    """Condition using only this target's new numerator and new selection mass."""
    import gegi_conditional_normalization as normalization
    output, declaration, window = _open(output)
    n, s = W.read(output / 'numerator.json'), W.read(output / 'selection.json')
    W.require(all(result['measurement_kind'] == MEASUREMENT_KIND and
        result['bindings']['plan'] == binding(output / 'plan.json') and
        result['same_declared_background_contract'] == window.same_declared_background_contract for result in (n, s)),
        'Never combine a numerator and selector from different declared background/conditioning targets.')
    ratio = normalization.ratio_diagnostic(n['summary'], s['summary'])
    if declaration['numerical_independence']['status'] != 'confirmed_disjoint':
        ratio['first_order_relative_mcse'] = None
        ratio['first_order_log_ratio_mcse'] = None
        ratio['error_method'] = 'Unavailable: shared numerical streams have no directly saved cross-lane covariance. Independence is not assumed.'
    result = {'kind': KIND + '_result', 'measurement_kind': MEASUREMENT_KIND,
        'plan': binding(output / 'plan.json'), 'original_trigger_id': declaration['original_trigger_id'],
        'common_target': declaration['common_target'], 'common_target_sha256': declaration['common_target_sha256'],
        'same_declared_background_contract': window.same_declared_background_contract,
        'numerator': binding(output / 'numerator.json'), 'selection': binding(output / 'selection.json'),
        'selection_event': declaration['selection_event'], 'conditional_diagnostic': ratio,
        'numerical_independence': declaration['numerical_independence'], 'known_history_status': declaration['known_history_status'],
        'old_scores_or_normalization_reused': False, 'new_native': 0, 'scope': SCOPE}
    path = output / 'result.json'
    if path.exists():
        W.require(W.read(path) == result, 'Preserve a different existing known-history pair result.')
    else:
        _new(path, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'numerator', 'selection', 'combine', 'pair'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--declaration', type=Path,
                        help='prepare-only JSON containing numerator_full/selection_full/archive/known_history ref+sha bindings and noise settings.')
    args = parser.parse_args()
    if args.stage == 'prepare':
        W.require(args.declaration is not None, 'Bind the existing trial inputs and separately declared fixed history.')
        declared = W.read(args.declaration)
        result = prepare(args.output, declared['numerator_full'], declared['selection_full'], declared['archive'],
            declared['known_history'], **declared['noise'])
    elif args.stage == 'numerator':
        result = evaluate_numerator(args.output)
    elif args.stage == 'selection':
        result = evaluate_selection(args.output)
    else:
        if args.stage == 'pair':
            evaluate_numerator(args.output); evaluate_selection(args.output)
        result = combine(args.output)
    print(json.dumps({'stage': args.stage, 'kind': result['kind'], 'status': result.get('status'),
        'measurement_kind': result.get('measurement_kind'), 'new_native': 0}, allow_nan=False))


if __name__ == '__main__':
    main()
