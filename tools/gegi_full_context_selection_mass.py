"""Physical-history weighted selection at the original fixed trigger anchor.

Only the event S_anchor is selected: a newly detected trigger starts at the
original observed ADC index and the normal candidate policy retains it. Other
triggers remain in the trial ledger. Noise draws never replace physical N.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

import gegi_full_context_integral as full
import gegi_candidate_latent_integral as integral
import gegi_candidate_storage as candidates
import gegi_physical_history_native as bridge
import scenario_workflow as W

KIND = 'gegi_full_context_anchor_selection_mass_v1'
SCOPE = ('Conditional finite-context selection mass for a candidate at the original fixed trigger anchor, '
         'given all original pre codes. Other trigger times are not this event. Frequencies and unknown upper '
         'terms are finite Monte Carlo estimates, not true-zero claims, global physical bounds or confidence bounds. '
         'No whole-acquisition retention, external native-history qualification or source likelihood ratio is supplied.')


def anchor_event(selection_result, anchor_index):
    """Match the fixed anchor without shifting codes or adopting another trigger."""
    matching = [row for row in selection_result['triggers'] if row['trigger_start_index'] == anchor_index]
    if any(row['decision'] == 'candidate' for row in matching):
        return True
    if any(row['decision'] == 'unknown' for row in matching):
        return None
    if matching:
        return False
    if selection_result.get('unknown_activity_group_indices'):
        return None  # An open boundary conservatively leaves the anchor's group ownership unresolved.
    return False


def selection_row(history, native_record, *, draws_per_history, selected_count, unknown_count,
                  noise_seed, evaluated_draws):
    """Keep original weights and N; apply only the selected/unknown noise fractions."""
    m = draws_per_history; k = selected_count; u = unknown_count
    W.require(type(m) is int and m > 0 and all(type(n) is int and n >= 0 for n in (k, u, evaluated_draws)) and
        k+u <= m and evaluated_draws in (0, m) and (evaluated_draws > 0 or k == 0),
        'Keep the declared per-history noise denominator and complete selected/unknown counts.')
    known = history['log_importance_weight_before_draw_average']
    bound = history['log_unknown_importance_upper_bound_before_draw_average']
    physical_unknown = history['physical_unknown']
    W.require(type(physical_unknown) is bool and all(value is None or math.isfinite(value) for value in (known, bound)) and
        (physical_unknown or bound is None), 'Keep original finite target/q weights and explicit unknown physical support.')
    if not native_record['native_qualified'] and (known is not None or bound is not None):
        W.require(evaluated_draws == 0 and k == 0, 'Unavailable native support cannot supply evaluated or selected noise draws.')
        u = m  # No native response leaves the whole selection probability unidentified in [0,1].
    row = {name: history[name] for name in ('history_id', 'ordinal', 'stratum_id', 'draw_index', 'incident_keV', 'branch')}
    for name in ('sampled_component_index', 'component_draw_index', 'allocation_importance_factor',
                 'log_allocation_importance_factor', 'logq_continuous', 'logq_atom', 'q_atom_mass', 'line_mass', 'onset_ns'):
        if name in history:
            row[name] = history[name]
    upper = []
    if known is not None and u:
        upper.append(known+math.log(u)-math.log(m))
    if bound is not None and k+u:
        upper.append(bound+math.log(k+u)-math.log(m))
    zero = known is None and bound is None and not physical_unknown
    row.update(physical_status=history['status'], native_status=native_record['status'],
        log_importance_weight_before_draw_average=known,
        log_unknown_importance_upper_bound_before_draw_average=bound, physical_unknown=physical_unknown,
        log_known_numerator_term_before_draw_average=known+math.log(k)-math.log(m) if known is not None and k else None,
        log_unknown_numerator_upper_term_before_draw_average=integral._logsum(upper),
        has_unknown=bool(physical_unknown or known is not None and u),
        unknown_bound_unavailable=physical_unknown and bound is None,
        status='known_physical_zero' if zero else 'computed_selection_frequency' if evaluated_draws else
            'unknown_native' if not native_record['native_qualified'] else 'unknown_physical',
        noise_seed=noise_seed, response={'kind': KIND+'_frequency', 'declared_draws': m, 'evaluated_draws': evaluated_draws,
            'selected_count': k, 'unknown_count': u, 'rejected_count': m-k-u if evaluated_draws else 0,
            'not_sampled_count': m-evaluated_draws, 'selected_frequency': k/m, 'unknown_frequency': u/m,
            'upper_selected_frequency': (k+u)/m,
            'scope': 'Per-history finite noise frequencies; K=0 does not establish a true zero selection probability.'})
    return row


def _source_hashes(prepared):
    sources = dict(prepared['source_sha256'])
    for name in ('gegi_full_context_selection_mass.py', 'gegi_full_context_integral.py',
                 'gegi_conditional_adc_selector.py', 'gegi_dual_source.py', 'gegi_event_energy.py', 'gegi_digital_pairs.py'):
        path = W.ROOT/'tools'/name
        sources[path.relative_to(W.ROOT).as_posix()] = W.sha(path)
    return sources


def checked(output):
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local', 'Use a project-local selection-mass output.')
    declaration = W.read(output/'selection-plan.json')
    W.require(declaration['kind'] == KIND and declaration['selection_event']['kind'] == 'fixed_original_trigger_anchor',
              'Use the declared fixed-anchor selection target.')
    full._check_bindings(declaration['input_bindings'], declaration['source_sha256'])
    full_output, prepared, prefix, plan, complete = full.checked(W.safe_path(W.ROOT, declaration['full_output_ref']))
    W.require(prepared['measurement_contract'] == declaration['measurement_contract'], 'The all-pre-code measurement target changed.')
    return output, declaration, full_output, prepared, prefix, plan, complete


def _summary(plan, rows):
    result = integral.summarize_rows(plan, rows)
    total_upper = None if result['unknown_bound_unavailable_rows'] else integral._logsum([
        value for value in (result['log_known_mc_numerator'], result['log_finite_unknown_upper_terms_mc_estimate'])
        if value is not None])
    result.update(log_known_mc_selection_mass=result['log_known_mc_numerator'],
        log_estimated_unknown_selection_mass_upper_bound=result['log_estimated_unknown_numerator_upper_bound'],
        log_total_mc_selection_mass_lower=result['log_known_mc_numerator'], log_total_mc_selection_mass_upper=total_upper,
        field_interpretation='All legacy numerator-named fields in this summary refer to anchor selection mass, not observed-code probability.',
        scope=SCOPE)
    return result


def run(output, full_output, archive, *, draws_per_history, seed_base, batch_size):
    """Generate/save each eligible history once; resume selection from saved codes."""
    output = Path(output).resolve(); archive = Path(archive).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local', 'Keep new selection artifacts project-local.')
    W.require(type(draws_per_history) is int and draws_per_history > 0 and type(batch_size) is int and batch_size > 0 and
        type(seed_base) is int and 0 <= seed_base < 2**64, 'Declare positive noise counts/batch size and a uint64 seed base.')
    full_output, prepared, prefix, plan, complete = full.checked(full_output)
    W.require(seed_base+len(plan['histories'])-1 < 2**64, 'Every original ordinal needs a valid uint64 noise seed.')
    archive_binding = bridge.binding(archive)
    W.require(archive_binding in prepared['input_bindings'], 'Use the original archive bound to the full-context preparation.')
    score_path = full_output/'score.json'
    W.require(score_path.is_file(), 'Reuse the already completed full-context numerator; do not launch scoring here.')
    old_score = W.read(score_path)
    expected_score_basis = {'prepared_sha256': W.sha(full_output/'prepared.json'),
        'measurement_kind': full.MEASUREMENT_KIND, 'source_sha256': prepared['source_sha256']}
    W.require(old_score['kind'] == full.KIND and old_score['bindings'] == expected_score_basis,
              'The retained numerator must use this exact full-context measurement target.')
    full._checked_rows(old_score['rows'], plan, complete)
    W.require(len(old_score['rows']) == len(plan['histories']), 'Keep the completed original numerator census.')
    observed_record = candidates.load_candidate(archive, prepared['original_trigger_id'])
    metadata = observed_record['context']
    from gegi_conditional_adc_context import ConditionalContext
    from gegi_conditional_adc_selector import ConditionalSelector
    selector = ConditionalSelector(metadata, plan['native_channels'])
    anchor = int(round((observed_record['trigger_time_ns']-metadata['adc_phase_ns'])/metadata['sample_period_ns']))
    W.require(float(selector.clock.sample_time_ns(anchor)) == observed_record['trigger_time_ns'], 'The original trigger must lie exactly on its ADC clock.')
    with np.load(full_output/'observed-context.npz', allow_pickle=False) as observed:
        codes = observed['codes'].copy(); times = observed['times_ns'].copy()
    W.require(np.array_equal(codes, metadata['adc_codes']) and anchor_event(selector.evaluate(codes), anchor) is True,
              'The original observed ADC must pass the identical fixed-anchor selection event.')
    inputs = [bridge.binding(full_output/'prepared.json'), bridge.binding(score_path), archive_binding]
    sources = _source_hashes(prepared)
    settings = {'draws_per_history': draws_per_history, 'seed_base': seed_base, 'batch_size': batch_size}
    declaration = {'kind': KIND, 'full_output_ref': full_output.relative_to(W.ROOT).as_posix(),
        'input_bindings': inputs, 'source_sha256': sources, **settings,
        'measurement_contract': prepared['measurement_contract'], 'original_trigger_id': prepared['original_trigger_id'],
        'selection_event': {'kind': 'fixed_original_trigger_anchor', 'anchor_index': anchor,
            'original_observed_passes': True, 'rule': 'A newly detected trigger starts at the original fixed ADC anchor and normal candidate_decision retains it.'},
        'scope': SCOPE}
    output.mkdir(parents=True, exist_ok=True)
    if (output/'selection-plan.json').exists():
        _, previous, _, _, _, _, _ = checked(output)
        W.require(previous == declaration, 'Selection resume changed its target, inputs, source, seed or per-history draw count.')
    else:
        integral.write_new(output/'selection-plan.json', declaration)
    basis = {'selection_plan_sha256': W.sha(output/'selection-plan.json')}
    progress_path = output/'selection-progress.json'
    progress = W.read(progress_path) if progress_path.exists() else {'bindings': basis, 'history_receipts': []}
    W.require(progress['bindings'] == basis and len(progress['history_receipts']) <= len(plan['histories']),
              'Selection progress belongs to a different declared run.')
    for ordinal, item in enumerate(progress['history_receipts']):
        W.require(item['ref'] == (output/'histories'/f'history-{ordinal}.json').relative_to(W.ROOT).as_posix(),
                  'Selection progress changed an original history ordinal.')
        bridge.selection._bound(item)
    if (output/'selection-mass.json').exists():
        result = W.read(output/'selection-mass.json')
        W.require(result['history_receipts'] == progress['history_receipts'] and
            len(result['history_receipts']) == len(plan['histories']) and
            result['rows'] == [W.read(W.safe_path(W.ROOT, item['ref']))['row'] for item in progress['history_receipts']],
            'Completed selection rows must match every original hash-bound history receipt.')
        W.require(result['kind'] == KIND and result['bindings'] == basis and result['summary'] == _summary(plan, result['rows']),
                  'Completed selection mass differs from the declared inputs or retained rows.')
        return result
    window = ConditionalContext(codes, times, onset_support_ns=prepared['onset_support_ns'])
    (output/'draws').mkdir(exist_ok=True); (output/'histories').mkdir(exist_ok=True)
    rows = []; receipts = []
    try:
        with np.load(full_output/'signal-means.npz', allow_pickle=False) as means:
            expected = {str(i) for i, record in enumerate(complete['records']) if record['native_qualified']}
            W.require(set(means.files) == expected, 'Keep every original qualified full-context mean.')
            for ordinal, (history, record) in enumerate(zip(plan['histories'], complete['records'], strict=True)):
                seed = seed_base+ordinal; receipt_path = output/'histories'/f'history-{ordinal}.json'
                if receipt_path.exists():
                    receipt = W.read(receipt_path)
                    W.require(receipt['bindings'] == basis and receipt['row']['history_id'] == history['history_id'] and
                        receipt['row']['ordinal'] == ordinal and receipt['row']['noise_seed'] == seed,
                        'Retained selection receipt changed its history, seed or declared inputs.')
                    if receipt['codes_binding'] is not None:
                        bridge.selection._bound(receipt['codes_binding'])
                    row = receipt['row']
                    counts = row['response']
                    expected_row = selection_row(history, record, draws_per_history=draws_per_history,
                        selected_count=counts['selected_count'], unknown_count=counts['unknown_count'], noise_seed=seed,
                        evaluated_draws=counts['evaluated_draws'])
                    W.require(all(row.get(name) == value for name, value in expected_row.items() if name != 'response') and
                        all(counts.get(name) == value for name, value in expected_row['response'].items()),
                        'Retained selection weights, allocations or counts changed.')
                else:
                    known = history['log_importance_weight_before_draw_average']
                    bound = history['log_unknown_importance_upper_bound_before_draw_average']
                    eligible = record['native_qualified'] and (known is not None or bound is not None)
                    trials = []; codes_binding = None; diagnostics = None; k = 0; u = 0
                    if eligible:
                        draw_path = output/'draws'/f'history-{ordinal}.npz'
                        if not draw_path.exists():
                            drawn = window.draw(means[str(ordinal)], count=draws_per_history, seed=seed, batch_size=batch_size)
                            drawn_codes = selector._checked_codes(drawn['codes'], batched=True)
                            W.require(len(drawn_codes) == draws_per_history, 'Keep the original per-history noise denominator.')
                            with draw_path.open('xb') as stream:
                                np.savez_compressed(stream, codes=np.asarray(drawn_codes, dtype='<i2', order='C'),
                                    noise_seed=np.asarray(seed, dtype=np.uint64), plan_sha256=np.asarray(basis['selection_plan_sha256']),
                                    sampler_diagnostics_json=np.asarray(json.dumps(drawn['sampler_diagnostics'], allow_nan=False)))
                        with np.load(draw_path, allow_pickle=False) as drawn:
                            W.require(int(drawn['noise_seed']) == seed and str(drawn['plan_sha256']) == basis['selection_plan_sha256'] and
                                len(drawn['codes']) == draws_per_history, 'Saved ADC draws belong to another history/run or count.')
                            generated = drawn['codes'].copy(); diagnostics = json.loads(str(drawn['sampler_diagnostics_json']))
                        codes_binding = bridge.binding(draw_path)
                        evaluated = selector.evaluate_draws(generated)['rows']
                        for trial_index, selection in enumerate(evaluated):
                            selected = anchor_event(selection, anchor); k += selected is True; u += selected is None
                            triggers = [{name: trigger[name] for name in ('trigger_id', 'trigger_start_index', 'trigger_time_ns',
                                'decision', 'reason', 'context_bounds')} | {
                                    'readout_sha256': bridge.storage.sha(bridge.storage.encoded(trigger['readout'])) if trigger['readout'] is not None else None,
                                    'card_sha256': bridge.storage.sha(bridge.storage.encoded(trigger['card'])) if trigger['card'] is not None else None}
                                for trigger in selection['triggers']]
                            trials.append({'trial_index': trial_index, 'selected_at_anchor': selected,
                                'activity_groups': selection['activity_groups'], 'triggers': triggers,
                                'unknown_reasons': selection['unknown_reasons'],
                                'adc_sha256': bridge.storage.sha(np.asarray(generated[trial_index], dtype='<i2', order='C'))})
                    elif known is not None or bound is not None or history['physical_unknown']:
                        u = draws_per_history
                    row = selection_row(history, record, draws_per_history=draws_per_history,
                        selected_count=k, unknown_count=u, noise_seed=seed,
                        evaluated_draws=draws_per_history if eligible else 0)
                    row['response']['sampler_diagnostics'] = diagnostics
                    receipt = {'kind': KIND+'_history', 'bindings': basis, 'row': row,
                        'codes_binding': codes_binding, 'trial_decisions': trials}
                    integral.write_new(receipt_path, receipt)
                rows.append(row); receipts.append(bridge.binding(receipt_path))
                W.write(progress_path, {'bindings': basis, 'history_receipts': receipts})
        result = {'kind': KIND, 'bindings': basis, 'status': 'completed_with_unknown_contributions' if any(row['has_unknown'] for row in rows)
            else 'completed_selection_mc_estimate', 'rows': rows, 'history_receipts': receipts,
            'selection_event': declaration['selection_event'], 'measurement_contract': prepared['measurement_contract'],
            'retained_full_numerator': bridge.binding(score_path), 'summary': _summary(plan, rows),
            'native_started': False, 'scope': SCOPE}
        integral.write_new(output/'selection-mass.json', result)
        return result
    except BaseException as error:
        with (output/'selection-failures.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'type': type(error).__name__, 'error': str(error), 'completed_histories': len(rows)})+'\n')
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True); parser.add_argument('--full-output', type=Path, required=True)
    parser.add_argument('--archive', type=Path, required=True); parser.add_argument('--draws-per-history', type=int, required=True)
    parser.add_argument('--seed-base', type=int, required=True); parser.add_argument('--batch-size', type=int, default=32)
    args = parser.parse_args()
    result = run(args.output, args.full_output, args.archive, draws_per_history=args.draws_per_history,
                 seed_base=args.seed_base, batch_size=args.batch_size)
    print(json.dumps({'status': result['status'], 'rows': len(result['rows']),
        'artifact': bridge.binding(args.output/'selection-mass.json'),
        'log_known_mc_selection_mass': result['summary']['log_known_mc_selection_mass'],
        'unknown_rows': result['summary']['unknown_rows'], 'native_started': False}, allow_nan=False))


if __name__ == '__main__':
    main()
