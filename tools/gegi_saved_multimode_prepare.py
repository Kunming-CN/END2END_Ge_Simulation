"""Draw new guided histories from a complete saved bounded-native model set.

Only gegi_multimode_bounded_native.SHAPES_KIND is supported. Models are read
unchanged; sampling, atom guidance and physical evaluation use existing code.
Preparation consumes the explicitly declared new experiment N/seeds. It does
not fit, collect native responses, draw readout noise, score ADCs or register a
study. Old histories retain their original q and scientific outputs.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

import numpy as np

import gegi_candidate_latent_prepare as declared
import gegi_multimode_bounded_native as bounded_native
import gegi_multimode_latent_proposal as multimode

base, W = multimode.base, multimode.W
KIND = 'gegi_saved_bounded_multimode_history_preparation_v1'
sample_stratum = multimode.sample_stratum
atom_distribution = multimode.atom_distribution
log_joint_q = multimode.log_joint_q


def load_models(experiment, shapes_binding):
    """Admit one complete bound model set without constructing a new model."""
    document = W.read(base._bound(shapes_binding))
    W.require(document.get('kind') == bounded_native.SHAPES_KIND,
              'Use the explicit bounded-native complete shape kind; no other proposal family is substituted.')
    W.require(document['status'] == 'available' and not document['not_executed_case_ids']
        and document['models'] and all(row['shape_status'] == 'available' for row in document['cases']),
        'Bounded-native shapes are ' + str(document['status']) +
        '; pending/unknown modes or orders leave this entire preparation unavailable. No histories were sampled.')
    plan_path = base._bound(document['plan'])
    source_plan = W.read(plan_path)
    run = W.read(base._bound(document['result']))
    origin = W.read(base._bound(source_plan['experiment']))
    packet = source_plan['original_fit']
    ids = [mode['mode_id'] for mode in packet['modes']]
    case_ids = [case['case_id'] for case in source_plan['cases']]
    expected = [f'line-{i}:{branch}' for i in range(len(experiment['incident_lines_keV']))
                for branch in experiment['branches']]
    multimode.check_config(experiment['proposal'])
    masses = multimode._masses(packet, experiment['proposal']['mode_masses'])
    W.require(source_plan['kind'] == bounded_native.PLAN_KIND
        and source_plan['adapter_kind'] == bounded_native.KIND
        and run['kind'] == bounded_native.RUN_KIND and run['plan'] == document['plan']
        and run['algorithm_identity'] == source_plan['algorithm_identity'] == document['algorithm_identity']
        and not run['not_executed_case_ids'] and run['execution_case_ids'] == case_ids
        and [row['case_id'] for row in document['cases']] == case_ids
        and [row['case_id'] for row in run['cases']] == case_ids
        and all(row['algorithm_identity'] == document['algorithm_identity']['solver_algorithm'] for row in document['cases'])
        and document['algorithm_identity']['solver_kind'] == bounded_native.solver.KIND
        and document['algorithm_identity']['solver_algorithm'] == bounded_native.solver.ALGORITHM_IDENTITY
        and document['source_plan'] == source_plan['source_plan']
        and document['initial_saved_step_result'] == source_plan['initial_saved_step_result'],
        'Keep the complete exact bounded-run/solver algorithm and every original case/order.')
    W.require(experiment['measured_fit'] == origin['measured_fit']
        and experiment['original_trigger_id'] == document['original_trigger_id'] == packet['original_trigger_id']
        and experiment['source_mm'] == document['source_position_mm'] == source_plan['source_position_mm']
        and experiment['source_model'] == origin['source_model']
        and experiment['source_choice'] == origin['source_choice']
        and experiment.get('physical_input_profile') == origin.get('physical_input_profile')
        and experiment['physical_inputs'] == document['physical_inputs'] == source_plan['physical_inputs']
        and experiment['incident_lines_keV'] == document['incident_lines_keV'] == origin['incident_lines_keV']
        and experiment['line_masses'] == document['line_masses'] == origin['line_masses']
        and experiment['branches'] == origin['branches']
        and experiment['proposal'] == origin['proposal']
        and experiment['first_interaction_onset_prior'] == origin['first_interaction_onset_prior']
        and document['source_adc_identity'] == packet['source_adc_identity'] == source_plan['source_adc_identity']
        and document['native_response_identity'] == packet['native_response_identity'] == source_plan['native_response_identity']
        and document['position_frame'] == packet['position_frame']
        and document['mode_ids'] == ids and document['candidate_mode_ledger'] == packet['candidate_mode_ledger']
        and set(document['models']) == set(expected),
        'Saved models must match the declared source, event/ADC/native/frame, physical target, lines/branches and complete mode ledger. Only the explicit new N/seeds are sampled.')
    atom_settings = declared.atom_proposal_config(experiment)
    continuous_settings = declared.continuous_proposal_config(experiment)
    W.require(continuous_settings is not None, 'Use the declared complete atom-aware bounded-native model.')
    # The artifact and its produced bindings freeze complete model bytes.
    # Admission checks their declared identities/masses; it does not rebuild
    # models, replay atom construction or revalidate fitted numerical shapes.
    for index, key in enumerate(expected):
        model = document['models'][key]
        line_index = index // len(experiment['branches'])
        branch = experiment['branches'][index % len(experiment['branches'])]
        W.require(model['kind'] == multimode.KIND and model['original_trigger_id'] == packet['original_trigger_id']
            and model['branch'] == branch and model['incident_keV'] == experiment['incident_lines_keV'][line_index]
            and model['source_mm'] == experiment['source_mm']
            and model['proposal_config'] == experiment['proposal']
            and model['mode_mass_declaration'] == experiment['proposal']['mode_masses']
            and model['atom_proposal_config'] == atom_settings and model['sampling_design'] == 'iid_mixture'
            and model['source_adc_identity'] == packet['source_adc_identity']
            and model['native_response_identity'] == packet['native_response_identity']
            and [entry['mode_id'] for entry in model['modes']] == ids
            and [entry['mass'] for entry in model['modes']] == masses,
            'Each original line/branch must retain all exact mode masses, source and proposal settings.')
        W.require(branch != 'escape' or model['bounded_native_algorithm'] == document['algorithm_identity'],
                  'The continuous escape model must retain the explicit bounded-native algorithm.')
        for entry in model['modes']:
            original, continuous = entry['base_model'], entry['continuous_model']
            W.require(original['fit']['bindings'] == packet['bindings']
                and original['fit']['case_id'] == entry['mode_id']
                and original['df'] == experiment['proposal']['df']
                and original['scale_multiplier'] == experiment['proposal']['scale_multiplier']
                and [row['site_permutation'] for row in original['components']] == [[0, 1], [1, 0]]
                and [row['mass'] for row in original['components']] == experiment['proposal']['permutation_masses']
                and [row['site_permutation'] for row in continuous['components']] == [[0, 1], [1, 0]]
                and [row['mass'] for row in continuous['components']] == experiment['proposal']['permutation_masses'],
                'Keep the declared exact base fit and both unchanged photon-order masses.')
            if branch != 'escape':
                continue
            metadata = continuous['atom_aware_continuous']
            native_shape = metadata['native_numerical_shape']
            W.require(metadata['base_mass_fraction'] == continuous_settings['base_mass_fraction']
                and metadata['incident_keV'] == model['incident_keV'] and metadata['source_mm'] == experiment['source_mm']
                and native_shape['mode_id'] == entry['mode_id']
                and native_shape['plan'] == document['plan'] and native_shape['result'] == document['result']
                and native_shape['algorithm_identity'] == document['algorithm_identity']
                and [row['site_permutation'] for row in native_shape['order_shapes']] == [[0, 1], [1, 0]],
                'Keep both orders, unchanged base/atom guidance and positive floors with the exact native-shape provenance.')
    for item in document['input_bindings']:
        base._bound(item)
    for ref, digest in document['source_sha256'].items():
        base._bound({'ref': ref, 'sha256': digest})
    return document, packet, source_plan


def build_histories(experiment, packet, physical_context, models):
    """Fixed-N bookkeeping around existing sampling, q and physical evaluators."""
    histories, strata = [], []
    count = experiment['samples_per_stratum']
    for line_index, (line, line_mass) in enumerate(zip(experiment['incident_lines_keV'], experiment['line_masses'], strict=True)):
        for branch in experiment['branches']:
            ordinal_stratum = len(strata); seed = experiment['seeds'][ordinal_stratum]
            key = f'line-{line_index}:{branch}'; model = models[key]
            draws = sample_stratum(model, count, seed, line_mass=line_mass)
            W.require(len(draws['samples']) == count
                and [row['sample_index'] for row in draws['samples']] == list(range(count)),
                'Keep every original draw once under its original full-mixture stratum denominator.')
            strata.append({**draws['stratum'], 'stratum_id': key, 'stratum_ordinal': ordinal_stratum,
                'proposal_count': count, 'proposal_sha256': draws['proposal_sha256']})
            for sample in draws['samples']:
                evaluated = declared.evaluate_sample(sample, experiment, physical_context, continuous_model=model)
                physical = evaluated['physical_branch_density']
                log_known = physical['log_density_per_emitted_photon']
                log_unknown = physical['log_unknown_density_upper_bound']
                model_unknown = (log_known is None and physical['density_per_emitted_photon'] is None
                    or log_unknown is not None or physical['unknown_density_upper_bound'] is None)
                inside = sample['onset_target_prior_density_per_ns'] > 0.
                # These are the already evaluated complete-mixture terms used
                # by multimode.log_joint_q. Reuse them rather than rebuilding
                # the entire mode/atom conditional distribution a second time.
                joint_logq = (None if evaluated['logq_atom'] is None else
                              sample['logq_continuous'] + evaluated['logq_atom'])
                shift = (-joint_logq + math.log(line_mass) + math.log(sample['onset_target_prior_density_per_ns'])
                         if joint_logq is not None and inside else None)
                weight = log_known + shift if log_known is not None and shift is not None else None
                upper = log_unknown + shift if log_unknown is not None and shift is not None else None
                unknown = bool(model_unknown and inside)
                status = ('zero_target_outside_onset_prior' if not inside else 'unknown_physical_density' if unknown
                          else 'weighted_known_history' if weight is not None else 'physical_zero')
                energies = evaluated['deposited_energies_keV']
                positive = energies is not None and all(math.isfinite(value) and value > 0. for value in energies)
                potential = weight is not None or unknown
                requestable = bool(inside and positive and potential)
                if inside and potential and not positive and evaluated['atom'] is not None:
                    status = 'unknown_native_point_deposit_support'
                ordinal = len(histories)
                histories.append({**sample, **evaluated,
                    'history_id': f'trigger-{packet["original_trigger_id"]}:{key}:draw-{sample["sample_index"]}',
                    'stratum_id': key, 'stratum_ordinal': ordinal_stratum, 'draw_index': sample['sample_index'],
                    'ordinal': ordinal, 'proposal_row_index': ordinal, 'sobol_row_index': None,
                    'source_id': 'predeclared_measured_candidate_source', 'seed': seed, 'status': status,
                    'native_requestable': requestable, 'native_support_status': 'not_evaluated' if requestable else 'not_requested',
                    'physical_model_unknown': bool(model_unknown), 'physical_unknown': unknown,
                    'logq_joint': joint_logq, 'log_importance_weight_before_draw_average': weight,
                    'log_importance_weight': weight, 'log_unknown_importance_upper_bound_before_draw_average': upper,
                    'weight_rule': 'Unchanged physical branch/atom density times declared line mass and original onset prior, '
                        'divided by complete saved q(x,j)=sum_m pi_m q_m(x) q_m(j|x). Mode/order/child labels '
                        'are sampling auxiliaries; no sampled-label denominator, Gaussian target factor or extra '
                        'Jacobian. One original stratum /N is applied only by the existing scorer.'})
    W.require(len(histories) == count * len(strata)
        and len({row['history_id'] for row in histories}) == len(histories),
        'Retain every physical-zero/unknown draw, original ordinal and stratum count.')
    return histories, strata


def prepare(output, experiment_path, shapes_binding):
    """Prepare new histories; requires a separately authorized sampling declaration."""
    output, experiment_path = (Path(path).resolve() for path in (output, experiment_path))
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local'
        and all(not (output / name).exists() for name in
            ('plan.json', 'native-request.json', 'native-complete.json', 'observation-plan.json')),
        'Use a new history output directory; never replace or reweight old histories.')
    experiment_binding = base.binding(experiment_path)
    experiment = declared.checked_experiment(experiment_path)
    shapes, packet, native_plan = load_models(experiment, shapes_binding)
    full_inputs = bounded_native.context.Inputs(W.ROOT)
    archive = base._bound(packet['source_adc_identity']['input_binding']['candidate_archive'])
    observed_full, times_full, _, _ = bounded_native.context._candidate_context(full_inputs, packet, archive)
    W.require(observed_full.shape == (34, 81) and times_full.tolist() == native_plan['sample_times_ns']
        and base.storage.sha(np.asarray(observed_full, dtype='<f8', order='C')) == native_plan['observed_volts_sha256'],
        'Saved numerical models must retain the complete original ADC window and clock.')
    observation_plan = declared.candidate_observation_plan(packet)
    W.require(observation_plan is not None, 'Use the exact original candidate observation/ADC adapter.')
    output.mkdir(parents=True, exist_ok=True)
    observation_path = output / 'observation-plan.json'
    with observation_path.open('xb') as stream:
        stream.write(declared.bridge.storage.encoded(observation_plan) + b'\n')
    observation, times = declared.load_measured_observation(packet, observation_path)
    fit_plan = W.read(base._bound(packet['bindings']['native_plan']))
    fit_run = W.read(base._bound(packet['bindings']['native_run']))
    ready_path = base._bound({'ref': (base._bound(packet['bindings']['native_run']).parent / 'native-ready.json').relative_to(W.ROOT).as_posix(),
                              'sha256': fit_run['artifacts']['native-ready.json']})
    ready = W.read(ready_path)
    physical_context = declared.load_physical_context(experiment)
    sources = declared.source_hashes(physical_context)
    for module in (multimode, bounded_native):
        sources['tools/' + Path(module.__file__).name] = W.sha(module.__file__)
    sources['tools/' + Path(__file__).name] = W.sha(__file__)
    inputs = declared.flat_bindings(experiment_binding, experiment, packet['bindings'], packet['source_adc_identity'],
        observation, base.binding(ready_path), shapes_binding, shapes['input_bindings'], shapes['plan'], shapes['result'],
        shapes['algorithm_identity'], full_inputs.unchanged())
    for item in inputs:
        base._bound(item)
    histories, strata = build_histories(experiment, packet, physical_context, shapes['models'])
    W.require(W.sha(experiment_path) == experiment_binding['sha256'], 'The explicit new sampling experiment changed.')
    plan = {'kind': declared.KIND, 'preparation_kind': KIND, 'experiment': experiment_binding,
        'saved_shapes': shapes_binding, 'bounded_native_algorithm': shapes['algorithm_identity'],
        'input_bindings': inputs, 'source_sha256': sources, 'physical_inputs': experiment['physical_inputs'],
        'native_response_identity': fit_plan['native_response_identity'], 'native_channels': ready['channels'],
        'native_ready_binding': base.binding(ready_path), 'sample_time_from_trigger_ns': times.tolist(),
        'observation': observation, 'codesref': observation['codes_file'],
        'onset_support_ns': experiment['first_interaction_onset_prior']['bounds_ns'],
        'original_trigger_id': packet['original_trigger_id'], 'source_mm': experiment['source_mm'],
        'source_choice': experiment['source_choice'], 'source_model': experiment['source_model'],
        'histories': histories, 'strata': strata,
        'fit': packet, 'proposals': shapes['models'],
        'shape_observation_context': {'shape': list(observed_full.shape), 'sample_times_ns': times_full.tolist(),
            'voltage_sha256': native_plan['observed_volts_sha256']},
        'physical_context': {'base_rate_basis': physical_context['basis'], 'source_response': physical_context['source_description'],
            'coefficient_support_keV': list(physical_context['coefficient_support_keV'])},
        'census': {'declared_histories': len(histories), 'status_counts': dict(Counter(row['status'] for row in histories)),
            'physical_unknown_rows': sum(row['physical_unknown'] for row in histories),
            'native_requestable_rows': sum(row['native_requestable'] for row in histories)},
        'scope': experiment['scope'], 'samples_drawn': True, 'native_started': False, 'adc_started': False,
        'models_rebuilt': False, 'old_histories_changed': False,
        'preparation_scope': 'New fixed-N/seeds histories from complete available saved bounded-native models only. '
            'The existing generic native/full-context chain consumes this plan unchanged. No model rebuild, '
            'fit, native worker, readout-noise draw, ADC score, normalization or study registration occurred. '
            'Original zeros, unknowns, complete mode/order mixtures and denominators remain. '
            'Numerical guidance is not a calibrated source likelihood or physical-event independence.'}
    if declared.atom_proposal_config(experiment) is not None:
        plan['atom_proposal_config'] = declared.atom_proposal_config(experiment)
    with (output / 'plan.json').open('xb') as stream:
        stream.write(declared.bridge.storage.encoded(plan) + b'\n')
    return {'kind': KIND, 'plan': base.binding(output / 'plan.json'), 'histories': len(histories),
        'strata': len(strata), 'census': plan['census'], 'saved_shapes': shapes_binding,
        'samples_drawn': True, 'native_started': False, 'adc_started': False, 'models_rebuilt': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment', type=Path, required=True)
    parser.add_argument('--shapes-ref', required=True); parser.add_argument('--shapes-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.output, args.experiment,
        {'ref': args.shapes_ref, 'sha256': args.shapes_sha256}), allow_nan=False))


if __name__ == '__main__':
    main()
