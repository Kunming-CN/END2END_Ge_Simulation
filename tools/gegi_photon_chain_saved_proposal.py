"""Normalized chain-coordinate guidance from a sealed bounded-native case.

The old CURRENT accepted latent8 and its projected J8 already use physical
interaction order: [r_first xyz, r_second xyz, E_second, first onset].  Both
orders therefore map to the N=2 escape coordinates without permuting J columns;
cells stay in their original site slots.  The old xyz stencil changes L/c along
with position.  This is that saved numerical metric, NOT the newer chain
forward Jacobian, a new fit, or a posterior covariance.

Only the saved projected matrix is used.  Its scaled-SVD inverse and normalized
full-support Student-t sampling/logpdf reuse the existing numerical kernels.
No response, derivative, physical density, ADC score or fit is recomputed.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np

import gegi_photon_chain_proposal as normalized
import scenario_workflow as W

KIND = 'gegi_saved_bounded_native_photon_chain_student_t_proposal_v1'
DECLARATION_KIND = KIND+'_declaration'
OLD_KIND = 'gegi_multimode_bounded_native_v1'
OLD_CASE_KIND = 'gegi_source_constrained_native_proposal_v1_case'
OLD_SOLVER_KIND = 'gegi_source_constrained_bounded_native_local_fit_v1'
OLD_ALGORITHM = 'bounded_latent8_actual_native_backtracking_v1'
OLD_PARAMETER_ORDER = ['first_x_mm', 'first_y_mm', 'first_z_mm',
    'second_x_mm', 'second_y_mm', 'second_z_mm', 'second_energy_keV', 'onset_ns']
PARAMETER_ORDER = ['vertex_0_x_mm', 'vertex_0_y_mm', 'vertex_0_z_mm',
    'vertex_1_x_mm', 'vertex_1_y_mm', 'vertex_1_z_mm', 'last_deposit_keV', 'first_interaction_onset_ns']
UNITS = ['mm']*6+['keV', 'ns']
# Exact executed source versions whose ordered-coordinate/current-point semantics
# are used below.  These are producer identities, not a particular run/case list.
MAPPING_SOURCES = {
    'gegi_affine_energy_proposal.py': 'd55f9db589630a8725e00d23f52019bda28b1534e9b96b0de647515bc225086b',
    'gegi_full_context_proposal.py': 'b5e1afa2e98e41c9f5c655f17f66f0be599b68508dd1567d0c2392f06dc454a4',
    'gegi_source_constrained_bounded_fit.py': 'ee21a55a164d11ebfc5db07b0c596b9c5f94f01cbb23e9b31d3f47dc7e28340b',
    'gegi_source_constrained_fit.py': '9882fe39cb6642b3dd19bf9a9d8117b1a16bb74f2952a42b4d3e40dd7c11a012',
    'gegi_source_constrained_saved_step.py': 'd8d7f096240cd76a6b7f0ab588720c301b3d3f23af8889684eefbf1c987e3038',
    'gegi_source_native_proposal.py': 'c7723c507e2af0f00a6c821c908e1a4017cf746abd94eb46f473e7fa6306b783',
}
SCOPE = ('One fixed N=2 escape/source/line/original empirical atom/physical-order/cell '
    'stratum, using an explicitly saved old position-plus-flight finite-difference numerical '
    'metric at its current accepted point. No new chain derivative or optimization is claimed. '
    'The original unresolved/stopped/unknown fit states remain. Full continuous support is '
    'not cut at the fit box or physical support. No source/line/atom/N/order prior, mixture, '
    'posterior covariance, calibrated precision, truth selection or scientific convergence is supplied.')


class _Unavailable(ValueError):
    pass


def _need(condition, message):
    if not condition:
        raise _Unavailable(message)


def _positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0.


def proposal_model(root, case_complete_binding, *, df, scale_multiplier):
    """Read one sealed case; return a model/unavailable state without filling J.

    ``case_complete_binding`` is the actual bounded-native case COMPLETE, never
    a synthetic chain FIT_COMPLETE.  Construction computes only the new local
    numerical SVD/Student-t shape; it must be separately declared by the caller.
    """
    if not _positive(df) or not _positive(scale_multiplier):
        raise ValueError('Explicitly declare positive finite Student-t df and scale_multiplier')
    root = Path(root).resolve(); files = {}; documents = {}
    base = {'kind': KIND, 'status': 'unavailable_saved_current_metric',
        'proposal_source_kind': 'saved_bounded_native_case', 'fit_complete': None,
        'saved_case_complete': deepcopy(case_complete_binding), 'df': float(df),
        'scale_multiplier': float(scale_multiplier), 'center': None,
        'gaussian_inverse_curvature': None, 'student_t_scale_matrix': None,
        'normalized_student_t': None, 'local_metric_diagnostics': None,
        'input_bindings': [], 'source_sha256': {'tools/'+Path(__file__).name: W.sha(__file__),
            'tools/gegi_photon_chain_proposal.py': W.sha(normalized.__file__)}, 'scope': SCOPE}

    def bound(item):
        _need(type(item) is dict and set(item) == {'ref', 'sha256'}, 'Use exact ref/SHA256 input bindings')
        path = W.safe_path(root, item['ref'])
        if item['ref'] not in files:
            _need(path.is_file() and W.sha(path) == item['sha256'], 'A saved input is missing or changed: '+item['ref'])
            files[item['ref']] = deepcopy(item)
        else:
            _need(files[item['ref']] == item, 'One saved path has conflicting hashes')
        return path

    def binding(path):
        return {'ref': path.relative_to(root).as_posix(), 'sha256': W.sha(path)}

    def read(item):
        path = bound(item)
        if item['ref'] not in documents:
            documents[item['ref']] = W.read(path)
        return documents[item['ref']]

    try:
        complete = read(case_complete_binding); plan = read(complete['plan'])
        case_id = complete['case_id']; case = next(row for row in plan['cases'] if row['case_id'] == case_id)
        run_binding = binding(bound(complete['plan']).parent/'RUN_COMPLETE.json'); run = read(run_binding)
        state = read(complete['result'])
        checkpoint_binding = binding(bound(case_complete_binding).parent/'checkpoint.json'); checkpoint = read(checkpoint_binding)
        base.update(saved_run=run_binding, saved_plan=deepcopy(complete['plan']),
            saved_result=deepcopy(complete['result']), saved_checkpoint=checkpoint_binding,
            saved_arrays=deepcopy(complete['arrays']),
            original_trigger_id=state.get('original_trigger_id'),
            fit_optimization_status=state.get('optimization_status'), fit_stop_reason=state.get('stop_reason'),
            fit_accepted_response_status=state.get('response_status'), fit_native_failure=deepcopy(state.get('native_failure')),
            source_fit_status=deepcopy(state.get('source_fit_status')), linearization_pending=state.get('linearization_pending'),
            saved_source_identity=deepcopy(state.get('identity')),
            saved_accepted_latent8=deepcopy(state.get('accepted_latent8')),
            saved_accepted_full9=deepcopy(state.get('accepted_full9')))
        _need(complete['kind'] == OLD_CASE_KIND and plan['kind'] == OLD_KIND+'_plan' and
            run['kind'] == OLD_KIND+'_run' and run['plan'] == complete['plan'] and
            run['status'] in ('completed_bounded_native_refinement', 'completed_declared_subset') and
            case_id in run['execution_case_ids'] and run['artifacts']['case-'+case_id] == case_complete_binding and
            case['branch'] == 'escape' and state['kind'] == OLD_SOLVER_KIND and
            state['algorithm_identity'] == OLD_ALGORITHM and
            state['execution_algorithm'] == plan['algorithm_identity'] == run['algorithm_identity'] and
            all(state[key] == value for key, value in checkpoint.items()),
            'Bind one actually completed bounded-native escape case and its unchanged final checkpoint')
        input_binding = state['input_binding']; identity = state['identity']
        encoded = json.dumps(input_binding, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        _need(sha256(encoded).hexdigest() == state['input_binding_sha256'] and
            input_binding['identity'] == identity and identity['plan'] == complete['plan'] and
            identity['case_id'] == case_id and identity['execution_algorithm'] == plan['algorithm_identity'] and
            identity['original_trigger_id'] == state['original_trigger_id'] == case['original_trigger_id'] == plan['original_trigger_id'] and
            identity['source_adc_identity'] == plan['source_adc_identity'] and
            identity['native_response_identity'] == plan['native_response_identity'] and
            input_binding['algorithm_identity'] == OLD_ALGORITHM and input_binding['config'] == state['config'] == plan['config'] and
            input_binding['cells'] == case['cells'] and input_binding['physical_bounds'] == case['bounds'] and
            input_binding['source_position_mm'] == state['source_position_mm'] == case['source_position_mm'] == plan['source_position_mm'] and
            input_binding['incident_keV'] == state['incident_keV'] == case['incident_keV'] and
            input_binding['original_atom'] == state['original_atom'] == case['atom'] and
            input_binding['electron_rest_keV'] == plan['electron_rest_keV'] and
            input_binding['observed_volts_sha256'] == plan['observed_volts_sha256'],
            'Keep the original current-point, source/line/atom, ADC, native, cell and declared fit identities')
        for name, digest in MAPPING_SOURCES.items():
            _need(plan['source_sha256'].get('tools/'+name) == digest,
                'Unsupported executed source version for the saved current-point/ordered metric: '+name)
            bound({'ref': 'tools/'+name, 'sha256': digest})
        _need(all(MAPPING_SOURCES.get(name) == digest for name, digest in input_binding['producer_sha256'].items()
            if name in MAPPING_SOURCES), 'The case and plan disagree on the executed metric producer')
        order = case['interaction_order']
        _need(order in ([0, 1], [1, 0]) and state['interaction_order'] == input_binding['interaction_order'] == order and
            state['parameter_order'] == OLD_PARAMETER_ORDER and state['parameter_scale_units'] == UNITS and
            plan['position_frame'] == case['position_frame'] == 'canonical_native_detector_local_mm',
            'Use the original physical-order latent8 and supported canonical native frame')
        indices = [4*site+axis for site in order for axis in range(3)]+[4*order[1]+3, 8]
        _need(case['latent_parameter_indices'] == indices and
            state['accepted_latent8'] == state['latent8'] == [state['parameters'][i] for i in indices] and
            state['accepted_full9'] == state['parameters'], 'The final free8/full9 points do not share the declared order')
        source_plan = read(plan['source_plan']); physical = plan['physical_inputs']
        _need(source_plan['physical_inputs'] == physical, 'Keep the original independently bound physical inputs')
        request_binding = run['artifacts']['native-request.json']; bound(request_binding)
        bound(physical['kernel']); bound(physical['geometry']); bound(plan['observation'])
        source_adc = plan['source_adc_identity']
        observation_binding = source_adc['input_binding']['candidate_observation']; observation = read(observation_binding)
        _need(observation['original_trigger_id'] == plan['original_trigger_id'] and
            observation['archive_adc_sha256'] == source_adc['archive_adc_sha256'] and
            type(observation['trigger_time_ns']) in (int, float) and math.isfinite(observation['trigger_time_ns']),
            'Retain the bound original trigger and raw ADC identity')
        times = np.asarray(plan['sample_times_ns'], dtype='<f8')
        _need(times.ndim == 1 and np.isfinite(times).all() and np.all(np.diff(times) > 0.) and
            sha256(times.tobytes()).hexdigest() == input_binding['sample_times_ns_sha256'],
            'Keep the complete original sample clock')
        atom = {key: deepcopy(case['atom'][key]) for key in
            ('incident_keV', 'angular_bin_index', 'residual_index', 'residual_value')}
        stratum = {'source_mm': deepcopy(plan['source_position_mm']), 'incident_keV': case['incident_keV'],
            'atom_identity': atom, 'vertex_count': 2, 'branch': 'escape',
            'interaction_order': deepcopy(order), 'cells': deepcopy(case['cells'])}
        provenance = {'saved_case_complete': deepcopy(case_complete_binding), 'saved_run': run_binding,
            'saved_plan': deepcopy(complete['plan']), 'saved_result': deepcopy(complete['result']),
            'saved_checkpoint': checkpoint_binding, 'saved_arrays': deepcopy(complete['arrays']),
            'source_plan': deepcopy(plan['source_plan'])}
        clock = {'kind': KIND+'_original_trigger_relative_clock', 'external_origin': 'original_trigger',
            'original_trigger_id': plan['original_trigger_id'], 'trigger_time_ns': observation['trigger_time_ns'],
            'sample_times_ns': times.tolist(), 'sample_times_ns_sha256': input_binding['sample_times_ns_sha256'],
            'onset_rule': 'The last free parameter is first-interaction onset relative to this original trigger; add trigger_time_ns once for absolute time.',
            'flight_rule': 'The old ordered model already includes inter-vertex L/c; source-to-first flight is not added to native onset.'}
        observation_identity = {'archive': deepcopy(plan['archive']), 'original_trigger_id': plan['original_trigger_id'],
            'source_adc_identity': deepcopy(source_adc), 'candidate_observation': observation_binding,
            'full_observation': deepcopy(plan['observation']), 'observed_volts_sha256': plan['observed_volts_sha256'],
            'full_shape': deepcopy(plan['observation_full_shape']), 'sample_times_ns_sha256': input_binding['sample_times_ns_sha256']}
        base.update(**provenance, stratum=stratum, original_trigger_id=plan['original_trigger_id'],
            parameter_order=PARAMETER_ORDER, parameter_units=UNITS, parameter_scales=deepcopy(state['parameter_scales']),
            center=deepcopy(state['accepted_latent8']), original_fit_bounds=deepcopy(case['latent_bounds']),
            original_physical_bounds=deepcopy(case['bounds']), original_fit_status_preserved=True,
            fit_optimization_status=state['optimization_status'], fit_stop_reason=state['stop_reason'],
            fit_accepted_response_status=state['response_status'], fit_native_failure=deepcopy(state['native_failure']),
            source_fit_status=deepcopy(state['source_fit_status']), linearization_pending=state['linearization_pending'],
            identity={'original_trigger_id': plan['original_trigger_id'], 'source_adc_identity': deepcopy(source_adc),
                'native_response_identity': deepcopy(plan['native_response_identity']), 'observation_identity': observation_identity,
                'kernel': deepcopy(physical['kernel']), 'atom_identity': atom, 'clock_contract': clock,
                'saved_case_complete': deepcopy(case_complete_binding)},
            source_inputs={'kernel': deepcopy(physical['kernel']), 'geometry': deepcopy(physical['geometry']),
                'native_request': deepcopy(request_binding), 'electron_rest_keV': plan['electron_rest_keV'],
                'native_response_identity': deepcopy(plan['native_response_identity']), 'observation_identity': observation_identity,
                'archive': deepcopy(plan['archive']), 'original_trigger_id': plan['original_trigger_id'],
                'source_adc_identity': deepcopy(source_adc), 'source_provenance': deepcopy(provenance),
                'physical_inputs': deepcopy(physical), 'stratum': deepcopy(stratum), 'clock_contract': deepcopy(clock),
                'position_frame': plan['position_frame'], 'requires_exact_native_to_transport_identity': True},
            metric_origin={'kind': 'saved_current_bounded_native_ordered_latent8_projected_metric',
                'projected_jacobian_key': 'jacobian_latent8', 'position_stencil': 'Central xyz +/-0.02 mm of the composed ordered prediction, recomputing L/c at each perturbed point.',
                'onset_stencil': 'Central common first-onset +/-0.1 ns with the original ordered offsets.',
                'projection': 'Original channel-major all34 two-pole projection and original sigma whitening.',
                'sigma_V': state['sigma_V'], 'new_chain_jacobian': False, 'new_optimization': False,
                'producer_sha256': deepcopy(input_binding['producer_sha256']), 'mapping_source_sha256': deepcopy(MAPPING_SOURCES)},
            coordinate_mapping={'full9_to_ordered_free8_indices': indices, 'jacobian_column_permutation': list(range(8)),
                'performed_permutation': False, 'cells_in_original_slot_order': deepcopy(case['cells']),
                'cells_in_physical_order': [deepcopy(case['cells'][i]) for i in order],
                'evidence': 'The bound energy_embedding and LATENT_ORDER already define physical-order positions, terminal energy and first onset for both orders.'},
            continuous_measure='Ordered d3r_first d3r_second dE_last dt; original atom is fixed counting identity.',
            proposal_support='Full R^8, untruncated; target physics determines zeros/unknowns later.',
            scale_definition='student_t_scale_matrix=gaussian_inverse_curvature*scale_multiplier^2; C is numerical inverse curvature, not posterior covariance.',
            student_t_covariance_factor=float(df/(df-2.)) if df > 2. else None,
            center_definition='Exact saved accepted latent8 location; no metric shift or new optimization.')
        if state['linearization_pending'] or state['response_status'] != 'available':
            base.update(status='unavailable_current_linearization', reason='Current accepted response/derivative is unavailable; no earlier point or new derivative is substituted.')
            return {**base, 'input_bindings': list(files.values())}
        contract = complete['array_contract']
        required = ('prediction_volts', 'residual', 'jacobian_full9', 'jacobian_latent8', 'embedding', 'raw_jacobian_full9_volts')
        _need(contract['file'] == complete['arrays'] and not contract['missing_keys'] and
            set(contract['available_keys']) == set(required), 'The saved current-point array contract is incomplete')
        with np.load(bound(complete['arrays']), allow_pickle=False) as archive:
            arrays = {key: archive[key].copy() for key in required}
        shapes = {'prediction_volts': (34, len(times)), 'residual': (34*len(times),),
            'jacobian_full9': (34*len(times), 9), 'jacobian_latent8': (34*len(times), 8),
            'embedding': (9, 8), 'raw_jacobian_full9_volts': (34*len(times), 9)}
        _need(all(value.shape == shapes[key] and np.isfinite(value).all() for key, value in arrays.items()) and
            all(np.array_equal(arrays['embedding'][row], np.eye(8)[column]) for column, row in enumerate(indices)),
            'Retain finite complete arrays in their original exact physical-order embedding')
        scales = np.asarray(state['parameter_scales'], dtype=float)
        _need(scales.shape == (8,) and np.isfinite(scales).all() and np.all(scales > 0.), 'Keep the original positive scales')
        import gegi_conditional_proposal_metric as metric
        covariance, diagnostic = metric._covariance(arrays['jacobian_latent8'], scales)
        base['source_sha256']['tools/gegi_conditional_proposal_metric.py'] = W.sha(metric.__file__)
        base['source_sha256']['tools/gegi_latent_history_proposal.py'] = W.sha(Path(normalized.__file__).with_name('gegi_latent_history_proposal.py'))
        base['local_metric_diagnostics'] = diagnostic
        if covariance is None:
            base.update(status='unavailable_rank_deficient_current_metric', reason='The saved full matrix is rank deficient; no ridge, pseudoinverse or alternative point is used.')
            return {**base, 'input_bindings': list(files.values())}
        with np.errstate(over='ignore', under='ignore', invalid='ignore'):
            scale = covariance*float(scale_multiplier)*float(scale_multiplier)
        _need(np.isfinite(covariance).all() and np.isfinite(scale).all(), 'The new numerical scale is not finitely representable')
        np.linalg.cholesky(scale)  # No jitter/eigenvalue repair.
        base.update(status='available_numerical_student_t_proposal', gaussian_inverse_curvature=covariance.tolist(),
            student_t_scale_matrix=scale.tolist(), normalized_student_t={'kind': normalized.KIND,
                'status': 'available_numerical_student_t_proposal', 'center': deepcopy(base['center']),
                'parameter_order': PARAMETER_ORDER, 'parameter_units': UNITS, 'df': float(df),
                'student_t_scale_matrix': scale.tolist(), 'stratum': deepcopy(stratum),
                'metric_origin_kind': base['metric_origin']['kind'], 'fit_complete': None,
                'source_model_kind': KIND, 'saved_case_complete': deepcopy(case_complete_binding)})
    except (_Unavailable, OSError, KeyError, ValueError, StopIteration, W.ControlError, np.linalg.LinAlgError) as error:
        base.update(status='unavailable_saved_current_metric', reason=str(error))
    return {**base, 'input_bindings': list(files.values())}


def _continuous(model):
    if model.get('kind') != KIND or model.get('status') != 'available_numerical_student_t_proposal':
        raise ValueError('An unavailable saved numerical metric cannot be evaluated or sampled')
    child = model['normalized_student_t']
    if (child.get('source_model_kind') != KIND or child.get('saved_case_complete') != model['saved_case_complete'] or
        any(child[key] != model[key] for key in ('center', 'parameter_order', 'parameter_units', 'df', 'student_t_scale_matrix', 'stratum'))):
        raise ValueError('Keep the normalized Student-t core bound to this exact saved-metric model')
    return child


def logq(model, free_vector):
    """The existing normalized full-support Student-t density in ordered free8."""
    return normalized.logq(_continuous(model), free_vector)


def sample(model, draw_count, seed):
    """Reuse original PCG64/t draws, retaining every index under the new identity."""
    packet = normalized.sample(_continuous(model), draw_count, seed)
    model_sha = W.digest(model)
    for row in packet['samples']:
        row['normalized_student_t_core_sample_id'] = row['sample_id']
        row['sample_id'] = f'{KIND}:{model_sha}:{seed}:{row["sample_index"]}'
        row['proposal_sha256'] = model_sha
    packet.update(kind=KIND+'_samples', proposal=deepcopy(model), proposal_sha256=model_sha,
        proposal_source_kind='saved_bounded_native_case', saved_case_complete=deepcopy(model['saved_case_complete']),
        numerical_sampling_core={'kind': normalized.KIND, 'source_sha256': W.sha(normalized.__file__),
            'rule': 'The original PCG64 draws, Student-t transform and logq are unchanged; only public proposal/sample identities bind the explicit saved-metric model.'},
        scope=SCOPE)
    return packet


def build(root, declaration_path, output):
    """Construct/save once, or reopen this exact declaration without another SVD.

    Declaration: {kind: DECLARATION_KIND, saved_case_complete: {ref, sha256},
    df: positive finite number, scale_multiplier: positive finite number}.
    Additional explanatory metadata may be included in the bound declaration.
    Both available and unavailable models are retained; this stage never draws.
    """
    root = Path(root).resolve(); declaration_path = Path(declaration_path).resolve(); output = Path(output).resolve()
    W.require(declaration_path.is_relative_to(root) and output.is_relative_to(root),
        'Keep the model declaration and saved output inside this project root.')
    declaration_binding = {'ref': declaration_path.relative_to(root).as_posix(), 'sha256': W.sha(declaration_path)}
    declaration = W.read(declaration_path)
    W.require(declaration.get('kind') == DECLARATION_KIND and
        all(key in declaration for key in ('saved_case_complete', 'df', 'scale_multiplier')),
        'Bind an explicit saved case and declare Student-t df and scale_multiplier.')
    model_path = output/'model.json'
    if model_path.exists():
        model = W.read(model_path)
        W.require(model.get('kind') == KIND and model.get('construction_declaration') == declaration_binding,
            'Preserve the existing model; this output belongs to another construction declaration.')
        return model
    model = proposal_model(root, declaration['saved_case_complete'],
        df=declaration['df'], scale_multiplier=declaration['scale_multiplier'])
    model['construction_declaration'] = declaration_binding
    model['input_bindings'].append(deepcopy(declaration_binding))
    W.require(W.sha(declaration_path) == declaration_binding['sha256'],
        'The construction declaration changed while building the numerical model.')
    output.mkdir(parents=True, exist_ok=True)
    W.write(model_path, model, fresh=True)
    return model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('model',))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    path = args.output.resolve()/'model.json'
    reused = path.exists()
    model = build(args.root, args.declaration, args.output)
    print(json.dumps({'status': model['status'],
        'model': {'ref': path.relative_to(args.root.resolve()).as_posix(), 'sha256': W.sha(path)},
        'reused_saved_model': reused}, allow_nan=False))


if __name__ == '__main__':
    main()
