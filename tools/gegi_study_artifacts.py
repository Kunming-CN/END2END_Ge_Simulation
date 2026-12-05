"""Read explicit saved source-study bindings without importing scientific solvers."""
from __future__ import annotations

import copy
from collections import Counter
import gzip
import json
from pathlib import Path

import scenario_workflow as W
from gegi_source_comparison import KIND as SOURCE_COMPARISON, legacy_summary

KIND = 'gegi_source_study_v1'
COMPARISON = 'gegi_fixed_modeled_pair_two_point_comparison_v1'
HOLDOUT = 'gegi_six_cell_interaction_holdout_completion_v1'
NORMALIZATION = 'gegi_finite_conditional_normalization_diagnostic_v1'
SOURCE_NATIVE = 'gegi_source_constrained_native_proposal_v1'
SOURCE_NATIVE_SHAPES = 'gegi_source_native_continuous_shapes_v1'
SPATIAL_MIXTURE = 'gegi_saved_spatial_single_photon_mixture_v1'
INDEPENDENT_EVENTS = 'gegi_independent_isolated_event_likelihood_v1'
INDEPENDENT_MODEL = 'conditionally_independent_isolated_single_photon_events_v1'
OBSERVATION_PARTITION = 'gegi_event_observation_partition_v1'
STAGE_KINDS = {'latent_prepare': 'gegi_candidate_latent_integral_v1',
               'native': 'gegi_candidate_latent_integral_v1',
               'full_prepare': 'gegi_full_context_latent_integral_v1',
               'numerator': 'gegi_full_context_latent_integral_v1',
               'selection': 'gegi_full_context_anchor_selection_mass_v1',
               'normalization': NORMALIZATION,
               'comparison': SOURCE_COMPARISON,
               'source_native_prepare': SOURCE_NATIVE,
               'source_native_fit': SOURCE_NATIVE,
               'source_native_shapes': SOURCE_NATIVE_SHAPES,
               'spatial_photon_mixture': SPATIAL_MIXTURE,
               'independent_event_likelihood': INDEPENDENT_EVENTS}


def source_models():
    """Describe current model capabilities; selecting a label changes no inputs."""
    return [
        dict(id='co60_single_photon', title='Co-60 two-line single-photon hypothesis',
             status='conditional_model_available_accuracy_unresolved',
             incident_lines_keV=[1173.228, 1332.492],
             line_weight_rule='Use the declared line masses; the saved reference uses [0.5, 0.5].',
             units=dict(positions='mm', energy='keV', time='ns', activity='Bq'),
             supported=['Full 34-channel finite-context conditional ADC numerator at declared source points.',
                        'Actual fixed-anchor DSP/card selection mass and saved conditional normalization.',
                        'Both photon orders, absorption/escape branches and unknown contributions.'],
             unsupported=['Co-60 cascade coincidence and overlapping-photon source likelihood.',
                          'Passive-scattered incident photons in the unscattered-source model.',
                          'Validated source distance, calibrated source uncertainty or a complete selected-population likelihood when original cases remain unresolved.']),
        dict(id='cs137_single_photon', title='Cs-137 661.657 keV single-photon hypothesis',
             status='conditional_model_requires_exact_profile_accuracy_unresolved',
             incident_lines_keV=[661.657],line_weight_rule='One declared photon line with mass 1.',
             units=dict(positions='mm',energy='keV',time='ns',activity='Bq'),
             supported=['Conditional all34-ADC numerator and fixed-anchor selection with an installed exact 661.657 keV native kernel and matching physical profile.',
                        'Both photon orders, absorption/escape branches, original denominators and unknown contributions.'],
             unsupported=['Substituting historical 662 keV atoms for the exact 661.657 keV kernel.',
                          'A joint Cs-137/Co-60 isotope, cascade or overlap source-inference likelihood.',
                          'Validated source precision, calibrated source probabilities or uncertainty coverage.']),
        dict(id='mixed_single_photon', title='Cs-137 / Co-60 exact-line single-photon mixture',
             status='conditional_model_requires_exact_profile_accuracy_unresolved',
             incident_lines_keV=[661.657, 1173.228, 1332.492],
             line_weight_rule='Explicit positive emitted-photon weights for all three exact lines, normalized by their declared sum. Activities are not photon weights.',
             spatial_scope='one_common_source_position_per_hypothesis',
             units=dict(positions='mm', energy='keV', time='ns', photon_weight='relative emitted-photon count'),
             supported=['One declared mixture of independent single photons using the original exact-line kernels and explicit photon weights.',
                        'The existing conditional all34-ADC and fixed-anchor selection chain at each common declared source point.',
                        'Both photon orders, absorption/escape branches, original line/branch denominators and unknown contributions.'],
             unsupported=['Converting isotope activity to photon weights without explicit emission yields and a declared acquisition model.',
                          'Co-60 cascade correlations, overlapping photons, background or different isotope source positions in one hypothesis.',
                          'Passive-scattered incident photons, validated source precision or calibrated uncertainty coverage.']),
        dict(id='joint_cs137_co60_acquisition', title='Joint Cs-137 / Co-60 acquisition',
             status='acquisition_supported_source_inference_unsupported',
             incident_lines_keV=[661.657, 1173.228, 1332.492],
             units=dict(positions='mm', energy='keV', time='ns', activity='Bq'),
             supported=['One chronological stream of configurable Cs-137 and Co-60 decays with delayed daughters and original identities.',
                        'Electrode currents combined in absolute time before shared electronics, noise, ADC and triggering.'],
             unsupported=['A joint isotope/cascade/overlap source-inference likelihood.',
                          'Calibrated source probabilities, distance or uncertainty coverage from the acquisition alone.'])]


def _pick(value, keys):
    return {key: copy.deepcopy(value[key]) for key in keys if key in value}


def _document(path):
    body = path.read_bytes()
    value = json.loads(gzip.decompress(body) if path.suffix == '.gz' else body)
    W.require(type(value) is dict, 'A study artifact must contain a JSON object.')
    return value


def _bound(root, binding):
    path = W.safe_path(root, binding['ref'])
    W.require(W.sha(path) == binding['sha256'], 'A saved study input changed: ' + binding['ref'])
    return path


def _reader(root):
    """Reuse explicitly referenced documents during one registration boundary."""
    documents = {}
    def read(binding):
        key = (binding['ref'], binding.get('sha256'))
        if key not in documents:
            path = _bound(root, binding) if binding.get('sha256') else W.safe_path(root, binding['ref'])
            documents[key] = (path, _document(path))
        return documents[key]
    return read


def _archive_identity(config, bindings):
    acquisition = config.get('acquisition', {})
    found = False
    for role, expected_role in (('acquisition', 'report'), ('candidate_archive', 'candidate_archive')):
        if role not in bindings:
            continue
        observed, expected = bindings[role], acquisition.get(expected_role)
        W.require(expected is not None and observed.get('sha256') == expected['sha256']
                  and observed.get('ref') == expected['ref'], 'Saved scientific result belongs to another acquisition or archive.')
        found |= role == 'candidate_archive'
    return found


def _target_identity(config, target):
    W.require(target.get('original_trigger_id') in config['original_trigger_ids'],
              'Saved scientific result belongs to an unselected original ID.')
    W.require(target.get('source_mm') in [row['source_mm'] for row in config['source_points']],
              'Saved scientific result uses an undeclared source point.')
    found = False
    for observation in (target.get('fit_observation_identity', {}), target.get('observation', {}), target):
        bindings = observation.get('source_adc_identity', {}).get('input_binding', {})
        found |= _archive_identity(config, bindings)
    return found


def _identity(root, config, value, path, read):
    kind = value.get('kind')
    if kind == HOLDOUT:
        return 'independent_evidence'
    if kind == INDEPENDENT_EVENTS:
        _, declaration = read(value['declaration'])
        W.require(declaration.get('kind') == 'gegi_independent_isolated_event_likelihood_declaration_v1' and
                  declaration.get('model_kind') == value.get('model_kind') == INDEPENDENT_MODEL and
                  declaration.get('acquisition') == config['acquisition'] and
                  declaration.get('source_points') == config['source_points'] and
                  all(declaration.get(key) == value.get(key) for key in ('per_event_mixture','observation_partition')),
                  'The independent-event result must retain its explicit model and original bound study inputs.')
        _, original = read(declaration['source_study'])
        W.require(original.get('acquisition') == config['acquisition'] and
                  original.get('source_points') == config['source_points'] and any(
                  all(row.get(key) == declaration['per_event_mixture'][key] for key in ('ref','sha256'))
                  for row in original.get('artifacts', [])),
                  'The conditional event model must retain its original saved spatial mixture study.')
        mixture_path, mixture = read(declaration['per_event_mixture'])
        _, partition = read(declaration['observation_partition'])
        ids = config['original_trigger_ids']
        W.require(mixture.get('kind') == SPATIAL_MIXTURE and partition.get('kind') == OBSERVATION_PARTITION and
                  value.get('selected_original_trigger_ids') == mixture.get('selected_original_trigger_ids') ==
                  partition.get('selected_original_trigger_ids') == ids and
                  value['full_joint']['original_trigger_ids'] == ids,
                  'The full conditional model and ADC partition must retain every original selected ID.')
        W.require(_archive_identity(config, {'candidate_archive':partition['archive']}) and
                  _identity(root, config, mixture, mixture_path, read) == 'bound',
                  'The independent-event model must retain the original archive and authenticated per-event mixture.')
        supports = [component['complete_component_target']['onset_support_ns']
                    for event in mixture['events'] for component in event.get('components', [])]
        W.require(supports and all(support == partition['onset_support_ns'] for support in supports),
                  'The ADC partition must use the original per-event onset contract.')
        return 'bound'
    if kind == SPATIAL_MIXTURE:
        _, declaration = read(value['declaration'])
        ids = config['original_trigger_ids']
        W.require(declaration.get('kind') == 'gegi_saved_spatial_single_photon_mixture_declaration_v1' and
                  declaration.get('selected_original_trigger_ids') == value.get('selected_original_trigger_ids') == ids and
                  declaration.get('weight_measure') == value.get('weight_measure') ==
                      'explicit_relative_emitted_photon_component_weights' and
                  declaration.get('source_points') == config['source_points'] and
                  declaration.get('acquisition') == config['acquisition'],
                  'The spatial photon mixture must retain its original selected group, acquisition, source points and declared photon-weight measure.')
        _, original = read(declaration['source_study'])
        W.require(original.get('acquisition') == declaration['acquisition'] and
                  original.get('source_points') == declaration['source_points'],
                  'A spatial photon mixture changed its bound original source-study inputs.')
        acquisition = declaration['acquisition']
        found = _archive_identity(config, {'acquisition': acquisition['report'],
                                           'candidate_archive': acquisition['candidate_archive']})
        components = declaration['components']
        W.require([(row['id'], row['photon_weight']) for row in value['components']] ==
                  [(row['id'], row['photon_weight']) for row in components],
                  'A spatial mixture changed a component identity, order or explicit photon weight.')
        points = {str(row['id']): row['source_mm'] for row in config['source_points']}
        declared = {row['id']: row for row in components}
        W.require(len(declared) == len(components) and all(points.get(str(row['source_id'])) == row['source_mm']
                  for row in components), 'Declare each photon component at an original explicit source point.')
        for row in value['components']:
            if row['physical_model'] is not None:
                W.require(row['physical_model']['source_mm'] == declared[row['id']]['source_mm'],
                          'A photon component changed its declared source position.')
        W.require([row['original_trigger_id'] for row in value['events']] == ids,
                  'Retain every original ID, including missing or unavailable component evidence.')
        for event in value['events']:
            tid = event['original_trigger_id']
            for component in event.get('components', []):
                item = declared[component['id']]
                W.require(component['photon_weight'] == item['photon_weight'] and
                          component['diagnostic'] == item['diagnostics'].get(str(tid)),
                          'A per-ID mixture contribution changed its declared diagnostic or photon weight.')
                _, diagnostic = read(component['diagnostic'])
                target = component['complete_component_target']
                W.require(diagnostic.get('kind') == NORMALIZATION and
                          diagnostic['common_target'] == target and
                          W.digest(target) == diagnostic['common_target_sha256'] == component['complete_component_target_sha256'] and
                          diagnostic['conditional_diagnostic'] == component['saved_conditional_diagnostic'] and
                          target['original_trigger_id'] == tid and target['source_mm'] == item['source_mm'],
                          'A spatial mixture changed its directly bound original ADC/physical component target.')
                W.require(_target_identity(config, target),
                          'A spatial mixture component must retain its exact original candidate archive.')
        # Missing components deliberately carry no fabricated target. The bound
        # declaration retains the acquisition/group while each row stays unknown.
        return 'bound' if found else 'unbound'
    if kind in (SOURCE_NATIVE, SOURCE_NATIVE_SHAPES):
        W.require(value.get('original_trigger_id') in config['original_trigger_ids'] and
                  value.get('source_position_mm') in [row['source_mm'] for row in config['source_points']],
                  'Source-native evidence belongs to an unselected original ID or undeclared source point.')
        for case in value.get('cases', []):
            W.require(case.get('original_trigger_id') == value['original_trigger_id'] and
                      case.get('source_position_mm') == value['source_position_mm'],
                      'A source-native case changed its original ID or source point.')
        if kind == SOURCE_NATIVE_SHAPES:
            W.require(value.get('plan') and value.get('result'),
                      'A source-native shape must retain its declared plan and completed native result.')
            result_path, result = read(value['result'])
            W.require(result.get('kind') == SOURCE_NATIVE and
                      result.get('original_trigger_id') == value['original_trigger_id'] and
                      result.get('source_position_mm') == value['source_position_mm'] and
                      result.get('plan') == value['plan'],
                      'A source-native shape changed its completed result or plan identity.')
            W.require(_identity(root, config, result, result_path, read) == 'bound',
                      'A source-native shape must retain its original archive binding.')
        if value.get('plan'):
            W.require(not value.get('plan_sha256') or value['plan']['sha256'] == value['plan_sha256'],
                      'Source-native result plan hashes differ.')
            plan_path, plan = read(value['plan'])
            W.require(plan.get('kind') == SOURCE_NATIVE and
                      plan.get('original_trigger_id') == value['original_trigger_id'] and
                      plan.get('source_position_mm') == value['source_position_mm'],
                      'Source-native results changed their declared original ID or source point.')
            return _identity(root, config, plan, plan_path, read)
        if value.get('plan_sha256'):
            plan_path, plan = read(dict(ref=(path.parent/'plan.json').relative_to(root).as_posix(),
                                        sha256=value['plan_sha256']))
            W.require(plan.get('kind') == SOURCE_NATIVE and
                      plan.get('original_trigger_id') == value['original_trigger_id'] and
                      plan.get('source_position_mm') == value['source_position_mm'],
                      'Source-native results changed their declared original ID or source point.')
            return _identity(root, config, plan, plan_path, read)
        archive = value.get('archive')
        found = bool(archive) and _archive_identity(config, {'candidate_archive': archive})
        return 'bound' if found else 'unbound'
    if kind == SOURCE_COMPARISON:
        ids = value['selected_original_trigger_ids']
        W.require(len(ids) == len(config['original_trigger_ids']) and set(ids) == set(config['original_trigger_ids'])
                  and value['source_points'] == config['source_points'],
                  'The source comparison changed the complete original-ID group or declared source points.')
        acquisition = value['acquisition']
        found = _archive_identity(config, {'acquisition': acquisition['report'],
                                           'candidate_archive': acquisition['candidate_archive']})
        points = {str(row['id']): row['source_mm'] for row in config['source_points']}
        for binding in value.get('input_diagnostics', []):
            _, diagnostic = read(binding)
            if diagnostic.get('kind') == NORMALIZATION:
                target = diagnostic['common_target']
                W.require(target['original_trigger_id'] == binding['original_trigger_id']
                          and target['source_mm'] == points[str(binding['source_id'])],
                          'A source-comparison diagnostic changed its original ID or source point.')
                _target_identity(config, target)
        return 'bound' if found else 'unbound'
    if kind == COMPARISON:
        modeled = value.get('modeled_original_trigger_ids', [])
        unknown = value.get('unresolved_original_trigger_ids', [])
        W.require(len(modeled + unknown) == len(config['original_trigger_ids'])
                  and set(modeled + unknown) == set(config['original_trigger_ids']),
                  'The saved comparison must retain every selected original ID, including unknowns.')
        declared = {str(row['id']): row['source_mm'] for row in config['source_points']}
        W.require(value.get('compared_source_hypotheses_mm')
                  and all(declared.get(str(key)) == xyz for key, xyz in value['compared_source_hypotheses_mm'].items()),
                  'The saved comparison uses undeclared source hypotheses.')
        found = False
        if value.get('common_model'):
            _, model = read(value['common_model'])
            for candidate in model.get('candidates', []):
                found |= _archive_identity(config, candidate.get('source_adc_identity', {}).get('input_binding', {}))
        return 'bound' if found else 'unbound'
    if kind == NORMALIZATION:
        return 'bound' if _target_identity(config, value.get('common_target', {})) else 'unbound'
    if kind == STAGE_KINDS['latent_prepare']:
        if value.get('plan_sha256'):
            _, plan = read(dict(ref=(path.parent/'plan.json').relative_to(root).as_posix(),sha256=value['plan_sha256']))
            return _identity(root, config, plan, path.parent/'plan.json', read)
        W.require(value.get('original_trigger_id') in config['original_trigger_ids']
                  and value.get('source_mm') in [row['source_mm'] for row in config['source_points']],
                  'Prepared histories belong to another original ID or source point.')
        archive = config.get('acquisition', {}).get('candidate_archive')
        found = any(archive and binding['ref'] == archive['ref'] and
                    _archive_identity(config, {'candidate_archive':binding})
                    for binding in value.get('input_bindings', []))
        return 'bound' if found else 'unbound'
    if kind == STAGE_KINDS['full_prepare'] and value.get('prefix_ref'):
        W.require(value.get('original_trigger_id') in config['original_trigger_ids'],
                  'Prepared full ADC context belongs to another original ID.')
        plan_ref=value['prefix_ref']+'/plan.json'
        binding=next(row for row in value['input_bindings'] if row['ref']==plan_ref)
        plan_path,plan=read(binding)
        W.require(plan['original_trigger_id']==value['original_trigger_id'],
                  'Full ADC preparation and physical histories use different original IDs.')
        archive=config.get('acquisition',{}).get('candidate_archive')
        found=any(archive and row['ref']==archive['ref'] and _archive_identity(config,{'candidate_archive':row})
                  for row in value['input_bindings'])
        return 'bound' if found and _identity(root,config,plan,plan_path,read)=='bound' else 'unbound'
    if kind == STAGE_KINDS['numerator'] and value.get('bindings', {}).get('prepared_sha256'):
        prepared_ref = (path.parent / 'prepared.json').relative_to(root).as_posix()
        _, prepared = read(dict(ref=prepared_ref, sha256=value['bindings']['prepared_sha256']))
        W.require(prepared['original_trigger_id'] in config['original_trigger_ids']
                  and value.get('source_mm') in [row['source_mm'] for row in config['source_points']],
                  'Saved numerator belongs to another original ID or source point.')
        archive = config.get('acquisition', {}).get('candidate_archive')
        found = False
        for binding in prepared.get('input_bindings', []):
            if archive and Path(binding['ref']).name == Path(archive['ref']).name:
                found |= _archive_identity(config, {'candidate_archive': binding})
        return 'bound' if found else 'unbound'
    if kind == STAGE_KINDS['selection'] and value.get('retained_full_numerator'):
        numerator_path, numerator = read(value['retained_full_numerator'])
        return _identity(root, config, numerator, numerator_path, read)
    return 'unbound'


def load(root, manifest_ref):
    """Load one explicit manifest and its declared inputs; never discover histories."""
    root = Path(root)
    path = W.safe_path(root, manifest_ref)
    config = _document(path)
    W.require(config.get('kind') == KIND, 'Choose a saved GeGI source-study manifest.')
    acquisition = config.get('acquisition', {})
    ids = acquisition.get('selected_original_trigger_ids', [])
    W.require(type(ids) is list and len(ids) == len(set(ids))
              and all(type(tid) is int and tid > 0 for tid in ids), 'Keep distinct original candidate IDs.')
    for role in ('report', 'candidate_archive'):
        if role in acquisition:
            _bound(root, acquisition[role])
    for row in config.get('candidate_sources', []):
        W.require(row['original_trigger_id'] in ids, 'A prepared source case belongs to an unselected original ID.')
        for role in ('numerator', 'selection'):
            if role in row:
                _bound(root, row[role])
    stages = config.setdefault('stages', [])
    W.require(len({row['key'] for row in stages}) == len(stages), 'Use distinct declared study stages.')
    for row in stages:
        for binding in row.get('inputs', {}).values():
            _bound(root, binding)
    config.setdefault('artifacts', [])
    config.setdefault('source_points', [])
    config['run_name'] = acquisition.get('run_name') or Path(acquisition.get('run_ref', '')).name
    config['original_trigger_ids'] = copy.deepcopy(ids)
    config['source_model'] = config.get('source_model', acquisition.get('source_model'))
    config['manifest_ref'] = path.relative_to(root).as_posix()
    config['manifest_sha256'] = W.sha(path)
    read = _reader(root)
    config['_artifact_binding_status'] = {}
    for binding in config['artifacts']:
        artifact_path, value = read(binding)
        W.require(not binding.get('kind') or binding['kind'] == value.get('kind'),
                  'Saved study artifact kind differs from its declaration.')
        key = binding['ref'] + '#' + (binding.get('sha256') or W.sha(artifact_path))
        config['_artifact_binding_status'][key] = _identity(root, config, value, artifact_path, read)
    return config


def _mass_summary(value):
    result = _pick(value, ('status_counts', 'unknown_rows', 'unknown_bound_unavailable_rows',
        'log_known_mc_numerator', 'log_known_mc_selection_mass', 'known_mc_relative_standard_error',
        'known_mc_uncertainty_scope', 'log_finite_unknown_upper_terms_mc_estimate',
        'log_total_mc_selection_mass_lower', 'log_total_mc_selection_mass_upper',
        'unknown_bound_scope', 'denominator_rule', 'field_interpretation', 'scope'))
    result['strata'] = [_pick(row, ('stratum_id', 'incident_keV', 'branch', 'proposal_count',
        'status_counts', 'unknown_rows', 'unknown_bound_unavailable_rows')) for row in value.get('strata', [])]
    return result


def _summary(value, declaration=None, observation_partition=None, per_event_mixture=None):
    kind = value.get('kind')
    result = _pick(value, ('kind', 'status', 'scope', 'original_trigger_id', 'source_mm', 'units'))
    if kind == INDEPENDENT_EVENTS:
        result.update(_pick(value, ('model_kind','model_definition','selected_original_trigger_ids',
            'unavailable_factor_original_ids','event_factor_statuses','full_joint','modeled_subset',
            'per_event_mixture','observation_partition','declaration')))
        result['per_event_factors'] = [_pick(row, ('original_trigger_id','status','log_mixture_known_part',
            'log_finite_mc_unknown_envelope_lower','log_finite_mc_unknown_envelope_upper',
            'unknown_contributions_present','numerical_error','unavailable_components','identity_mismatches'))
            for row in per_event_mixture['events']]
        result['partition_evidence'] = dict(
            _pick(observation_partition, ('kind','onset_support_ns','physical_event_independence_status')),
            events=[_pick(row, ('original_trigger_id','observation_status','conditioning_sample_interval',
                'predicted_sample_interval','conditioning_status','known_isolation_conflicts',
                'physical_parent_assignment_status','background_status','unmeasured_parent_or_background_dependence'))
                for row in observation_partition['events']],
            pairs=[_pick(row, ('left_original_trigger_id','right_original_trigger_id','comparison_status',
                'shared_sample_interval','shared_sample_count','shared_adc_code_count','shared_adc_bytes_equal',
                'conditioning_with_conditioning','conditioning_with_predicted','predicted_with_conditioning',
                'predicted_with_predicted','physical_event_independence_status'))
                for row in observation_partition['pairs']])
    elif kind == SPATIAL_MIXTURE:
        result.update(_pick(value, ('selected_original_trigger_ids', 'retained_unresolved_original_ids',
            'weight_measure', 'formula', 'component_specific_target_fields', 'new_physical_histories',
            'new_native', 'new_noise', 'new_scores', 'new_normalizations', 'declaration')))
        declared = {row['id']: row for row in declaration['components']}
        result['components'] = []
        for row in value['components']:
            component = _pick(row, ('id', 'photon_weight'))
            component.update(_pick(declared[row['id']], ('source_id', 'source_mm')))
            component.update(_pick(row['physical_model'] or {}, ('incident_lines_keV', 'line_masses')))
            result['components'].append(component)
        result['events'] = []
        for row in value['events']:
            event = _pick(row, ('original_trigger_id', 'status', 'log_mixture_known_part',
                'log_finite_mc_unknown_envelope_lower', 'log_finite_mc_unknown_envelope_upper',
                'unknown_contributions_present', 'numerical_error', 'unavailable_components', 'identity_mismatches'))
            event['components'] = [_pick(item, ('id', 'photon_weight', 'diagnostic',
                'complete_component_target_sha256')) for item in row.get('components', [])]
            result['events'].append(event)
    elif kind == SOURCE_COMPARISON:
        result.update(_pick(value, ('selected_original_trigger_ids', 'common_modeled_original_trigger_ids',
            'source_points', 'sources', 'contrasts', 'acquisition', 'input_diagnostics', 'target_compatibility',
            'full_joint_status', 'conditional_model_preference', 'source_distance_mm', 'scientific_stages_recomputed',
            'numerical_error_evidence')))
    elif kind == COMPARISON:
        result.update(_pick(value, ('modeled_original_trigger_ids', 'unresolved_original_trigger_ids',
            'full_fixed_three_candidate_joint_status', 'compared_source_hypotheses_mm',
            'modeled_pair_log_conditional_by_source', 'first_order_independent_mcse',
            'finite_mc_unknown_contrast_envelope', 'accuracy_checks', 'total_original_histories',
            'new_declared_physical_histories', 'distinct_declared_mc_streams', 'truth_accessed')))
        # Retain the saved contrast's actual name rather than assuming source indices.
        result.update({key: value[key] for key in value if key.endswith('_log_conditional')})
        result['per_candidate_source'] = [dict(_pick(row, ('original_trigger_id', 'source_index')),
            conditional=_pick(row.get('conditional', {}), ('log_conditional_estimate',
                'first_order_log_ratio_mcse', 'log_mc_envelope_lower', 'log_mc_envelope_upper',
                'unknown_contributions_present', 'unknowns', 'mc_envelope_scope')))
            for row in value.get('per_candidate_source', [])]
    elif kind == HOLDOUT:
        result.update(_pick(value, ('independent_positions', 'physical_cases', 'conditional_ADC_observations',
            'conditional_site_observations', 'current_error_summary', 'current_status_counts',
            'independent_coverage_protocol', 'availability', 'conditional_position_containment',
            'unknown_independent_positions', 'all20_conditional_covariance')))
    elif kind == NORMALIZATION:
        target = value.get('common_target', {})
        result['target'] = _pick(target, ('original_trigger_id', 'source_mm', 'incident_lines_keV',
            'line_masses', 'measurement_contract', 'native_channels', 'onset_support_ns'))
        result['conditional_diagnostic'] = copy.deepcopy(value.get('conditional_diagnostic', {}))
        result['lanes'] = {name: dict(_pick(lane, ('physical_histories', 'concentration')),
            summary=_mass_summary(lane.get('summary', {}))) for name, lane in value.get('lanes', {}).items()}
    elif kind in (SOURCE_NATIVE, SOURCE_NATIVE_SHAPES):
        result.update(_pick(value, ('source_position_mm', 'incident_lines_keV', 'line_masses',
            'plan', 'plan_sha256', 'result', 'archive', 'observation_full_shape', 'config',
            'native_groups', 'new_native_groups', 'restored_native_groups', 'worker_load_seconds',
            'elapsed_seconds', 'case_status_counts', 'native_started', 'native_response_recomputed',
            'physical_target_unchanged', 'sampling_eligible')))
        result['cases'] = [_pick(row, ('case_id', 'original_trigger_id', 'source_position_mm',
            'incident_keV', 'interaction_order', 'preparation_status', 'optimization_status',
            'response_status', 'shape_status', 'stop_reason', 'attempted_steps', 'accepted_steps',
            'native_objective_chi2', 'initial_native_objective_chi2', 'final_scaled_gradient_inf',
            'native_failure', 'arrays')) for row in value.get('cases', [])]
        result['preparation_status_counts'] = dict(Counter(row['preparation_status']
            for row in value.get('cases', []) if row.get('preparation_status') is not None))
        result['optimization_status_counts'] = dict(Counter(row['optimization_status']
            for row in value.get('cases', []) if row.get('optimization_status') is not None))
        result['shape_status_counts'] = dict(Counter(row['shape_status']
            for row in value.get('cases', []) if row.get('shape_status') is not None))
    elif kind in STAGE_KINDS.values():
        result.update(_pick(value, ('measurement_contract', 'selection_event', 'source_choice','census',
                                   'new_field_solve','worker_load_seconds','elapsed_seconds','preparation_elapsed_seconds')))
        result['summary'] = _mass_summary(value.get('summary', {}))
        if value.get('records'):
            result['original_histories']=len(value['records'])
            result['record_status_counts']=dict(Counter(row['status'] for row in value['records']))
    else:
        # An unfamiliar/legacy diagnostic retains its own name and is never relabelled full ADC.
        result.update(_pick(value, ('measurement_contract', 'source_census', 'counts', 'storage_counts')))
    return result


def _artifact(root, binding, config):
    path = _bound(root, binding) if binding.get('sha256') else W.safe_path(root, binding['ref'])
    value = _document(path)
    W.require(not binding.get('kind') or binding['kind'] == value.get('kind'),
              'Saved study artifact kind differs from its declaration.')
    identities = config.setdefault('_artifact_binding_status', {})
    digest = binding.get('sha256') or W.sha(path)
    key = binding['ref'] + '#' + digest
    if key not in identities:
        identities[key] = _identity(root, config, value, path, _reader(root))
    identity = identities[key]
    declaration = (_document(_bound(root, value['declaration']))
                   if value.get('kind') in (SPATIAL_MIXTURE,INDEPENDENT_EVENTS) else None)
    partition = (_document(_bound(root, value['observation_partition']))
                 if value.get('kind') == INDEPENDENT_EVENTS else None)
    mixture = (_document(_bound(root, value['per_event_mixture']))
               if value.get('kind') == INDEPENDENT_EVENTS else None)
    return dict(key=binding.get('key', path.name), title=binding.get('title', path.name),
        role=binding.get('role'), kind=value.get('kind'), ref=binding['ref'],
        sha256=digest, binding_status=identity,
        execution_status='unsupported' if identity == 'unbound' else 'completed',
        scientific_status=value.get('status'), summary=_summary(value, declaration, partition, mixture))


def results(root, config):
    """Return small summaries of existing files, keeping execution/science states separate."""
    root = Path(root)
    artifacts = [_artifact(root, row, config) for row in config.get('artifacts', [])]
    stages = []
    for row in config.get('stages', []):
        stage = _pick(row, ('key', 'kind', 'output_ref', 'unsupported_reason'))
        path = W.safe_path(root, row['output_ref']) if row.get('output_ref') else None
        if row.get('status') == 'unsupported' or row['kind'] not in STAGE_KINDS:
            stage['status'] = 'unsupported'
        elif path is not None and path.is_file():
            binding = dict(key=row['key'], title=row.get('title', row['key']), ref=row['output_ref'],
                           kind=STAGE_KINDS[row['kind']])
            if row.get('output_sha256'):
                binding['sha256'] = row['output_sha256']
            artifact = _artifact(root, binding, config)
            artifacts.append(artifact)
            stage.update(status=artifact['execution_status'], scientific_status=artifact['scientific_status'])
        else:
            stage['status'] = 'prepared'
        stages.append(stage)
    comparison = next((row['summary'] for row in artifacts
                       if row['kind'] == SOURCE_COMPARISON and row['binding_status'] == 'bound'), None)
    if comparison is None:
        comparison = next((row['summary'] for row in artifacts
                           if row['kind'] == COMPARISON and row['binding_status'] == 'bound'), {})
    source_comparison = (copy.deepcopy(comparison) if comparison.get('kind') == SOURCE_COMPARISON else
                         legacy_summary(comparison, config['original_trigger_ids']) if comparison else None)
    spatial_mixture = next((row['summary'] for row in artifacts
        if row['kind'] == SPATIAL_MIXTURE and row['binding_status'] == 'bound'), None)
    independent_events = next((row['summary'] for row in artifacts
        if row['kind'] == INDEPENDENT_EVENTS and row['binding_status'] == 'bound'), None)
    unknown = comparison.get('unresolved_original_trigger_ids', [])
    if comparison.get('kind') == SOURCE_COMPARISON:
        unknown = [tid for tid in config['original_trigger_ids'] if any(
            tid in row['unknown_original_trigger_ids'] or tid in row['missing_original_trigger_ids']
            for row in comparison['sources'])]
    if spatial_mixture is not None:
        unknown = spatial_mixture['retained_unresolved_original_ids']
    if independent_events is not None:
        unknown = independent_events['unavailable_factor_original_ids']
    current = independent_events or spatial_mixture or comparison
    summary = dict(title=config.get('title', config['run_name']), run_name=config['run_name'],
        selected_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
        source_points=copy.deepcopy(config.get('source_points', [])), source_model=config.get('source_model'),
        binding_status='bound' if current else 'no_bound_source_comparison',
        scientific_status=(independent_events['full_joint']['status'] if independent_events else current.get('status')),
        scope=current.get('scope'),
        hypotheses=copy.deepcopy(comparison.get('compared_source_hypotheses_mm',
            {str(row['id']): row['source_mm'] for row in comparison.get('source_points', [])})),
        modeled_original_trigger_ids=(independent_events['modeled_subset']['original_trigger_ids'] if independent_events else
            [row['original_trigger_id'] for row in spatial_mixture['events']
            if row['log_mixture_known_part'] is not None] if spatial_mixture else
            copy.deepcopy(comparison.get('modeled_original_trigger_ids', comparison.get('common_modeled_original_trigger_ids', [])))),
        unresolved_original_trigger_ids=copy.deepcopy(unknown),
        numeric_error=(independent_events['full_joint']['numerical_error'] if independent_events else
            _pick(comparison, ('first_order_independent_mcse', 'finite_mc_unknown_contrast_envelope', 'contrasts',
                                        'numerical_error_evidence'))))
    return dict(summary=summary, artifacts=artifacts, stages=stages, source_comparison=source_comparison,
                spatial_photon_mixture=spatial_mixture,
                independent_event_likelihood=independent_events,
                m4=[row['summary'] for row in artifacts if row['kind'] == HOLDOUT], m5=source_models())
