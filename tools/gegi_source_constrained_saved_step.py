"""Source-constrained local matrices and bounded steps from sealed nodes only.

Fit/cell boxes constrain optimization points and trials. They do not by
themselves invalidate an already saved, qualified central-difference node.
Every declared case is retained; missing nodes remain unavailable and never
start native work. A linear proposal is not an accepted nonlinear/native step.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import platform

import numpy as np

import gegi_bounded_gauss_newton as bounded
import gegi_full_context_proposal as context
import gegi_multimode_full_context as saved_shapes
import gegi_source_constrained_fit as solver
import gegi_source_native_proposal as native

W = native.W
KIND = 'gegi_source_constrained_saved_bounded_step_v1'


def _square(values):
    vector = np.asarray(values).ravel()
    return float(vector @ vector)


def _exact_trial(latent, case, plan, initial_full9, embedding, initial_latent):
    """Check only the analytic energy/geometry map; evaluate no trial waveform."""
    latent = np.asarray(latent, dtype=float)
    low, high = map(np.asarray, case['latent_bounds'])
    result = {'latent8': latent.tolist(),
        'latent_box_outside_indices': solver._outside(latent, low, high),
        'native_evaluated': False, 'accepted': False}
    try:
        point, _ = solver.exact_embedding(latent, case['interaction_order'], case['atom'],
            plan['source_position_mm'], case['incident_keV'], plan['electron_rest_keV'])
    except ValueError as error:
        return result | {'status': 'unavailable_exact_trial_geometry', 'reason': str(error)}
    violations = native._violations(point, case['bounds'])
    tangent = initial_full9 + embedding @ (latent - initial_latent)
    first_energy_index = 4 * case['interaction_order'][0] + 3
    return result | {'status': 'exact_geometry_checked', 'full9': point.tolist(),
        'full9_bounds_violations': violations, 'full9_inside_original_open_box': not violations,
        'first_energy_exact_minus_tangent_keV': float(point[first_energy_index] - tangent[first_energy_index]),
        'scope': 'Full9 first-energy and original-box check only. No exact trial native residual, physical weight, ADC score or accepted point is supplied.'}


def _step_diagnostic(step, latent, case, plan, full9, embedding, jacobian, residual):
    change = jacobian @ step
    return {'step_latent8': step.tolist(),
        'scaled_step_l2': float(np.linalg.norm(step / solver.LATENT_SCALES)),
        'predicted_chi2_decrease': -float(2. * (residual @ change) + change @ change),
        'linear_predicted_chi2': _square(residual + change),
        'trial': _exact_trial(latent + step, case, plan, full9, embedding, latent)}


def linearize_and_step(latent8, case, plan, observed_volts, sample_times_ns, site_response):
    """Reusable local source-constrained matrices and paired step proposals.

    The caller supplies qualified per-keV responses and owns their provenance,
    node availability, any later exact trial evaluation and backtracking. This
    function uses the existing finite-flight linearizer and bounded LS routine;
    it starts no worker and contains no fit/acceptance loop. Return numerical
    diagnostics plus the raw/projected matrices for reuse by the caller.
    """
    latent = np.asarray(latent8, dtype=float)
    full9, embedding = solver.exact_embedding(latent, case['interaction_order'], case['atom'],
        plan['source_position_mm'], case['incident_keV'], plan['electron_rest_keV'])
    W.require(not native._violations(full9, case['bounds']),
              'The current source-constrained optimization point must be inside its original full9 box.')
    def response(position, cell, onset):
        return site_response(position, cell, onset)
    response.order = case['interaction_order']
    local = solver._linearize(full9, embedding, case['cells'], observed_volts, sample_times_ns, response)
    residual, jacobian = local['residual'], local['jacobian_latent8']
    scaled = jacobian * solver.LATENT_SCALES
    unconstrained, _, rank, singular = np.linalg.lstsq(scaled, -residual, rcond=None)
    capped = unconstrained / max(1., float(np.linalg.norm(unconstrained))) * solver.LATENT_SCALES
    bounded_result = bounded.bounded_step(jacobian, residual, latent,
        *case['latent_bounds'], solver.LATENT_SCALES)
    bounded_direction = np.asarray(bounded_result['step'])
    gradient = scaled.T @ residual
    diagnostics = {'status': 'computed' if bounded_result['status'] == 'bounded_linear_kkt_satisfied'
        else 'computed_bounded_linear_unresolved',
        'linearization_latent8': latent.tolist(), 'linearization_full9': full9.tolist(),
        'local_rank': int(rank), 'scaled_jacobian_singular_values': singular.tolist(),
        'initial_chi2': _square(residual), 'initial_scaled_gradient': gradient.tolist(),
        'initial_scaled_gradient_inf': float(np.max(np.abs(gradient))),
        'initial_projected_gradient': bounded_result['initial_projected_gradient'],
        'unconstrained_scaled_ls_solution': unconstrained.tolist(),
        'unconstrained_unlimited_scaled_norm': float(np.linalg.norm(unconstrained)),
        'old_unconstrained_capped_step': _step_diagnostic(capped, latent, case, plan, full9, embedding, jacobian, residual),
        'bounded_linear_step': bounded_result,
        'bounded_step_check': _step_diagnostic(bounded_direction, latent, case, plan, full9, embedding, jacobian, residual),
        'accepted_native_step': False}
    diagnostics['backtrack_geometry_checks'] = {name: [
        {'fraction': fraction} | _exact_trial(latent + fraction * step, case, plan, full9, embedding, latent)
        for fraction in solver.BACKTRACK_FRACTIONS]
        for name, step in (('old_unconstrained', capped), ('bounded', bounded_direction))}
    return diagnostics, local


def derive(output, plan_binding):
    """Save all case matrices and paired linear directions for one bound plan.

    This performs one new deterministic saved-node linearization and one
    existing bounded linear subproblem per available declared start. It never
    calls solve_case/native.run, samples, scores or requests a missing node.
    """
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local'
        and not (output / 'result.json').exists() and not (output / 'arrays.npz').exists(),
        'Preserve saved numerical evidence; choose a new project-local output root.')
    plan_path = native._bound(plan_binding)
    W.require(plan_path.name == 'plan.json', 'Bind the standard source-native plan.json.')
    _, plan = native.checked(plan_path.parent)
    packet = plan['original_fit']
    inputs = context.Inputs(W.ROOT)
    inputs.add(plan_path, plan_binding['sha256'])
    for item in plan['input_bindings']:
        inputs.add(W.ROOT / item['ref'], item['sha256'])
    fit_plan = inputs.read(W.ROOT / packet['bindings']['native_plan']['ref'],
                           packet['bindings']['native_plan']['sha256'])
    fit_run = inputs.read(W.ROOT / packet['bindings']['native_run']['ref'],
                          packet['bindings']['native_run']['sha256'])
    W.require(plan['native_response_identity'] == packet['native_response_identity'] == fit_plan['native_response_identity']
        and plan['source_adc_identity'] == packet['source_adc_identity']
        and plan['native_response_identity']['diffusion'] is False
        and plan['native_response_identity']['self_repulsion'] is False,
        'Keep the same original ADC and linear native response identity for saved-node scaling.')
    observed, times, _, _ = context._candidate_context(inputs, packet, native._bound(plan['archive']))
    W.require(observed.shape == (34, 81) and times.tolist() == plan['sample_times_ns']
        and native.F.storage.sha(np.asarray(observed, dtype='<f8', order='C')) == plan['observed_volts_sha256'],
        'Use the complete original34x81 ADC and exact source-native observation clock.')
    with np.load(native._bound(plan['observation']), allow_pickle=False) as observation:
        W.require(np.array_equal(observation['codes'] * native.F.digital._LSB_V, observed)
            and np.array_equal(observation['times_ns'], times), 'The plan observation differs from the original archive.')
    responses = context.SavedResponses(times)
    fit_root = (W.ROOT / packet['bindings']['native_plan']['ref']).parent
    saved_shapes._catalog(inputs, responses, fit_root, fit_plan, fit_run)
    # Complete all repeatable identity, geometry, availability and saved-node
    # admission before any local matrix/LS/QP work. A late input admission
    # failure must not discard already computed numerical subproblems.
    cases, admitted = [], []
    for case in plan['cases']:
        latent = np.asarray(case['start_latent8'], dtype=float)
        row = {key: deepcopy(case[key]) for key in ('case_id', 'mode_id', 'mode_index',
            'initial_mode_indices', 'source_fit_status', 'stratum_id', 'incident_keV',
            'line_mass', 'interaction_order', 'cells', 'bounds', 'latent_bounds',
            'start_rule', 'start_onset_approximation', 'atom_identity', 'preparation_status')}
        row.update(original_trigger_id=plan['original_trigger_id'], source_position_mm=plan['source_position_mm'],
            start_latent8=latent.tolist(), native_evaluated=False, accepted=False)
        cases.append(row)
        if case['start_full9'] is None or case['atom'] is None:
            row.update(status='unavailable_declared_start', old_stencil_boundary_full9_indices=None,
                required_saved_nodes=None, missing_qualified_saved_nodes=None,
                reason=case['preparation_status'])
            continue
        full9, embedding = solver.exact_embedding(latent, case['interaction_order'], case['atom'],
            plan['source_position_mm'], case['incident_keV'], plan['electron_rest_keV'])
        stored = np.asarray(case['start_full9'], dtype=float)
        indices = [4 * site + axis for site in case['interaction_order'] for axis in range(3)] + [
            4 * case['interaction_order'][1] + 3, 8]
        first_energy_index = 4 * case['interaction_order'][0] + 3
        free = [index for index in range(9) if index != first_energy_index]
        W.require(stored.shape == (9,) and latent.shape == (8,) and np.isfinite(stored).all()
            and case['latent_parameter_indices'] == indices
            and np.array_equal(stored[indices], latent)
            and np.array_equal(full9[free], stored[free]),
            'The bound latent input or a saved free full9 coordinate changed.')
        W.require(case['latent_bounds'] == [[values[index] for index in indices] for values in case['bounds']],
                  'The latent box must retain the original free-coordinate bounds exactly.')
        lower, upper = map(np.asarray, case['bounds'])
        row.update(start_full9=full9.tolist(), saved_start_full9=stored.tolist(),
            first_energy_recomputation={'full9_parameter_index': first_energy_index,
                'saved_keV': float(stored[first_energy_index]),
                'recomputed_keV': float(full9[first_energy_index]),
                'recomputed_minus_saved_keV': float(full9[first_energy_index] - stored[first_energy_index]),
                'saved_float64_hex': float(stored[first_energy_index]).hex(),
                'recomputed_float64_hex': float(full9[first_energy_index]).hex(),
                'free_coordinates_exact': True,
                'rule': 'Source/atom/incident/latent inputs are hash-bound. First energy is a derived floating-point value, not a bitwise identity input. No allclose threshold, clipping or saved-plan modification is used; this execution uses the recomputed energy.'},
            old_stencil_boundary_full9_indices=solver._stencil_boundary(full9, lower, upper))
        needed = context.required_nodes(full9, case['cells'])
        for node in needed:
            site = node['site']; position = np.asarray(node['position_mm'])
            node['position_inside_original_open_fit_box'] = bool(np.all(position > lower[4*site:4*site+3])
                and np.all(position < upper[4*site:4*site+3]))
        missing = responses.missing(needed)
        row.update(required_saved_nodes=needed, missing_qualified_saved_nodes=missing,
            saved_node_status='complete_qualified_catalog' if not missing else 'unavailable_missing_qualified_saved_nodes',
            start_bounds_violations=native._violations(full9, case['bounds']))
        if case['preparation_status'] != 'ready' or row['start_bounds_violations']:
            row.update(status='unavailable_declared_start', reason=case['preparation_status'])
            continue
        if missing:
            row.update(status='unavailable_missing_qualified_saved_nodes',
                reason='Every center/difference node must already exist with exact identity and qualification; no new native point is requested.')
            continue
        bounded._inputs(latent, *case['latent_bounds'], solver.LATENT_SCALES)
        responses.load([node for node in needed if context.node_key(node['cell'], node['position_mm']) not in responses.nodes])
        receipts = {context.node_key(node['cell'], node['position_mm']): node for node in responses.receipts}
        row['saved_node_receipts'] = [deepcopy(receipts[context.node_key(node['cell'], node['position_mm'])]) for node in needed]
        admitted.append((case, latent, row))
    input_bindings = inputs.unchanged()
    arrays = {}
    for case, latent, row in admitted:
        # Reuse exactly the source solver's projection, finite-flight full9
        # differences and full9->latent8 analytic embedding. No box-stencil
        # early exit is applied: only existing qualified responses are read.
        diagnostics, local = linearize_and_step(latent, case, plan, observed, times, responses)
        row.update(diagnostics)
        row['array_keys'] = []
        for name, value in local.items():
            key = case['case_id'] + '__' + name
            arrays[key] = np.asarray(value)
            row['array_keys'].append(key)
    W.require([row['case_id'] for row in cases] == [case['case_id'] for case in plan['cases']],
              'Retain the entire declared case sequence, including every unavailable mode/line/order.')
    output.mkdir(parents=True, exist_ok=True)
    with (output / 'arrays.npz').open('xb') as stream:
        np.savez_compressed(stream, **arrays)
    modules = (bounded, context, saved_shapes, solver, native, native.F,
               context.pulse, context.digital, context.storage, context.metric, context.metric.window, W)
    result = {'kind': KIND, 'status': 'completed_saved_linear_subproblems', 'plan': deepcopy(plan_binding),
        'original_trigger_id': plan['original_trigger_id'], 'source_position_mm': deepcopy(plan['source_position_mm']),
        'source_adc_identity': deepcopy(plan['source_adc_identity']),
        'native_response_identity': deepcopy(plan['native_response_identity']),
        'position_frame': plan['position_frame'], 'parameter_order_full9': native.PARAMETER_ORDER,
        'parameter_order_latent8': solver.LATENT_ORDER, 'latent_scales': solver.LATENT_SCALES.tolist(),
        'units': {'positions': 'mm', 'energies': 'keV', 'onset': 'ns', 'signal': 'V'},
        'sample_times_ns': times.tolist(), 'sigma_V': native.F.SIGMA_V,
        'mode_ids': deepcopy(plan['mode_ids']), 'candidate_mode_ledger': deepcopy(plan['candidate_mode_ledger']),
        'cases': cases, 'case_count': len(cases), 'case_status_counts': dict(Counter(row['status'] for row in cases)),
        'arrays': native.binding(output / 'arrays.npz'),
        'array_convention': 'Per-case raw full34 prediction_volts and raw_jacobian_full9_volts; channel-major two-pole projected sigma-whitened residual/J9/J8; embedding maps ordered latent8 into physical full9. All derivatives use the existing saved central stencils and actual ordered L/c.',
        'input_bindings': input_bindings,
        'admission_completed_before_local_linearizations': True,
        'local_linearizations_computed': len(admitted),
        'bounded_subproblems_computed': len(admitted),
        'producer_sha256': {'tools/' + Path(module.__file__).name: W.sha(module.__file__) for module in modules}
            | {'tools/' + Path(__file__).name: W.sha(__file__)},
        'versions': {'python': platform.python_version(), 'numpy': np.__version__},
        'new_native': 0, 'noise_drawn': False, 'likelihood_recomputed': False,
        'samples_drawn': False, 'fit_updated': False, 'accepted_native_steps': 0,
        'scope': 'New deterministic saved-node local matrices and paired linear proposals, not a nonlinear/native fit. '
            'The original fit/cell box constrains current/trial parameters, not the physical legality of a saved '
            'qualified difference node. Missing/unqualified catalog nodes remain unavailable; original failures '
            'and all source-plan cases remain bound. The existing bounded step constrains only the latent8 '
            'box; exact full9 energy/geometry and box checks are reported separately, including the four '
            'existing backtrack fractions for each direction. No trial native residual was evaluated, no '
            'linear step is accepted, and native convergence, physical support or source accuracy is not established.'}
    native._new(output / 'result.json', result)
    return {'kind': KIND, 'result': native.binding(output / 'result.json'), 'arrays': result['arrays'],
        'case_count': len(cases), 'case_status_counts': result['case_status_counts'],
        'new_native': 0, 'accepted_native_steps': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan-ref', required=True)
    parser.add_argument('--plan-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(derive(args.output, {'ref': args.plan_ref, 'sha256': args.plan_sha256}), allow_nan=False))


if __name__ == '__main__':
    main()
