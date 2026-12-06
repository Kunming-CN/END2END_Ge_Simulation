"""Export complete-mode full-context numerical shapes from sealed native nodes.

Every distinct mode and both photon orders are retained, including unavailable
guidance and the original M1 stopping states. This producer never fits, samples,
starts a native worker, draws noise or evaluates an ADC likelihood. Its artifact
does not change the original fit or establish source accuracy or convergence.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

import numpy as np

import gegi_candidate_storage as candidates
import gegi_full_context_proposal as context
import gegi_multimode_latent_proposal as multimode

W = context.W
KIND = 'gegi_multimode_full_context_flight_shapes_v1'
ORDERS = ([0, 1], [1, 0])


def _native_identity(ready, physics):
    W.require(ready['new_field_solve'] is False and
        [row['id'] for row in ready['channels']] == list(context.digital.CONTACT_IDS) and
        ready['field_cache_sha256'] == physics['field_cache_sha256'] and
        ready['fields']['drift_precision_bits'] == physics['drift_precision_bits'] and
        all(ready['source_code_sha256'].get(name) == digest
            for name, digest in physics['source_sha256'].items()),
        'The sealed native store differs from the declared response identity.')


def _catalog(inputs, responses, fit_root, plan, run):
    """Reuse the declared primary store and its exactly bound reused stores."""
    physics = plan['native_response_identity']
    ready = context._catalog(inputs, responses, fit_root, run['artifacts'], qualified_only=True)
    _native_identity(ready, physics)
    for source in plan.get('reuse_prefix_sources', []):
        W.require(source['native_response_identity'] == physics,
                  'A reused saved-node source has another native response identity.')
        folder = W.safe_path(inputs.root, source['source_prefix_ref'])
        bindings = source['bindings']
        for name, item in bindings.items():
            W.require(item['ref'] == (folder / name).relative_to(inputs.root).as_posix(),
                      'Retain the exact declared source folder for each reused native artifact.')
            inputs.add(folder / name, item['sha256'])
        old_plan = inputs.read(folder / 'plan.json', bindings['plan.json']['sha256'])
        W.require(old_plan['native_response_identity'] == physics,
                  'The reused source plan differs from its declared response identity.')
        expected = {name: bindings[name]['sha256'] for name in
                    ('native-ready.json', 'forward-progress.json', 'native.sqlite')}
        old_ready = context._catalog(inputs, responses, folder, expected, qualified_only=True)
        _native_identity(old_ready, physics)
    return ready


def _unavailable_orders(status, reason):
    return [{'site_permutation': list(order), 'status': status, 'reason': reason}
            for order in ORDERS]


def _mode_base(mode, packet, observation_binding):
    return {'kind': context.ORDERED_KIND, 'case_id': mode['mode_id'],
        'mode_id': mode['mode_id'], 'original_trigger_id': packet['original_trigger_id'],
        'representative_initial_mode_index': mode['representative_initial_mode_index'],
        'initial_mode_indices': deepcopy(mode['initial_mode_indices']),
        'retained_by_m1_cutoff': mode['retained_by_m1_cutoff'],
        'source_fit_status': deepcopy(mode['source_fit_status']),
        'parameter_order': deepcopy(packet['full_parameter_order']),
        'original_fit_binding': deepcopy(packet['bindings']['final_fit']),
        'original_fit_mean': deepcopy(mode['mean']), 'cells': deepcopy(mode['cells']),
        'source_adc_identity': deepcopy(packet['source_adc_identity']),
        'position_frame': packet['position_frame'], 'observation_binding': observation_binding,
        'original_fit_onset_reference': 'common_site_onset',
        'proposal_onset_reference': 'first_interaction',
        'interaction_timing': {'kind': 'ordered_photon_flight_v1',
            'speed_mm_per_ns': context.C_MM_PER_NS,
            'onset_reference': 'first_interaction_relative_to_trigger_ns',
            'delay_rule': 'norm(r_second-r_first)/speed_mm_per_ns'}}


def build(root, declaration, archive):
    """Return one bound bundle without writing or modifying any scientific input.

    ``declaration`` is the existing ``gegi_multimode_native_fit_v1`` mapping.
    The output ``modes`` follows the exact distinct-mode packet order; its
    ``numerical_shape`` is ready for ``proposal_model(..., numerical_shape=...)``
    only when both orders are available. No incomplete subset is renormalized.
    """
    root, archive = (Path(path).resolve() for path in (root, archive))
    W.require(root == W.ROOT, 'Use the existing project root and sealed native mode ledger.')
    packet = multimode.load_modes(declaration)
    inputs = context.Inputs(root)
    for item in packet['bindings'].values():
        inputs.add(root / item['ref'], item['sha256'])
    plan = inputs.read(root / packet['bindings']['native_plan']['ref'],
                       packet['bindings']['native_plan']['sha256'])
    run = inputs.read(root / packet['bindings']['native_run']['ref'],
                      packet['bindings']['native_run']['sha256'])
    physics = packet['native_response_identity']
    W.require(physics == plan['native_response_identity'] and
        physics['diffusion'] is False and physics['self_repulsion'] is False,
        'Saved-node waveform scaling requires the original declared linear native response.')
    for module in (context.pulse, context.digital):
        W.require(W.sha(module.__file__) == plan['source_sha256'][Path(module.__file__).name],
                  'The saved pulse/electronics implementation changed.')
    observed, times, pre_samples, observation_binding = context._candidate_context(inputs, packet, archive)
    W.require(observed.shape == (34, 81), 'Retain the original full34x81 candidate ADC context.')
    fit_root = (root / packet['bindings']['native_plan']['ref']).parent
    arrays_path = inputs.add(fit_root / 'final-direct-arrays.npz', run['artifacts']['final-direct-arrays.npz'])
    responses = context.SavedResponses(times)
    _catalog(inputs, responses, fit_root, plan, run)
    cases = {case['case_id']: case for case in packet['candidate_mode_ledger']['plan_cases']}
    executed = {case['case_id']: case for case in run['cases']}
    rows = []
    with np.load(arrays_path, allow_pickle=False) as arrays:
        for mode in packet['modes']:
            base = _mode_base(mode, packet, observation_binding)
            if mode['status'] != 'available':
                row = {**base, 'status': 'unavailable_guidance', 'reason': mode['reason'],
                    'order_shapes': _unavailable_orders('unavailable_guidance', mode['reason'])}
            else:
                case, saved = cases[mode['mode_id']], executed[mode['mode_id']]
                W.require(np.array_equal(mode['mean'], saved['parameters']) and
                    case['cells'] == mode['cells'] and case['parameter_order'] == packet['full_parameter_order'],
                    'Keep the exact final mode parameters, cells and original full9 ordering.')
                old_arrays = tuple(arrays[mode['mode_id'] + suffix].copy()
                                   for suffix in ('_prediction_V', '_residual', '_jacobian'))
                row = context._ordered_numerical_shapes(inputs, base, plan, case,
                    responses, observed, times, old_arrays, mode['joint_metric'], pre_samples)
            W.require([item['site_permutation'] for item in row['order_shapes']] == list(ORDERS),
                      'Every original mode must retain both photon-order records.')
            row['numerical_shape'] = ({'order_shapes': [
                {'site_permutation': item['site_permutation'], 'mean': item['proposal_mean'],
                 'joint_metric': item['proposal_metric_matrix']} for item in row['order_shapes']]}
                if row['status'] == 'available' else None)
            rows.append(row)
    mode_ids = [mode['mode_id'] for mode in packet['modes']]
    W.require([row['mode_id'] for row in rows] == mode_ids,
              'Keep every distinct original mode exactly once in ledger order.')
    available = packet['status'] == 'available' and bool(rows) and all(row['status'] == 'available' for row in rows)
    modules = (context, multimode, multimode.base, multimode.base.local,
               multimode.base.local.F, candidates, candidates.stream,
               context.pulse, context.digital, context.metric, context.metric.window, W)
    return {'kind': KIND, 'status': 'available' if available else 'unavailable_complete_mode_shapes',
        'declaration': deepcopy(declaration),
        'declaration_sha256': context.storage.sha(context.storage.encoded(declaration)),
        'original_trigger_id': packet['original_trigger_id'],
        'source_fit_status': packet['source_fit_status'],
        'original_fit_bindings': deepcopy(packet['bindings']),
        'source_adc_identity': deepcopy(packet['source_adc_identity']),
        'native_response_identity': deepcopy(physics), 'position_frame': packet['position_frame'],
        'full_parameter_order': deepcopy(packet['full_parameter_order']),
        'units': {'positions': 'mm', 'energies': 'keV', 'onset': 'ns', 'signal': 'V'},
        'observation_binding': observation_binding,
        'full_context': {'shape': list(observed.shape), 'sample_times_ns': times.tolist(),
            'voltage_sha256': context.storage.sha(np.asarray(observed, dtype='<f8', order='C')),
            'pre_signal_samples': pre_samples, 'pre_signal_rule': 'sample_time_from_trigger_ns < -40',
            'pole_taus_ns': list(context.metric.window.POLE_TAUS_NS),
            'noise_model': deepcopy(plan['noise_model'])},
        'original_fit_onset_reference': 'common_site_onset', 'proposal_onset_reference': 'first_interaction',
        'candidate_mode_ledger': deepcopy(packet['candidate_mode_ledger']),
        'unavailable_modes': deepcopy(packet['unavailable_modes']),
        'mode_ids': mode_ids, 'mode_count': len(rows), 'modes': rows,
        'mode_status_counts': dict(Counter(row['status'] for row in rows)),
        'order_record_count': sum(len(row['order_shapes']) for row in rows),
        'order_status_counts': dict(Counter(item['status'] for row in rows for item in row['order_shapes'])),
        'input_bindings': inputs.unchanged(),
        'producer_sha256': {'tools/' + Path(module.__file__).name: W.sha(module.__file__) for module in modules}
            | {'tools/' + Path(__file__).name: W.sha(__file__)},
        'native_started': False, 'noise_drawn': False, 'likelihood_recomputed': False,
        'samples_drawn': False, 'fit_updated': False,
        'scope': 'Complete distinct-mode numerical guidance only. Every initial mode/outcome, '
            'including unavailable modes and stopped M1 fits, is retained through the sealed ledger. '
            'No mode or photon order is dropped or renormalized. Full-context two-pole metrics and '
            'order-specific finite-flight means use saved native nodes only; missing nodes remain '
            'unavailable. Original ADC, bounds, model identity and fit status are unchanged. '
            'Availability is not a fitted-result promotion, a source-constrained native relinearization, '
            'a repair of joint mode/atom coverage, a target likelihood or a calibrated uncertainty.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--declaration', type=Path, help='JSON containing the complete sealed multimode declaration.')
    source.add_argument('--experiment', type=Path, help='Existing experiment JSON whose measured_fit is that declaration; no experiment stages run.')
    parser.add_argument('--archive', type=Path, required=True, help='Original candidate archive bound to the sealed fit.')
    parser.add_argument('--output', type=Path, required=True, help='New project-local .local JSON artifact.')
    args = parser.parse_args()
    output = args.output.resolve()
    W.require(output.is_relative_to(W.ROOT / '.local') and not output.exists(),
              'Preserve existing scientific outputs; choose a new project-local shape artifact.')
    path = (args.declaration or args.experiment).resolve()
    source_inputs = context.Inputs(W.ROOT)
    document = source_inputs.read(path)
    declaration = document if args.declaration is not None else document['measured_fit']
    result = build(W.ROOT, declaration, args.archive)
    result['declaration_source'] = {'file': source_inputs.unchanged()[0],
        'field': None if args.declaration is not None else 'measured_fit'}
    result['input_bindings'] += source_inputs.unchanged()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as stream:
        stream.write(W.encoded(result) + b'\n')
    print(json.dumps({'output': output.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(output),
        'status': result['status'], 'mode_count': result['mode_count'],
        'order_record_count': result['order_record_count'], 'native_started': False,
        'likelihood_recomputed': False}))


if __name__ == '__main__':
    main()
