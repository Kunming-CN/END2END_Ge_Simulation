"""Prepare the declared measured-candidate latent prefix without a native launch.

All continuous draws, physical zeros and unresolved densities retain their
original stratum denominator. The plan refers to the original measured ADC;
it neither copies waveforms nor writes the Windows native request.
"""
from __future__ import annotations

import argparse
from collections import Counter
import importlib
import json
import math
from pathlib import Path

import numpy as np

import gegi_latent_history_proposal as proposal
import gegi_measured_conditional_atom_proposal as measured_atoms
import gegi_physical_history_native as bridge
import scenario_workflow as W

KIND = 'gegi_candidate_latent_integral_v1'
EXPERIMENT_KIND = 'gegi_candidate_latent_integral_experiment_v1'
DEFAULT_EXPERIMENT = W.ROOT/'.local/gegi-reconstruction-v1/latent-integral-dec02/experiment.json'
DECLARED_EXPERIMENT_SHA256 = '59561398006b8d1a3ff8d07740d82f04690a2bdeacaaf72044fb7fc750c4dd65'


def flat_bindings(*documents):
    """Flatten existing ref/hash bindings, retaining exact paths and conflicts."""
    found = {}
    def visit(value):
        if isinstance(value, dict):
            if 'ref' in value and 'sha256' in value:
                item = {'ref': value['ref'], 'sha256': value['sha256']}
                W.require(item['ref'] not in found or found[item['ref']] == item,
                          'One input path has conflicting sealed hashes.')
                found[item['ref']] = item
            else:
                for child in value.values(): visit(child)
        elif isinstance(value, (list, tuple)):
            for child in value: visit(child)
    for document in documents: visit(document)
    return list(found.values())


def checked_experiment(path):
    path = Path(path).resolve(); experiment = W.read(path)
    W.require(path != DEFAULT_EXPERIMENT or W.sha(path) == DECLARED_EXPERIMENT_SHA256,
              'The original predeclared 32-row experiment changed.')
    W.require(experiment.get('kind') == EXPERIMENT_KIND and
              type(experiment['original_trigger_id']) is int and experiment['original_trigger_id'] > 0 and
              len(experiment['incident_lines_keV']) == len(experiment['line_masses']) and
              len(experiment['seeds']) == len(experiment['incident_lines_keV'])*len(experiment['branches']) and
              experiment['branches'] == ['absorption', 'escape'] and
              type(experiment['samples_per_stratum']) is int and experiment['samples_per_stratum'] > 0 and
              experiment['first_interaction_onset_prior'] ==
                  {'bounds_ns': proposal.ONSET_SUPPORT_NS, 'density_per_ns': 1./60.} and
              all(type(v) in (int, float) and math.isfinite(v) and v > 0. for v in experiment['line_masses']) and
              math.isclose(math.fsum(experiment['line_masses']), 1., rel_tol=0., abs_tol=1e-14),
              'Use the complete predeclared line/branch strata and original uniform onset prior.')
    if 'component_counts' in experiment['proposal']:
        proposal.checked_component_counts(experiment['proposal']['component_counts'], experiment['samples_per_stratum'])
    continuous_proposal_config(experiment)
    for item in flat_bindings(experiment): proposal._bound(item)
    return experiment


def load_physical_context(experiment):
    """Reuse the physical measure's initialized rate/kernel/geometry functions."""
    physical = importlib.import_module('gegi_physical_history_measure')
    density = importlib.import_module('gegi_photon_vertex_density')
    inputs = experiment['physical_inputs']
    paths = {key: proposal._bound(value) for key, value in inputs.items() if key != 'rate_tables'}
    rate_paths = [proposal._bound(item) for item in inputs['rate_tables']]
    preparation = physical.preparation
    rates, basis = preparation.coefficient_inputs(rate_paths, paths['geometry'], paths['kernel'],
                                                 W.read(paths['normalization']), paths['grid'])
    rate_at, outgoing_total = preparation.BANK.trial.rate_functions(rates)
    crystal = preparation.photon.ge_halfspaces_from_gdml(paths['geometry'])
    model = physical.passive.load(paths['passive_rates'], paths['geometry'], experiment['incident_lines_keV'])
    W.require(model.admissible(experiment['source_mm']), 'Keep the declared exterior source inside the canonical source domain.')
    kernel = W.read(paths['kernel'])
    return {'density': density, 'kernel': kernel, 'crystal': crystal, 'rate_at': rate_at,
            'outgoing_total': outgoing_total, 'coefficient_support_keV': (min(rates), max(rates)),
            'source_model': model, 'basis': basis, 'source_description': model.describe(),
            'angular_models': {line: density.joint.angular_model(kernel, line) for line in experiment['incident_lines_keV']},
            'producer_paths': [module.__file__ for module in (physical, density, physical.normalization,
                physical.empirical, physical.shared, physical.ideal, preparation, preparation.photon,
                physical.passive, density.joint, density.arrival,
                importlib.import_module(density.first_compton_state.__module__))]}


def load_declared_fit(experiment):
    """Resolve a declared sealed native fit; historical trigger4 keeps its default."""
    declaration = experiment.get('measured_fit')
    if declaration is None:
        W.require(experiment['original_trigger_id'] == 4,
                  'Declare measured_fit.complete and case_id for this original candidate.')
        fit = proposal.load_fit()
    else:
        if declaration.get('kind') == 'gegi_multimode_native_fit_v1':
            import gegi_multimode_latent_proposal as multimode
            fit = multimode.load_modes(declaration)
            W.require(fit['original_trigger_id'] == experiment['original_trigger_id'],
                      'The multimode ledger and experiment must retain one original event identity.')
            return fit
        complete = proposal._bound(declaration['complete'])
        W.require(complete.name == 'COMPLETE.json' and isinstance(declaration['case_id'], str) and declaration['case_id'],
                  'Declare the existing native COMPLETE.json and one explicit supported case ID.')
        fit = proposal.load_fit(complete.parent, case_id=declaration['case_id'])
        W.require(fit['bindings']['fit_complete'] == declaration['complete'],
                  'The declared fit completion differs from the loaded native fit.')
    W.require(fit['original_trigger_id'] == experiment['original_trigger_id'],
              'Measured trigger and declaration differ.')
    return fit


def candidate_observation_plan(fit):
    """Normalize M1's bound observation metadata for the existing window reader."""
    native = W.read(proposal._bound(fit['bindings']['native_plan']))
    if native.get('candidate_source') is not True:
        return None
    identity = fit['source_adc_identity']; bindings = identity['input_binding']
    named = {key: bindings[key] for key in ('candidate_observation', 'adc-windows.npz')}
    W.require(named['adc-windows.npz'] == identity['file_binding'] and all(
        native['input_binding'][item['ref']] == item['sha256'] for item in named.values()),
        'M1 native plan and candidate observation/window bindings differ.')
    observed = W.read(proposal._bound(named['candidate_observation']))
    W.require(observed['original_trigger_id'] == native['original_trigger_id'] == fit['original_trigger_id'] and
        observed['archive_adc_sha256'] == identity['archive_adc_sha256'] and
        observed['adc_window_volts_sha256'] == identity['voltage_window_sha256'] and
        observed['sample_time_from_trigger_ns'] == proposal.local.F.SAMPLE_NS.tolist(),
        'M1 candidate identity or the native fitter\'s sampled window changed.')
    return {'kind': 'gegi_candidate_latent_observation_binding_v1', 'native_plan': fit['bindings']['native_plan'],
        'input_binding': named, 'original_trigger_id': observed['original_trigger_id'],
        'sample_time_from_trigger_ns': observed['sample_time_from_trigger_ns'],
        'source_sha256': {'gegi_digital_readout.py': native['source_sha256']['gegi_digital_readout.py']},
        'original_archive_adc_sha256': observed['archive_adc_sha256'],
        'original_archive_record_sha256': observed['archive_record_sha256'],
        'original_adc_window_volts_sha256': observed['adc_window_volts_sha256'],
        'scope': 'Observation metadata adapter only; original M1 observation and ADC files are not copied or changed.'}


def load_measured_observation(fit, observation_plan=None):
    window = importlib.import_module('gegi_candidate_adc_window')
    identity = fit['source_adc_identity']
    document = proposal._bound(identity['input_binding']['candidate_observation'])
    codes = proposal._bound(identity['file_binding']); prefix_plan = observation_plan or document.parent/'plan.json'
    observed = window.load_observation(document, adc_windows=codes, plan=prefix_plan)
    observation = {'document': proposal.binding(document), 'codes_file': identity['file_binding'],
        'original_trigger_id': fit['original_trigger_id'], 'observation_index': str(fit['original_trigger_id']),
        'bindings': observed['bindings'], 'source_adc_identity': identity}
    W.require(observed['bindings']['original_trigger_id'] == fit['original_trigger_id'],
              'The original measured trigger identity changed.')
    return observation, np.asarray(observed['times_ns'], dtype=float)


def _empty_branch(status, *, unknown=False):
    return {'status': status, 'density_per_emitted_photon': None if unknown else 0.,
            'log_density_per_emitted_photon': None, 'unknown_density_upper_bound': None if unknown else 0.,
            'log_unknown_density_upper_bound': None}


def atom_proposal_config(experiment):
    config = experiment['proposal'].get('atom_proposal_config')
    if config is None:
        return None
    W.require(isinstance(config, dict) and config.get('kind') == measured_atoms.KIND and
              type(config.get('physical_mass_fraction')) in (int, float) and
              math.isfinite(config['physical_mass_fraction']) and 0. < config['physical_mass_fraction'] <= 1.,
              'Explicitly declare the measured conditional atom mixture and a positive original physical-mass fraction.')
    return config


def evaluate_sample(sample, experiment, context, *, continuous_model=None):
    """Draw the declared atom proposal and retain the original physical target."""
    first = sample['r1_mm']; second = sample['r2_mm']; branch = sample['branch']
    source = experiment['source_mm']; line = sample['incident_keV']; density = context['density']
    result = {'atom': None, 'atom_table': None, 'q_atom_mass': None, 'logq_atom': None,
              'first_mm': first, 'second_mm': second, 'deposited_energies_keV': None,
              'interaction_offsets_ns': [0., math.dist(first, second)/bridge.C_MM_PER_NS]}
    if math.dist(first, second) == 0. or math.dist(source, first) == 0.:
        result['physical_branch_density'] = _empty_branch('unknown_degenerate_latent_geometry', unknown=True)
        return result
    state = density.first_compton_state(source, first, second, line)
    table = density.conditional_atoms(context['kernel'], line, state['first_scatter_cosine'],
                                      model=context['angular_models'][line])
    result['atom_table'] = {'status': table['status'], 'angular_density_per_sr': table['angular_density_per_sr'],
                           'atom_count': len(table['atoms']), 'conditional_mass': table['conditional_mass'],
                           'atoms_sha256': bridge.storage.sha(bridge.storage.encoded(table['atoms']))}
    if table['angular_density_per_sr'] == 0.:
        result['physical_branch_density'] = _empty_branch('zero_empirical_angular_density')
        return result
    if not table['atoms']:
        result['physical_branch_density'] = _empty_branch(table['status'], unknown=True)
        return result
    settings = atom_proposal_config(experiment)
    if settings is None:
        atom = proposal.select_physical_atom(table, sample['atom_uniform'])
    else:
        W.require(continuous_model is not None, 'The measured atom proposal needs its matching continuous mixture.')
        if continuous_model.get('kind') == 'gegi_multimode_latent_proposal_v1':
            import gegi_multimode_latent_proposal as multimode
            distribution = multimode.atom_distribution(table, continuous_model, sample['latent_parameters'],
                physical_mass_fraction=settings['physical_mass_fraction'])
        else:
            distribution = measured_atoms.build_distribution(table, continuous_model, sample['latent_parameters'],
                physical_mass_fraction=settings['physical_mass_fraction'])
        atom = measured_atoms.select_atom(distribution, sample['atom_uniform'])
    result.update(atom=atom, q_atom_mass=atom['q_atom_mass'], logq_atom=atom['logq_atom'])
    second_energy = atom['intermediate_keV'] if branch == 'absorption' else sample['second_deposit_keV']
    result['deposited_energies_keV'] = [atom['first_deposit_keV'], second_energy]
    evaluated = density.evaluate(crystal=context['crystal'], source_mm=source, first_mm=first, second_mm=second,
        incident_keV=line, kernel=context['kernel'], atom_index=atom['atom_index'], rate_at=context['rate_at'],
        outgoing_total=context['outgoing_total'], coefficient_support_keV=context['coefficient_support_keV'],
        second_deposit_keV=second_energy if branch == 'escape' else None,
        source_model=context['source_model'], azimuth_samples=experiment['azimuth_samples'],
        angular_model=context['angular_models'][line])
    result.update(physical_branch_density=evaluated[branch], physical_evaluation=evaluated)
    return result


def load_numerical_shape(config, fit):
    """Bind an explicit full-context proposal to the unchanged measured fit."""
    binding = config.get('numerical_shape')
    if binding is None:
        return None
    document = W.read(proposal._bound(binding))
    W.require(document['kind'] in ('gegi_full_context_local_proposal_shape_v1',
                                  'gegi_full_context_flight_proposal_shape_v1') and
              document['status'] == 'available' and document['case_id'] == fit['case_id'] and
              document['original_trigger_id'] == fit['original_trigger_id'] and
              document['parameter_order'] == fit['full_parameter_order'] and
              document['original_fit_mean'] == fit['mean'] and
              document['original_fit_binding'] == fit['bindings']['final_fit'] and
              document['source_adc_identity'] == fit['source_adc_identity'] and
              document['position_frame'] == fit['position_frame'],
              'The declared numerical shape must retain the exact original fit, ADC identity, parameter order and frame.')
    for item in document['input_bindings']:
        proposal._bound(item)
    result = {'binding': binding, 'observation_binding': document['observation_binding'],
              'scope': document['scope']}
    if document['kind'] == 'gegi_full_context_flight_proposal_shape_v1':
        orders = document['order_shapes']
        W.require([row['site_permutation'] for row in orders] == [[0, 1], [1, 0]] and
                  all(row['status'] == 'available' for row in orders) and
                  document['proposal_onset_reference'] == 'first_interaction',
                  'The finite-flight shape requires both original orders and first-interaction onset.')
        result.update(order_shapes=[{'site_permutation': row['site_permutation'],
            'mean': row['proposal_mean'], 'joint_metric': row['proposal_metric_matrix']} for row in orders],
            interaction_timing=document['interaction_timing'])
    else:
        result.update(mean=document['proposal_mean'], joint_metric=document['proposal_metric_matrix'])
    return result


def resolve_numerical_shape(output, experiment, experiment_binding, fit):
    """Resolve a declared saved-node shape on Run, without changing its declaration."""
    request = experiment['proposal'].get('numerical_shape_request')
    if request is None:
        return experiment, experiment_binding
    W.require(request['kind'] == 'finite_flight_full_context_saved_nodes_v1' and
              'numerical_shape' not in experiment['proposal'],
              'Declare the finite-flight saved-node shape or an existing bound shape, not both.')
    import gegi_full_context_proposal as shapes
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    shape_path = W.safe_path(W.ROOT, request['output_ref'])
    W.require(shape_path.is_relative_to(W.ROOT/'.local'), 'Save the generated proposal shape under .local.')
    shape_path.parent.mkdir(parents=True, exist_ok=True)
    if not shape_path.exists():
        document = shapes.build_candidate(W.ROOT, proposal._bound(fit['bindings']['fit_complete']).parent,
            proposal._bound(request['archive']), fit['case_id'])
        with shape_path.open('xb') as stream:
            stream.write(bridge.storage.encoded(document)+b'\n')
    import copy
    resolved = copy.deepcopy(experiment)
    resolved['prepared_from'] = experiment_binding
    resolved['proposal'].pop('numerical_shape_request')
    resolved['proposal']['numerical_shape'] = proposal.binding(shape_path)
    load_numerical_shape(resolved['proposal'], fit)
    path = output/'resolved-experiment.json'
    content = bridge.storage.encoded(resolved)+b'\n'
    if path.exists():
        W.require(path.read_bytes() == content, 'The saved resolved experiment belongs to a different declaration.')
    else:
        with path.open('xb') as stream:
            stream.write(content)
    return resolved, proposal.binding(path)


def load_source_native_shapes(experiment, fit):
    """Read a complete source-native proposal while retaining original q_atom."""
    config = experiment['proposal']; binding = config.get('source_native_shapes')
    W.require('source_native_shapes_request' not in config,
              'Resolve the requested source-native shapes before drawing any latent histories.')
    if binding is None:
        return None
    document = W.read(proposal._bound(binding))
    expected = {'original_fit': fit, 'source_position_mm': experiment['source_mm'],
        'incident_lines_keV': experiment['incident_lines_keV'], 'line_masses': experiment['line_masses'],
        'physical_inputs': experiment['physical_inputs'], 'source_adc_identity': fit['source_adc_identity']}
    W.require(document.get('kind') == 'gegi_source_native_continuous_shapes_v1' and
              all(document.get(key) == value for key, value in expected.items()),
              'Source-native shapes must retain this exact original candidate fit, measured ADC, source, lines and physical inputs.')
    bindings = document.get('input_bindings')
    W.require(isinstance(bindings, list) and bindings and all(isinstance(item, dict) and
              {'ref', 'sha256'} <= item.keys() for item in bindings),
              'Source-native shapes must retain their original input bindings.')
    for item in flat_bindings(bindings):
        proposal._bound(item)
    W.require(document.get('status') == 'available',
              'Source-native shapes are '+str(document.get('status'))+'; no latent histories may be sampled.')
    settings = continuous_proposal_config(experiment)
    W.require(settings is not None and 'saved_direction_component' not in settings,
              'Use the complete source-native continuous mixture without a saved-direction tail.')
    expected_ids = {f'line-{index}:escape' for index in range(len(experiment['incident_lines_keV']))}
    W.require(isinstance(document.get('models'), dict) and set(document['models']) == expected_ids,
              'Source-native shapes must retain every declared escape line stratum.')
    numerical = load_numerical_shape(config, fit)
    original_base = proposal.proposal_model(fit, 'escape', df=config['df'],
        scale_multiplier=config['scale_multiplier'], permutation_masses=config['permutation_masses'],
        numerical_shape=numerical)
    for index, line in enumerate(experiment['incident_lines_keV']):
        row = document['models'][f'line-{index}:escape']
        base = row.get('base_model'); model = row.get('continuous_model')
        W.require(base == original_base and isinstance(model, dict) and
                  all(model.get(key) == value for key, value in base.items() if key != 'components') and
                  [component.get('site_permutation') for component in model.get('components', [])] == [[0, 1], [1, 0]],
                  'Source-native continuous shapes must retain the exact original two-order base and atom-guidance model.')
        metadata = model.get('atom_aware_continuous', {})
        W.require(metadata.get('kind') == 'atom_aware_cartesian8_mixture_v1' and
                  metadata.get('incident_keV') == line and metadata.get('source_mm') == experiment['source_mm'] and
                  metadata.get('base_mass_fraction') == settings['base_mass_fraction'] and
                  metadata.get('atom_guidance_model_sha256') == bridge.storage.sha(bridge.storage.encoded(base)) and
                  'saved_direction_component' not in model,
                  'Source-native mixture line/source, original atom guidance and positive base floor must remain bound.')
        for original, component in zip(base['components'], model['components'], strict=True):
            children = component.get('subcomponents', [])
            W.require(all(component.get(key) == value for key, value in original.items()) and children and
                      children[0].get('kind') == 'base_student_t_floor_v1' and
                      children[0].get('mass') == settings['base_mass_fraction'] and
                      children[0].get('mean') == original['mean'] and
                      children[0].get('student_t_scale_matrix') == original['student_t_scale_matrix'],
                      'Keep both original orders and their unchanged positive full-support floors.')
    return document


def resolve_source_native_shapes(output, experiment, experiment_binding, fit):
    """Bind a completed native artifact on Run after the saved-node resolution."""
    request = experiment['proposal'].get('source_native_shapes_request')
    if request is None:
        return experiment, experiment_binding
    W.require(isinstance(request, dict) and isinstance(request.get('output_ref'), str) and
              'source_native_shapes' not in experiment['proposal'],
              'Declare one completed source-native shapes output or one existing binding, not both.')
    shape_path = W.safe_path(W.ROOT, request['output_ref'])
    W.require(shape_path.is_relative_to(W.ROOT/'.local') and shape_path.is_file(),
              'Complete the requested project-local source-native shapes before latent sampling.')
    import copy
    resolved = copy.deepcopy(experiment)
    resolved['prepared_from'] = experiment_binding
    resolved['proposal'].pop('source_native_shapes_request')
    resolved['proposal']['source_native_shapes'] = proposal.binding(shape_path)
    load_source_native_shapes(resolved, fit)
    output = Path(output); output.mkdir(parents=True, exist_ok=True)
    path = output/'resolved-source-native-experiment.json'
    content = bridge.storage.encoded(resolved)+b'\n'
    if path.exists():
        W.require(path.read_bytes() == content,
                  'The saved source-native resolved experiment belongs to a different declaration.')
    else:
        with path.open('xb') as stream:
            stream.write(content)
    return resolved, proposal.binding(path)


def continuous_proposal_config(experiment):
    """An explicit opt-in keeps the original continuous and atomic paths intact."""
    config = experiment['proposal'].get('continuous_proposal_config')
    if config is not None:
        fraction = config.get('base_mass_fraction')
        W.require(config.get('kind') == 'atom_aware_cartesian8_mixture_v1' and
                  type(fraction) in (int, float) and math.isfinite(fraction) and 0. < fraction < 1.,
                  'Declare the atom-aware Cartesian8 proposal with a positive original-q fraction below one.')
        if 'nonlinear_energy' in config:
            settings = config['nonlinear_energy']
            W.require(isinstance(settings, dict) and {'max_steps'} <= set(settings) <= {'max_steps', 'exact_curvature'} and
                      type(settings['max_steps']) is int and settings['max_steps'] > 0 and
                      type(settings.get('exact_curvature', False)) is bool,
                      'Declare a positive nonlinear energy refinement step count.')
        if 'saved_direction_component' in config:
            binding = config['saved_direction_component']
            W.require(isinstance(binding, dict) and set(binding) == {'ref', 'sha256'},
                      'Bind one optional saved-direction component by its exact ref and sha256.')
    return config


def load_saved_direction_component(experiment):
    """Read one bound numerical component for one exact candidate/source stratum."""
    config = continuous_proposal_config(experiment)
    if config is None or 'saved_direction_component' not in config:
        return None
    declaration = W.read(proposal._bound(config['saved_direction_component']))
    matching_lines = [index for index, line in enumerate(experiment['incident_lines_keV'])
                      if line == declaration.get('incident_keV')]
    order = declaration.get('site_permutation')
    digest = declaration.get('base_proposal_sha256')
    W.require(declaration.get('kind') == 'gegi_saved_direction_student_t_component_v1'
              and type(declaration.get('original_trigger_id')) is int
              and declaration['original_trigger_id'] == experiment['original_trigger_id']
              and declaration.get('source_mm') == experiment['source_mm']
              and declaration.get('branch') == 'escape' and 'escape' in experiment['branches']
              and len(matching_lines) == 1
              and declaration.get('stratum_id') == f'line-{matching_lines[0]}:escape'
              and order in ([0, 1], [1, 0]) and all(type(index) is int for index in order)
              and isinstance(digest, str) and len(digest) == 64 and all(c in '0123456789abcdef' for c in digest),
              'Saved-direction component must match this original ID, source, line, escape stratum, order and full base-model hash.')
    bindings = declaration.get('input_bindings')
    W.require(isinstance(bindings, list) and bindings and all(isinstance(item, dict) and {'ref', 'sha256'} <= item.keys()
              for item in bindings), 'Retain the saved-direction component input bindings.')
    for item in flat_bindings(bindings):
        proposal._bound(item)
    return declaration


def build_histories(experiment, fit, context, *, source_native_shapes=None):
    """Fixed line-outer/branch-inner strata, with every original draw retained."""
    if fit.get('kind') == 'gegi_multimode_native_fit_packet_v1':
        import gegi_multimode_latent_proposal as multimode
        return multimode.build_histories(experiment, fit, context, evaluate_sample)
    histories = []; strata = []; models = {}
    config = experiment['proposal']; count = experiment['samples_per_stratum']
    atom_settings = atom_proposal_config(experiment)
    source_native_shapes = (load_source_native_shapes(experiment, fit)
                            if source_native_shapes is None else source_native_shapes)
    saved_direction = load_saved_direction_component(experiment)
    continuous_settings = experiment['proposal'].get('continuous_proposal_config')
    if continuous_settings is not None:
        import gegi_atom_aware_continuous_proposal as atom_continuous
    numerical_shape = load_numerical_shape(config, fit)
    allocation = ({'component_counts': proposal.checked_component_counts(config['component_counts'], count)}
                  if 'component_counts' in config else {})
    base_models = {}
    for branch in experiment['branches']:
        base_models[branch] = proposal.proposal_model(fit, branch, df=config['df'], scale_multiplier=config['scale_multiplier'],
                                                permutation_masses=config['permutation_masses'], numerical_shape=numerical_shape)
    saved_model = None; saved_applications = 0
    if saved_direction is not None:
        saved_model = atom_continuous.build_model(base_models['escape'], context['kernel'],
            saved_direction['incident_keV'], experiment['source_mm'],
            base_mass_fraction=continuous_settings['base_mass_fraction'],
            nonlinear_energy=continuous_settings.get('nonlinear_energy'))
        # The pure helper checks the complete pre-add model hash and one order
        # before any sampling. q_atom keeps the untouched base_models below.
        saved_model = atom_continuous.add_saved_direction_component(saved_model, saved_direction)
    if continuous_settings is None:
        models.update(base_models)
    for line_index, (line, line_mass) in enumerate(zip(experiment['incident_lines_keV'], experiment['line_masses'], strict=True)):
        for branch in experiment['branches']:
            stratum_ordinal = len(strata); seed = experiment['seeds'][stratum_ordinal]
            stratum_id = f'line-{line_index}:{branch}'
            model = base_models[branch]; atom_model = base_models[branch]
            if continuous_settings is not None:
                if branch == 'escape':
                    if source_native_shapes is not None:
                        source_native = source_native_shapes['models'][stratum_id]
                        model = source_native['continuous_model']; atom_model = source_native['base_model']
                    elif saved_direction is not None and stratum_id == saved_direction['stratum_id']:
                        model = saved_model; saved_applications += 1
                    else:
                        model = atom_continuous.build_model(model, context['kernel'], line, experiment['source_mm'],
                            base_mass_fraction=continuous_settings['base_mass_fraction'],
                            nonlinear_energy=continuous_settings.get('nonlinear_energy'))
                models[stratum_id] = model
            draws = proposal.sample_stratum(model, count, seed, incident_keV=line,
                                            line_mass=line_mass, source_mm=experiment['source_mm'], **allocation)
            W.require(len(draws['samples']) == count and [r['sample_index'] for r in draws['samples']] == list(range(count)),
                      'Keep every original draw in each fixed-N stratum.')
            strata.append({**draws['stratum'], 'stratum_id': stratum_id, 'stratum_ordinal': stratum_ordinal,
                           'proposal_count': count, 'proposal_sha256': draws['proposal_sha256']})
            for sample in draws['samples']:
                # The full9 conditional-energy guidance remains a normalized q_atom
                # of its own. Actual continuous weights use the new complete q above.
                evaluated = evaluate_sample(sample, experiment, context, continuous_model=atom_model)
                physical = evaluated['physical_branch_density']
                log_known = physical['log_density_per_emitted_photon']
                log_unknown = physical['log_unknown_density_upper_bound']
                model_unknown = (log_known is None and physical['density_per_emitted_photon'] is None or
                                 log_unknown is not None or physical['unknown_density_upper_bound'] is None)
                inside = proposal.ONSET_SUPPORT_NS[0] <= sample['onset_ns'] <= proposal.ONSET_SUPPORT_NS[1]
                logq_atom = evaluated['logq_atom']; shift = None
                if logq_atom is not None and inside:
                    shift = -sample['logq_continuous']-logq_atom+math.log(line_mass)+math.log(1./60.)
                    if allocation:
                        shift += sample['log_allocation_importance_factor']
                weight = log_known+shift if log_known is not None and shift is not None else None
                upper = log_unknown+shift if log_unknown is not None and shift is not None else None
                unknown = bool(model_unknown and inside)
                if not inside:
                    status = 'zero_target_outside_onset_prior'
                elif unknown:
                    status = 'unknown_physical_density'
                elif weight is not None:
                    status = 'weighted_known_history'
                else:
                    status = 'physical_zero'
                energies = evaluated['deposited_energies_keV']
                positive_deposits = energies is not None and all(math.isfinite(v) and v > 0. for v in energies)
                potential = weight is not None or unknown
                requestable = bool(inside and positive_deposits and potential)
                if inside and potential and not positive_deposits and evaluated['atom'] is not None:
                    status = 'unknown_native_point_deposit_support'
                ordinal = len(histories)
                histories.append({**sample, **evaluated, 'history_id': f'trigger-{fit["original_trigger_id"]}:{stratum_id}:draw-{sample["sample_index"]}',
                    'stratum_id': stratum_id, 'stratum_ordinal': stratum_ordinal, 'draw_index': sample['sample_index'],
                    'ordinal': ordinal, 'proposal_row_index': ordinal, 'sobol_row_index': None,
                    'source_id': 'predeclared_measured_candidate_source', 'seed': seed, 'status': status,
                    'native_requestable': requestable, 'native_support_status': 'not_evaluated' if requestable else 'not_requested',
                    'physical_model_unknown': bool(model_unknown), 'physical_unknown': unknown,
                    'log_importance_weight_before_draw_average': weight, 'log_importance_weight': weight,
                    'log_unknown_importance_upper_bound_before_draw_average': upper,
                    'weight_rule': 'Physical branch density includes the sampled empirical atom mass. Divide by continuous mixture q and that exact atom mass, then multiply line mass and uniform onset density. Original stratum /N is applied only during scoring.'})
                if atom_settings is not None:
                    histories[-1]['weight_rule'] = ('The physical branch retains its original empirical atom mass. Divide by the declared complete continuous mixture q and the declared measured-conditional atom mixture q_atom; physical mass and q_atom do not cancel. Line mass and uniform onset prior multiply target/q; original stratum /N is applied only during scoring.')
                if allocation:
                    histories[-1]['weight_rule'] += (' Fixed mixture-component allocation additionally multiplies N*alpha_j/n_j exactly once, for known weight and unknown upper bound alike. Each component spans the full ordered latent space; it is not a separate physical-order integral.')
                if continuous_settings is not None and branch == 'escape':
                    histories[-1]['weight_rule'] += (' Continuous q is the complete line/source-specific atom-aware Cartesian8 mixture, including its original-q floor. Atom-energy guidance uses the separately bound original two-order full9 proposal, not the continuous mixture responsibilities. No affine Gaussian or Jacobian multiplies the physical target.')
    W.require(saved_direction is None or saved_applications == 1,
              'The declared saved-direction component must be applied to exactly one escape stratum.')
    W.require(len(histories) == count*len(strata) and len({h['history_id'] for h in histories}) == len(histories),
              'Latent physical-zero/unknown rows or their original IDs disappeared.')
    return histories, strata, models


def source_hashes(context):
    paths = []
    for name, digest in bridge.producer_hashes().items():
        candidates = [W.ROOT/directory/name for directory in ('tools', 'transport', 'simulation')]
        matched = [path for path in candidates if path.is_file() and W.sha(path) == digest]
        W.require(len(matched) == 1, 'Resolve one exact existing native bridge producer: '+name)
        paths.append(matched[0])
    paths.extend(Path(path) for path in context['producer_paths'])
    paths.extend(W.ROOT/'tools'/name for name in ('gegi_candidate_latent_prepare.py', 'gegi_candidate_latent_integral.py',
        'gegi_latent_history_proposal.py', 'gegi_photon_vertex_density.py', 'gegi_candidate_adc_window.py',
        'gegi_measured_conditional_atom_proposal.py', 'gegi_atom_aware_continuous_proposal.py',
        'gegi_affine_energy_proposal.py', 'gegi_empirical_atom_anchors.py', 'gegi_nonlinear_energy_proposal.py'))
    return {path.resolve().relative_to(W.ROOT).as_posix(): W.sha(path) for path in paths}


def prepare(output, experiment_path=DEFAULT_EXPERIMENT):
    output = Path(output).resolve(); experiment_path = Path(experiment_path).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local' and
              all(not (output/name).exists() for name in ('plan.json', 'native-request.json', 'native-complete.json', 'observation-plan.json')),
              'Keep existing latent evidence; preparation requires a new plan and no native request.')
    declaration_binding = proposal.binding(experiment_path); experiment = checked_experiment(experiment_path)
    fit = load_declared_fit(experiment)
    if fit.get('kind') == 'gegi_multimode_native_fit_packet_v1':
        import gegi_multimode_latent_proposal as multimode
        multimode.check_config(experiment['proposal'])
    experiment, experiment_binding = resolve_numerical_shape(output, experiment, declaration_binding, fit)
    experiment, experiment_binding = resolve_source_native_shapes(output, experiment, experiment_binding, fit)
    source_native_shapes = load_source_native_shapes(experiment, fit)
    observation_plan = candidate_observation_plan(fit)
    if observation_plan is not None:
        output.mkdir(parents=True, exist_ok=True)
        observation_path = output/'observation-plan.json'
        with observation_path.open('xb') as stream: stream.write(bridge.storage.encoded(observation_plan)+b'\n')
        observation, times = load_measured_observation(fit, observation_path)
    else:
        observation, times = load_measured_observation(fit)
    fit_plan = W.read(proposal._bound(fit['bindings']['native_plan']))
    run = W.read(proposal._bound(fit['bindings']['native_run']))
    ready_path = proposal._bound({'ref': (proposal._bound(fit['bindings']['native_run']).parent/'native-ready.json').relative_to(W.ROOT).as_posix(),
                                 'sha256': run['artifacts']['native-ready.json']})
    ready = W.read(ready_path)
    context = load_physical_context(experiment)
    histories, strata, models = build_histories(experiment, fit, context, source_native_shapes=source_native_shapes)
    sources = source_hashes(context)
    if fit.get('kind') == 'gegi_multimode_native_fit_packet_v1':
        sources['tools/gegi_multimode_latent_proposal.py'] = W.sha(multimode.__file__)
    inputs = flat_bindings(experiment_binding, experiment, fit['bindings'], fit['source_adc_identity'], observation, proposal.binding(ready_path))
    if source_native_shapes is not None:
        inputs = flat_bindings(inputs, source_native_shapes['input_bindings'])
    saved_components = [model['saved_direction_component'] for model in models.values() if 'saved_direction_component' in model]
    if saved_components:
        inputs = flat_bindings(inputs, saved_components)
    for item in inputs: proposal._bound(item)
    W.require(W.sha(experiment_path) == declaration_binding['sha256'], 'Experiment changed during latent preparation.')
    plan = {'kind': KIND, 'experiment': experiment_binding, 'input_bindings': inputs, 'source_sha256': sources,
            'physical_inputs': experiment['physical_inputs'], 'native_response_identity': fit_plan['native_response_identity'],
            'native_channels': ready['channels'], 'native_ready_binding': proposal.binding(ready_path),
            'sample_time_from_trigger_ns': times.tolist(), 'observation': observation, 'codesref': observation['codes_file'],
            'onset_support_ns': experiment['first_interaction_onset_prior']['bounds_ns'],
            'original_trigger_id': fit['original_trigger_id'], 'source_mm': experiment['source_mm'],
            'source_choice': experiment['source_choice'],
            'histories': histories, 'strata': strata, 'fit': fit, 'proposals': models,
            'physical_context': {'base_rate_basis': context['basis'], 'source_response': context['source_description'],
                                 'coefficient_support_keV': list(context['coefficient_support_keV'])},
            'census': {'declared_histories': len(histories), 'status_counts': dict(Counter(h['status'] for h in histories)),
                       'physical_unknown_rows': sum(h['physical_unknown'] for h in histories),
                       'native_requestable_rows': sum(h['native_requestable'] for h in histories)},
            'scope': experiment['scope'], 'native_started': False, 'adc_started': False}
    if atom_proposal_config(experiment) is not None:
        plan['atom_proposal_config'] = atom_proposal_config(experiment)
    output.mkdir(parents=True, exist_ok=True)
    with (output/'plan.json').open('xb') as stream: stream.write(bridge.storage.encoded(plan)+b'\n')
    return {'plan': proposal.binding(output/'plan.json'), 'histories': len(histories), 'strata': len(strata),
            'census': plan['census'], 'native_started': False, 'adc_started': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True); parser.add_argument('--experiment', type=Path, default=DEFAULT_EXPERIMENT)
    args = parser.parse_args(); print(json.dumps(prepare(args.output, args.experiment), allow_nan=False))


if __name__ == '__main__':
    main()
