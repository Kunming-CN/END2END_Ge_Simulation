"""Augment one completed anchor-selection prefix with saved finite-window controls.

This is a replacement aggregate for the same physical draws, not an independent
batch to pool with its base. Original global native qualification stays intact.
No native worker, likelihood scoring, noise sampling or old-output write runs.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import numpy as np

import gegi_candidate_latent_integral as integral
import gegi_full_context_integral as full
import gegi_full_context_selection_mass as selection
import gegi_physical_history_native as bridge
import scenario_workflow as W

KIND = 'gegi_finite_context_anchor_selection_mass_v1'
CONTROL_KIND = 'gegi_single_history_finite_context_selection_control_v1'
PROOF_KIND = 'gegi_finite_context_native_proof_v1'
SCOPE = ('Replacement aggregate of one original physical prefix using independently saved finite-window '
         'controls at the identical original anchor and all-pre-code target. Original weights, allocations, '
         'physical N and global native flags remain unchanged. K/M and U/M are finite Monte Carlo frequencies; '
         'zero frequency is not a true-zero probability, confidence bound or convergence claim. '
         'Do not pool this aggregate with its base. The retained observed-code numerator is unchanged; '
         'no source likelihood ratio is supplied.')


def _object_sha(value):
    return bridge.storage.sha(bridge.storage.encoded(value))


def _array_sha(value, dtype):
    return bridge.storage.sha(np.asarray(value, dtype=dtype, order='C').tobytes())


def _support_fields(proof):
    return {name: value for name, value in proof.items() if name != 'signal_mean_sha256'}


def finite_response_row(base_row, history, raw_native, proof, *, draws_per_history,
                        selected_count, unknown_count, noise_seed):
    """Apply saved K/M and U/M without fabricating global native qualification."""
    m, k, u = draws_per_history, selected_count, unknown_count
    W.require(type(m) is int and m > 0 and all(type(n) is int and n >= 0 for n in (k, u)) and
              k+u <= m and type(noise_seed) is int and 0 <= noise_seed < 2**64,
              'Keep positive noise M, complete K/U counts and the declared uint64 seed.')
    raw_status = raw_native.get('native_status', raw_native['status'])
    W.require(raw_native['native_qualified'] is False and
              proof['kind'] == 'gegi_native_finite_context_v1' and
              proof['finite_window_qualified'] is True and proof['terminal_contacts_complete'] is False and
              proof['native_global_qualification_changed'] is False and proof['raw_native_status'] == raw_status,
              'A finite response requires a separate proven window and the unchanged false global native flag.')
    W.require(base_row['status'] == 'unknown_native' and base_row['response']['evaluated_draws'] == 0 and
              base_row['response']['selected_count'] == 0 and base_row['response']['declared_draws'] == m and
              base_row['native_status'] == raw_native['status'] and
              all(base_row[name] == history[name] == raw_native[name] for name in ('history_id', 'ordinal')),
              'Replace only the same previously undrawn raw-native-unqualified history.')
    known = history['log_importance_weight_before_draw_average']
    bound = history['log_unknown_importance_upper_bound_before_draw_average']
    physical_unknown = history['physical_unknown']
    W.require(type(physical_unknown) is bool and
              all(value is None or math.isfinite(value) for value in (known, bound)) and
              (physical_unknown or bound is None) and (known is not None or bound is not None or physical_unknown),
              'Keep finite original target/q weights and explicit physical unknown support.')
    upper = []
    if known is not None and u:
        upper.append(known+math.log(u)-math.log(m))
    if bound is not None and k+u:
        upper.append(bound+math.log(k+u)-math.log(m))
    row = deepcopy(base_row)
    row.update(original_native_qualified=False, raw_native_status=raw_status, finite_window_qualified=True,
        log_known_numerator_term_before_draw_average=known+math.log(k)-math.log(m) if known is not None and k else None,
        log_unknown_numerator_upper_term_before_draw_average=integral._logsum(upper),
        has_unknown=bool(physical_unknown or known is not None and u),
        unknown_bound_unavailable=physical_unknown and bound is None,
        status='computed_finite_window_selection_frequency', noise_seed=noise_seed,
        response={'kind': KIND+'_frequency', 'declared_draws': m, 'evaluated_draws': m,
            'selected_count': k, 'unknown_count': u, 'rejected_count': m-k-u, 'not_sampled_count': 0,
            'selected_frequency': k/m, 'unknown_frequency': u/m, 'upper_selected_frequency': (k+u)/m,
            'original_native_qualified': False, 'raw_native_status': raw_status,
            'finite_window_qualified': True, 'window_proof': deepcopy(proof),
            'scope': 'Saved finite noise frequencies at the fixed anchor; K=0 does not establish a true zero probability.'})
    return row


def _checked_base(base_selection):
    base, declaration, full_output, prepared, prefix, plan, native = selection.checked(base_selection)
    result = W.read(base/'selection-mass.json'); progress = W.read(base/'selection-progress.json')
    basis = {'selection_plan_sha256': W.sha(base/'selection-plan.json')}
    W.require(result['kind'] == selection.KIND and result['bindings'] == progress['bindings'] == basis and
              result['selection_event'] == declaration['selection_event'] and
              result['measurement_contract'] == prepared['measurement_contract'] and
              result['retained_full_numerator'] == bridge.binding(full_output/'score.json') and
              result['history_receipts'] == progress['history_receipts'] and
              len(result['history_receipts']) == len(result['rows']) == len(plan['histories']) and
              result['native_started'] is False and result['status'] ==
              ('completed_with_unknown_contributions' if any(row['has_unknown'] for row in result['rows'])
               else 'completed_selection_mc_estimate'),
              'Reuse a complete hash-bound base selection with the original target, numerator and census.')
    for ordinal, (row, item) in enumerate(zip(result['rows'], result['history_receipts'], strict=True)):
        path = bridge.selection._bound(item)
        W.require(path == base/'histories'/f'history-{ordinal}.json', 'Base receipt changed its original ordinal.')
        receipt = W.read(path)
        W.require(receipt['kind'] == selection.KIND+'_history' and receipt['bindings'] == basis and receipt['row'] == row,
                  'Completed base rows must equal every original hash-bound receipt.')
        if receipt['codes_binding'] is not None:
            bridge.selection._bound(receipt['codes_binding'])
        counts = row['response']
        expected = selection.selection_row(plan['histories'][ordinal], native['records'][ordinal],
            draws_per_history=declaration['draws_per_history'], selected_count=counts['selected_count'],
            unknown_count=counts['unknown_count'], noise_seed=declaration['seed_base']+ordinal,
            evaluated_draws=counts['evaluated_draws'])
        W.require(all(row.get(name) == value for name, value in expected.items() if name != 'response') and
                  all(counts.get(name) == value for name, value in expected['response'].items()),
                  'Base weights, allocations, original seeds or frequency counts changed.')
    W.require(result['summary'] == selection._summary(plan, result['rows']), 'Completed base selection summary changed.')
    return base, declaration, full_output, prepared, prefix, plan, native, result


def _contains_bindings(declaration, paths):
    W.require(all(bridge.binding(path) in declaration['input_bindings'] for path in paths),
              'Finite control must bind the same original native, input and observation artifacts.')


def _checked_proof(declaration, prefix, full_output, history, raw_native, observed, times):
    """Authenticate the saved proof chain and mean; do not repeat its physics."""
    if 'finite_proof' in declaration:
        return _checked_generated_proof(declaration, prefix, full_output, history, raw_native, observed, times)
    receipts = [item for item in declaration['input_bindings'] if
                Path(item['ref']).name == 'finite-context-support-corrected.json']
    W.require(len(receipts) == 1, 'Bind one corrected finite-window support receipt.')
    corrected = W.read(bridge.selection._bound(receipts[0]))
    proof = declaration['window_proof']
    W.require(corrected['kind'] == 'gegi_saved_finite_context_corrected_support_v1' and
              corrected[f"ordinal{history['ordinal']}"] == proof and corrected['original_native_qualified'] is False and
              corrected['helper'] == bridge.binding(W.ROOT/'tools/gegi_native_finite_context.py') and
              declaration['source_sha256'].get(corrected['helper']['ref']) == corrected['helper']['sha256'],
              'Finite proof must retain its original ordinal and exact helper source hash.')
    diagnostic = W.read(bridge.selection._bound(corrected['original_diagnostic']))
    _contains_bindings(declaration, [bridge.selection._bound(corrected[name]) for name in
                                   ('original_diagnostic', 'original_mean')])
    W.require(all(diagnostic['input_sha256'][name] == W.sha(prefix/name) for name in
                  ('plan.json', 'native-request.json', 'native-ready.json', 'native.sqlite', 'native-complete.json')) and
              diagnostic['original_global_native_qualification'] is False and
              diagnostic['original_native_status'] == declaration['raw_native_status'] and
              diagnostic['onset_ns'] == history['onset_ns'] and diagnostic['sample_time_from_trigger_ns'] == times.tolist(),
              'Finite proof belongs to different original native inputs, history onset or observation times.')
    request = W.read(prefix/'native-request.json')
    full._check_bindings([], proof['exporter_sha256'])
    W.require(all(request['source_sha256'].get(ref) == digest for ref, digest in proof['exporter_sha256'].items()) and
              raw_native['input_sha256'] == _object_sha(bridge.injection_group(history, history['ordinal'])),
              'Finite proof must retain the authentic native request and original injected history.')
    with np.load(bridge.selection._bound(corrected['original_mean']), allow_pickle=False) as saved:
        mean = saved['signal_mean_V']
        W.require(np.array_equal(saved['sample_time_from_trigger_ns'], times) and
                  np.array_equal(saved['relative_times_ns'], times-history['onset_ns']) and
                  mean.shape == observed.shape and np.isfinite(mean).all() and
                  np.all(mean[:, declaration['measurement_contract']['pre_signal_indices']] == 0.) and
                  _array_sha(mean, '<f8') == proof['signal_mean_sha256'] == declaration['mean_sha256'],
                  'Finite response mean changed its identity, time alignment, pre-signal zeros or values.')
    W.require(proof['shape'] == list(observed.shape) and
              proof['required_native_time_ns'] == float(max(times-history['onset_ns'])) and
              proof['required_right_knot_ns'] <= proof['conservative_real_support_end_ns'],
              'Saved finite qualification does not cover this exact measurement window.')
    return receipts[0]


def _checked_generated_proof(declaration, prefix, full_output, history, raw_native, observed, times):
    receipt = W.read(bridge.selection._bound(declaration['finite_proof']))
    full._check_bindings(receipt['input_bindings'], receipt['source_sha256'])
    paths = [prefix/name for name in ('plan.json', 'native-complete.json', 'native-request.json',
                                     'native-ready.json', 'native.sqlite')]
    paths += [full_output/'prepared.json', full_output/'observed-context.npz']
    _contains_bindings(receipt, paths)
    _contains_bindings(declaration, paths+[bridge.selection._bound(declaration['finite_proof']),
                                         bridge.selection._bound(declaration['signal_mean'])])
    proof = declaration['window_proof']
    if receipt.get('extended_native') is not None:
        extension = receipt['extended_native']
        directory = bridge.selection._bound(extension['complete']).parent
        _, done, bindings = _checked_extended_native(directory, prefix, full_output, history, raw_native)
        W.require(extension == bindings and _support_fields(proof) == _support_fields(done['control_finite_proof']) and
                  receipt['original_extension_signal_mean_sha256'] == done['control_finite_proof']['signal_mean_sha256'] and
                  declaration.get('extended_native_ref') == directory.relative_to(W.ROOT).as_posix(),
                  'Finite proof changed its separately retained extended-native control.')
        _contains_bindings(receipt, [bridge.selection._bound(bindings[key]) for key in
                                    ('complete', 'plan', 'request', 'ready', 'store', 'input_group', 'mean')])
    imported_mean = None
    if receipt.get('saved_finite_window_input') is not None:
        import gegi_saved_finite_window_native as saved_native
        item = receipt['saved_finite_window_input']; loaded = saved_native.load_input(item, history['ordinal'])
        document = W.read(bridge.selection._bound(item)); row = loaded['row']
        W.require(declaration.get('saved_finite_window_input') == item and
                  receipt.get('native_mean_recomputed') is False and declaration.get('native_mean_recomputed') is False and
                  loaded['original_prepared'] == bridge.binding(full_output/'prepared.json') and
                  loaded['measurement_contract'] == declaration['measurement_contract'] and
                  np.array_equal(loaded['sample_time_from_trigger_ns'], times) and
                  row['original_physical_history'] == history and row['original_native_record'] == raw_native and
                  row['finite_window_qualified'] is True and row['window_proof'] == proof and
                  loaded['signal_mean_V'] is not None and
                  receipt['source_sha256'].get('tools/gegi_saved_finite_window_native.py') ==
                  W.sha(W.ROOT/'tools/gegi_saved_finite_window_native.py'),
                  'The imported mean must retain its original saved finite proof, global flags and exact target.')
        _contains_bindings(receipt, [bridge.selection._bound(item), bridge.selection._bound(document['signal_means'])])
        imported_mean = loaded['signal_mean_V']
    W.require(receipt['kind'] == PROOF_KIND and receipt['ordinal'] == history['ordinal'] and
              receipt['history_id'] == history['history_id'] and
              receipt['original_physical_history_sha256'] == _object_sha(history) and
              receipt['raw_native_record'] == raw_native and receipt['original_native_qualified'] is False and
              receipt['native_input_sha256'] == raw_native['input_sha256'] ==
              _object_sha(bridge.injection_group(history, history['ordinal'])) and
              receipt['source_sha256'] == declaration['source_sha256'] and
              receipt['helper'] == bridge.binding(W.ROOT/'tools/gegi_native_finite_context.py') and
              receipt['source_sha256'].get(receipt['helper']['ref']) == receipt['helper']['sha256'] and
              receipt['source_sha256'].get('tools/gegi_finite_context_control.py') ==
              W.sha(W.ROOT/'tools/gegi_finite_context_control.py') and
              receipt['window_proof'] == proof and receipt['onset_ns'] == history['onset_ns'] and
              receipt['sample_time_from_trigger_ns'] == times.tolist() and
              all(isinstance(receipt['runtime'].get(name), str) and receipt['runtime'][name] for name in ('python', 'numpy')) and
              receipt['signal_mean'] == declaration['signal_mean'],
              'Finite proof changed its original native input, history, source, mean or measurement identity.')
    full._check_bindings([], proof['exporter_sha256'])
    request = W.read(prefix/'native-request.json')
    W.require(all(request['source_sha256'].get(ref) == digest for ref, digest in proof['exporter_sha256'].items()),
              'Finite proof changed its pinned native exporter request.')
    with np.load(bridge.selection._bound(receipt['signal_mean']), allow_pickle=False) as saved:
        mean = saved['signal_mean_V']
        W.require(imported_mean is None or np.array_equal(mean, imported_mean),
                  'A copied control mean must preserve every byte-valued saved finite sample.')
        W.require(np.array_equal(saved['sample_time_from_trigger_ns'], times) and
                  np.array_equal(saved['relative_times_ns'], times-history['onset_ns']) and
                  mean.shape == observed.shape and np.isfinite(mean).all() and
                  np.all(mean[:, declaration['measurement_contract']['pre_signal_indices']] == 0.) and
                  _array_sha(mean, '<f8') == proof['signal_mean_sha256'] == declaration['mean_sha256'],
                  'Finite response mean changed its time alignment, pre-signal zeros or values.')
    W.require(proof['shape'] == list(observed.shape) and proof['finite_window_qualified'] is True and
              proof['terminal_contacts_complete'] is False and proof['native_global_qualification_changed'] is False and
              proof['raw_native_status'] == raw_native.get('native_status', raw_native['status']) and
              proof['required_native_time_ns'] == float(max(times-history['onset_ns'])) and
              proof['required_right_knot_ns'] <= proof['conservative_real_support_end_ns'],
              'Saved finite qualification does not cover this original measurement window.')
    return declaration['finite_proof']


def _checked_extended_native(directory, prefix, full_output, history, raw_native):
    """Authenticate the one-history drift-cap extension, without native replay."""
    directory = Path(directory).resolve()
    W.require(directory.is_relative_to(W.ROOT/'.local'), 'Keep the separate extended-native control project-local.')
    done = W.read(directory/'COMPLETE.json'); plan = W.read(directory/'plan.json')
    full._check_bindings(done['input_bindings'], {plan['producer']['ref']: plan['producer']['sha256']})
    _contains_bindings(done, [prefix/name for name in ('plan.json', 'native-request.json', 'native-ready.json',
                                                    'native-complete.json', 'native.sqlite')]+[full_output/'observed-context.npz'])
    W.require(done['kind'] == 'gegi_single_history_extended_native_control_v1' and done['status'] == 'completed_control' and
              plan['kind'] == 'gegi_single_history_extended_native_control_plan_v1' and
              done['declaration'] == bridge.binding(directory/'plan.json') and
              done['input_bindings'] == plan['input_bindings'] and plan['original_physical_history'] == history and
              done['ordinal'] == plan['ordinal'] == history['ordinal'] and
              done['history_id'] == plan['history_id'] == history['history_id'] and
              done['input_sha256'] == plan['input_sha256'] == raw_native['input_sha256'] and
              W.read(directory/'input-group.json') == bridge.injection_group(history, history['ordinal']) and
              done['original_native_qualified'] is False and done['original_bindings_unchanged'] is True and
              done['accepted_for_finite_use'] is True and done['common_prefix_equal'] is True and
              done['native_groups'] == plan['native_groups'] == 1 and plan['new_physical_histories'] == 0 and
              done['new_field_solve'] is False and done['new_transport_calls'] == 0 and
              done['original_native_status'] == done['control_native_status'] == 'step_limit',
              'Extended native control changed its original history, inputs or separate single-response scope.')
    for key, filename in (('native_request', 'native-request.json'), ('native_ready', 'native-ready.json'), ('native_store', 'native.sqlite')):
        W.require(done[key] == bridge.binding(directory/filename), 'Extended native artifact binding changed: '+key)
    original_request = W.read(prefix/'native-request.json'); request = W.read(directory/'native-request.json')
    expected = deepcopy(original_request); original_cap = original_request['numerics']['drift_cap_ns']
    control_cap = request['numerics']['drift_cap_ns']; expected['numerics']['drift_cap_ns'] = control_cap
    W.require(type(control_cap) in (int, float) and math.isfinite(control_cap) and control_cap > original_cap and request == expected and
              done['only_request_change'] == plan['only_request_change'] ==
              {'numerics.drift_cap_ns': {'original': original_cap, 'control': control_cap}},
              'Only an explicitly increased drift cap may differ in the extended native request.')
    original_ready = W.read(prefix/'native-ready.json'); ready = W.read(directory/'native-ready.json')
    original_fields = {key: value for key, value in original_ready['fields'].items() if key != 'load_or_solve_seconds'}
    fields = {key: value for key, value in ready['fields'].items() if key != 'load_or_solve_seconds'}
    W.require(ready['new_field_solve'] is False and ready['request_sha256'] == W.sha(directory/'native-request.json') and
              fields == original_fields and fields['solve_seconds'] == 0. and
              all(ready[key] == original_ready[key] for key in ('channels', 'field_cache_sha256',
                  'model_sha256', 'profile_sha256', 'source_code_sha256', 'source_sha256')) and
              done['common_prefix_end_ns'] == plan['common_prefix_end_ns'] ==
              done['original_finite_proof']['conservative_real_support_end_ns'],
              'Extended native fields, exporter, channels or original proven prefix changed.')
    records = done['common_prefix_channels']
    W.require([row['contact_id'] for row in records] == list(bridge.digital.CONTACT_IDS) and
              all(row['time_bytes_equal'] is True and row['charge_bytes_equal'] is True and
                  row['max_abs_charge_difference_keV'] == 0. and row['samples'] > 1 for row in records),
              'Keep all34 independently compared exact common native prefixes.')
    with np.load(full_output/'observed-context.npz', allow_pickle=False) as observed:
        times = observed['times_ns'].copy()
    with np.load(directory/'finite-mean.npz', allow_pickle=False) as saved:
        W.require(np.array_equal(saved['sample_time_from_trigger_ns'], times) and
                  np.array_equal(saved['relative_times_ns'], times-history['onset_ns']) and
                  list(saved['signal_mean_V'].shape) == done['control_finite_proof']['shape'] and
                  np.isfinite(saved['signal_mean_V']).all() and
                  _array_sha(saved['signal_mean_V'], '<f8') == done['control_finite_proof']['signal_mean_sha256'],
                  'Original extended-native mean changed its separately recorded hash or time alignment.')
    bindings = {'complete': bridge.binding(directory/'COMPLETE.json'), 'plan': done['declaration'],
        'request': done['native_request'], 'ready': done['native_ready'], 'store': done['native_store'],
        'mean': bridge.binding(directory/'finite-mean.npz'),
        'input_group': bridge.binding(directory/'input-group.json'), 'common_prefix_end_ns': done['common_prefix_end_ns'],
        'common_prefix_channels': records}
    return request, done, bindings


def _checked_control(control, base_selection, declaration, full_output, prepared, prefix, plan, native, base_result):
    control = Path(control).resolve(); declared = W.read(control/'control-plan.json'); done = W.read(control/'COMPLETE.json')
    W.require(control.is_relative_to(W.ROOT/'.local'), 'Use a saved project-local finite-window control.')
    full._check_bindings(declared['input_bindings'], declared['source_sha256'])
    ordinal = declared['ordinal']
    W.require(type(ordinal) is int and 0 <= ordinal < len(plan['histories']), 'Control ordinal is outside the original census.')
    history = plan['histories'][ordinal]; raw = native['records'][ordinal]
    _contains_bindings(declared, [base_selection/'selection-mass.json', prefix/'plan.json', prefix/'native-complete.json',
        prefix/'native.sqlite', prefix/'native-request.json', prefix/'native-ready.json',
        full_output/'prepared.json', full_output/'observed-context.npz'])
    _contains_bindings(declared, [W.safe_path(W.ROOT, item['ref']) for item in prepared['input_bindings']])
    stratum = next(item for item in plan['strata'] if item['stratum_id'] == history['stratum_id'])
    W.require(declared['kind'] == done['kind'] == CONTROL_KIND and
              done['status'] == 'completed_separate_finite_window_control' and
              declared['original_physical_history'] == history and declared['history_id'] == history['history_id'] and
              declared['physical_denominator_N'] == stratum['proposal_count'] and
              declared['draws_per_history'] == declaration['draws_per_history'] and
              declared['original_trigger_id'] == prepared['original_trigger_id'] and
              declared['measurement_contract'] == prepared['measurement_contract'] and
              declared['fixed_anchor_sample_index'] == declaration['selection_event']['anchor_index'] and
              done['declaration'] == bridge.binding(control/'control-plan.json') and
              done['draws'] == bridge.binding(control/'conditional-adc-draws.npz') and
              done['source_sha256'] == declared['source_sha256'] and
              all(declared['source_sha256'].get(ref) == digest for ref, digest in declaration['source_sha256'].items()),
              'Completed finite control changed its original history, physical N, noise M, anchor, target or bindings.')
    for name in ('original_native_qualified', 'finite_window_qualified', 'raw_native_status',
                 'fixed_anchor_sample_index', 'noise_seed', 'window_proof'):
        W.require(done[name] == declared[name], 'Completed finite control differs from its declaration: '+name)
    W.require(declared['original_native_qualified'] is False and declared['finite_window_qualified'] is True and
              done['original_bindings_unchanged'] is True,
              'Finite qualification must preserve the original false global native flag.')
    if 'finite_proof' in declared:
        proof_receipt = W.read(bridge.selection._bound(declared['finite_proof']))
        W.require(done['mean_runtime'] == proof_receipt['runtime'] and
                  all(isinstance(done['runtime'].get(name), str) and done['runtime'][name] for name in ('python', 'numpy')),
                  'New finite control must retain separate mean and noise runtime provenance.')
    with np.load(full_output/'observed-context.npz', allow_pickle=False) as saved:
        observed = saved['codes'].copy(); times = saved['times_ns'].copy()
    proof_binding = _checked_proof(declared, prefix, full_output, history, raw, observed, times)
    pre = prepared['measurement_contract']['pre_signal_indices']; context = declared['conditional_context']
    W.require(context['pre_signal_indices'] == pre and context['pre_signal_times_ns'] == times[pre].tolist() and
              context['onset_support_ns'] == prepared['onset_support_ns'], 'Finite control changed the all-pre conditioning target.')
    with np.load(control/'conditional-adc-draws.npz', allow_pickle=False) as saved:
        codes = saved['codes']; diagnostics = json.loads(str(saved['sampler_diagnostics_json']))
        W.require(int(saved['noise_seed']) == declared['noise_seed'] and
                  str(saved['control_plan_sha256']) == done['declaration']['sha256'] and
                  codes.shape == (declared['draws_per_history'], *observed.shape) and
                  np.issubdtype(codes.dtype, np.integer) and
                  np.all((codes >= bridge.digital._ADC_MIN) & (codes <= bridge.digital._ADC_MAX)) and
                  np.array_equal(codes[:, :, pre], np.broadcast_to(observed[:, pre], (len(codes), 34, len(pre)))) and
                  diagnostics == done['sampler_diagnostics'],
                  'Saved finite ADC draws changed their declaration, seed, count, shape, pre codes or diagnostics.')
        trials = done['trials']
        W.require(len(trials) == len(codes), 'Keep every saved finite-control trial, including nonanchor triggers.')
        for index, (trial, code) in enumerate(zip(trials, codes, strict=True)):
            W.require(trial['trial_index'] == index and trial['adc_sha256'] == _array_sha(code, '<i2') and
                      (type(trial['selected_at_anchor']) is bool or trial['selected_at_anchor'] is None) and
                      trial['selected_at_anchor'] is selection.anchor_event(trial, declared['fixed_anchor_sample_index']),
                      'Saved trial identity or fixed-anchor decision differs from its retained trigger ledger.')
    m = declared['draws_per_history']; k = sum(t['selected_at_anchor'] is True for t in trials)
    u = sum(t['selected_at_anchor'] is None for t in trials)
    W.require(done['response'] == {'K': k, 'U': u, 'M': m, 'rejected_at_anchor': m-k-u,
              'selected_frequency': k/m, 'unknown_frequency': u/m, 'upper_selected_frequency': (k+u)/m},
              'Finite control K/U/M must equal every retained fixed-anchor trial.')
    row = finite_response_row(base_result['rows'][ordinal], history, raw, declared['window_proof'],
        draws_per_history=m, selected_count=k, unknown_count=u, noise_seed=declared['noise_seed'])
    row['response']['sampler_diagnostics'] = diagnostics
    return row, {'ordinal': ordinal, 'history_id': history['history_id'], 'original_row_sha256': _object_sha(base_result['rows'][ordinal]),
        'raw_native_record': raw, 'original_native_qualified': False, 'finite_window_qualified': True,
        'window_proof': declared['window_proof'], 'proof_binding': proof_binding,
        'control_plan': done['declaration'], 'control_complete': bridge.binding(control/'COMPLETE.json'), 'draws': done['draws']}


def assemble(output, base_selection, controls):
    """Validate completed inputs and save a distinct same-prefix aggregate once."""
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local', 'Keep the new aggregate project-local.')
    base, declaration, full_output, prepared, prefix, plan, native, original = _checked_base(base_selection)
    controls = [Path(path).resolve() for path in controls]
    W.require(bool(controls) and len(set(controls)) == len(controls) and
              all(output != path and not output.is_relative_to(path) and not path.is_relative_to(output)
                  for path in (base, prefix, full_output, *controls)), 'Use a separate new aggregate and unique completed controls.')
    rows = list(original['rows']); replacements = []
    for path in controls:
        row, record = _checked_control(path, base, declaration, full_output, prepared, prefix, plan, native, original)
        W.require(record['ordinal'] not in {item['ordinal'] for item in replacements}, 'Do not replace an original ordinal twice.')
        rows[record['ordinal']] = row; replacements.append(record)
    replacements.sort(key=lambda item: item['ordinal'])
    inputs = [bridge.binding(base/name) for name in ('selection-plan.json', 'selection-progress.json', 'selection-mass.json')]
    inputs += [bridge.binding(prefix/name) for name in ('plan.json', 'native-complete.json')]
    control_bindings = [{key: item[key] for key in ('control_plan', 'control_complete', 'draws')} for item in replacements]
    sources = dict(declaration['source_sha256']); sources[Path(__file__).resolve().relative_to(W.ROOT).as_posix()] = W.sha(__file__)
    aggregate_plan = {'kind': KIND, 'input_bindings': inputs, 'control_bindings': control_bindings,
        'source_sha256': sources, 'base_selection_ref': base.relative_to(W.ROOT).as_posix(),
        'prefix_ref': prefix.relative_to(W.ROOT).as_posix(), 'selection_event': declaration['selection_event'],
        'measurement_contract': prepared['measurement_contract'], 'replaced_ordinals': [item['ordinal'] for item in replacements],
        'same_original_physical_prefix': True, 'scope': SCOPE}
    output.mkdir(parents=True, exist_ok=True)
    plan_path = output/'aggregate-plan.json'; result_path = output/'finite-selection-mass.json'
    W.require(not result_path.exists() or plan_path.exists(), 'Completed finite aggregate lost its original declaration.')
    if plan_path.exists():
        W.require(W.read(plan_path) == aggregate_plan, 'Aggregate resume changed the base, control, source or target bindings.')
    else:
        integral.write_new(plan_path, aggregate_plan)
    summary = selection._summary(plan, rows); summary['scope'] = SCOPE
    result = {'kind': KIND, 'bindings': {'aggregate_plan_sha256': W.sha(plan_path)},
        'status': 'completed_with_unknown_contributions' if any(row['has_unknown'] for row in rows) else 'completed_selection_mc_estimate',
        'base_selection': inputs[2], 'input_bindings': inputs, 'control_bindings': control_bindings,
        'replacement_records': replacements, 'rows': rows, 'summary': summary,
        'selection_event': declaration['selection_event'], 'measurement_contract': prepared['measurement_contract'],
        'retained_full_numerator': original['retained_full_numerator'], 'same_original_physical_prefix': True,
        'evaluated_noise_trials': sum(row['response']['evaluated_draws'] for row in rows),
        'original_requested_native_histories': sum(history['native_requestable'] for history in plan['histories']),
        'original_global_qualified_native_histories': sum(row['native_qualified'] for row in native['records']),
        'original_global_unqualified_requested_histories': sum(history['native_requestable'] and not record['native_qualified']
            for history, record in zip(plan['histories'], native['records'], strict=True)),
        'finite_response_supported_histories': sum(row['native_qualified'] for row in native['records'])+len(replacements),
        'native_started': False, 'transport_started': False, 'noise_drawn': False, 'old_aggregate_modified': False, 'scope': SCOPE}
    if result_path.exists():
        saved = W.read(result_path)
        W.require(saved == result, 'Completed finite aggregate changed its bound rows, controls or summary.')
        return saved
    integral.write_new(result_path, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--base-selection', type=Path, required=True)
    parser.add_argument('--control', type=Path, action='append', required=True)
    args = parser.parse_args(); result = assemble(args.output, args.base_selection, args.control)
    print(json.dumps({'status': result['status'], 'rows': len(result['rows']),
        'replaced_ordinals': [row['ordinal'] for row in result['replacement_records']],
        'artifact': bridge.binding(args.output/'finite-selection-mass.json'),
        'log_known_mc_selection_mass': result['summary']['log_known_mc_selection_mass'],
        'unknown_rows': result['summary']['unknown_rows'], 'noise_drawn': False}, allow_nan=False))


if __name__ == '__main__':
    main()
