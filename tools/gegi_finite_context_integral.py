"""Replace unavailable observed-code numerator terms using saved finite controls.

The original physical prefix, weights, N and all-pre-code target remain intact.
Completed finite controls authenticate the native window and its actual mean;
their noise frequencies never enter this observed-code numerator. No old output,
native response, selection result or source likelihood ratio is produced here.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import platform

import numpy as np
import scipy

import gegi_candidate_latent_integral as integral
from gegi_conditional_adc_context import ConditionalContext
import gegi_finite_context_control as control
import gegi_finite_context_selection as selection
import gegi_full_context_integral as full
import gegi_physical_history_native as bridge
import scenario_workflow as W

KIND = 'gegi_finite_context_latent_integral_v1'
RESPONSE_KIND = 'gegi_conditional_two_pole_adc_context_v1'
SCOPE = ('Replacement observed-code numerator for the same original physical prefix and all-pre-code target, '
         'using authentic saved finite-window means. Keep original global native failures, weights, allocations '
         'and N. Conditional noise-selection frequencies do not weight this numerator. Do not pool with its '
         'own base. This supplies neither a calibrated source likelihood ratio nor a convergence claim.')


def finite_score_row(base_row, history, raw_native, proof, response):
    """Apply actual P(post codes|all pre codes,h), retaining global failure."""
    W.require(raw_native['native_qualified'] is False and base_row['status'] == 'unknown_native' and
              base_row['response'] is None and base_row['native_status'] == raw_native['status'] and
              all(base_row[name] == history[name] == raw_native[name] for name in ('history_id', 'ordinal')) and
              proof['kind'] == 'gegi_native_finite_context_v1' and proof['finite_window_qualified'] is True and
              proof['terminal_contacts_complete'] is False and proof['native_global_qualification_changed'] is False and
              proof['raw_native_status'] == raw_native.get('native_status', raw_native['status']),
              'Replace only the identical unavailable original native row with its separate authentic finite window.')
    known = history['log_importance_weight_before_draw_average']
    bound = history['log_unknown_importance_upper_bound_before_draw_average']; unknown = history['physical_unknown']
    W.require(type(unknown) is bool and all(value is None or math.isfinite(value) for value in (known, bound)) and
              (unknown or bound is None) and response['kind'] == RESPONSE_KIND,
              'Keep original finite physical weights and the full all-pre-code likelihood response.')
    row = deepcopy(base_row); upper = []
    row.update(original_native_qualified=False, raw_native_status=proof['raw_native_status'],
        finite_window_qualified=True, window_proof=deepcopy(proof), response=deepcopy(response),
        log_known_numerator_term_before_draw_average=None, has_unknown=unknown,
        unknown_bound_unavailable=unknown and bound is None)
    if response['status'] == 'completed':
        logp = response['log_probability']
        W.require(type(logp) in (int, float) and math.isfinite(logp) and logp <= 0.,
                  'Completed conditional ADC probability must have a finite nonpositive logarithm.')
        if known is not None:
            row['log_known_numerator_term_before_draw_average'] = known+logp
        if bound is not None:
            upper.append(bound+logp)
        row['status'] = 'known_response_with_physical_unknown' if unknown else 'computed_finite_window_response'
    else:
        W.require(response['status'] == 'unknown_quadrature', 'Keep an explicit completed or unknown-quadrature response.')
        if known is not None:
            upper.append(known); row['has_unknown'] = True
        if bound is not None:
            upper.append(bound)
        row['status'] = 'unknown_quadrature'
    row['log_unknown_numerator_upper_term_before_draw_average'] = integral._logsum(upper)
    return row


def _checked_base(full_output):
    full_output, prepared, prefix, plan, native = full.checked(full_output)
    original = W.read(full_output/'score.json')
    basis = {'prepared_sha256': W.sha(full_output/'prepared.json'), 'measurement_kind': full.MEASUREMENT_KIND,
             'source_sha256': prepared['source_sha256']}
    W.require(original['kind'] == full.KIND and original['bindings'] == basis and original['native_started'] is False and
              original['measurement_contract'] == prepared['measurement_contract'] and
              len(original['rows']) == len(plan['histories']) and original['source_mm'] == plan['source_mm'] and
              original['source_choice'] == plan['source_choice'],
              'Reuse a completed original full-context numerator with the identical target, source and census.')
    full._checked_rows(original['rows'], plan, native)
    W.require(original['summary'] == integral.summarize_rows(plan, original['rows']) and
              original['status'] == ('completed_with_unknown_contributions' if any(row['has_unknown'] for row in original['rows'])
                                     else 'completed_known_conditional_numerator'),
              'Original completed numerator summary or status changed.')
    return full_output, prepared, prefix, plan, native, original


def _checked_controls(paths, full_output, prefix, plan):
    entries = []
    for path in paths:
        path, declaration, state, _, _ = control._prepared(path)
        W.require(state[2] == full_output and state[4] == prefix and state[5] == plan,
                  'Finite control belongs to a different original prefix or full-context measurement.')
        _, record = selection._checked_control(path, *state)
        ordinal = declaration['ordinal']
        W.require(ordinal not in {entry['declaration']['ordinal'] for entry in entries},
                  'Replace each original numerator ordinal at most once.')
        entries.append({'path': path, 'declaration': declaration, 'record': record})
    return sorted(entries, key=lambda entry: entry['declaration']['ordinal'])


def score(output, full_output, controls):
    """Score only new finite rows; reuse completed rows without rescoring."""
    output = Path(output).resolve(); paths = [Path(path).resolve() for path in controls]
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local' and
              bool(paths) and len(set(paths)) == len(paths), 'Use a new local output and unique completed finite controls.')
    full_output, prepared, prefix, plan, native, original = _checked_base(full_output)
    entries = _checked_controls(paths, full_output, prefix, plan)
    W.require(all(output != path and not output.is_relative_to(path) and not path.is_relative_to(output)
                  for path in (full_output, prefix, *paths)), 'Keep the replacement numerator separate from original data and controls.')
    inputs = [bridge.binding(full_output/name) for name in ('prepared.json', 'score.json', 'observed-context.npz')]
    inputs += [bridge.binding(prefix/name) for name in ('plan.json', 'native-complete.json')]
    sources = dict(prepared['source_sha256']); bindings = []
    for entry in entries:
        declaration, record = entry['declaration'], entry['record']
        sources.update(declaration['source_sha256'])
        bindings.append({'ordinal': declaration['ordinal'], 'history_id': declaration['history_id'],
            'control_plan': record['control_plan'], 'control_complete': record['control_complete'],
            'finite_proof': declaration['finite_proof'], 'signal_mean': declaration['signal_mean'],
            'window_proof': declaration['window_proof'], 'raw_native_record': record['raw_native_record'],
            'original_numerator_row_sha256': selection._object_sha(original['rows'][declaration['ordinal']])})
    for path in (Path(__file__), Path(control.__file__), Path(selection.__file__)):
        sources[path.resolve().relative_to(W.ROOT).as_posix()] = W.sha(path)
    declaration = {'kind': KIND, 'full_output_ref': full_output.relative_to(W.ROOT).as_posix(),
        'input_bindings': inputs, 'control_bindings': bindings, 'source_sha256': sources,
        'measurement_contract': prepared['measurement_contract'], 'same_original_physical_prefix': True, 'scope': SCOPE}
    plan_path = output/'finite-integral-plan.json'; progress_path = output/'score-progress.json'; result_path = output/'finite-score.json'
    W.require(not result_path.exists() or plan_path.exists() and progress_path.exists(),
              'Completed finite numerator requires its original declaration and saved progress.')
    output.mkdir(parents=True, exist_ok=True)
    if plan_path.exists():
        W.require(W.read(plan_path) == declaration, 'Finite numerator resume changed its target, base, controls or producer bindings.')
    else:
        integral.write_new(plan_path, declaration)
    basis = {'finite_integral_plan_sha256': W.sha(plan_path)}
    progress = W.read(progress_path) if progress_path.exists() else {'bindings': basis, 'replacement_rows': [],
                                                                  'rows_sha256': selection._object_sha([])}
    replacement_rows = progress['replacement_rows']
    W.require(progress['bindings'] == basis and progress['rows_sha256'] == selection._object_sha(replacement_rows) and
              len(replacement_rows) <= len(entries), 'Saved numerator progress changed its bindings, rows or census.')
    for row, entry in zip(replacement_rows, entries):
        declared = entry['declaration']; ordinal = declared['ordinal']; response = row['response']
        W.require(response['conditioning'] == declared['conditional_context'] and row == finite_score_row(
            original['rows'][ordinal], plan['histories'][ordinal], native['records'][ordinal], declared['window_proof'], response),
            'Saved finite numerator row changed original identity, weight, support, conditioning or likelihood algebra.')
    if result_path.exists():
        W.require(len(replacement_rows) == len(entries), 'Completed finite numerator lost a replacement row.')
    window = None
    for entry in entries[len(replacement_rows):]:
        if window is None:
            with np.load(full_output/'observed-context.npz', allow_pickle=False) as observed:
                W.require(observed['times_ns'].tolist() == prepared['sample_time_from_trigger_ns'] and
                          list(observed['codes'].shape) == prepared['measurement_contract']['full_shape'],
                          'Keep the original full-context clock and code shape.')
                window = ConditionalContext(observed['codes'], observed['times_ns'], onset_support_ns=prepared['onset_support_ns'])
            W.require(window.pre.tolist() == prepared['measurement_contract']['pre_signal_indices'],
                      'Condition the numerator on every original strictly pre-signal code.')
        declared = entry['declaration']; ordinal = declared['ordinal']
        W.require(window.contract == declared['conditional_context'], 'The numerator and saved finite control condition on different codes or state measures.')
        with np.load(bridge.selection._bound(declared['signal_mean']), allow_pickle=False) as saved:
            response = window.log_likelihood(saved['signal_mean_V'])
        W.require(response['conditioning'] == declared['conditional_context'], 'Likelihood response changed its original all-pre conditioning.')
        replacement_rows.append(finite_score_row(original['rows'][ordinal], plan['histories'][ordinal], native['records'][ordinal],
                                                declared['window_proof'], response))
        W.write(progress_path, {'bindings': basis, 'replacement_rows': replacement_rows,
                                'rows_sha256': selection._object_sha(replacement_rows)})
    rows = list(original['rows'])
    for row in replacement_rows:
        rows[row['ordinal']] = row
    result = {'kind': KIND, 'bindings': basis, 'status': 'completed_with_unknown_contributions' if any(row['has_unknown'] for row in rows)
        else 'completed_known_conditional_numerator', 'base_numerator': bridge.binding(full_output/'score.json'),
        'measurement_contract': prepared['measurement_contract'], 'control_bindings': bindings,
        'replacement_records': bindings, 'rows': rows, 'summary': integral.summarize_rows(plan, rows),
        'source_mm': plan['source_mm'], 'source_choice': plan['source_choice'], 'same_original_physical_prefix': True,
        'native_started': False, 'transport_started': False, 'noise_drawn': False, 'old_numerator_modified': False, 'scope': SCOPE}
    if result_path.exists():
        saved = W.read(result_path)
        W.require(all(saved.get(name) == value for name, value in result.items()) and
                  all(isinstance(saved['runtime'].get(name), str) and saved['runtime'][name] for name in ('python', 'numpy', 'scipy')),
                  'Completed finite numerator changed its bound rows, summary or provenance.')
        return saved
    full._check_bindings(inputs, sources)
    result['runtime'] = {'python': platform.python_version(), 'numpy': np.__version__, 'scipy': scipy.__version__}
    integral.write_new(result_path, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True); parser.add_argument('--full-output', type=Path, required=True)
    parser.add_argument('--control', type=Path, action='append', required=True)
    args = parser.parse_args(); result = score(args.output, args.full_output, args.control)
    print(json.dumps({'artifact': bridge.binding(args.output/'finite-score.json'), 'status': result['status'],
        'replaced_ordinals': [row['ordinal'] for row in result['replacement_records']],
        'log_known_mc_numerator': result['summary']['log_known_mc_numerator'], 'unknown_rows': result['summary']['unknown_rows'],
        'native_started': False, 'noise_drawn': False}, allow_nan=False))


if __name__ == '__main__':
    main()
