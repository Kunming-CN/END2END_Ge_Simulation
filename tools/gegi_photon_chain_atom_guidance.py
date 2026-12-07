"""Saved full9 conditional-energy guidance for the complete current atom roster.

The existing measured conditional-atom helper supplies all Schur/Gaussian
scores and its normalized categorical mixture.  This wrapper never builds a
mode, covariance, Jacobian or nonlinear-energy fit.  The original physical p_j
is retained separately; only the numerical table passed to that helper uses
b_j=p_j/fsum(all p).  Its explicitly declared positive physical_mass_fraction
is a numerical support fraction, not a physical atom/source/order prior.

Current nonlinear empirical energies come from the saved complete roster.
The old two-order continuous responsibilities guide energy scores only; they
do not replace the actual continuous q or add a physical permutation weight.
The unchanged target remains the sole physical rho.  A caller selects with the
same original uniform through the complete-roster selector, retaining positive
mass/CDF failures as unknown rather than trimming or redrawing.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np

import scenario_workflow as W

KIND = 'gegi_complete_atom_conditional_energy_guidance_v1'
MODEL_AVAILABLE = 'available_saved_full9_atom_guidance'
AVAILABLE = 'available_complete_atom_guidance'
FULL_ORDER = ['x1_mm', 'y1_mm', 'z1_mm', 'energy1_keV',
    'x2_mm', 'y2_mm', 'z2_mm', 'energy2_keV', 'onset_ns']
SCOPE = ('Numerical conditional-energy guidance for a complete current original '
    'empirical-atom roster, using one explicitly bound complete saved full9 mode '
    'and both of its stored order components. Original physical masses/identities '
    'and unresolved fit state remain. No physical ADC likelihood, source/atom/order '
    'prior, new fit/covariance, altered continuous proposal, calibrated uncertainty '
    'or scientific convergence is supplied.')


class _Unavailable(ValueError):
    pass


def _need(condition, message):
    if not condition:
        raise _Unavailable(message)


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _orders(branch):
    old = ['r1_x_mm', 'r1_y_mm', 'r1_z_mm', 'r2_x_mm', 'r2_y_mm', 'r2_z_mm']
    new = [f'vertex_{i}_{axis}_mm' for i in range(2) for axis in ('x', 'y', 'z')]
    units = ['mm']*6
    if branch == 'escape':
        old.append('second_deposit_keV'); new.append('last_deposit_keV'); units.append('keV')
    return old+['onset_ns'], new+['first_interaction_onset_ns'], units+['ns']


def model(root, source_binding):
    """Read {document:{ref,sha256},json_pointer} naming a complete base_model.

    The pointer is /models/<stratum>/modes/<original-index>/base_model.  Source
    arrays are copied, not refit/factorized.  Actual GDML/native identity is
    checked by the existing coordinate-evidence metadata helper; nonidentity
    frames stay unsupported instead of guessing a transform.
    """
    import gegi_physical_history_native as bridge

    root = Path(root).resolve(); files = {}; documents = {}
    result = {'kind': KIND+'_model', 'status': 'unknown_saved_full9_atom_guidance',
        'source_binding': deepcopy(source_binding), 'guidance_only': True, 'target_model_eligible': False,
        'continuous_energy_guide': None, 'compatibility_contract': None, 'guidance_origin': None,
        'input_bindings': [], 'source_sha256': {'tools/'+Path(__file__).name: W.sha(__file__),
            'tools/gegi_measured_conditional_atom_proposal.py': W.sha(Path(__file__).with_name('gegi_measured_conditional_atom_proposal.py')),
            'tools/gegi_latent_history_proposal.py': W.sha(Path(__file__).with_name('gegi_latent_history_proposal.py')),
            'tools/gegi_physical_history_native.py': W.sha(bridge.__file__)}, 'scope': SCOPE}

    def bound(item):
        _need(type(item) is dict and set(item) == {'ref', 'sha256'}, 'Use exact saved guidance input bindings')
        path = W.safe_path(root, item['ref'])
        if item['ref'] not in files:
            _need(path.is_file() and W.sha(path) == item['sha256'], 'A saved guidance input is missing or changed: '+item['ref'])
            files[item['ref']] = deepcopy(item)
        else:
            _need(files[item['ref']] == item, 'One guidance input has conflicting hashes')
        return path

    def read(item):
        path = bound(item)
        if item['ref'] not in documents:
            documents[item['ref']] = W.read(path)
        return documents[item['ref']]

    try:
        _need(root == W.ROOT and type(source_binding) is dict and set(source_binding) == {'document', 'json_pointer'},
            'Bind the complete saved mode in this existing project')
        packet = read(source_binding['document']); pointer = source_binding['json_pointer']
        _need(type(pointer) is str and pointer.startswith('/'), 'Use an explicit saved complete-mode JSON pointer')
        tokens = [x.replace('~1', '/').replace('~0', '~') for x in pointer[1:].split('/')]
        _need(len(tokens) == 5 and tokens[0] == 'models' and tokens[2] == 'modes' and
            tokens[3].isdecimal() and str(int(tokens[3])) == tokens[3] and tokens[4] == 'base_model',
            'Select the existing complete base_model, not an atom-less marginal floor or a searched best mode')
        stratum_id = tokens[1]; mode_index = int(tokens[3]); outer = packet['models'][stratum_id]
        mode = outer['modes'][mode_index]; continuous = mode['base_model']; branch = continuous['branch']
        old_order, new_order, units = _orders(branch)
        bundle = read(packet['shape_bundle']); fit = continuous['fit']; shape = continuous['numerical_shape']
        matches = [row for row in bundle['modes'] if row['mode_id'] == mode['mode_id']]
        _need(packet['kind'] == 'gegi_multimode_shaped_proposal_models_v1' and packet['status'] == 'prepared_models_only' and
            packet['mode_ids'][mode_index] == mode['mode_id'] and len(matches) == 1 and
            outer['kind'] == 'gegi_multimode_latent_proposal_v1' and continuous['kind'] == 'gegi_measured_latent_history_proposal_v1' and
            branch in ('absorption', 'escape') and outer['branch'] == branch and outer['latent_order'] == continuous['latent_order'] == old_order and
            fit['full_parameter_order'] == bundle['full_parameter_order'] == FULL_ORDER and
            bundle['kind'] == 'gegi_multimode_full_context_flight_shapes_v1' and bundle['status'] == 'available' and matches[0]['status'] == 'available' and
            fit['covariance_eligibility']['eligible'] is True and
            shape['binding'] == packet['shape_bundle'] and shape['mode_id'] == mode['mode_id'] and
            bundle['units'] == {'positions': 'mm', 'energies': 'keV', 'onset': 'ns', 'signal': 'V'} and
            fit['position_frame'] == bundle['position_frame'] == 'canonical_native_detector_local_mm' and
            bundle['proposal_onset_reference'] == 'first_interaction' and
            shape['interaction_timing'] == matches[0]['interaction_timing'] and
            shape['interaction_timing']['onset_reference'] == 'first_interaction_relative_to_trigger_ns' and
            shape['interaction_timing']['delay_rule'] == 'norm(r_second-r_first)/speed_mm_per_ns' and
            shape['interaction_timing']['speed_mm_per_ns'] == 299.792458,
            'Keep the full original mode, both order metrics, exact units/native frame and first-interaction flight clock')
        _need([row['site_permutation'] for row in continuous['components']] == [[0, 1], [1, 0]] and
            [row['site_permutation'] for row in shape['order_shapes']] == [[0, 1], [1, 0]],
            'The complete saved guide must retain its two original order components')
        mapping = []
        for component, ordered_shape in zip(continuous['components'], shape['order_shapes'], strict=True):
            order = component['site_permutation']; indices = [4*site+axis for site in order for axis in range(3)]
            if branch == 'escape':
                indices.append(4*order[1]+3)
            indices.append(8)
            mean = np.asarray(ordered_shape['mean']); covariance = np.asarray(ordered_shape['joint_metric'])
            _need(component['marginal_indices'] == indices and mean.shape == (9,) and covariance.shape == (9, 9) and
                np.isfinite(mean).all() and np.isfinite(covariance).all(), 'Keep the finite saved full9 arrays and actual order-specific conditioning indices')
            mapping.append({'site_permutation': deepcopy(order), 'continuous_full9_indices': indices,
                'excluded_energy_indices': [4*order[0]+3]+([4*order[1]+3] if branch == 'absorption' else [])})
        adc = packet['source_adc_identity']; observed = read(adc['input_binding']['candidate_observation'])
        archive = adc['input_binding']['candidate_archive']; bound(archive)
        _need(packet['original_trigger_id'] == bundle['original_trigger_id'] == observed['original_trigger_id'] and
            adc == bundle['source_adc_identity'] == fit['source_adc_identity'] and
            packet['native_response_identity'] == bundle['native_response_identity'] == outer['native_response_identity'] and
            observed['archive_adc_sha256'] == adc['archive_adc_sha256'] and bundle['observation_binding'] == archive,
            'The full9 guide must keep its original all34 ADC/native identity')
        native_plan_binding = outer['original_fit_bindings']['native_plan']; native_plan_path = bound(native_plan_binding)
        native_plan = read(native_plan_binding)
        request_binding = {'ref': (native_plan_path.parent/'native-request.json').relative_to(root).as_posix(),
            'sha256': native_plan['native_request_sha256']}
        request = read(request_binding); geometry = packet['physical_inputs']['geometry']; bound(geometry)
        _need(bridge.admission.native_response_identity(request, field_precision_bits=packet['native_response_identity']['field_precision_bits']) == packet['native_response_identity'],
            'The actual saved request must retain the guide native/model/field identity')
        coordinates = bridge.coordinate_evidence({'bindings': {'geometry': geometry}}, request)
        _need(coordinates['status'] == 'verified_exact_identity' and coordinates['positions_copied_without_transform'] is True,
            'The numerical guide requires the existing proved canonical world/native identity')
        for key in ('authority', 'native_deposit_implementation', 'existing_transport_extractor'):
            bound(coordinates[key])
        bound({'ref': request['model_ref'], 'sha256': request['model_sha256']}); bound(packet['physical_inputs']['kernel'])
        full = bundle['full_context']; times = np.asarray(full['sample_times_ns'], dtype='<f8')
        _need(times.ndim == 1 and len(times) > 0 and np.isfinite(times).all() and np.all(np.diff(times) > 0.) and
            full['shape'] == [34, len(times)], 'Keep the complete finite original ADC clock in the guidance identity')
        contract = {'original_trigger_id': packet['original_trigger_id'], 'vertex_count': 2, 'branch': branch,
            'parameter_order': new_order, 'parameter_units': units, 'archive': deepcopy(archive),
            'archive_adc_sha256': adc['archive_adc_sha256'], 'archive_record_sha256': observed['archive_record_sha256'],
            'observed_volts_sha256': full['voltage_sha256'], 'full_shape': deepcopy(full['shape']),
            'sample_times_ns_sha256': sha256(times.tobytes()).hexdigest(),
            'native_response_identity': deepcopy(packet['native_response_identity']), 'geometry': deepcopy(geometry),
            'clock': {'external_origin': 'original_trigger', 'trigger_time_ns': observed['trigger_time_ns'],
                'free_last_coordinate': 'first_interaction_onset_ns_relative_to_original_trigger',
                'internal_flight': 'complete_intervertex_L_over_c', 'source_to_first_flight_added': False}}
        result.update(status=MODEL_AVAILABLE, continuous_energy_guide=deepcopy(continuous), compatibility_contract=contract,
            source_family={'source_mm': deepcopy(packet['source_mm']), 'incident_keV': outer['incident_keV'],
                'branch': branch, 'vertex_count': 2}, original_trigger_id=packet['original_trigger_id'],
            parameter_order=new_order, parameter_units=units, old_latent_order=old_order,
            variable_mapping={'new_to_old_latent_indices': list(range(len(new_order))), 'order_conditions': mapping,
                'rule': 'Both free vectors already follow physical interaction order. Stored site_permutation maps each full9 guide; no vertex sorting, target-order selection or coordinate permutation is performed.'},
            coordinate_evidence=coordinates,
            guidance_origin={'model_pack': deepcopy(source_binding['document']), 'model_pointer': pointer,
                'stratum_id': stratum_id, 'mode_id': mode['mode_id'], 'mode_index': mode_index,
                'shape_bundle': deepcopy(packet['shape_bundle']), 'original_fit_bindings': deepcopy(outer['original_fit_bindings']),
                'source_fit_status': deepcopy(matches[0]['source_fit_status']), 'native_request': request_binding,
                'kernel': deepcopy(packet['physical_inputs']['kernel']), 'position_frame': bundle['position_frame'],
                'saved_df': continuous['df'], 'saved_scale_multiplier': continuous['scale_multiplier'],
                'scale_rule': 'The existing helper applies the saved scale_multiplier squared once to full9 joint_metric; stored continuous t scales are unchanged.',
                'old_outer_mode_mass_used': False, 'order_masses_role': 'Saved numerical guide responsibilities only; not physical priors or the actual continuous q.'})
    except (_Unavailable, OSError, KeyError, IndexError, TypeError, ValueError, W.ControlError) as error:
        result.update(status='unknown_saved_full9_atom_guidance', reason=str(error))
    return {**result, 'input_bindings': list(files.values())}


def distribution(guidance_model, saved_roster, free_vector, *, physical_mass_fraction):
    """Score the saved complete roster once through the EXISTING conditional helper.

    Physical p_j and original identities remain in returned atoms. The helper's
    numerical table alone receives b=p/S. Its guided output is normalized over
    that same complete table in log space; positive mass loss stays unknown.
    CDF/selection uses the caller's common complete-roster selector and original u.
    """
    import gegi_measured_conditional_atom_proposal as conditional

    if (type(physical_mass_fraction) not in (int, float) or not math.isfinite(physical_mass_fraction) or
        not 0. < physical_mass_fraction <= 1.):
        raise ValueError('Explicitly declare a positive numerical physical_mass_fraction <=1; it is not a physical prior')
    result = {'kind': KIND, 'status': 'unknown_complete_atom_guidance', 'physical_mass_fraction': physical_mass_fraction,
        'source_binding': deepcopy(guidance_model.get('source_binding')), 'guidance_model_sha256': _digest(guidance_model),
        'saved_roster_sha256': saved_roster.get('roster_sha256'), 'atoms': [], 'normalization': None,
        'diagnostics': None, 'variable_mapping': deepcopy(guidance_model.get('variable_mapping')),
        'actual_continuous_q_modified': False, 'physical_target_modified': False, 'scope': SCOPE}
    for row in saved_roster.get('full_roster', []):
        result['atoms'].append({**{key: deepcopy(row[key]) for key in
            ('atom_index', 'identity', 'conditional_atom_mass', 'first_deposit_keV', 'intermediate_keV') if key in row},
            'physical_normalized_mass': None, 'q_atom_mass': None, 'logq_atom': None,
            'q_atom_is_negative_infinity': False, 'informed_atom_mass': None, 'log_energy_proposal_score': None})
    if saved_roster.get('zero_target_cemetery') is True and saved_roster.get('known_zero_support') is True:
        return {**result, 'status': 'known_zero_cemetery', 'zero_target_cemetery': True,
            'support_evidence': deepcopy(saved_roster.get('support_evidence')),
            'reason': 'The existing proved target-zero cemetery needs no numerical energy score.'}
    try:
        _need(guidance_model.get('kind') == KIND+'_model' and guidance_model.get('status') == MODEL_AVAILABLE and
            saved_roster.get('roster_complete') is True and saved_roster.get('full_roster'),
            'Use the complete saved full9 guide and actual complete physical roster; no missing data or unknown support is dropped')
        family = guidance_model['source_family']; branch = family['branch']; point = np.asarray(free_vector, dtype=float)
        _need(point.shape == (8 if branch == 'escape' else 7,) and np.isfinite(point).all() and
            saved_roster['incident_keV'] == family['incident_keV'] and saved_roster['source_mm'] == family['source_mm'] and
            saved_roster['vertex_count'] == 2 and point[:6].reshape(2, 3).tolist() == saved_roster['vertices_mm'],
            'Keep the explicit source/line, physical-ordered continuous coordinates and saved roster geometry')
        original = saved_roster['full_roster']; masses = [row['conditional_atom_mass'] for row in original]
        _need([row['atom_index'] for row in original] == list(range(len(original))) and
            all(type(p) in (int, float) and math.isfinite(p) and p >= 0. for p in masses),
            'Retain every original current index and physical mass in order')
        total = math.fsum(masses)
        _need(math.isfinite(total) and total > 0., 'A complete positive physical mass sum is required; missing support is not a zero')
        baseline = [p/total for p in masses]
        _need(all(p == 0. or b > 0. and math.isfinite(b) for p, b in zip(masses, baseline, strict=True)),
            'Positive physical mass underflowed in the complete numerical baseline')
        adapter = {'atoms': [{'atom_index': row['atom_index'], 'identity': deepcopy(row['identity']),
            'conditional_atom_mass': b, 'first_deposit_keV': row['first_deposit_keV'],
            'intermediate_keV': row['intermediate_keV']} for row, b in zip(original, baseline, strict=True)]}
        guided = conditional.build_distribution(adapter, guidance_model['continuous_energy_guide'], point,
            physical_mass_fraction=physical_mass_fraction)
        _need([row['atom_index'] for row in guided['atoms']] == list(range(len(original))),
            'The existing conditional helper must preserve the full current atom index ledger')
        logs = np.asarray([-math.inf if row['logq_atom'] is None else row['logq_atom'] for row in guided['atoms']])
        log_sum = conditional._logsumexp(logs)
        _need(math.isfinite(log_sum), 'The complete guided numerical distribution has no finite normalizer')
        conditions = guided['diagnostics']['permutation_conditions']
        _need(len(conditions) == 2 and all(np.isfinite(condition['conditional_energy_mean_keV']).all() and
            np.isfinite(condition['conditional_energy_metric_keV2']).all() and
            math.isfinite(condition['log_responsibility']) for condition in conditions) and
            all(math.isfinite(row['log_energy_proposal_score']) for row in guided['atoms']),
            'A declared order/atom energy score is numerically unavailable; do not drop it or serialize a fake zero')
        log_sum = float(log_sum); probabilities = np.exp(logs-log_sum)
        for output, source, guided_row, b, probability, log_probability in zip(result['atoms'], original, guided['atoms'], baseline, probabilities, logs-log_sum, strict=True):
            output.update({'atom_index': source['atom_index'], 'identity': deepcopy(source['identity']),
                'conditional_atom_mass': source['conditional_atom_mass'], 'physical_normalized_mass': b,
                'first_deposit_keV': source['first_deposit_keV'], 'intermediate_keV': source['intermediate_keV'],
                'q_atom_mass': float(probability), 'logq_atom': float(log_probability) if math.isfinite(float(log_probability)) else None,
                'q_atom_is_negative_infinity': source['conditional_atom_mass'] == 0.,
                'informed_atom_mass': guided_row['informed_atom_mass'],
                'informed_mass_linear_underflow': source['conditional_atom_mass'] > 0. and guided_row['informed_atom_mass'] == 0.,
                'log_energy_proposal_score': guided_row['log_energy_proposal_score']})
        lost = [row['atom_index'] for row in result['atoms'] if row['conditional_atom_mass'] > 0. and
            (row['q_atom_mass'] <= 0. or not math.isfinite(row['q_atom_mass']) or row['logq_atom'] is None)]
        result['normalization'] = {'physical_mass_sum': total, 'baseline_mass_sum': math.fsum(baseline),
            'guided_complete_log_normalizer': log_sum, 'proposal_mass_sum': math.fsum(float(p) for p in probabilities),
            'positive_q_loss_indices': lost, 'physical_masses_modified': False, 'subset_normalization': False,
            'rule': 'The existing helper receives b=p/S only as a numerical table; complete output q is normalized in log space. Original physical p remains unchanged for rho.'}
        _need(not lost and all(row['q_atom_mass'] == 0. for row in result['atoms'] if row['conditional_atom_mass'] == 0.),
            'A positive original atom lost guided support, or a zero physical atom gained mass; retain the whole conditional draw unknown')
        result.update(status=AVAILABLE, diagnostics=deepcopy(guided['diagnostics']),
            conditional_helper_bindings=deepcopy(guided['bindings']),
            numerical_energy_score_measure='dE_first in keV' if branch == 'escape' else 'dE_first dE_second in keV^2',
            categorical_measure='Original empirical atom counting coordinate; q_atom is dimensionless.',
            helper_table_mass_semantics='conditional_atom_mass inside the temporary helper table is b=p/S, not a changed physical mass.',
            conditional_helper_bindings_scope='Legacy physical_atoms_sha256 names the temporary numerical b table; original physical-roster provenance remains saved_roster_sha256.',
            guidance_continuous_logq_is_not_actual_q=True,
            atoms_sha256=_digest(result['atoms']), reason=None)
    except (_Unavailable, KeyError, IndexError, TypeError, ValueError, W.ControlError, np.linalg.LinAlgError, FloatingPointError) as error:
        result.update(status='unknown_complete_atom_guidance', reason=str(error))
    return result
