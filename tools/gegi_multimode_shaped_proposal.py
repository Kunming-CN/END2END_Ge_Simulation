"""Prepare complete-mode numerical q from a bound full-context shape bundle.

Both continuous source projections and conditional atom guidance use the same
per-mode, per-order shapes. Existing complete-mixture sampling/density functions
are reused unchanged. Preparation never samples, fits native responses, scores
ADC data, draws noise, registers a study or changes any existing history's q.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import numpy as np

import gegi_atom_aware_continuous_proposal as informed
import gegi_candidate_latent_prepare as declared
import gegi_multimode_full_context as shapes
import gegi_multimode_latent_proposal as multimode

base = multimode.base
W = base.W
KIND = 'gegi_multimode_shaped_proposal_models_v1'

# These are the existing complete-mixture contracts, with no alternate density
# evaluator or sampled-mode/child denominator introduced by this adapter.
continuous_terms = multimode.continuous_terms
sample_stratum = multimode.sample_stratum
atom_distribution = multimode.atom_distribution
log_joint_q = multimode.log_joint_q


def load_bundle(packet, binding):
    """Authenticate a complete bound bundle against the sealed packet once."""
    W.require(packet.get('kind') == multimode.FIT_KIND and packet['status'] == 'available'
        and not packet['unavailable_modes'] and packet['modes'],
        'Keep incomplete native mode guidance unavailable; do not select a subset.')
    bundle = W.read(base._bound(binding))
    mode_ids = [mode['mode_id'] for mode in packet['modes']]
    W.require(bundle.get('kind') == shapes.KIND and bundle['status'] == 'available'
        and bundle['original_trigger_id'] == packet['original_trigger_id']
        and bundle['source_fit_status'] == packet['source_fit_status']
        and bundle['original_fit_bindings'] == packet['bindings']
        and bundle['source_adc_identity'] == packet['source_adc_identity']
        and bundle['native_response_identity'] == packet['native_response_identity']
        and bundle['position_frame'] == packet['position_frame']
        and bundle['full_parameter_order'] == packet['full_parameter_order']
        and bundle['candidate_mode_ledger'] == packet['candidate_mode_ledger']
        and bundle['unavailable_modes'] == packet['unavailable_modes']
        and bundle['mode_ids'] == mode_ids and bundle['mode_count'] == len(mode_ids)
        and [row['mode_id'] for row in bundle['modes']] == mode_ids
        and bundle['order_record_count'] == 2 * len(mode_ids)
        and bundle['original_fit_onset_reference'] == 'common_site_onset'
        and bundle['proposal_onset_reference'] == 'first_interaction'
        and bundle['full_context']['shape'] == [34, 81]
        and bundle['units'] == {'positions': 'mm', 'energies': 'keV', 'onset': 'ns', 'signal': 'V'},
        'The shape bundle must retain the complete original mode order, ADC, native response, fit ledger and clock convention.')
    for mode, row in zip(packet['modes'], bundle['modes'], strict=True):
        W.require(mode['status'] == row['status'] == 'available'
            and row['representative_initial_mode_index'] == mode['representative_initial_mode_index']
            and row['initial_mode_indices'] == mode['initial_mode_indices']
            and row['retained_by_m1_cutoff'] == mode['retained_by_m1_cutoff']
            and row['source_fit_status'] == mode['source_fit_status']
            and row['original_fit_mean'] == mode['mean'] and row['cells'] == mode['cells']
            and row['original_fit_binding'] == packet['bindings']['final_fit']
            and row['source_adc_identity'] == packet['source_adc_identity']
            and row['parameter_order'] == packet['full_parameter_order']
            and row['position_frame'] == packet['position_frame']
            and row['original_fit_onset_reference'] == 'common_site_onset'
            and row['proposal_onset_reference'] == 'first_interaction'
            and [item['site_permutation'] for item in row['order_shapes']] == [[0, 1], [1, 0]]
            and all(item['status'] == 'available'
                and item['full_context_diagnostics']['shape'] == bundle['full_context']['shape']
                and item['full_context_diagnostics']['sample_times_ns'] == bundle['full_context']['sample_times_ns']
                and item['full_context_diagnostics']['pre_signal_samples'] == bundle['full_context']['pre_signal_samples']
                for item in row['order_shapes']),
            'Each exact original mode must retain both available orders without changing its M1 state.')
        expected = {'order_shapes': [{'site_permutation': item['site_permutation'],
            'mean': item['proposal_mean'], 'joint_metric': item['proposal_metric_matrix']}
            for item in row['order_shapes']]}
        W.require(row['numerical_shape'] == expected,
                  'The consumable means/metrics must exactly match the sealed ordered shape records.')
    for item in bundle['input_bindings']:
        base._bound(item)
    return bundle


def _compose(packet, branch, *, config, kernel, incident_keV, source_mm, bundle, binding):
    multimode.check_config(config)
    continuous_settings = declared.continuous_proposal_config({'proposal': config})
    atom_settings = declared.atom_proposal_config({'proposal': config})
    source = np.asarray(source_mm, dtype=float)
    W.require(branch in ('absorption', 'escape') and math.isfinite(incident_keV) and incident_keV > 0.
        and source.shape == (3,) and np.isfinite(source).all(),
        'Keep one declared physical line, branch and finite source position in millimeters.')
    masses = multimode._masses(packet, config.get('mode_masses'))
    entries = []
    for mode, row, mass in zip(packet['modes'], bundle['modes'], masses, strict=True):
        numerical = deepcopy(row['numerical_shape']) | {'binding': deepcopy(binding),
            'mode_id': mode['mode_id'], 'observation_binding': deepcopy(bundle['observation_binding']),
            'interaction_timing': deepcopy(row['interaction_timing']),
            'scope': 'The same saved full-context ordered shape guides continuous and conditional-atom proposals; the original fit is unchanged.'}
        original = base.proposal_model(mode['fit'], branch, df=config['df'],
            scale_multiplier=config['scale_multiplier'], permutation_masses=config['permutation_masses'],
            numerical_shape=numerical)
        continuous = original
        if branch == 'escape' and continuous_settings is not None:
            # build_model reads original.numerical_shape for every atom/ordered
            # projection. Do not pass it as native_numerical_shape: this bundle
            # has not performed source-constrained native relinearization.
            continuous = informed.build_model(original, kernel, incident_keV, source.tolist(),
                base_mass_fraction=continuous_settings['base_mass_fraction'],
                nonlinear_energy=continuous_settings.get('nonlinear_energy'))
        entries.append({'mode_id': mode['mode_id'], 'mass': mass,
                        'base_model': original, 'continuous_model': continuous})
    return {'kind': multimode.KIND, 'shape_adapter_kind': KIND,
        'branch': branch, 'incident_keV': incident_keV, 'source_mm': source.tolist(),
        'original_trigger_id': packet['original_trigger_id'], 'modes': entries,
        'latent_order': deepcopy(entries[0]['continuous_model']['latent_order']),
        'mode_mass_declaration': deepcopy(config['mode_masses']),
        'atom_proposal_config': deepcopy(atom_settings), 'proposal_config': deepcopy(config),
        'sampling_design': 'iid_mixture', 'shape_bundle': deepcopy(binding),
        'original_fit_bindings': deepcopy(packet['bindings']),
        'source_adc_identity': deepcopy(packet['source_adc_identity']),
        'native_response_identity': deepcopy(packet['native_response_identity']),
        'scope': 'New complete numerical q only. Existing complete mode/order mixtures, '
            'conditional physical-atom floors and positive base floors retain their declared masses. '
            'Both continuous atom-source projection and base conditional energy guidance use the '
            'same ordered full-context shape. q(x,j)=sum_m pi_m q_m(x) q_m(j|x); no sampled-mode '
            'denominator or Gaussian target factor is introduced. The physical target, original '
            'histories and M1 states remain unchanged. This is not source-native nonlinear '
            'relinearization, complete joint-coverage repair or evidence of converged source inference.'}


def build_model(packet, branch, *, config, kernel, incident_keV, source_mm, bundle_binding):
    """Compose one complete model after checking its exactly bound shape bundle."""
    bundle = load_bundle(packet, bundle_binding)
    return _compose(packet, branch, config=config, kernel=kernel, incident_keV=incident_keV,
                    source_mm=source_mm, bundle=bundle, binding=bundle_binding)


def prepare(experiment_path, bundle_binding):
    """Return all original line/branch models; no experiment stage is executed."""
    experiment_path = Path(experiment_path).resolve()
    experiment_binding = base.binding(experiment_path)
    experiment = declared.checked_experiment(experiment_path)
    packet = multimode.load_modes(experiment['measured_fit'])
    W.require(packet['original_trigger_id'] == experiment['original_trigger_id'],
              'Retain the original event of the declared numerical recipe.')
    bundle = load_bundle(packet, bundle_binding)
    W.require(bundle['declaration'] == experiment['measured_fit'],
              'The complete shape declaration differs from the experiment\'s sealed measured fit.')
    kernel = W.read(base._bound(experiment['physical_inputs']['kernel']))
    models, strata = {}, []
    for line_index, (line, mass) in enumerate(zip(experiment['incident_lines_keV'], experiment['line_masses'], strict=True)):
        for branch in experiment['branches']:
            key = f'line-{line_index}:{branch}'
            models[key] = _compose(packet, branch, config=experiment['proposal'], kernel=kernel,
                incident_keV=line, source_mm=experiment['source_mm'], bundle=bundle, binding=bundle_binding)
            strata.append({'stratum_id': key, 'incident_keV': line, 'line_mass': mass, 'branch': branch})
    inputs = declared.flat_bindings(experiment_binding, experiment, packet['bindings'],
                                    bundle_binding, bundle['input_bindings'])
    for item in inputs:
        base._bound(item)
    modules = (multimode, base, multimode.atoms, informed, declared, shapes,
        __import__('gegi_affine_energy_proposal'), __import__('gegi_nonlinear_energy_proposal'),
        __import__('gegi_empirical_atom_anchors'), __import__('gegi_compton_energy_kernel'))
    return {'kind': KIND, 'status': 'prepared_models_only', 'experiment': experiment_binding,
        'shape_bundle': deepcopy(bundle_binding), 'original_trigger_id': packet['original_trigger_id'],
        'source_mm': deepcopy(experiment['source_mm']), 'source_choice': experiment['source_choice'],
        'source_model': experiment['source_model'], 'physical_inputs': deepcopy(experiment['physical_inputs']),
        'original_fit_status': packet['source_fit_status'],
        'source_adc_identity': deepcopy(packet['source_adc_identity']),
        'native_response_identity': deepcopy(packet['native_response_identity']),
        'candidate_mode_ledger': deepcopy(packet['candidate_mode_ledger']),
        'mode_ids': deepcopy(bundle['mode_ids']), 'mode_count': bundle['mode_count'],
        'strata': strata, 'models': models, 'model_count': len(models),
        'input_bindings': inputs,
        'producer_sha256': {'tools/' + Path(module.__file__).name: W.sha(module.__file__) for module in modules}
            | {'tools/' + Path(__file__).name: W.sha(__file__)},
        'native_started': False, 'noise_drawn': False, 'likelihood_recomputed': False,
        'samples_drawn': False, 'fit_updated': False, 'study_registered': False,
        'scope': 'Model preparation for a new opt-in numerical proposal only. The existing experiment '
            'binds line/branch, source and positive mixture/floor configuration; none of its N/seeds '
            'is executed. Existing source-study producers are not switched to this artifact, and '
            'old histories must keep their original q and scores. No physical target, source '
            'accuracy, event independence or calibrated uncertainty is established.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment', type=Path, required=True)
    parser.add_argument('--shapes-ref', required=True, help='Exact project-relative complete shape bundle ref.')
    parser.add_argument('--shapes-sha256', required=True, help='Predeclared SHA256 of that bundle.')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    W.require(output.is_relative_to(W.ROOT / '.local') and not output.exists(),
              'Keep original models/histories; save preparation to a new project-local JSON file.')
    result = prepare(args.experiment, {'ref': args.shapes_ref, 'sha256': args.shapes_sha256})
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as stream:
        stream.write(W.encoded(result) + b'\n')
    print(json.dumps({'output': output.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(output),
        'status': result['status'], 'mode_count': result['mode_count'], 'model_count': result['model_count'],
        'samples_drawn': False, 'native_started': False, 'study_registered': False}))


if __name__ == '__main__':
    main()
