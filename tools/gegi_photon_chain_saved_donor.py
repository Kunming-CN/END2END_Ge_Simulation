"""A donor-only normalized Student-t extracted from one saved base floor.

The old ordered mean, Student-t scale and df are copied exactly. No derivative,
SVD, new metric, fit, native response or physical atom is constructed. Original
mode/order/floor probabilities are provenance, never an inherited new weight.
An independent real target model must define the physical stratum elsewhere.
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

KIND = 'gegi_saved_photon_chain_student_t_donor_v1'
DECLARATION_KIND = KIND+'_declaration'
AVAILABLE = 'available_numerical_student_t_proposal'
OLD_ORDER = ['r1_x_mm', 'r1_y_mm', 'r1_z_mm', 'r2_x_mm', 'r2_y_mm', 'r2_z_mm',
             'second_deposit_keV', 'onset_ns']
PARAMETER_ORDER = ['vertex_0_x_mm', 'vertex_0_y_mm', 'vertex_0_z_mm',
                   'vertex_1_x_mm', 'vertex_1_y_mm', 'vertex_1_z_mm',
                   'last_deposit_keV', 'first_interaction_onset_ns']
UNITS = ['mm']*6+['keV', 'ns']
SCOPE = ('One explicitly identified saved base_student_t_floor_v1 numerical donor in physical-ordered '
    'escape8 coordinates, retaining its original ADC/native/clock provenance and unresolved fit state. '
    'No atom, physical target, new fit COMPLETE, metric factorization, density/prior, mixture mass or '
    'source inference is supplied. Old floor/order/mode masses are not inherited as new weights. '
    'A separate explicitly bound genuine target model defines physics; all continuous support remains untruncated.')


class _Unavailable(ValueError):
    pass


def _need(condition, message):
    if not condition:
        raise _Unavailable(message)


def _positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0.


def _pointer(document, pointer):
    _need(type(pointer) is str and pointer.startswith('/'), 'Declare the exact saved subcomponent JSON pointer')
    tokens = [token.replace('~1', '/').replace('~0', '~') for token in pointer[1:].split('/')]
    _need(len(tokens)==9 and tokens[0]=='models' and tokens[2]=='modes' and
          tokens[4]=='continuous_model' and tokens[5]=='components' and tokens[7]=='subcomponents',
          'Select an existing explicit mode/continuous-model/order/subcomponent path; no shape search is performed')
    indices = []
    for token in (tokens[3], tokens[6], tokens[8]):
        _need(token.isdecimal() and str(int(token))==token, 'Use canonical nonnegative saved array indices')
        indices.append(int(token))
    stratum = document['models'][tokens[1]]; mode = stratum['modes'][indices[0]]
    continuous = mode['continuous_model']; order = continuous['components'][indices[1]]
    return tokens[1], indices, stratum, mode, continuous, order, order['subcomponents'][indices[2]]


def component_model(root, declaration_binding):
    """Extract a saved base t and its measured-coordinate contract, or unavailable.

    The declaration binds ``model_pack`` and explicitly names ``stratum_id``,
    ``mode_id``, ``interaction_order`` and ``subcomponent_pointer``. Only existing
    physical-ordered two-vertex escape base floors are supported. Shape and df
    overrides are not accepted; the stored scale is already scaled, not a t
    covariance to convert. This call does no Cholesky, SVD, fitting or sampling.
    """
    root = Path(root).resolve(); files = {}; documents = {}
    base = {'kind':KIND, 'status':'unavailable_saved_numerical_donor',
        'declaration':deepcopy(declaration_binding), 'proposal_source_kind':'saved_base_student_t_donor',
        'donor_only':True, 'target_model_eligible':False, 'fit_complete':None, 'saved_case_complete':None,
        'stratum':None, 'center':None, 'student_t_scale_matrix':None, 'df':None,
        'normalized_student_t':None, 'compatibility_contract':None, 'guidance_origin':None,
        'input_bindings':[], 'source_sha256':{'tools/'+Path(__file__).name:W.sha(__file__),
            'tools/gegi_photon_chain_proposal.py':W.sha(normalized.__file__),
            'tools/gegi_latent_history_proposal.py':W.sha(Path(__file__).with_name('gegi_latent_history_proposal.py'))},
        'new_shape_factorizations':0, 'new_fits':0, 'new_native':0, 'new_scores':0, 'scope':SCOPE}

    def bound(item):
        _need(type(item) is dict and set(item)=={'ref', 'sha256'}, 'Use exact saved ref/SHA256 bindings')
        path = W.safe_path(root, item['ref'])
        if item['ref'] not in files:
            _need(path.is_file() and W.sha(path)==item['sha256'], 'A saved donor input is missing or changed: '+item['ref'])
            files[item['ref']] = deepcopy(item)
        else:
            _need(files[item['ref']]==item, 'One donor input has conflicting hashes')
        return path

    def read(item):
        path = bound(item)
        if item['ref'] not in documents:
            documents[item['ref']] = W.read(path)
        return documents[item['ref']]

    try:
        _need(root==W.ROOT, 'Read the saved donor in this existing project')
        declaration = read(declaration_binding)
        _need(declaration.get('kind')==DECLARATION_KIND and
              'df' not in declaration and 'scale_multiplier' not in declaration,
              'Declare one saved donor without replacing its stored df or scale')
        base.update(model_pack=deepcopy(declaration['model_pack']),
            guidance_origin={'kind':'requested_saved_base_student_t_floor',
                **{key:deepcopy(declaration[key]) for key in
                   ('model_pack', 'stratum_id', 'mode_id', 'interaction_order', 'subcomponent_pointer')},
                'source_evidence_status':'not_yet_validated'})
        packet = read(declaration['model_pack'])
        _need(packet.get('kind')=='gegi_multimode_shaped_proposal_models_v1' and
              packet['status']=='prepared_models_only', 'Use the sealed saved shaped-proposal model packet')
        stratum_id, indices, branch, mode, continuous, order, floor = _pointer(packet, declaration['subcomponent_pointer'])
        interaction_order = declaration['interaction_order']
        _need(stratum_id==declaration['stratum_id'] and mode['mode_id']==declaration['mode_id'] and
              packet['mode_ids'][indices[0]]==mode['mode_id'] and
              branch['kind']=='gegi_multimode_latent_proposal_v1' and branch['branch']=='escape' and
              continuous['kind']=='gegi_measured_latent_history_proposal_v1' and continuous['branch']=='escape' and
              branch['latent_order']==continuous['latent_order']==OLD_ORDER and
              interaction_order in ([0, 1], [1, 0]) and order['site_permutation']==interaction_order and
              order['marginal_indices']==([0, 1, 2, 4, 5, 6, 7, 8] if interaction_order==[0, 1] else [4, 5, 6, 0, 1, 2, 3, 8]) and
              floor.get('kind')=='base_student_t_floor_v1',
              'Use this exact saved physical-order escape8 base t; nonlinear/atomic/different-measure components are unsupported')
        center = np.asarray(floor['mean'], dtype=float); scale = np.asarray(floor['student_t_scale_matrix'], dtype=float)
        _need(center.shape==(8,) and scale.shape==(8, 8) and np.isfinite(center).all() and np.isfinite(scale).all() and
              _positive(continuous['df']) and _positive(continuous['scale_multiplier']),
              'The saved base t must retain its complete finite mean/scale and original positive df')
        bundle = read(packet['shape_bundle']); shape = continuous['numerical_shape']
        matches = [row for row in bundle['modes'] if row['mode_id']==mode['mode_id']]
        _need(len(matches)==1, 'The exact saved donor mode is missing from its full-context shape bundle')
        mode_shape = matches[0]; timing = shape['interaction_timing']
        _need(bundle.get('kind')=='gegi_multimode_full_context_flight_shapes_v1' and
              bundle['status']=='available' and mode_shape['status']=='available' and
              bundle['position_frame']==mode_shape['position_frame']=='canonical_native_detector_local_mm' and
              bundle['units']=={'positions':'mm', 'energies':'keV', 'onset':'ns', 'signal':'V'} and
              bundle['proposal_onset_reference']==mode_shape['proposal_onset_reference']=='first_interaction' and
              shape['binding']==packet['shape_bundle'] and shape['mode_id']==mode['mode_id'] and
              timing==mode_shape['interaction_timing'] and timing['kind']=='ordered_photon_flight_v1' and
              timing['onset_reference']=='first_interaction_relative_to_trigger_ns' and
              timing['delay_rule']=='norm(r_second-r_first)/speed_mm_per_ns' and timing['speed_mm_per_ns']==299.792458,
              'Keep the proven original first-interaction relative clock and complete intervertex L/c, without a new clock transform')
        adc = packet['source_adc_identity']; measured_binding = adc['input_binding']['candidate_observation']
        observed = read(measured_binding); archive = adc['input_binding']['candidate_archive']; bound(archive)
        _need(adc==bundle['source_adc_identity']==continuous['fit']['source_adc_identity'] and
              packet['native_response_identity']==bundle['native_response_identity']==branch['native_response_identity'] and
              packet['original_trigger_id']==bundle['original_trigger_id']==branch['original_trigger_id']==observed['original_trigger_id'] and
              observed['archive_adc_sha256']==adc['archive_adc_sha256'] and
              bundle['observation_binding']==shape['observation_binding']==archive and
              continuous['fit']['cells']==mode_shape['cells'],
              'Retain the actual original ADC/archive/record, all34 native identity and saved cell slots')
        for item in packet['input_bindings']+bundle['input_bindings']:
            bound({'ref':item['ref'], 'sha256':item['sha256']})
        for item in packet['physical_inputs'].values():
            if type(item) is dict:bound(item)
            elif type(item) is list:
                for entry in item:bound(entry)
        full = bundle['full_context']; times = np.asarray(full['sample_times_ns'], dtype='<f8')
        _need(times.ndim==1 and len(times)>0 and np.isfinite(times).all() and np.all(np.diff(times)>0) and
              full['shape']==[34, len(times)] and math.isfinite(observed['trigger_time_ns']),
              'The donor needs the full original all34 sample clock, not only an old fitting crop')
        clock = {'external_origin':'original_trigger', 'trigger_time_ns':observed['trigger_time_ns'],
            'free_last_coordinate':'first_interaction_onset_ns_relative_to_original_trigger',
            'internal_flight':'complete_intervertex_L_over_c', 'source_to_first_flight_added':False}
        contract = {'original_trigger_id':packet['original_trigger_id'], 'vertex_count':2, 'branch':'escape',
            'parameter_order':deepcopy(PARAMETER_ORDER), 'parameter_units':deepcopy(UNITS),
            'archive':deepcopy(archive), 'archive_adc_sha256':adc['archive_adc_sha256'],
            'archive_record_sha256':observed['archive_record_sha256'], 'observed_volts_sha256':full['voltage_sha256'],
            'full_shape':deepcopy(full['shape']), 'sample_times_ns_sha256':sha256(times.tobytes()).hexdigest(),
            'native_response_identity':deepcopy(packet['native_response_identity']),
            'geometry':deepcopy(packet['physical_inputs']['geometry']), 'clock':clock}
        origin = {'kind':'saved_shaped_proposal_base_student_t_floor', 'model_pack':deepcopy(declaration['model_pack']),
            'subcomponent_pointer':declaration['subcomponent_pointer'], 'shape_bundle':deepcopy(packet['shape_bundle']),
            'stratum_id':stratum_id, 'mode_id':mode['mode_id'], 'mode_index':indices[0],
            'component_index':indices[1], 'subcomponent_index':indices[2], 'interaction_order':deepcopy(interaction_order),
            'source_mm':deepcopy(packet['source_mm']), 'incident_keV':branch['incident_keV'], 'branch':'escape',
            'cells':deepcopy(continuous['fit']['cells']), 'position_frame':bundle['position_frame'],
            'source_fit_status':deepcopy(mode_shape['source_fit_status']),
            'original_fit_bindings':deepcopy(branch['original_fit_bindings']),
            'saved_df':continuous['df'], 'saved_scale_multiplier_already_applied':continuous['scale_multiplier'],
            'old_mode_mass':mode['mass'], 'old_order_mass':order['mass'],
            'old_subcomponent_mass':floor['mass'], 'old_subcomponent_log_mass':floor['log_mass'],
            'old_masses_inherited':False, 'atom_identity_available':False,
            'stored_scale_rule':'The saved Student-t scale is copied exactly; no multiplier/covariance conversion/refactorization is applied.',
            'coordinate_rule':'The saved mean8/scale8 already follow physical interaction order. Parameter names change; matrix/coordinates are not permuted.',
            'original_producer_sha256':deepcopy(packet['producer_sha256'])}
        child = {'kind':normalized.KIND, 'status':AVAILABLE, 'source_model_kind':KIND,
            'donor_declaration':deepcopy(declaration_binding), 'donor_only':True, 'stratum':None,
            'center':deepcopy(floor['mean']), 'student_t_scale_matrix':deepcopy(floor['student_t_scale_matrix']),
            'df':continuous['df'], 'parameter_order':deepcopy(PARAMETER_ORDER), 'parameter_units':deepcopy(UNITS)}
        base.update(status=AVAILABLE, original_trigger_id=packet['original_trigger_id'],
            center=deepcopy(floor['mean']), student_t_scale_matrix=deepcopy(floor['student_t_scale_matrix']),
            df=continuous['df'], parameter_order=deepcopy(PARAMETER_ORDER), parameter_units=deepcopy(UNITS),
            normalized_student_t=child, compatibility_contract=contract, guidance_origin=origin,
            source_inputs={'archive':deepcopy(archive), 'geometry':deepcopy(packet['physical_inputs']['geometry']),
                'physical_inputs':deepcopy(packet['physical_inputs']), 'source_adc_identity':deepcopy(adc),
                'candidate_observation':deepcopy(measured_binding), 'native_response_identity':deepcopy(packet['native_response_identity'])})
    except (_Unavailable, OSError, KeyError, IndexError, TypeError, ValueError, W.ControlError) as error:
        base.update(status='unavailable_saved_numerical_donor', reason=str(error))
    return {**base, 'input_bindings':list(files.values())}


def _continuous(model):
    if (model.get('kind')!=KIND or model.get('status')!=AVAILABLE or model.get('donor_only') is not True or
        model.get('target_model_eligible') is not False):
        raise ValueError('Only the exact available saved numerical donor can guide a continuous proposal')
    child = model['normalized_student_t']
    if (child.get('source_model_kind')!=KIND or child['donor_declaration']!=model['declaration'] or
        child.get('donor_only') is not True or child['stratum'] is not None or any(child[key]!=model[key] for key in
        ('center', 'student_t_scale_matrix', 'df', 'parameter_order', 'parameter_units'))):
        raise ValueError('Keep the normalized Student-t core bound to the unchanged saved donor shape')
    return child


def logq(model, free_vector):
    return normalized.logq(_continuous(model), free_vector)


def sample(model, draw_count, seed):
    packet = normalized.sample(_continuous(model), draw_count, seed); digest = W.digest(model)
    for row in packet['samples']:
        row['normalized_student_t_core_sample_id'] = row['sample_id']
        row['sample_id'] = f'{KIND}:{digest}:{seed}:{row["sample_index"]}'; row['proposal_sha256'] = digest
    packet.update(kind=KIND+'_samples', proposal=deepcopy(model), proposal_sha256=digest,
        donor_only=True, target_model_eligible=False, guidance_origin=deepcopy(model['guidance_origin']), scope=SCOPE)
    return packet


def build(root, declaration_path, output):
    """Save an explicitly requested donor once; reopen without extracting again."""
    root, declaration_path, output = (Path(path).resolve() for path in (root, declaration_path, output))
    W.require(root==W.ROOT and declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local') and
              output!=root/'.local', 'Keep the declared numerical donor in a separate local model file.')
    declared = {'ref':declaration_path.relative_to(root).as_posix(), 'sha256':W.sha(declaration_path)}
    if output.exists():
        model = W.read(output)
        W.require(model.get('kind')==KIND and model['declaration']==declared, 'Preserve a different saved numerical donor.')
        for item in model['input_bindings']:
            path = W.safe_path(root, item['ref'])
            W.require(path.is_file() and W.sha(path)==item['sha256'], 'A saved donor input changed: '+item['ref'])
        reused = True
    else:
        model = component_model(root, declared); W.write(output, model, fresh=True); reused = False
    return {'kind':KIND, 'status':model['status'], 'reason':model.get('reason'),
        'model':{'ref':output.relative_to(root).as_posix(), 'sha256':W.sha(output)},
        'reused_saved_model':reused, 'donor_only':True, 'target_model_eligible':False,
        'new_shape_factorizations':0, 'new_fits':0, 'new_native':0, 'new_scores':0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('build',))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True); parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); print(json.dumps(build(args.root, args.declaration, args.output), allow_nan=False))


if __name__=='__main__':
    main()
