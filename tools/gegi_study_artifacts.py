"""Read explicit saved source-study bindings without importing scientific solvers."""
from __future__ import annotations

import copy
from collections import Counter
import gzip
import hashlib
import json
import math
from pathlib import Path

import scenario_workflow as W
from gegi_source_comparison import KIND as SOURCE_COMPARISON, legacy_summary, physical_target_signature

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
FRACTION_PROFILE = 'gegi_two_source_photon_fraction_profile_v1'
KNOWN_HISTORY_PAIR = 'gegi_paired_known_history_evaluation_v1_result'
KNOWN_HISTORY_EVALUATION = 'gegi_paired_known_history_evaluation_v1'
KNOWN_HISTORY_MEASUREMENT = 'gegi_all_pre_codes_known_native_history_adc_target_v1'
FINITE_BACKGROUND_MIXTURE = 'gegi_finite_background_history_mixture_v1'
PARENT_HISTORY = 'gegi_finite_parent_history_evaluation_v1_result'
PARENT_MEASUREMENT = 'gegi_all_pre_codes_empirical_parent_history_adc_target_v1'
PARENT_SOURCE_MIXTURE = 'gegi_saved_complete_parent_source_mixture_v1'
PARENT_ARRIVAL = 'gegi_finite_parent_arrival_evaluation_v1'
PARENT_ARRIVAL_RESULT = PARENT_ARRIVAL + '_result'
PARENT_ARRIVAL_DRAWS = PARENT_ARRIVAL + '_draw_plan'
PARENT_ARRIVAL_MEASUREMENT = 'gegi_all_pre_codes_uniform_parent_arrival_adc_target_v1'
PARENT_ARRIVAL_ANCHOR = 'gegi_parent_arrival_anchor_refinement_v1'
POPULATION_IMPORTANCE_INTEGRAL = 'gegi_population_importance_integral_v1'
POPULATION_SELECTION_REFINEMENT = 'gegi_saved_population_selection_refinement_v1'
POPULATION_ACTIVITY_PROFILE = 'gegi_saved_population_activity_profile_v1'
POPULATION_ZERO_MARGINAL = 'gegi_saved_population_zero_marginal_profile_v1'
POPULATION_OBSERVED_CELL = 'gegi_saved_population_observed_cell_v1'
POPULATION_NOISE_FACTORIZATION = 'gegi_saved_population_noise_factorization_v1'
POPULATION_ANCHOR_OWNERSHIP = 'gegi_saved_population_anchor_ownership_certificates_v1'
POPULATION_ANCHOR_REFINEMENT = 'gegi_saved_population_anchor_refinement_v1'
POPULATION_PROJECTED_NOISE = 'gegi_saved_population_projected_noise_v1'
PAIRED_LOG_MOMENTS = 'gegi_saved_paired_log_moments_v1'
PHOTON_CHAIN_PREPARED = 'gegi_ordered_photon_chain_preparation_v1'
PHOTON_CHAIN_NATIVE = 'gegi_ordered_photon_chain_native_v1'
PHOTON_CHAIN_SITE_BASIS = 'gegi_photon_chain_site_basis_v1'
PHOTON_CHAIN_ADC = 'gegi_fixed_photon_chain_adc_factor_v1'
PHOTON_CHAIN_FIT = 'gegi_declared_photon_chain_fit_v1'
PHOTON_CHAIN_FIT_CORE = 'gegi_fixed_atom_ordered_photon_chain_native_fit_v1'
PHOTON_CHAIN_FIT_ALGORITHM = 'finite_chain_bounded_actual_native_backtracking_v1'
PHOTON_CHAIN_FIT_SESSION = 'gegi_photon_chain_native_fit_session_v1'
PHOTON_CHAIN_INITIALIZATION = 'gegi_declared_measured_photon_chain_initialization_v1'
PHOTON_CHAIN_PROPOSAL_PREPARATION = 'gegi_fixed_stratum_photon_chain_proposal_preparation_v1'
PHOTON_CHAIN_ATOM_PREPARATION = 'gegi_complete_atom_photon_chain_proposal_preparation_v1'
PHOTON_CHAIN_ATOM_GUIDANCE = 'gegi_complete_atom_conditional_energy_guidance_v1'
PHOTON_CHAIN_GUIDED_ATOM = 'gegi_complete_original_empirical_guided_atom_proposal_v1'
PHOTON_CHAIN_PROPOSAL = 'gegi_fixed_stratum_photon_chain_student_t_proposal_v1'
PHOTON_CHAIN_SAVED_PROPOSAL = 'gegi_saved_bounded_native_photon_chain_student_t_proposal_v1'
PHOTON_CHAIN_PROPOSAL_MIXTURE = 'gegi_declared_photon_chain_student_t_mixture_v1'
PHOTON_CHAIN_PHYSICAL_MIXTURE = 'gegi_declared_photon_chain_physical_mixture_v1'
PHOTON_CHAIN_PHYSICAL_PROPOSAL = 'gegi_fixed_atom_box_ray_proposal_v1'
PHOTON_CHAIN_SAVED_DONOR = 'gegi_saved_photon_chain_student_t_donor_v1'
PHOTON_CHAIN_INTEGRAL_EXECUTION = 'gegi_photon_chain_integral_execution_v1'
PHOTON_CHAIN_INTEGRAL = PHOTON_CHAIN_INTEGRAL_EXECUTION+'_completion'
PHOTON_CHAIN_INTEGRAL_RESULT = 'gegi_fixed_stratum_photon_chain_joint_integral_v1'
PHOTON_CHAIN_ATOM_INTEGRAL_RESULT = 'gegi_complete_atom_photon_chain_joint_integral_v1'
PHOTON_CHAIN_ATOM_MARGINAL_EXECUTION = 'gegi_photon_chain_atom_marginal_execution_v1'
PHOTON_CHAIN_ATOM_MARGINAL = PHOTON_CHAIN_ATOM_MARGINAL_EXECUTION+'_completion'
PHOTON_CHAIN_ATOM_MARGINAL_RESULT = 'gegi_complete_atom_marginal_photon_chain_joint_integral_v1'
PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION = 'gegi_native_energy_joint_photon_chain_preparation_v1'
PHOTON_CHAIN_NATIVE_ENERGY_EXECUTION = 'gegi_native_energy_joint_photon_chain_execution_v1'
PHOTON_CHAIN_NATIVE_ENERGY = PHOTON_CHAIN_NATIVE_ENERGY_EXECUTION+'_completion'
PHOTON_CHAIN_NATIVE_ENERGY_RESULT = 'gegi_native_energy_joint_photon_chain_integral_v1'
PHOTON_CHAIN_POSITION_TIME_PROPOSAL = 'gegi_photon_chain_position_time_proposal_v1'
PHOTON_CHAIN_NATIVE_ENERGY_GUIDE = 'gegi_native_linear_complete_atom_terminal_energy_guide_v1'
PHOTON_CHAIN_MODEL = 'fixed_order_empirical_first_kn_single_photon_chain'
PASSIVE_PHOTON_PREPARED = 'gegi_declared_passive_photon_chain_preparation_v1'
PASSIVE_PHOTON_NATIVE = 'gegi_declared_passive_photon_chain_native_v1'
PASSIVE_PHOTON_MODEL = 'one_passive_compton_then_active_kn_absorption_chain'
PASSIVE_ESCAPE_MODEL = 'one_passive_compton_then_active_kn_directed_escape_chain'
PASSIVE_ESCAPE_ENERGY = 'gegi_passive_fixed_escape_energy_v1'
PASSIVE_TERMINAL_RESPONSE = 'gegi_passive_terminal_response_v1'
PASSIVE_TERMINAL_INTEGRAL = 'gegi_passive_terminal_integral_v1'
INCIDENT_INTEGRAL = 'gegi_measured_incident_path_integral_v1'
INCIDENT_INPUTS = INCIDENT_INTEGRAL+'_incidence'
INCIDENT_PHASE = 'gegi_measured_incident_phase_v1'
INCIDENT_SITE_FIT = 'gegi_measured_incident_site_fit_v1'
INCIDENT_MODEL = 'fixed_three_active_direct_and_once_scattered_kn'
PASSIVE_TERMINAL_MODEL = 'one_passive_compton_then_active_kn_competing_terminals'
DIRECT_PHOTON_MODEL = 'uncollided_incidence_active_kn_absorption_chain'
DIRECT_ESCAPE_MODEL = 'uncollided_incidence_active_kn_directed_escape_chain'
DIRECT_TERMINAL_MODEL = 'uncollided_incidence_active_kn_competing_terminals'
POPULATION_IMPORTANCE_MODEL = 'finite_inventory_parent_population_joint_adc_importance'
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
               'independent_event_likelihood': INDEPENDENT_EVENTS,
               'photon_fraction_profile': FRACTION_PROFILE,
               'known_history_diagnostic': KNOWN_HISTORY_PAIR,
               'background_history_mixture': FINITE_BACKGROUND_MIXTURE,
               'parent_history_diagnostic': PARENT_HISTORY,
               'parent_source_mixture': PARENT_SOURCE_MIXTURE,
               'parent_arrival_fit': PARENT_ARRIVAL_DRAWS,
               'parent_arrival_diagnostic': PARENT_ARRIVAL_RESULT,
               'population_activity_profile': POPULATION_ACTIVITY_PROFILE,
               'population_zero_marginal': POPULATION_ZERO_MARGINAL,
               'population_observed_cell': POPULATION_OBSERVED_CELL,
               'population_noise_factorization': POPULATION_NOISE_FACTORIZATION,
               'population_anchor_ownership': POPULATION_ANCHOR_OWNERSHIP,
               'population_anchor_refinement': POPULATION_ANCHOR_REFINEMENT,
               'population_projected_noise': POPULATION_PROJECTED_NOISE,
               'paired_log_moments': PAIRED_LOG_MOMENTS,
               'photon_chain_preparation': PHOTON_CHAIN_PREPARED,
               'photon_chain_native': PHOTON_CHAIN_NATIVE,
               'photon_chain_site_basis': PHOTON_CHAIN_SITE_BASIS,
               'photon_chain_adc': PHOTON_CHAIN_ADC,
               'photon_chain_fit': PHOTON_CHAIN_FIT,
               'photon_chain_fit_session': PHOTON_CHAIN_FIT_SESSION,
               'photon_chain_initialization': PHOTON_CHAIN_INITIALIZATION,
               'photon_chain_proposal_preparation': PHOTON_CHAIN_PROPOSAL_PREPARATION,
               'photon_chain_atom_preparation': PHOTON_CHAIN_ATOM_PREPARATION,
               'photon_chain_integral': PHOTON_CHAIN_INTEGRAL,
               'photon_chain_atom_marginal': PHOTON_CHAIN_ATOM_MARGINAL,
               'photon_chain_native_energy_preparation': PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION,
               'photon_chain_native_energy': PHOTON_CHAIN_NATIVE_ENERGY,
               'passive_escape_energy': PASSIVE_ESCAPE_ENERGY,
               'passive_terminal_response': PASSIVE_TERMINAL_RESPONSE,
               'passive_terminal_integral': PASSIVE_TERMINAL_INTEGRAL,
               'measured_incident_inputs': INCIDENT_INPUTS,
               'measured_incident_integral': INCIDENT_INTEGRAL,
               'measured_incident_phase': INCIDENT_PHASE,
               'measured_incident_site_fit': INCIDENT_SITE_FIT,
               'passive_photon_preparation': PASSIVE_PHOTON_PREPARED,
               'passive_photon_native': PASSIVE_PHOTON_NATIVE}


def source_models():
    """Describe current model capabilities; selecting a label changes no inputs."""
    return [
        *[dict(id=model, title='Uncollided incidence in Ge with '+title,
               status='nominal_direct_active_chain_source_unresolved',
               units=dict(positions='mm', energy='keV', time='ns'),
               supported=['All traversed material attenuations before the first active interaction.',
                          'Ordered Ge deposits, explicit first-active clock and nominal free-electron KN physics.'],
               unsupported=['An empirical first atom, passive interaction, cascade or source localization.'])
          for model, title in ((DIRECT_PHOTON_MODEL, 'terminal absorption'),
                               (DIRECT_ESCAPE_MODEL, 'directed escape'),
                               (DIRECT_TERMINAL_MODEL, 'competing terminals'))],
        dict(id=INCIDENT_MODEL, title='Measured three-site direct and once-scattered incidence',
             status='conditional_model_source_inference_unresolved',
             units=dict(positions='mm', energy='keV', time='ns'),
             supported=['All measured basins, six orders per draw and separate direct, Al and air terms.',
                        'Conditional terminal factors use each original ADC clock. Unknown terms stay visible.'],
             unsupported=['Inferred site count, implicit event independence, source accuracy or interval coverage.']),
        dict(id=PASSIVE_TERMINAL_MODEL, title='Passive chain with competing absorption and escape responses',
             status='declared_terminal_quadrature_available_source_unresolved',
             units=dict(positions='mm', energy='keV', time='ns', voltage='V'),
             supported=['One absorption and ordered fixed-energy escape responses on a common incident path.',
                        'Separate spatial and spatial-per-energy densities with independent 34-channel means.',
                        'Explicit full energy partition with matched pre evidence and fixed-anchor selection.'],
             unsupported=['An observed trigger assignment, an implicit energy measure or source inference.']),
        dict(id=PASSIVE_ESCAPE_MODEL, title='Declared passive scatter followed by active Ge scatters and escape',
             status='nominal_physical_chain_preparation_available_no_source_inference',
             units=dict(positions='mm', energy='keV', time='ns', outgoing_solid_angle='sr'),
             supported=['One Al or air scatter, ordered Ge Compton recoils and one declared outgoing unit vector.',
                        'Survival through all materials to the world exit, with separate recoil and escape energy.',
                        'Only positive active recoils enter the native group at the first active clock.',
                        'Separate periodic exit-azimuth quadrature at fixed recoil, retaining unknown rays.'],
             unsupported=['An integral over recoil energy, additional passive scatters, cascades or source inference.']),
        dict(id=PASSIVE_PHOTON_MODEL, title='Declared passive scatter followed by active Ge absorption',
             status='nominal_physical_chain_preparation_available_no_source_inference',
             units=dict(positions='mm', energy='keV', time='ns'),
             supported=['One explicit Al/air Compton vertex before ordered active Ge vertices and terminal absorption.',
                        'Complete material path, energy and flight ledger; passive deposits remain outside native Ge inputs.',
                        'Exact saved coefficient energies with missing support retained as unknown; no automatic initialization.',
                        'Use the existing explicit native collection and full original ADC factor with the first active interaction onset.'],
             unsupported=['Livermore final-state equivalence, full passive-scatter multiplicity, secondary-electron transport or nuclear cascades.',
                          'A source integral, original-event reconstruction, validated accuracy or uncertainty coverage.']),
        dict(id=PHOTON_CHAIN_MODEL,title='Explicit fixed-order single-photon chain',
             status='fixed_chain_factor_and_numerical_fit_available_source_inference_unresolved',
             units=dict(positions='mm',energy='keV',time='ns'),
             supported=['Caller-declared source, line, ordered vertices, first empirical atom and terminal branch using bound existing physical inputs.',
                        'Complete energy/flight ledger and native-group metadata only after actual geometry/model coordinate proof.',
                        'One fixed-chain conditional factor on the original full34 ADC/pre clock at an explicitly declared onset, retaining native/quadrature unknowns.',
                        'Reopen one declared fixed-N/order/atom/source numerical native-response local fit, retaining original ADC bindings, stopping states and pending derivatives.',
                        'Retain every declared finite-N measured center-template topology and optimizer outcome as numerical starts, with the full original ADC separately bound.',
                        'Prepare one fixed-stratum continuous numerical proposal and explicit-onset physical importance weights, preserving every draw/zero/unknown without a group likelihood.',
                        'Reopen one declared fixed-stratum joint numerator/selection diagnostic with the same raw weight and pre evidence, original N/M and explicit unknowns.',
                        'Prepare and integrate one explicit source/line/N/branch/order family over its complete current original empirical atom counting roster, retaining all draws and unknowns.',
                        'Reopen the explicit native-energy joint proposal and its same-target ADC/selection integral, retaining original position/time samples and true atom-counting/terminal-energy density.'],
             unsupported=['A chain-length/order mixture, full nuclear decay, normalized source ratio or reconstruction of context original IDs.',
                          'Source inference, experimental validation or calibrated accuracy/coverage.']),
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
        dict(id='finite_complete_parent_history', title='Declared complete source-parent library',
             status='finite_empirical_conditional_model_accuracy_unresolved',
             units=dict(positions='mm', energy='keV', time='ns', parent_weight='initial-parent count / all initial parents'),
             supported=['All original parent emissions, deposits and internal clocks retained jointly at the original library source position.',
                        'Positive prior mass for zero-deposit parents; missing or failed native groups remain unknown.',
                        'Whole-parent pre-code evidence, conditional ADC response and new fixed-anchor selection under an explicit fixed onset.'],
             unsupported=['Moving saved histories to a different source position without new transport.',
                          'A continuous exact source law, arbitrary arrival process, inter-parent overlap or initial daughter inventory.',
                          'Independent experimental cascade/angular validation, calibrated source distance or coverage.']),
        dict(id='finite_complete_parent_source_mixture', title='Saved complete-parent source components',
             status='saved_arithmetic_available_requires_distinct_forward_libraries',
             units=dict(positions='mm', time='ns', source_weight='initial-parent prior before pre codes'),
             supported=['Explicit positive priors over registered complete-parent sources, keeping their original libraries, positions, onsets and 1/N measures.',
                        'Per-original-ID saved numerator/selection mixtures with unknown contributions and shared-noise covariance.'],
             unsupported=['Treating repeated registrations of one physical library as a second source.',
                          'Photon-weight or activity conversion, new physical source generation, a joint product across observed events or calibrated source uncertainty.']),
        dict(id='finite_complete_parent_arrival', title='Complete parent with a declared finite arrival-time prior',
             status='finite_empirical_conditional_arrival_model_accuracy_unresolved',
             units=dict(positions='mm', time='ns', parent_weight='initial-parent count / all initial parents'),
             supported=['One complete parent under an explicitly declared finite uniform arrival interval, preserving all correlated internal emissions.',
                        'Saved full-support onset guidance with exact prior/proposal weights, paired numerator/selection and authenticated zero-response reuse.',
                        'Original ADC pre frames and residual-state measure remain unchanged; original observed IDs stay separate.'],
             unsupported=['A Poisson arrival/activity law, multiple-parent overlap or a joint event likelihood.',
                          'Mixing arrival-prior results through the fixed-onset source-mixture entry or interpreting guidance as a physical time prior.',
                          'Continuous source accuracy, finite-library physics precision or calibrated uncertainty coverage.']),
        dict(id=POPULATION_IMPORTANCE_MODEL, title='Joint finite-population importance model',
             status='finite_importance_inference_numerically_unresolved',
             units=dict(positions='mm', time='ns', activity='Bq', parent_mark_mass='1 / all original library roots'),
             supported=['Declared complete Cs/Co parent populations and separate initial Ba inventory with their original source libraries, clocks and zero marks.',
                        'One quiet-start ADC union for the full selected original-ID group and shared finite-anchor selection.',
                        'Fresh full-support Palm importance proposals and saved paired-population numerator/selection arithmetic, with unknown contributions and MCSE.',
                        'Explicit finite activity grids from saved complete populations, with associated initial inventory, zero marks and shared-sample numerical covariance retained.',
                        'Saved zero-mark Poisson marginalization when the complete proposal and ADC factor admit that exact factorization; all zero census and nonzero unknowns remain bound.',
                        'Saved observed-ADC-cell selection decomposition only after the original fixed anchors explicitly admit the original code union.',
                        'Conditional noise products over disjoint ADC components using distinct saved noise rows, retaining complete populations as the independent outer units.'],
             unsupported=['Resolved source position/distance, calibrated source probabilities or uncertainty coverage.',
                          'Treating shared inner noise draws as independent populations or multiplying old event conditional ratios.',
                          'Whole-acquisition baseline estimation or stationary electronic history, and nonlinear carrier interactions across separate families.']),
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


def _atom_guidance_summary(value):
    return _pick(value,('kind','status','source_binding','source_family','guidance_only','target_model_eligible',
        'original_trigger_id','parameter_order','parameter_units','old_latent_order','variable_mapping',
        'continuous_energy_guide','guidance_origin','compatibility_contract','coordinate_evidence',
        'input_bindings','source_sha256','reason','scope'))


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


def _chain_initialization(root, value, read):
    """Read the saved ID/N/topology tree without importing its fitting engine."""
    _,plan=read(value['plan']);_,result=read(value['result']);events=[]
    for event in result['events']:
        _,observation=read(event['observation']);_bound(root,observation['arrays']);groups=[]
        for entry in event['groups']:
            _,group=read(entry['result']);hypotheses=[]
            for row in group['hypotheses']:
                _,hypothesis=read(row['result']);hypotheses.append(hypothesis)
                W.require(hypothesis['kind']==PHOTON_CHAIN_INITIALIZATION+'_hypothesis' and
                          hypothesis['status']=='completed_center_hypothesis' and hypothesis['plan']==value['plan'] and
                          hypothesis['observation']==event['observation'] and
                          hypothesis['original_trigger_id']==event['original_trigger_id'] and
                          hypothesis['site_count']==entry['site_count'] and
                          hypothesis['initialization']['hypothesis']==hypothesis['hypothesis'] and
                          hypothesis['clock_contract']==plan['clock_contract'],
                          'Retain each saved original-ID/N/topology, clock and complete optimizer outcomes.')
            W.require(group['kind']==PHOTON_CHAIN_INITIALIZATION+'_topology_group' and
                      group['plan']==value['plan'] and group['observation']==event['observation'] and
                      group['original_trigger_id']==event['original_trigger_id'] and group['site_count']==entry['site_count'] and
                      group['status']==entry['status'] and group['topology_selection_performed'] is False,
                      'Read every declared topology group without selecting a site count or photon order.')
            groups.append(dict(result=copy.deepcopy(entry['result']),summary=group,hypotheses=hypotheses))
        W.require(observation['kind']==PHOTON_CHAIN_INITIALIZATION+'_observation' and
                  observation['original_trigger_id']==event['original_trigger_id'],
                  'The center projection and separately bound complete ADC belong to the same original trigger.')
        events.append(dict(original_trigger_id=event['original_trigger_id'],observation=observation,groups=groups))
    return plan,result,events


def _native_energy_preparation(root, config, value, read):
    """Authenticate the new saved inputs; never reopen old per-atom science."""
    _,plan=read(value['plan']);_,declared=read(plan['declaration'])
    _,source=read(value['source_preparation']);_,basis=read(value['site_basis_complete'])
    _,full=read(value['full_context_prepared']);_,model=read(value['model'])
    _,source_model=read(value['source_model'])
    observation=plan['observation_identity'];family=value['target_family'];count=value['original_stratum_denominator']
    W.require(config.get('source_model')==PHOTON_CHAIN_MODEL and
              plan['kind']==PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION+'_plan' and
              declared['kind']==PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION+'_declaration' and plan['configuration']==declared and
              value['declaration']==plan['declaration'] and value['source_preparation']==plan['source_preparation']==declared['source_preparation'] and
              source['kind']==PHOTON_CHAIN_ATOM_PREPARATION and
              value['source_model']==plan['source_model']==declared['source_model']==source['mixture_model'] and
              value['site_basis_complete']==plan['site_basis_complete']==declared['site_basis_complete'] and
              value['full_context_prepared']==plan['full_context_prepared']==declared['full_context_prepared'] and
              basis['kind']==PHOTON_CHAIN_SITE_BASIS and basis['status']=='completed_site_basis_collection' and
              basis['preparation_result']==value['source_preparation'] and basis['target_family']==source['target_family']==family==plan['target_family'] and
              family['vertex_count']==2 and family['branch']=='escape' and
              family['source_mm'] in [row['source_mm'] for row in config['source_points']] and
              value['original_trigger_id']==declared['original_trigger_id']==source['original_trigger_id']==full['original_trigger_id']==observation['original_trigger_id'] and
              value['original_trigger_id'] in config['original_trigger_ids'] and
              observation['archive']==full['original_archive']==config['acquisition']['candidate_archive'] and
              observation['full_context_prepared']==value['full_context_prepared'] and
              observation['native_response_identity']==basis['native_response_identity'] and observation['native_channels']==basis['native_channels'] and
              value['seed']==value['joint_energy_seed']==plan['joint_energy_seed']==declared['joint_energy_seed'] and
              value['original_position_time_seed']==plan['original_position_time_seed']==source['proposal_seed'] and
              value['onset_prior']==declared['onset_prior']==source['onset_prior'] and value['stratum']==family and
              value['declared_draw_count']==count==plan['original_stratum_denominator']==source['original_stratum_denominator'] and
              value['fit_complete'] is None and value['saved_case_complete'] is None and
              model['kind']==PHOTON_CHAIN_POSITION_TIME_PROPOSAL and model['source_model']==value['source_model'] and
              model['source_proposal']==source_model and model['dimension']==7 and model['source_dimension']==8 and
              model['retained_source_indices']==[0,1,2,3,4,5,7] and model['removed_coordinate']['source_index']==6 and
              model['guidance_only'] is True and model['target_model_eligible'] is False and model['old_model_rebuilt'] is False and
              all(value[key]==0 for key in ('new_native','new_adc_scores','new_noise','new_position_time_draws')) and
              value['source_posterior_computed'] is False and value['measure_contract']['self_normalized'] is False and
              value['measure_contract']['old_selection_denominator_applied'] is False and value['source_sha256']==plan['source_sha256'] and
              value['artifacts']['position-time-model']==value['model'] and value['artifacts']['samples']==value['proposal_samples'],
              'Bind the true seven-dimensional marginal and native-guided counting/energy preparation, same original ADC/source/clock and all original N; no old q8 or selected target is substituted.')
    _bound(root,observation['observed_context'])
    for key in ('native_store','native_request'):_bound(root,basis[key])
    if basis['native_ready'] is not None:_bound(root,basis['native_ready'])
    if value['status']=='unavailable_native_joint_energy_proposal_no_samples':
        W.require(value['retained_sample_count']==0 and not value['records'] and source['retained_sample_count']==0,
                  'An unavailable saved coordinate source retains N without fabricated joint samples or observation factors.')
        return plan,model,source,basis,None
    _,packet=read(value['proposal_samples']);_,mapped=read(value['position_time_samples'])
    W.require(value['status']=='prepared_native_joint_energy_samples' and
              value['retained_sample_count']==len(value['records'])==packet['retained_samples']==len(packet['samples'])==
                  source['retained_sample_count']==len(source['records'])==count and
              packet['kind']==PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION+'_samples' and packet['plan']==value['plan'] and
              packet['model']==value['model'] and packet['position_time_samples']==value['position_time_samples'] and
              packet['seed']==packet['joint_energy_seed']==value['seed'] and packet['original_position_time_seed']==value['original_position_time_seed'] and
              mapped['kind']==PHOTON_CHAIN_POSITION_TIME_PROPOSAL+'_mapped_samples' and mapped['position_time_model']==value['model'] and
              mapped['source_model']==value['source_model'] and mapped['seed']==value['original_position_time_seed'] and
              mapped['declared_samples']==len(mapped['samples'])==count and mapped['source_packet']==value['position_time_source_packet']==plan['source_continuous_packet'] and
              packet['source_position_time_packet']==value['position_time_source_packet'],
              'Retain every original mapped position/time index and its one new joint atom/energy draw, including unknowns.')
    for index,(spec,sample,point,old) in enumerate(zip(value['records'],packet['samples'],mapped['samples'],source['records'])):
        _,record=read(spec['record']);_,guide=read(sample['guide_binding']);_,draw=read(sample['joint_draw'])
        W.require(spec['sample_index']==sample['sample_index']==point['sample_index']==record['sample_index']==index and
                  spec['seed']==sample['seed']==record['seed']==value['seed'] and
                  record['kind']==PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION+'_sample' and record['plan']==value['plan'] and
                  record['proposal_samples']==value['proposal_samples'] and record['proposal_draw']==sample and
                  record['stratum']==record['target_family']==family and record['source_continuous_record']==sample['source_continuous_record']==old['record'] and
                  record['roster_binding']==sample['roster_binding']==old['atom_proposal'] and
                  record['position_time_source_packet']==value['position_time_source_packet'] and record['original_position_time_seed']==value['original_position_time_seed'] and
                  record['guide_binding']==sample['guide_binding']==value['artifacts']['guide-'+str(index)] and
                  record['joint_draw']==sample['joint_draw']==value['artifacts']['draw-'+str(index)] and
                  guide['kind']==PHOTON_CHAIN_NATIVE_ENERGY_GUIDE and guide['preparation_plan']==value['plan'] and
                  guide['identity']['sample_index']==index and guide['identity']['position_time_point']==point['position_time_point7'] and
                  all(guide['identity']['target_family'][key]==family[key] for key in ('source_mm','incident_keV','vertex_count','branch','interaction_order')) and
                  draw['kind']==PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION+'_saved_joint_draw' and draw['plan']==value['plan'] and draw['guide']==sample['guide_binding'] and
                  draw['draw']['kind']==PHOTON_CHAIN_NATIVE_ENERGY_GUIDE+'_draw' and draw['draw']['sample_index']==index and draw['draw']['seed']==value['seed'] and
                  record['joint_uniforms']==sample['joint_uniforms']==draw['draw']['raw_draw']['uniforms'] and
                  record['selected_atom_identity']==sample['selected_atom_identity']==draw['draw']['selected_atom_identity'] and
                  record['selected_atom_index']==sample['selected_atom_index']==draw['draw']['selected_atom_index'] and
                  all(record[key]==sample[key] for key in ('logq_position_time','logq_atom_energy','logq_joint')) and
                  spec['target_status']==record['importance']['target_status'] and spec['weight_status']==record['importance']['weight_status'] and
                  spec['native_status']==record['native_status'] and value['artifacts']['sample-'+str(index)]==spec['record'],
                  'The new per-index record retains its actual guide/roster/raw uniforms and joint density measure, never a relabeled categorical atom sample.')
        if guide.get('numerical_model_constructed'):
            W.require(guide['df']==declared['df'] and guide['physical_mass_fraction']==declared['physical_mass_fraction'],
                      'Keep the explicitly declared Student-t df and numerical baseline fraction without fitted retuning.')
        if guide['status']=='available_normalized_joint_atom_energy_guide':
            W.require(guide['baseline_support_keV']==[0.,family['incident_keV']],
                      'The complete baseline uses the declared common terminal-energy interval, not per-atom support trimming.')
            if record['selected_atom_index'] is not None:
                j=record['selected_atom_index'];atom=guide['atoms'][j]
                W.require(atom['atom_index']==j and atom['identity']==record['selected_atom_identity'] and
                          atom['conditional_atom_mass']==record['selected_physical_atom_mass'],
                          'The retained selected counting identity and original physical mass are read from the complete guide roster without another atom weight.')
    return plan,model,source,basis,packet


def terminal_inputs(root, declaration, read):
    """Bind each competing terminal measure to its own native store on the same incident path."""
    W.require(declaration['kind'] == PASSIVE_TERMINAL_RESPONSE+'_declaration' and
              type(declaration['escape_nodes']) is list and declaration['escape_nodes'],
              'Declare one absorption and at least one fixed-energy escape node.')
    def load(item, kind):
        W.require(set(item) == {'ref','sha256'} and item['sha256'], 'Bind each terminal input by ref and SHA256.')
        path, data = read(item)
        W.require(data['kind'] == kind, 'Unexpected terminal input kind.')
        return path, data

    primary = declaration['absorption_native']
    _, native = load(primary, PASSIVE_PHOTON_NATIVE)
    _, parent = load(native['prepared'], PASSIVE_PHOTON_PREPARED)
    points = [dict(source_mm=parent['source_mm'])]
    def check(item, kind, model):
        path, data = load(item, kind)
        config = dict(source_model=model, source_points=points)
        W.require(_identity(root, config, data, path, read) == 'bound', 'Unbound passive terminal input.')
        return data

    direct = parent['passive_mm'] is None
    check(primary, PASSIVE_PHOTON_NATIVE, DIRECT_PHOTON_MODEL if direct else PASSIVE_PHOTON_MODEL)
    escape_model = DIRECT_ESCAPE_MODEL if direct else PASSIVE_ESCAPE_MODEL
    history = parent['history']
    W.require(parent['branch'] == 'absorption' and parent['status'] == 'known_chain_density' and
              history['physical_branch_density']['status'] == 'computed',
              'Start from a known absorption density at the same final active vertex.')
    unit = f"mm^(-{3*parent['vertex_count']})"
    results = []
    def node(item, data, prepared, energy_item, density, bounds, unit):
        ledger = prepared['history']['ledger']
        return dict(branch=prepared['branch'], native=item, prepared=data['prepared'],
            history_id=prepared['history']['history_id'], energy_result=energy_item,
            outgoing_keV=ledger['escaped_photon_keV'], terminal_recoil_keV=ledger['vertices'][-1]['deposited_energy_keV'],
            active_deposited_keV=ledger['active_deposited_keV'], native_status=data['status'],
            log_density_per_emitted_photon=density, log_density_bounds=bounds, density_unit=unit)

    loga = history['physical_branch_density']['log_density_per_emitted_photon']
    results.append(node(primary, native, parent, None, loga, [loga, loga], unit))
    for spec in declaration['escape_nodes']:
        esc = check(spec['native'], PASSIVE_PHOTON_NATIVE, escape_model)
        _, prepared = load(esc['prepared'], PASSIVE_PHOTON_PREPARED)
        energy = check(spec['energy'], PASSIVE_ESCAPE_ENERGY, escape_model)
        W.require(prepared['incidence_prepared'] == native['prepared'] and
                  energy['directed_prepared'] == esc['prepared'] and
                  prepared['native_request'] == parent['native_request'] and
                  esc['native_response_identity'] == native['native_response_identity'] and
                  esc['native_channels'] == native['native_channels'] and
                  all(prepared['history']['clock'][k] == v for k, v in history['clock'].items()) and
                  energy['terminal_recoil_keV'] == prepared['history']['ledger']['vertices'][-1]['deposited_energy_keV']
                  and energy['outgoing_keV'] > results[-1]['outgoing_keV'],
                  'Retain the exact common incidence, clock, channel identity and distinct increasing outgoing energies.')
        results.append(node(spec['native'], esc, prepared, spec['energy'], energy['log_density_per_emitted_photon'],
                            energy['log_density_bounds'], energy['density_unit']))
    return parent, native, results


def terminal_widths(spec, nodes, read):
    """One tagged point per explicit outgoing-energy interval over full KN support."""
    _, parent = read(nodes[0]['prepared'])
    incident = parent['history']['ledger']['vertices'][-1]['incoming_photon_keV']
    rest = parent['evaluation']['canonical_electron_rest_keV']
    minimum = incident/(1. + 2.*incident/rest)
    fractions = spec['outgoing_edge_fractions']
    W.require(len(fractions) == len(nodes) and fractions[0] == 0 and fractions[-1] == 1 and
              all(type(v) in (int, float) and math.isfinite(v) for v in fractions) and
              all(a < b for a, b in zip(fractions, fractions[1:])),
              'Partition the complete outgoing-energy support from fraction zero to one.')
    edges = [minimum] + [minimum+(incident-minimum)*f for f in fractions[1:-1]] + [incident]
    widths = [None]
    for node, a, b in zip(nodes[1:], edges[:-1], edges[1:], strict=True):
        W.require(a < node['outgoing_keV'] < b, 'Use one declared interior escape energy in each bin.')
        widths.append(b-a)
    return widths


def _incident_identity(root, config, value, read):
    if value['kind'] == INCIDENT_SITE_FIT:
        _, declaration = read(value['declaration'])
        _, parent = read(value['phase_result'])
        _, scores = read(parent['scores'])
        _, columns = read(scores['columns'])
        _, site = read(value['site_basis'])
        summary = value['summary']
        fits = value['fits']
        W.require(declaration['kind']==INCIDENT_SITE_FIT+'_declaration'
                  and declaration['phase_result']==value['phase_result'] and parent['kind']==INCIDENT_PHASE
                  and _incident_identity(root,config,parent,read)=='bound'
                  and value['site_basis']==columns['site_basis'] and site['preparation_result']==columns['incidence']
                  and [r['original_trigger_id'] for r in summary['events']]==config['original_trigger_ids']
                  and summary['distinct_fits']==len(fits)
                  and summary['new_native']==summary['new_adc_scores']==summary['new_draws']==summary['new_selector_calls']==0,
                  'Bind the unmodified measured phase and independent site collection.')
        for row,term,slot in zip(parent['rows'],value['terms'],site['slots'],strict=True):
            W.require(term['index']==row['index']==slot['term']['index']
                      and term['original_trigger_id']==row['original_trigger_id'] and term['original_status']==row['status'],
                      'Retain every ordered energy comparison and every original unavailable path.')
            if 'terminal' not in row:
                W.require(not term['comparisons'],'No invented signal for an unavailable or zero term.')
                continue
            _, factor = read(row['terminal'])
            timing = factor['bindings']
            W.require([v['offset_periods'] for v in term['comparisons']]==timing['offsets'],
                      'Keep all original onset offsets.')
            for v in term['comparisons']:
                g = fits[v['fit_index']]
                W.require(g['fit_index']==v['fit_index'] and g['original_trigger_id']==row['original_trigger_id']
                          and g['basis_nodes']==[p['basis_node_index'] for p in slot['sites']]
                          and g['positions_mm']==[p['position_mm'] for p in slot['sites']]
                          and g['first_active_absolute_ns']==slot['term']['first_active_absolute_ns']
                            +v['offset_periods']*timing['period_ns'],
                          'A voltage comparison refers to another site, order or clock.')
        return 'bound'
    if value['kind'] == INCIDENT_PHASE:
        _, parent = read(value['original'])
        _, declaration = read(value['declaration'])
        _, scores = read(value['scores'])
        _, execution = read(value['plan'])
        W.require(parent['kind']==INCIDENT_INTEGRAL and _incident_identity(root,config,parent,read)=='bound'
                  and declaration['kind']==INCIDENT_PHASE+'_declaration'
                  and declaration['original']==value['original'] and declaration['scores']==value['scores']
                  and declaration['prepared']==scores['prepared']==value['prepared']==parent['prepared']
                  and execution['declaration']==value['declaration'] and execution['score_plan']==scores['plan']
                  and parent['dependence']=='retain_dependence' and value['dependence']==declaration['dependence']
                  and value['dependence'] in ('retain_dependence','isolated_independent_photons')
                  and value['source_points']==parent['source_points']
                  and value['selected_original_trigger_ids']==parent['selected_original_trigger_ids']
                  and [r['source'] for r in value['sources']]==parent['source_points']
                  and all([v['original_trigger_id'] for v in r['events']]==parent['selected_original_trigger_ids']
                          for r in value['sources'])
                  and value['summary']['original_draws_per_event']==parent['summary']['original_draws_per_event']
                  and value['summary']['new_noise']==value['summary']['new_native']==0,
                  'Keep the original measured event group, noise samples and outer denominators.')
        if value['dependence']=='isolated_independent_photons':
            _bound(root,declaration['observation_partition'])
        for old,new in zip(parent['rows'],value['rows'],strict=True):
            W.require(all(new[k]==old[k] for k in ('index','original_trigger_id','sample','path_index','order',
                      'source_id','family','incident_keV','log_outer_weight'))
                      and ('terminal' in old)==('terminal' in new), 'A phase group lost its original path.')
            if 'terminal' in old:
                _, factor = read(new['terminal'])
                bind = factor['bindings']
                W.require(factor['kind']==INCIDENT_PHASE+'_factor' and bind['source']==old['terminal']
                          and bind['index']==old['index'] and bind['plan']==value['plan'] and 0 in bind['offsets'],
                          'The period sum must include the original terminal factor.')
                _bound(root,factor['evidence'])
        return 'bound'
    _, prepared = read(value['prepared'])
    _, plan = read(prepared['plan'])
    _, spec = read(plan['declaration'])
    _, stage = read(value['declaration'])
    aggregate = value['kind'] == INCIDENT_INTEGRAL
    ids = config['original_trigger_ids']
    n = spec['proposal']['count_per_event']
    W.require(prepared['kind'] == INCIDENT_INTEGRAL+'_prepared' and plan['kind'] == INCIDENT_INTEGRAL+'_plan' and
              spec == plan['configuration'] and spec['source_model'] == config['source_model'] == INCIDENT_MODEL and
              spec['site_count'] == 3 and spec['families'] == ['direct','G4_Al','G4_AIR'] and
              plan['archive'] == config['acquisition']['candidate_archive'] and
              spec['selected_original_trigger_ids'] == ids == [ev['original_trigger_id'] for ev in plan['events']] and
              spec['source_points'] == config['source_points'] and len(prepared['samples']) == len(ids)*n and
              stage['prepared'] == value['prepared'], 'Bind the original incidence law, ADC group and source roster.')
    if aggregate:
        W.require(stage['kind'] == INCIDENT_INTEGRAL+'_combination' and
                  value['dependence'] == stage['dependence'] and value['selected_original_trigger_ids'] == ids and
                  value['source_points'] == spec['source_points'] and
                  [r['source'] for r in value['sources']] == spec['source_points'] and
                  all([e['original_trigger_id'] for e in r['events']] == ids for r in value['sources']) and
                  value['summary']['original_draws_per_event'] == n,
                  'Keep all original events per source and the declared dependence assumption.')
        if stage['dependence'] == 'isolated_independent_photons':
            _bound(root, stage['observation_partition'])
        factors = {entry['index']:entry['terminal'] for entry in stage['factors']}
        rows = value['rows']
    else:
        _, execution = read(value['plan'])
        _, inventory = read(stage['requirements'])
        W.require(stage['kind'] == INCIDENT_INTEGRAL+'_incidence_declaration' and
                  execution['declaration'] == value['declaration'] and inventory['prepared'] == value['prepared'] and
                  value['summary']['new_native'] == value['summary']['new_adc'] == value['summary']['new_noise'] == 0,
                  'Preserve the separate incidence preparation, inventory and execution plan.')
        for item in stage['passive_rates']+[stage['native_request']]:
            _bound(root, item)
        rows = value['terms']
    i = 0
    for k, entry in enumerate(prepared['samples']):
        _, draw = read(entry)
        tid = ids[k//n]
        W.require(draw['plan'] == prepared['plan'] and draw['sample_index'] == k%n and
                  draw['original_trigger_id'] == tid and len(draw['paths']) == 18*len(spec['source_points']),
                  'Keep every ordered direct, aluminium and air path within its original outer draw.')
        for j, path in enumerate(draw['paths']):
            for energy in spec['incident_lines_keV']:
                row = rows[i]
                W.require(row['index'] == i and row['original_trigger_id'] == tid and row['source_id'] == path['source_id'],
                          'Retain the original path and line index.')
                if aggregate:
                    W.require(row['sample'] == entry and row['path_index'] == j and row['incident_keV'] == energy and
                              row.get('terminal') == factors.pop(i,None), 'Preserve every bound fixed-path factor.')
                    if 'terminal' in row:
                        _bound(root,row['terminal'])
                elif path['status'] == 'pending_terminal':
                    branch = _document(_bound(root,row['prepared']))
                    W.require(branch['kind'] == PASSIVE_PHOTON_PREPARED and branch['branch'] == 'absorption' and
                              branch['status'] == row['status'] and branch['incident_keV'] == energy and
                              branch['native_request'] == stage['native_request'] and
                              branch['passive_rates'] == stage['passive_rates'] and
                              all(branch[key] == path[key] for key in ('source_mm','source_id','passive_mm','active_vertices_mm'))
                              and row['first_active_absolute_ns'] == path['first_active_absolute_ns'],
                              'A saved incidence no longer matches its ordered path, clock or material table.')
                else:
                    W.require(row['status'] == path['status'] and 'prepared' not in row,
                              'Preserve unsupported or zero slots without fabricated native inputs.')
                i += 1
    W.require(i == len(rows) == value['summary']['term_count'] and
              dict(Counter(row['status'] for row in rows)) == value['summary']['statuses'] and
              (not aggregate or not factors), 'Keep the complete incidence census including missing terms.')
    return 'bound'


def _identity(root, config, value, path, read):
    kind = value.get('kind')
    if kind in (INCIDENT_INPUTS, INCIDENT_INTEGRAL, INCIDENT_PHASE, INCIDENT_SITE_FIT):
        return _incident_identity(root,config,value,read)
    if kind == PASSIVE_TERMINAL_INTEGRAL:
        _, spec = read(value['declaration'])
        _, plan = read(value['plan'])
        _, admission = read(value['anchor_admission'])
        terminal_path, terminal = read(value['terminal_result'])
        obs = plan['observation']
        tid = value['original_trigger_id']
        W.require(spec['kind'] == kind+'_declaration' and plan['kind'] == kind+'_plan' and
                  plan['declaration'] == value['declaration'] and
                  terminal['kind'] == PASSIVE_TERMINAL_RESPONSE and
                  value['terminal_result'] == spec['terminal_result'] and
                  _identity(root, config, terminal, terminal_path, read) == 'bound' and
                  all(value[k] == terminal[k] for k in ('source_model', 'source_id', 'source_mm')) and
                  tid in config['original_trigger_ids'] and tid == obs['original_trigger_id'] == spec['original_trigger_id'] and
                  obs['archive'] == config['acquisition']['candidate_archive'] and
                  obs['full_context_prepared'] == spec['full_context_prepared'] and
                  obs['trigger_time_ns'] == terminal['reference_time_ns'] and
                  obs['sample_times_from_trigger_ns'] == terminal['sample_times_from_reference_ns'] and
                  spec['anchor_admission'] == value['anchor_admission'] and
                  admission['selection_event']['original_observed_passes'] is True and
                  admission['selection_event']['anchor_index'] == obs['anchor_index'] == value['anchor_index'] and
                  admission['original_trigger_id'] == tid and spec['full_context_prepared'] in admission['input_bindings'] and
                  value['status'] == value['summary']['status'] and value['summary']['convergence'] == 'numerically_unresolved',
                  'Retain the same terminal measures, original observation, admitted anchor and unresolved status.')
        for item in plan['input_bindings']:
            _bound(root, item)
        nodes = terminal['nodes']
        widths = terminal_widths(spec, nodes, read)
        W.require(widths == plan['widths_keV'] and len(nodes) == len(value['rows']) == len(spec['noise_seeds']),
                  'Keep absorption once and every declared escape interval.')
        artifacts = []
        for i, (node, row) in enumerate(zip(nodes, value['rows'])):
            basis = row['bindings']
            _, conditional = read(row['conditional'])
            m = spec['draws_per_node']
            W.require(row['branch'] == node['branch'] and row['outgoing_keV'] == node['outgoing_keV'] and
                      row['width_keV'] == widths[i] and basis['plan'] == value['plan'] and
                      basis['node_index'] == i and basis['native'] == node['native'] and
                      basis['energy_result'] == node['energy_result'] and basis['original_trigger_id'] == tid and
                      basis['noise_seed'] == spec['noise_seeds'][i] and row['declared_draws'] == m and
                      conditional['bindings'] == basis and
                      conditional['conditional']['conditioning']['chain_response_identity'] ==
                      terminal['responses'][i]['receipt']['identity'] and
                      len(row['decisions']) == (0 if row['noise'] is None else m),
                      'Retain the response-specific likelihood, weights, draws and selection decisions.')
            artifacts.append(row['conditional'])
            if row['noise'] is not None:
                _bound(root, row['noise'])
                artifacts.append(row['noise'])
            selected, unknown = 0, m-len(row['decisions'])
            for j, entry in enumerate(row['decisions']):
                _, decision = read(entry)
                W.require(decision['bindings'] == basis and decision['noise'] == row['noise'] and
                          decision['anchor_index'] == value['anchor_index'] and decision['ordinal'] == j,
                          'A saved selection decision has different inputs.')
                selected += decision['selected'] is True
                unknown += decision['selected'] is None
                artifacts.append(entry)
            W.require((selected, unknown) == (row['selected'], row['unknown']), 'Keep all K/M and unknown counts.')
        W.require(artifacts == value['artifacts'], 'Retain every sealed conditional, noise and decision artifact.')
        return 'bound'
    if kind == PASSIVE_TERMINAL_RESPONSE:
        _, declaration = read(value['declaration'])
        parent, native, nodes = terminal_inputs(root, declaration, read)
        times = declaration['sample_times_from_reference_ns']
        expected_model = DIRECT_TERMINAL_MODEL if parent['passive_mm'] is None else PASSIVE_TERMINAL_MODEL
        W.require(config['source_model'] == value['source_model'] == expected_model and
                  value['source_mm'] in [row['source_mm'] for row in config['source_points']] and
                  all(value[k] == parent[k] for k in ('source_id', 'source_mm', 'incident_keV', 'vertex_count')) and
                  value['nodes'] == nodes and len(value['responses']) == len(nodes) and
                  value['full_shape'] == [34, len(times)] and value['sample_times_from_reference_ns'] == times and
                  all(value[k] == declaration[k] for k in ('reference_time_ns', 'first_active_absolute_ns')) and
                  all(value[k] == 0 for k in ('new_transport', 'new_native', 'new_adc', 'new_noise')),
                  'Keep the complete terminal roster, two distinct measures and common analog sample grid.')
        for node, row in zip(nodes, value['responses']):
            receipt, mean = row['receipt'], row['mean_V']
            identity = receipt['identity']
            W.require(identity['complete'] == node['native'] and identity['prepared'] == node['prepared'] and
                      identity['channels'] == native['native_channels'] and
                      identity['native_response_identity'] == native['native_response_identity'] and
                      identity['sample_times_from_trigger_ns'] == times and
                      identity['trigger_time_ns'] == declaration['reference_time_ns'] and
                      identity['first_interaction_onset_absolute_ns'] == declaration['first_active_absolute_ns'] and
                      (mean is None) == (receipt['status'] == 'unknown_chain_response') and
                      (mean is None or (len(mean) == 34 and all(len(r) == len(times) for r in mean)
                                        and W.digest(mean) == row['mean_json_sha256'])),
                      'Keep each complete readout on its own branch with unknown responses explicit.')
        return 'bound'
    if kind == PASSIVE_ESCAPE_ENERGY:
        _, declaration = read(value['declaration'])
        prepared_path, prepared = read(value['directed_prepared'])
        rows = value['rays']
        count = declaration['azimuth_points']
        missing = [r['index'] for r in rows if r['status'] != 'known']
        W.require(declaration['kind'] == kind+'_declaration' and
                  declaration['directed_prepared'] == value['directed_prepared'] and
                  prepared['kind'] == PASSIVE_PHOTON_PREPARED and prepared['branch'] == 'escape' and
                  _identity(root, config, prepared, prepared_path, read) == 'bound' and
                  prepared['status'] == 'known_chain_density' and
                  all(value[k] == prepared[k] for k in ('source_id', 'source_model', 'source_mm',
                                                         'incident_keV', 'vertex_count')) and
                  value['history_id'] == prepared['history']['history_id'] and
                  value['outgoing_keV'] == declaration['outgoing_keV'] == prepared['history']['ledger']['escaped_photon_keV'] and
                  type(count) is int and count > 0 and count == value['azimuth_points'] == len(rows) and
                  all(r['index'] == i for i, r in enumerate(rows)) and
                  rows[0]['reused_directed_exit'] and rows[0]['segment'] == prepared['evaluation']['legs'][-1]['segment'] and
                  value['known_points'] == count-len(missing) and missing == value['unknown_indices'] and
                  (value['log_density_per_emitted_photon'] is None) == bool(missing) and
                  value['density_unit'] == f"mm^(-{3*prepared['vertex_count']}) keV^(-1)" and
                  all(value[k] == 0 for k in ('new_transport','new_native','new_adc','new_noise','new_random')),
                  'Retain the directed input, fixed recoil, full periodic quadrature and all unknown exits.')
        return 'bound'
    if kind == HOLDOUT:
        return 'independent_evidence'
    if kind == PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION:
        _native_energy_preparation(root,config,value,read)
        return 'bound'
    if kind == PHOTON_CHAIN_NATIVE_ENERGY:
        _,plan=read(value['plan']);_,declared=read(plan['declaration']);_,result=read(value['result'])
        prepared_path,prepared=read(value['preparation_result']);_,basis=read(value['site_basis_complete'])
        W.require(_identity(root,config,prepared,prepared_path,read)=='bound' and
                  value['status']=='completed_declared_native_energy_joint_execution' and
                  plan['kind']==PHOTON_CHAIN_NATIVE_ENERGY_EXECUTION+'_plan' and
                  declared['kind']==PHOTON_CHAIN_NATIVE_ENERGY_EXECUTION+'_declaration' and plan['configuration']==declared and
                  plan['preparation_kind']==PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION and
                  value['preparation_result']==plan['preparation_result']==declared['preparation_result'] and
                  value['source_preparation']==plan['source_preparation']==prepared['source_preparation']==basis['preparation_result'] and
                  value['site_basis_complete']==plan['site_basis_complete']==declared['site_basis_complete']==prepared['site_basis_complete'] and
                  declared['full_context_prepared']==prepared['full_context_prepared'] and
                  value['original_trigger_id']==declared['original_trigger_id']==prepared['original_trigger_id'] and
                  plan['target_family']==prepared['target_family']==basis['target_family'] and
                  result['kind']==PHOTON_CHAIN_NATIVE_ENERGY_RESULT and
                  result['status']==value['result_status'] and result['scientific_status']==value['scientific_status']=='numerically_unresolved' and
                  result['execution_plan']==value['plan'] and result['plan']==prepared['plan'] and
                  result['preparation_result']==value['preparation_result'] and result['site_basis_complete']==value['site_basis_complete'] and
                  all(result[key]==prepared[key] for key in ('model','proposal_samples','target_family','seed','original_position_time_seed','measure_contract')) and
                  result['source_sha256']==plan['source_sha256'] and result['selection_design']==plan['selection_design'] and
                  value['original_stratum_denominator']==plan['original_stratum_denominator']==prepared['original_stratum_denominator']==result['original_stratum_denominator'] and
                  value['evaluated_sample_count']==plan['retained_sample_count']==prepared['retained_sample_count']==result['retained_sample_count']==len(result['rows']) and
                  value['execution_counts_this_activation']==result['execution_counts_this_activation'] and
                  value['completed_scientific_steps']==result['completed_scientific_steps'] and
                  value['saved_phase_elapsed_seconds']==result['saved_phase_elapsed_seconds'] and
                  value['phase_helpers']==result['phase_helpers']==plan['phase_helpers'] and
                  plan['phase_helpers']['producer']=='tools/gegi_photon_chain_atom_marginal_runner.py' and
                  plan['phase_helpers']['response_schema']==PHOTON_CHAIN_ATOM_MARGINAL_EXECUTION+'_response' and
                  plan['phase_helpers']['selection_schema']==PHOTON_CHAIN_ATOM_MARGINAL_EXECUTION+'_selection' and
                  value['preparation_science_reexecuted'] is False and result['preparation_science_reexecuted'] is False and
                  all(value[key]==0 for key in ('new_native','new_transport','new_target_evaluations','new_guide_fits','new_joint_draws')) and
                  value['source_posterior_computed'] is False and value['artifacts']['plan']==value['plan'] and value['artifacts']['result']==value['result'],
                  'Bind the new joint-measure execution and real phase-helper schemas; preparation science is not repeated and pure-core zero counters are not execution totals.')
        if not prepared['records']:
            W.require(plan['status']=='unavailable_preparation_no_samples' and plan['observation'] is None and
                      plan['observation_identity'] is None and result['status']=='unavailable_prepared_proposal' and
                      result['numerator'] is None and result['selection'] is None,
                      'No original coordinates means zero actual evaluations with original N retained, never fake known-zero histories.')
            return 'bound'
        observation=plan['observation_identity'];design=plan['selection_design'];ids=config['original_trigger_ids']
        W.require(plan['status']=='prepared_not_executed' and result['status']=='numerically_unresolved_native_energy_joint_integral' and
                  observation['original_trigger_id']==value['original_trigger_id'] and observation['original_trigger_id'] in ids and
                  observation['archive']==config['acquisition']['candidate_archive'] and
                  observation['full_context_prepared']==declared['full_context_prepared'] and
                  observation['native_response_identity']==design['native_response_identity']==basis['native_response_identity'] and
                  observation['native_channels']==design['native_channels']==basis['native_channels'] and
                  observation['anchor_index']==design['anchor_index'] and
                  design['draw_count_per_history']==declared['noise_draws_per_history'] and design['noise_seeds']==declared['noise_seeds'] and
                  prepared['seed'] not in design['noise_seeds'] and prepared['original_position_time_seed'] not in design['noise_seeds'] and
                  value['artifacts']['observation']==plan['observation'],
                  'Keep the same original ADC/anchor/partition/native response and independently declared noise stream for every original joint index.')
        _bound(root,plan['observation'])
        for index,(row,spec) in enumerate(zip(result['rows'],prepared['records'])):
            _,record=read(spec['record']);evaluation_binding=value['artifacts']['evaluation-'+str(index)];_,evaluation=read(evaluation_binding)
            headers={'plan':value['plan'],'source_record':spec['record'],'sample_index':index,
                'sample_id':record['sample_id'],'seed':prepared['seed'],'noise_seed':design['noise_seeds'][index]}
            W.require(row['sample_index']==spec['sample_index']==index and row['source_record']==spec['record'] and
                      row['evaluation_binding']==evaluation_binding and evaluation['kind']==PHOTON_CHAIN_NATIVE_ENERGY_EXECUTION+'_evaluation' and
                      all(evaluation[key]==item for key,item in headers.items()) and
                      all(row[key]==record[key] for key in ('selected_atom_identity','selected_atom_index','logq_position_time','logq_atom_energy','logq_joint','guide_binding','roster_binding','joint_draw')),
                      'Each saved integral row retains its actual new joint record, complete conditional density measure and original noise index.')
            if evaluation['response_binding'] is not None:
                _,response=read(evaluation['response_binding'])
                W.require(value['artifacts']['response-'+str(index)]==evaluation['response_binding'] and
                          response['kind']==plan['phase_helpers']['response_schema'] and response['bindings']==headers and
                          response['response']['kind']=='gegi_original_atom_photon_chain_site_basis_response_v1' and
                          response['response']['identity']['site_basis_completion']==value['site_basis_complete'] and
                          response['response']['identity']['source_record']==spec['record'],
                          'The genuine shared phase helper retains the new execution headers and independent site-basis receipt; do not relabel it as a new native group.')
                if response['arrays'] is not None:_bound(root,response['arrays'])
            else:response=None
            if evaluation['conditional_response_binding'] is not None:
                _,conditional=read(evaluation['conditional_response_binding'])
                W.require(value['artifacts']['conditional-'+str(index)]==evaluation['conditional_response_binding'] and
                          conditional['kind']==PHOTON_CHAIN_NATIVE_ENERGY_EXECUTION+'_conditional' and conditional['bindings']==headers and
                          conditional['response']==evaluation['conditional_response'] and response is not None and
                          conditional['response']['conditioning']['chain_response_identity']==response['response']['identity'] and
                          conditional['response']['conditioning']['chain_response_identity']['chain']['original_atom_identity']==record['selected_atom_identity'],
                          'Conditional ADC and pre evidence must belong to this actual selected original atom and the same complete composed mean.')
            if evaluation['selection_binding'] is not None:
                _,selection=read(evaluation['selection_binding'])
                W.require(value['artifacts']['selection-'+str(index)]==evaluation['selection_binding'] and
                          selection==evaluation['selection'] and selection['kind']==plan['phase_helpers']['selection_schema'] and
                          selection['bindings']==headers and selection['conditioning']==evaluation['conditional_response']['conditioning'] and
                          selection['declared_draws']==design['draw_count_per_history'] and selection['noise_seed']==headers['noise_seed'] and
                          selection['anchor_index']==design['anchor_index'] and selection['original_trigger_id']==value['original_trigger_id'],
                          'Retain the real helper selection kind and new same-target fixed-anchor M/seed, without old selection reuse.')
                if selection['noise'] is not None:_bound(root,selection['noise'])
                for decision in selection['rows']:_bound(root,decision['decision'])
        return 'bound'
    if kind == PHOTON_CHAIN_ATOM_MARGINAL:
        _,plan=read(value['plan']);_,declared=read(plan['declaration']);_,result=read(value['result'])
        _,prepared=read(value['preparation_result']);_,basis=read(value['site_basis_complete'])
        observation=plan['observation_identity'];design=plan['selection_design'];tid=value['original_trigger_id']
        _,full=read(declared['full_context_prepared'])
        W.require(config.get('source_model')==PHOTON_CHAIN_MODEL and
                  value['status']=='completed_numerically_unresolved_complete_atom_marginal_execution' and
                  plan['kind']==PHOTON_CHAIN_ATOM_MARGINAL_EXECUTION+'_plan' and
                  declared['kind']==PHOTON_CHAIN_ATOM_MARGINAL_EXECUTION+'_declaration' and plan['configuration']==declared and
                  value['preparation_result']==plan['preparation_result']==declared['preparation_result'] and
                  value['site_basis_complete']==plan['site_basis_complete']==declared['site_basis_complete'] and
                  prepared['kind']==PHOTON_CHAIN_ATOM_PREPARATION and basis['kind']==PHOTON_CHAIN_SITE_BASIS and
                  basis['status']=='completed_site_basis_collection' and basis['preparation_result']==value['preparation_result'] and
                  result['kind']==PHOTON_CHAIN_ATOM_MARGINAL_RESULT and result['status']=='numerically_unresolved_complete_atom_marginal_integral' and
                  result['execution_plan']==value['plan'] and result['preparation_result']==value['preparation_result'] and
                  result['site_basis_complete']==value['site_basis_complete'] and result['source_sha256']==plan['source_sha256'] and
                  result['target_family']==plan['target_family']==basis['target_family']==prepared['target_family'] and
                  tid==declared['original_trigger_id']==observation['original_trigger_id']==prepared['original_trigger_id']==full['original_trigger_id'] and
                  tid in config['original_trigger_ids'] and observation['archive']==full['original_archive']==config['acquisition']['candidate_archive'] and
                  observation['full_context_prepared']==declared['full_context_prepared'] and
                  observation['native_response_identity']==design['native_response_identity']==basis['native_response_identity'] and
                  observation['native_channels']==design['native_channels']==basis['native_channels'] and
                  observation['anchor_index']==design['anchor_index'] and
                  value['atom_noise_policy']==design['atom_noise_policy']==declared['atom_noise_policy']=='independent_per_atom' and
                  design['draw_count_per_history']==declared['noise_draws_per_atom'] and result['selection_design']==design and
                  value['original_stratum_denominator']==plan['original_stratum_denominator']==prepared['original_stratum_denominator']==
                      result['original_stratum_denominator']==result['retained_sample_count']==len(result['rows'])==len(plan['slots']) and
                  value['completed_atom_records']==plan['declared_atom_records']==result['original_roster_atom_count'] and
                  value['execution_counts_this_activation']==result['execution_counts_this_activation'] and
                  value['new_native']==value['new_transport']==0 and value['source_posterior_computed'] is False and
                  value['artifacts']['result']==value['result'] and value['artifacts']['plan']==value['plan'] and
                  value['artifacts']['observation']==plan['observation'],
                  'Bind the real complete-atom marginal execution, original ADC/anchor, independent site bases and outer N; atoms never become independent outer samples.')
        for item in plan['input_bindings']:_bound(root,item)
        _bound(root,plan['observation'])
        # The authenticated result retains the full atom ledger. Summary reading
        # checks its saved bindings without opening every per-atom science file.
        for index,(slot,row,spec) in enumerate(zip(plan['slots'],result['rows'],prepared['records'])):
            W.require(slot['sample_index']==row['sample_index']==spec['sample_index']==index and
                      slot['source_record']==row['source_record']==spec['record'] and
                      slot['roster_binding']==row['roster_binding']==spec['atom_proposal'] and
                      slot['original_atom_count']==row['original_atom_count']==len(slot['atoms'])==len(row['provided_atom_evidence']),
                      'Retain every original continuous slot and complete atom-index/seed ledger without available-only counting.')
            for atom,evidence in zip(slot['atoms'],row['provided_atom_evidence']):
                j=atom['atom_index']
                W.require(evidence['atom_index']==j and evidence['declared_noise_seed']==atom['noise_seed'],
                          'Keep each independently declared atom-noise stream in its original slot.')
                for key,prefix in (('record_binding','record'),('evaluation_binding','evaluation')):
                    if evidence[key] is not None:
                        W.require(evidence[key]==value['artifacts'][prefix+'-'+str(index)+'-'+str(j)],
                                  'The marginal ledger links the actual new per-atom record/evaluation, not a relabeled selected-atom sample.')
        return 'bound'
    if kind == PHOTON_CHAIN_SITE_BASIS:
        _,plan=read(value['plan']);_,declared=read(plan['declaration']);prepared_path,prepared=read(value['preparation_result'])
        W.require(config.get('source_model')==PHOTON_CHAIN_MODEL and
                  plan['kind']==PHOTON_CHAIN_SITE_BASIS+'_plan' and declared['kind']==PHOTON_CHAIN_SITE_BASIS+'_declaration' and
                  plan['configuration']==declared and plan['preparation_result']==value['preparation_result']==declared['preparation_result'] and
                  prepared['kind']==PHOTON_CHAIN_ATOM_PREPARATION and _identity(root,config,prepared,prepared_path,read)=='bound' and
                  value['original_stratum_denominator']==plan['original_stratum_denominator']==prepared['original_stratum_denominator'] and
                  value['target_family']==plan['target_family']==prepared['target_family'] and
                  value['slots']==plan['slots'] and len(value['slots'])==plan['retained_continuous_slots']==prepared['retained_sample_count'] and
                  value['native_response_identity']==plan['native_response_identity'] and value['native_request']==plan['native_request'] and
                  plan['original_native_request']==declared['native_request'] and
                  plan['native_request']['sha256']==declared['native_request']['sha256'] and
                  value['coordinate_evidence']==plan['coordinate_evidence'] and value['linearity_contract']==plan['linearity_contract'] and
                  plan['original_selected_atom_target_or_score_reused'] is False and value['new_field_solve'] is False and
                  all(value[key]==0 for key in ('new_target_evaluations','new_adc_scores','new_noise','new_transport')) and
                  len(value['basis_records'])==len(plan['nodes']) and value['store_seal']['plan']==value['plan'] and
                  value['artifacts']['native.sqlite']==value['native_store'] and value['artifacts']['native-request.json']==value['native_request'] and
                  value['status']==('completed_site_basis_collection' if plan['status']=='prepared_site_basis_inputs' else plan['status']),
                  'Read independently declared site groups and every original continuous slot; no total waveform is split into fabricated per-site data.')
        for item in plan['input_bindings']:_bound(root,item)
        for item in value['artifacts'].values():_bound(root,item)
        for node,row in zip(plan['nodes'],value['basis_records']):
            step=node['group']['steps']
            W.require(node['basis_node_index']==row['basis_node_index'] and node['input_sha256']==row['input_sha256'] and
                      node['position_mm']==row['position_mm'] and node['original_indices']==row['original_indices'] and
                      len(step)==1 and step[0]['position_mm']==node['position_mm'] and step[0]['time_ns']==0. and
                      step[0]['energy_keV']==row['basis_energy_keV']==plan['basis_energy_keV'] and row['group_id']==0 and
                      row['event_id']==node['group']['event_id'],
                      'Retain exact independent fixed-energy/t0 input hashes and all duplicate-slot mappings, including failed native responses.')
        if value['native_ready'] is not None:
            _,ready=read(value['native_ready'])
            W.require(value['artifacts']['native-ready.json']==value['native_ready'] and
                      value['native_channels']==ready['channels'] and [row['id'] for row in ready['channels']]==list(range(1,35)) and
                      ready['request_sha256']==plan['native_request']['sha256'] and ready['new_field_solve'] is False,
                      'The actual independent site store retains all34 native channels and its reused-field readiness evidence.')
        else:
            W.require(not value['basis_records'] and not value['native_started'] and value['native_channels'] is None,
                      'An unrequested/unavailable basis has no fabricated native channels or waveforms.')
        return 'bound'
    if kind == PHOTON_CHAIN_FIT_SESSION:
        _,plan=read(value['plan']);_,result=read(value['result'])
        W.require(config.get('source_model')==PHOTON_CHAIN_MODEL and
                  plan['kind']==PHOTON_CHAIN_FIT_SESSION+'_plan' and
                  result['kind']==PHOTON_CHAIN_FIT_SESSION+'_result' and result['plan']==value['plan'] and
                  value['status']==result['status']=='completed_numerical_proposals_accuracy_unresolved' and
                  result['case_plans']==plan['case_plans'] and value['cases']==result['cases'] and
                  value['case_count']==result['case_count']==len(plan['case_plans'])==len(result['cases']) and
                  all(result[key]==0 for key in ('new_transport','new_noise','new_exact_adc_scores')),
                  'Read the explicit ordered independent cases and their shared-worker execution, without forming a cross-case likelihood.')
        if plan['declaration'] is not None:
            _,declared=read(plan['declaration'])
            W.require(declared['kind']==PHOTON_CHAIN_FIT_SESSION+'_declaration' and declared['case_plans']==plan['case_plans'],
                      'Retain the exact caller-declared native-session case order.')
        for item,row in zip(plan['case_plans'],result['cases']):
            case_path,case=read(row['completion'])
            W.require(row['case_plan']==item==case['plan'] and case['kind']==PHOTON_CHAIN_FIT and
                      all(row[key]==case[key] for key in ('original_trigger_id','vertex_count','optimization_status','status')) and
                      _identity(root,config,case,case_path,read)=='bound',
                      'Every session entry retains its own authenticated fit completion, observation and numerical stopping state.')
        return 'bound'
    if kind == PHOTON_CHAIN_INITIALIZATION:
        plan,result,events=_chain_initialization(root,value,read);_,declaration=read(plan['declaration'])
        ids=config['original_trigger_ids'];counts=declaration['site_counts']
        W.require(config.get('source_model')==PHOTON_CHAIN_MODEL and
                  value['status']==result['status']=='completed_center_initialization_only' and
                  plan['kind']==PHOTON_CHAIN_INITIALIZATION+'_plan' and
                  result['kind']==PHOTON_CHAIN_INITIALIZATION+'_result' and
                  declaration['kind']==PHOTON_CHAIN_INITIALIZATION+'_declaration' and plan['configuration']==declaration and
                  result['plan']==value['plan'] and result['declaration']==plan['declaration'] and
                  value['selected_original_trigger_ids']==result['selected_original_trigger_ids']==plan['selected_original_trigger_ids']==declaration['selected_original_trigger_ids']==ids and
                  value['site_counts']==result['site_counts']==plan['site_counts']==counts and
                  result['candidate_archive']==plan['candidate_archive']==declaration['candidate_archive']==config['acquisition']['candidate_archive'] and
                  all(result[key]==plan[key]==declaration[key] for key in ('candidate_acquisition','center_calibration','config')) and
                  [row['original_trigger_id'] for row in events]==ids and
                  [row['original_trigger_id'] for row in plan['events']]==ids and
                  all([group['summary']['site_count'] for group in event['groups']]==counts for event in events) and
                  all(event['observation']==plan['events'][index]['observation'] for index,event in enumerate(result['events'])) and
                  result['clock_contract']==plan['clock_contract'] and result['site_count_inferred'] is False and
                  result['topology_selection_performed'] is False and value['native_started'] is False and
                  all(value[key]==result[key]==0 for key in ('new_native','new_noise','new_scores')),
                  'Bind the whole declared original-ID/N initialization group; numerical starts are not source inference or reconstructed coverage.')
        for item in plan['input_bindings']:_bound(root,item)
        return 'bound'
    if kind == PHOTON_CHAIN_INTEGRAL:
        _,plan=read(value['plan']);_,declaration=read(plan['declaration']);_,result=read(value['result'])
        preparation_path,prepared=read(value['preparation_result']);design=plan['selection_design']
        complete_atoms=prepared['kind']==PHOTON_CHAIN_ATOM_PREPARATION
        W.require(config.get('source_model')==PHOTON_CHAIN_MODEL and
                  value['status']==('completed_declared_complete_atom_execution' if complete_atoms else 'completed_declared_fixed_stratum_execution') and
                  plan['kind']==PHOTON_CHAIN_INTEGRAL_EXECUTION+'_plan' and
                  declaration['kind']==PHOTON_CHAIN_INTEGRAL_EXECUTION+'_declaration' and plan['configuration']==declaration and
                  value['preparation_result']==plan['preparation_result']==declaration['preparation_result'] and
                  prepared['kind'] in (PHOTON_CHAIN_PROPOSAL_PREPARATION,PHOTON_CHAIN_ATOM_PREPARATION) and
                  _identity(root,config,prepared,preparation_path,read)=='bound' and
                  plan['preparation_status']==prepared['status'] and
                  value['declared_draw_count']==plan['declared_draw_count']==prepared['original_stratum_denominator'] and
                  value['original_trigger_id']==declaration['original_trigger_id'] and
                  design['original_trigger_id']==declaration['original_trigger_id'] and
                  design['draw_count_per_history']==declaration['noise_draws_per_history'] and
                  design['noise_seeds']==declaration['noise_seeds'] and
                  result['kind']==(PHOTON_CHAIN_ATOM_INTEGRAL_RESULT if complete_atoms else PHOTON_CHAIN_INTEGRAL_RESULT) and result['execution_plan']==value['plan'] and
                  result['preparation_result']==value['preparation_result'] and result['source_sha256']==plan['source_sha256'] and
                  result['selection_design']==design and result['source_posterior_computed'] is False and value['source_posterior_computed'] is False and
                  all(result[key]==prepared[key] for key in ('plan','declaration','fit_complete','model','proposal_samples',
                      'stratum','original_trigger_id','onset_prior','measure_contract','seed','original_stratum_denominator')) and
                  all(result.get(key)==prepared.get(key) for key in ('proposal_source_kind','saved_case_complete')) and
                  value['artifacts']['plan']==value['plan'] and value['artifacts']['result']==value['result'],
                  'Bind the authenticated preparation, original denominator and separate execution plan; a fixed-stratum diagnostic is not a group/source likelihood.')
        for item in plan['input_bindings']:_bound(root,item)
        for item in value['artifacts'].values():_bound(root,item)
        if complete_atoms:
            W.require(value['preparation_kind']==plan['preparation_kind']==PHOTON_CHAIN_ATOM_PREPARATION and
                      all(value[key]==plan[key]==prepared[key] for key in ('target_family','atom_measure','atom_seed')) and
                      all(result[key]==prepared[key] for key in ('target_family','atom_measure','proposal_seed','atom_seed',
                          'atom_uniforms','continuous_proposal_samples','saved_continuous_samples',
                          'continuous_proposal_model_semantic_sha256','continuous_sampling_mode','reference_target_model','guidance_reference','mixture_model')),
                      'Keep the complete-atom counting family and both proposal streams, with the old fixed atom labeled only as guidance.')
        if prepared['status'] in ('unavailable_proposal_no_samples','unavailable_complete_atom_proposal_no_samples'):
            W.require(plan['status']=='unavailable_preparation_no_samples' and plan['observation_identity'] is None and
                      plan['observation'] is None and plan['native_request'] is None and not plan['groups'] and
                      plan['retained_sample_count']==value['evaluated_sample_count']==result['retained_sample_count']==0 and
                      result['status']=='unavailable_prepared_proposal' and not result['rows'] and not result['evaluation_bindings'] and
                      all(result[key] is None for key in ('numerator','selection','conditional_diagnostic','numerical_error')),
                      'A real unavailable preparation keeps its original N and zero actual samples, without fake zero contributions or observation coverage.')
            return 'bound'
        observation=plan['observation_identity'];tid=declaration['original_trigger_id']
        _,full=read(declaration['full_context_prepared']);_,original_plan=read(observation['native_plan'])
        _,native_completion=read(value['artifacts']['native-complete.json'])
        W.require(prepared['status']==('prepared_complete_atom_samples' if complete_atoms else 'prepared_fixed_stratum_samples') and plan['status']=='prepared_not_executed' and
                  tid==prepared['original_trigger_id']==observation['original_trigger_id']==full['original_trigger_id'] and
                  tid in config['original_trigger_ids'] and observation['full_context_prepared']==declaration['full_context_prepared'] and
                  observation['archive']==full['original_archive']==config['acquisition']['candidate_archive'] and
                  observation['sample_times_from_trigger_ns']==full['sample_time_from_trigger_ns'] and
                  observation['pre_indices']==full['measurement_contract']['pre_signal_indices'] and
                  declaration['onset_support_ns']==full['onset_support_ns'] and
                  observation['native_response_identity']==plan['native_response_identity']==design['native_response_identity']==original_plan['native_response_identity'] and
                  observation['native_channels']==plan['native_channels']==design['native_channels']==original_plan['native_channels'] and
                  design['anchor_index']==observation['anchor_index'] and
                  design['original_adc_contract']['sample_times_ns_sha256']==observation['sample_times_from_trigger_ns_sha256'] and
                  design['original_adc_contract']['trigger_time_ns']==observation['trigger_time_ns'] and
                  design['original_adc_contract']['pre_signal_indices']==observation['pre_indices'] and
                  plan['native_request']['sha256']==plan['original_native_request']['sha256'] and
                  plan['coordinate_evidence']['status']=='verified_exact_identity' and
                  value['artifacts']['observation.npz']==plan['observation'] and
                  native_completion['kind']==PHOTON_CHAIN_INTEGRAL_EXECUTION+'_native_completion' and
                  native_completion['plan']==value['plan'] and native_completion['preparation_result']==value['preparation_result'] and
                  native_completion['new_field_solve'] is False and
                  plan['retained_sample_count']==value['evaluated_sample_count']==result['retained_sample_count']==
                      len(prepared['records'])==len(result['rows'])==len(result['evaluation_bindings'])==len(native_completion['records'])==prepared['original_stratum_denominator'],
                  'Retain the original ADC/pre clock, fixed anchor and all shared-store native/evaluation slots, never an available-only denominator.')
        for item in native_completion['artifacts'].values():_bound(root,item)
        for index,(spec,row,item) in enumerate(zip(prepared['records'],result['rows'],result['evaluation_bindings'])):
            _,evaluation=read(item);basis={key:evaluation[key] for key in ('plan','source_record','sample_index','sample_id','seed')}
            W.require(evaluation['kind']==PHOTON_CHAIN_INTEGRAL_EXECUTION+'_evaluation' and
                      evaluation['plan']==value['plan'] and evaluation['source_record']==row['source_record']==spec['record'] and
                      evaluation['sample_index']==row['sample_index']==spec['sample_index']==index and
                      evaluation['sample_id']==row['sample_id'] and evaluation['seed']==row['seed']==prepared['seed'] and
                      row['stratum']==prepared['stratum'] and row['onset_prior']==prepared['onset_prior'] and
                      row['evaluation_binding']==value['artifacts']['evaluation-'+str(index)]==item,
                      'Read each original raw-weight history and paired evaluation exactly once without aggregating or changing its saved terms.')
            if complete_atoms:
                _,record=read(spec['record'])
                W.require(all(row[key]==record[key] for key in ('target_family','atom_measure','atom_seed','atom_uniform',
                          'atom_uniforms','atom_proposal_binding','atom_proposal_status','selected_atom_identity','selected_atom_index',
                          'selected_physical_atom_mass','q_atom','logq_atom','logq_joint','atom_normalization',
                          'reference_target_model','guidance_reference','logq_continuous')),
                          'Retain the actual selected original atom, complete-roster proposal binding and joint q without another evaluation.')
            if evaluation['response_binding'] is not None:
                _,response=read(evaluation['response_binding']);identity=response['response']['identity']
                W.require(response['plan']==value['plan'] and response['source_record']==spec['record'] and
                          identity['source_provenance_kind']==PHOTON_CHAIN_INTEGRAL_EXECUTION+'_shared_native_store' and
                          identity['shared_native_completion']==value['artifacts']['native-complete.json'] and
                          identity['execution_plan']==value['plan'] and identity['source_record']==spec['record'] and
                          identity['native_response_identity']==plan['native_response_identity'] and identity['channels']==plan['native_channels'],
                          'A shared-store response keeps its real execution provenance, not a fabricated single-chain COMPLETE.')
                if response['arrays'] is not None:_bound(root,response['arrays'])
            if evaluation['conditional_response_binding'] is not None:
                _,conditional=read(evaluation['conditional_response_binding'])
                W.require(conditional['bindings']==basis and conditional['response']==evaluation['conditional_response'],
                          'Retain the saved exact ADC/pre-evidence object without running quadrature.')
            if evaluation['selection_binding'] is not None:
                _,selection=read(evaluation['selection_binding'])
                W.require(selection==evaluation['selection'] and selection['bindings']==basis and
                          selection['conditioning']==evaluation['conditional_response']['conditioning'] and
                          selection['anchor_index']==design['anchor_index'] and selection['declared_draws']==design['draw_count_per_history'] and
                          selection['noise_seed']==design['noise_seeds'][index],
                          'Retain the same-conditioning independent noise stream, original M and fixed-anchor decision evidence.')
                if selection['noise'] is not None:_bound(root,selection['noise'])
        return 'bound'
    if kind == PHOTON_CHAIN_ATOM_PREPARATION:
        _,plan=read(value['plan']);_,declared=read(value['declaration']);_,model=read(value['model'])
        family=value['target_family'];prior=value['onset_prior'];count=value['original_stratum_denominator']
        W.require(config.get('source_model')==PHOTON_CHAIN_MODEL and
                  plan['kind']==PHOTON_CHAIN_ATOM_PREPARATION+'_plan' and
                  declared['kind']==PHOTON_CHAIN_ATOM_PREPARATION+'_declaration' and
                  plan['declaration']==value['declaration'] and plan['configuration']==declared and
                  family==plan['target_family']==declared['target_family']==value['stratum'] and
                  family['atom_measure']==value['atom_measure']=='complete_current_original_empirical_roster' and
                  'atom_identity' not in family and family['source_mm'] in [row['source_mm'] for row in config['source_points']] and
                  value['fit_complete'] is None and value['saved_case_complete'] is None and
                  value['mixture_model']==plan['mixture_model']==declared['mixture_model'] and
                  value['reference_target_model']==plan['reference_target_model']==model['target_model'] and
                  value['guidance_reference']==plan['guidance_reference'] and value['source_sha256']==plan['source_sha256'] and
                  value['original_trigger_id']==model.get('original_trigger_id') and value['model_status']==model['status'] and
                  value['model_reason']==model.get('reason') and value['proposal_source_kind']==model['proposal_source_kind'] and
                  count==value['declared_draw_count']==declared['draw_count'] and
                  value['seed']==value['proposal_seed']==declared['proposal_seed'] and value['atom_seed']==declared['atom_seed'] and
                  value['seed']!=value['atom_seed'] and prior==declared['onset_prior'] and
                  prior['kind']=='uniform_first_interaction_relative_to_original_trigger' and
                  value['measure_contract']['self_normalized'] is False and
                  value['measure_contract']['old_selection_denominator_applied'] is False and
                  value['source_posterior_computed'] is False and all(value[key]==0 for key in ('new_native','new_transport','new_adc_scores','new_noise')),
                  'Bind an explicit complete-current-original-atom family, independent proposal streams and original denominator; its reference atom is numerical guidance only.')
        _,saved_model=read(value['mixture_model'])
        W.require(saved_model==model and model['kind'] in (PHOTON_CHAIN_PROPOSAL_MIXTURE,PHOTON_CHAIN_PHYSICAL_MIXTURE),
                  'Use the entire exact saved continuous guide without model rebuilding or a fixed-atom target substitution.')
        for item in value['input_bindings']:_bound(root,item)
        for item in value['artifacts'].values():_bound(root,item)
        W.require(value['artifacts']['model']==value['model'], 'Keep the actual available or unavailable continuous guide.')
        settings=declared.get('atom_guidance');source=None
        W.require(value.get('atom_guidance')==plan.get('atom_guidance')==settings,
                  'The optional numerical energy guide and its explicit base fraction remain bound to this declaration.')
        if settings is not None:
            _,guide=read(settings['model']);fraction=settings['physical_mass_fraction']
            W.require(guide['kind']==PHOTON_CHAIN_ATOM_GUIDANCE+'_model' and guide['guidance_only'] is True and
                      guide['target_model_eligible'] is False and value['atom_guidance_model_status']==guide['status'] and
                      type(fraction) in (int,float) and math.isfinite(fraction) and 0.<fraction<=1.,
                      'Keep the saved full9 mode as numerical guidance; its positive base fraction is not a physical prior.')
            for item in guide['input_bindings']:_bound(root,item)
        uniform_source_plan=value.get('atom_uniform_source_plan',value['plan'])
        if declared.get('saved_atom_preparation') is not None:
            _,source=read(declared['saved_atom_preparation']);_bound(root,uniform_source_plan)
            W.require(value['saved_atom_preparation']==plan['saved_atom_preparation']==value['roster_source_preparation']==declared['saved_atom_preparation'] and
                      source['kind']==PHOTON_CHAIN_ATOM_PREPARATION and source['target_family']==family and
                      source['original_trigger_id']==value['original_trigger_id'] and
                      source['original_stratum_denominator']==source['retained_sample_count']==value['saved_rosters_reused_count']==count and
                      source['proposal_seed']==value['proposal_seed'] and source['atom_seed']==value['atom_seed'] and
                      source['atom_uniforms']==value['atom_uniforms'] and
                      source.get('atom_uniform_source_plan',source['plan'])==uniform_source_plan==plan['atom_uniform_source_plan'] and
                      value['atom_uniforms_regenerated'] is False and value['old_selected_atoms_or_targets_reused'] is False,
                      'Retain the real saved roster/uniform source plan and all original indices, without reusing selected atoms or old target/response/score evidence.')
        else:
            W.require(uniform_source_plan==value['plan'], 'New atom uniforms retain their actual generating plan.')
        if value['status']=='unavailable_complete_atom_proposal_no_samples':
            W.require(value['retained_sample_count']==0 and not value['records'] and value['proposal_samples'] is None and
                      value['continuous_proposal_samples'] is None and value['atom_uniforms'] is None,
                      'Unavailable guidance retains N without fabricated atom draws or coverage.')
            return 'bound'
        _,packet=read(value['proposal_samples']);_,cont=read(value['continuous_proposal_samples']);_,uniforms=read(value['atom_uniforms'])
        W.require(value['status']=='prepared_complete_atom_samples' and
                  value['original_trigger_id'] in config['original_trigger_ids'] and
                  model['compatibility_contract']['archive']==config['acquisition']['candidate_archive'] and
                  packet['kind']==PHOTON_CHAIN_ATOM_PREPARATION+'_samples' and packet['plan']==value['plan'] and
                  packet['continuous_proposal_samples']==value['continuous_proposal_samples'] and packet['atom_uniforms']==value['atom_uniforms'] and
                  cont['proposal']==model and cont['proposal_sha256']==value['continuous_proposal_model_semantic_sha256'] and
                  packet['seed']==cont['seed']==value['proposal_seed'] and packet['atom_seed']==uniforms['seed']==value['atom_seed'] and
                  uniforms['plan']==uniform_source_plan and
                  value['retained_sample_count']==len(value['records'])==len(packet['samples'])==len(cont['samples'])==len(uniforms['uniforms'])==count,
                  'Retain all continuous draws, separately saved atom uniforms and joint draw identities without sampling or recomputing q.')
        if value['saved_continuous_samples'] is not None:
            _,original=read(value['saved_continuous_samples'])
            W.require(value['saved_continuous_samples']==declared['saved_continuous_samples'] and original==cont,
                      'An explicitly reused continuous packet keeps its exact original model, draws and random-state evidence.')
        for index,(entry,sample,continuous_sample) in enumerate(zip(value['records'],packet['samples'],cont['samples'])):
            _,record=read(entry['record']);_,selection=read(entry['atom_proposal']);atom=selection['result']
            W.require(entry['sample_index']==sample['sample_index']==index and sample['continuous_proposal_sample_id']==continuous_sample['sample_id'] and
                      sample['free_vector']==continuous_sample['free_vector'] and sample['logq_continuous']==continuous_sample['logq_continuous'] and
                      sample['atom_uniform']==uniforms['uniforms'][index] and sample['atom_uniforms']==value['atom_uniforms'] and
                      selection['kind']==PHOTON_CHAIN_ATOM_PREPARATION+'_atom_selection' and
                      selection['bindings']==dict(plan=value['plan'],proposal_samples=value['proposal_samples'],sample_id=sample['sample_id'],
                          sample_index=index,atom_seed=value['atom_seed'],uniform=sample['atom_uniform']) and
                      atom['kind'] in (('gegi_complete_original_empirical_atom_proposal_v1',PHOTON_CHAIN_GUIDED_ATOM)
                          if settings is not None else ('gegi_complete_original_empirical_atom_proposal_v1',)) and atom['atom_policy']=='complete_atoms' and
                      record['kind']==PHOTON_CHAIN_ATOM_PREPARATION+'_sample' and record['plan']==value['plan'] and
                      record['original_trigger_id']==value['original_trigger_id'] and record['seed']==entry['seed']==value['proposal_seed'] and
                      record['proposal_samples']==value['proposal_samples'] and record['proposal_draw']==sample and
                      record['target_family']==family and record['stratum']==family and record['atom_seed']==entry['atom_seed']==value['atom_seed'] and
                      record['atom_proposal_binding']==entry['atom_proposal'] and record['atom_uniforms']==value['atom_uniforms'] and
                      record['selected_atom_identity']==atom['selected_identity'] and record['q_atom']==atom['q_atom'] and record['logq_atom']==atom['logq_atom'] and
                      record['selected_atom_index']==atom['selected_atom_index'] and record['selected_physical_atom_mass']==atom.get('selected_physical_mass') and
                      record['atom_measure']==value['atom_measure'] and
                      record['atom_proposal_status']==atom['status'] and record['reference_target_model']==value['reference_target_model'] and
                      record['guidance_reference']==value['guidance_reference'] and record['fit_complete'] is None and record['saved_case_complete'] is None and
                      all(entry[key]==record['importance'][key] for key in ('target_status','weight_status')) and entry['native_status']==record['native_status'] and
                      value['artifacts']['sample-'+str(index)]==entry['record'] and value['artifacts']['atom-'+str(index)]==entry['atom_proposal'],
                      'Keep each original draw, complete-roster evidence, selected identity or unknown/cemetery state and joint-weight record; never evaluate the roster or density while reading.')
            if settings is not None:
                W.require(selection['atom_guidance']==record['atom_guidance']==settings and
                          (atom['kind']==PHOTON_CHAIN_GUIDED_ATOM or atom['status'] in ('known_zero_cemetery','unknown_conditional_atoms')),
                          'A declared guided draw keeps its actual guided q; proved all-atom zeros and unavailable support remain distinct.')
            if source is not None:
                W.require(selection['saved_roster_source']==source['records'][index]['atom_proposal'] and
                          selection['roster_source_preparation']==record['roster_source_preparation']==value['saved_atom_preparation'],
                          'Keep this index\'s exact old physical roster binding, without treating its old choice or score as new evidence.')
                _bound(root,selection['saved_roster_source'])
        return 'bound'
    if kind == PHOTON_CHAIN_PROPOSAL_PREPARATION:
        _,plan=read(value['plan']);_,declaration=read(value['declaration']);_,model=read(value['model'])
        prior=declaration['onset_prior']
        selected=[key for key in ('fit_complete','saved_case_complete','mixture_model') if key in declaration]
        W.require(len(selected)==1, 'Retain the explicitly selected single proposal source; do not substitute another provider.')
        source_key=selected[0];mixture_source=source_key=='mixture_model';saved_source=source_key=='saved_case_complete'
        source_kind=(('declared_continuous_physical_model_mixture' if model['kind']==PHOTON_CHAIN_PHYSICAL_MIXTURE else
                     'declared_continuous_model_mixture') if mixture_source else
                     'saved_bounded_native_case' if saved_source else 'chain_fit_complete')
        W.require(config.get('source_model')==PHOTON_CHAIN_MODEL and
                  plan['kind']==PHOTON_CHAIN_PROPOSAL_PREPARATION+'_plan' and
                  declaration['kind']==PHOTON_CHAIN_PROPOSAL_PREPARATION+'_declaration' and
                  plan['declaration']==value['declaration'] and plan['configuration']==declaration and
                  value['source_sha256']==plan['source_sha256'] and
                  (model['kind'] in (PHOTON_CHAIN_PROPOSAL_MIXTURE,PHOTON_CHAIN_PHYSICAL_MIXTURE) if mixture_source else
                   model['kind']==(PHOTON_CHAIN_SAVED_PROPOSAL if saved_source else PHOTON_CHAIN_PROPOSAL)) and
                  (mixture_source or model[source_key]==declaration[source_key]) and
                  model.get('fit_complete')==value.get('fit_complete') and
                  model.get('saved_case_complete')==value.get('saved_case_complete') and
                  (mixture_source or (value.get('fit_complete')==declaration.get('fit_complete') and
                   value.get('saved_case_complete')==declaration.get('saved_case_complete'))) and
                  value.get('proposal_source_kind','chain_fit_complete')==plan.get('proposal_source_kind','chain_fit_complete')==source_kind and
                  plan.get('proposal_source',declaration[source_key])==declaration[source_key] and
                  (('df' not in declaration and 'scale_multiplier' not in declaration) if mixture_source else
                   model['df']==declaration['df'] and model['scale_multiplier']==declaration['scale_multiplier']) and
                  value['model_status']==model['status'] and value['model_reason']==model.get('reason') and
                  value['original_trigger_id']==model.get('original_trigger_id') and value['stratum']==model.get('stratum') and
                  prior['kind']=='uniform_first_interaction_relative_to_original_trigger' and
                  value['onset_prior']==prior and len(prior['support_ns'])==2 and
                  all(type(t) in (int,float) and math.isfinite(t) for t in prior['support_ns']) and
                  prior['support_ns'][0]<prior['support_ns'][1] and
                  value['declared_draw_count']==value['original_stratum_denominator']==declaration['draw_count'] and
                  value['seed']==declaration['seed'] and value['retained_sample_count']==len(value['records']) and
                  all(value[key]==0 for key in ('new_native','new_transport','new_adc_scores','new_noise')) and
                  value['source_posterior_computed'] is False and
                  all(value['measure_contract'][key] is False for key in
                      ('extra_discrete_priors_applied','self_normalized','old_selection_denominator_applied')),
                  'Bind the saved fixed-stratum preparation and independent explicit onset model without self-normalization, extra priors or an old selection denominator.')
        for item in value['input_bindings']:_bound(root,item)
        for item in value['artifacts'].values():_bound(root,item)
        W.require(value['artifacts']['model']==value['model'], 'Retain the original available or unavailable saved-current-point proposal.')
        if mixture_source:
            _,saved_mixture=read(declaration['mixture_model'])
            component_bindings=[row['model'] for row in model['components']]
            W.require(model==saved_mixture and model['proposal_source_kind']==source_kind and
                      value['mixture_model']==plan['mixture_model']==declaration['mixture_model'] and
                      value['target_model']==plan['target_model']==model['target_model'] and
                      value['target_provenance']==plan['target_provenance']==model['target_provenance'] and
                      value['component_model_bindings']==plan['component_model_bindings']==component_bindings,
                      'Bind the complete saved numerical mixture and its separate target; donor components never define the physical target.')
        if model['status']==('available_numerical_continuous_proposal' if model['kind']==PHOTON_CHAIN_PHYSICAL_MIXTURE else 'available_numerical_student_t_proposal'):
            expected_fit_plan=None
            target=model;target_saved=saved_source
            if mixture_source:
                _,target=read(model['target_model']);target_saved=model['target_provenance']['proposal_source_kind']=='saved_bounded_native_case'
                W.require(target['kind'] in (PHOTON_CHAIN_PROPOSAL,PHOTON_CHAIN_SAVED_PROPOSAL) and
                          target.get('donor_only') is not True and
                          model['identity']==target['identity'] and model['stratum']==target['stratum'] and
                          model['original_trigger_id']==target['original_trigger_id'] and
                          all(model['target_provenance'].get(key)==target.get(key) for key in ('fit_complete','saved_case_complete','fit_plan')),
                          'Use the separately bound target identity, including an unavailable target shape, without inventing a fit source.')
                for row in model['components']:
                    _,component=read(row['model'])
                    W.require(component==row['component_model'] and row['status']=='available_component',
                              'Retain every saved positive-weight numerical component and its complete original provenance.')
                    if component['kind'] in (PHOTON_CHAIN_SAVED_DONOR,PHOTON_CHAIN_PHYSICAL_PROPOSAL):
                        W.require(component['donor_only'] is True and component['target_model_eligible'] is False and
                                  row['donor_only'] is True and row['target_model_eligible'] is False and
                                  row['guidance_origin']==component['guidance_origin'],
                                  'A numerical component retains its donor-only identity and actual source; it never replaces the independently declared physical target.')
                        for item in component['input_bindings']:_bound(root,item)
            if target_saved:
                inputs=target['source_inputs'];_bound(root,value['saved_case_complete'])
                _target_identity(config,dict(original_trigger_id=inputs['original_trigger_id'],
                    source_mm=model['stratum']['source_mm'],source_adc_identity=inputs['source_adc_identity']))
                W.require(target.get('fit_complete') is None and target['proposal_source_kind']=='saved_bounded_native_case' and
                          inputs['archive']==config['acquisition']['candidate_archive'] and
                          inputs['original_trigger_id']==value['original_trigger_id'] and inputs['stratum']==model['stratum'] and
                          inputs['source_provenance']['saved_case_complete']==value['saved_case_complete'] and
                          inputs['source_adc_identity']==model['identity']['source_adc_identity'] and
                          inputs['native_response_identity']==model['identity']['native_response_identity'] and
                          inputs['observation_identity']==model['identity']['observation_identity'] and
                          target['metric_origin']['new_chain_jacobian'] is False and target['metric_origin']['new_optimization'] is False and
                          (not mixture_source or model['source_inputs']==inputs),
                          'Retain the real saved native metric and original ADC/source provenance without fabricating a new chain fit or Jacobian.')
            else:
                fit_path,fit=read(value['fit_complete'])
                W.require(fit['kind']==PHOTON_CHAIN_FIT and _identity(root,config,fit,fit_path,read)=='bound',
                          'An available chain-fit proposal requires the complete bound original fit identity.')
                _,fit_plan=read(fit['plan']);_,fit_document=read(fit['result'])
                expected_fit_plan=None if mixture_source else fit['plan']
                W.require(target['identity']==fit_document['result']['identity'] and target['fit_plan']==fit['plan'] and
                          target['fit_result']==fit['result'] and target['fit_checkpoint']==fit_document['checkpoint'] and
                          all(model['stratum'][key]==fit_plan['configuration'][key] for key in
                              ('source_mm','incident_keV','atom_identity','vertex_count','branch','interaction_order','cells')),
                          'Keep the current sealed chain-fit point, stratum and pending/optimization states.')
                inputs=model['source_inputs'] if mixture_source else fit_plan['configuration']
                if mixture_source:
                    W.require(all(inputs[key]==fit_plan['configuration'][key] for key in
                              ('kernel','geometry','native_request','electron_rest_keV')) and
                              inputs['observation_identity']==fit_plan['observation_identity'] and
                              inputs['native_response_identity']==fit_plan['native_response_identity'] and
                              inputs['source_provenance']==dict(fit_complete=value['fit_complete'],fit_plan=fit['plan']),
                              'The mixture physical inputs come from the independently bound target fit, never a numerical donor.')
            _,packet=read(value['proposal_samples']);_,physical=read(value['artifacts']['physical-context'])
            W.require(value['status']=='prepared_fixed_stratum_samples' and value['artifacts']['samples']==value['proposal_samples'] and
                      declaration['native_request']==inputs['native_request'] and declaration['geometry']==inputs['geometry'] and
                      packet['kind']==model['kind']+'_samples' and packet['proposal']==model and
                      packet['declared_samples']==value['declared_draw_count'] and packet['seed']==value['seed'] and
                      len(packet['samples'])==len(value['records'])==value['declared_draw_count'] and
                      [row['sample_index'] for row in value['records']]==list(range(value['declared_draw_count'])),
                      'Keep every original full-support draw and the same fit/source/line/N/atom/order/cells, including zero or unavailable weights.')
            if physical.get('kind')==PHOTON_CHAIN_PROPOSAL_PREPARATION+'_physical_context':
                _,experiment=read(declaration['physical_context_experiment'])
                W.require(physical['physical_context_experiment']==declaration['physical_context_experiment'] and
                          physical['physical_inputs']==experiment['physical_inputs'] and
                          physical['physical_inputs']['kernel']==inputs['kernel'] and
                          physical['fit_plan']==expected_fit_plan and physical['geometry']==declaration['geometry'] and
                          physical['native_request']==declaration['native_request'] and
                          physical['coordinate_evidence']['status']=='verified_exact_identity',
                          'Retain the original atom/kernel, physical tables and actual native-coordinate proof; reading does not evaluate the density.')
                if saved_source or mixture_source:
                    W.require(physical['source_inputs']==inputs and physical['proposal_source_kind']==source_kind and
                              physical['saved_case_complete']==value['saved_case_complete'],
                              'The physical target retains the real saved-metric inputs, never a synthetic fit plan.')
                if mixture_source:
                    W.require(all(physical[key]==value[key] for key in
                              ('mixture_model','target_model','target_provenance','component_model_bindings')),
                              'Retain the distinct physical target and all numerical mixture origins without another density evaluation.')
            else:
                W.require(physical['status']=='unavailable_declared_physical_context',
                          'Unavailable physical context remains explicit, without substituting a target.')
            for entry,sample in zip(value['records'],packet['samples']):
                _,record=read(entry['record']);importance=record['importance'];index=entry['sample_index']
                W.require(record['kind']==PHOTON_CHAIN_PROPOSAL_PREPARATION+'_sample' and
                          record['plan']==value['plan'] and record['proposal_samples']==value['proposal_samples'] and
                          record['proposal_draw']==sample and record['sample_index']==sample['sample_index']==index and
                          record['seed']==entry['seed']==value['seed'] and record['original_trigger_id']==value['original_trigger_id'] and
                          record['stratum']==value['stratum'] and record['onset_prior']==prior and
                          record.get('fit_complete')==value.get('fit_complete') and
                          record.get('saved_case_complete')==value.get('saved_case_complete') and
                          all(record.get(key)==value.get(key) for key in
                              ('mixture_model','target_model','target_provenance','component_model_bindings')) and
                          record.get('proposal_source_kind','chain_fit_complete')==source_kind and record['geometry']==declaration['geometry'] and
                          record['native_request']==declaration['native_request'] and record['clock_contract']==model['identity']['clock_contract'] and
                          entry['target_status']==importance['target_status'] and entry['weight_status']==importance['weight_status'] and
                          entry['native_status']==record['native_status'] and
                          value['artifacts']['sample-'+str(index)]==entry['record'],
                          'Read the exact saved draw and its distinct target/weight/native states; never infer physical zero from underflow or remove unknown draws.')
        else:
            W.require(value['status']=='unavailable_proposal_no_samples' and value['proposal_samples'] is None and
                      value['retained_sample_count']==0 and not value['records'],
                      'Unavailable current curvature prepares no fabricated proposal samples while retaining the declared denominator.')
        return 'bound'
    if kind == PHOTON_CHAIN_FIT:
        _,plan=read(value['plan']);_,raw_declaration=read(plan['declaration'])
        declaration=plan['configuration'];initialization=plan.get('initialization_source')
        expected=copy.deepcopy(raw_declaration)
        if 'saved_initialization' in raw_declaration:
            selected=raw_declaration['saved_initialization'];mapping=initialization['mapping']
            W.require('cells' not in raw_declaration and 'start_free_vector' not in raw_declaration and
                      initialization['kind']==PHOTON_CHAIN_FIT+'_saved_measured_initialization' and
                      initialization['hypothesis_result']==selected['hypothesis_result'] and
                      initialization['alternative_index']==selected['alternative_index'] and
                      mapping['status']=='numerical_initialization_only' and
                      all(mapping[key]==declaration[key] for key in ('vertex_count','branch','interaction_order')),
                      'Retain the explicitly selected saved alternative and declared physical assumptions without remapping or selecting it.')
            for key in ('hypothesis_result','initialization_plan','initialization_observation'):_bound(root,initialization[key])
            expected.update(cells=mapping['cells'],start_free_vector=mapping['start_free_vector'])
        else:
            W.require(initialization is None, 'A direct free-vector declaration has no saved-initialization source.')
        W.require(declaration==expected, 'Retain the original declaration and only its saved numerical start resolution.')
        _,document=read(value['result']);_,checkpoint=read(document['checkpoint'])
        fit=document['result'];binding=fit['input_binding'];identity=fit['identity']
        observation=plan['observation_identity'];tid=declaration['original_trigger_id']
        _,prepared=read(declaration['full_context_prepared']);_,original_plan=read(observation['native_plan'])
        _,request=read(plan['native_request']);clock=plan['clock_contract']
        W.require(config.get('source_model')==PHOTON_CHAIN_MODEL and
                  value['status']=='completed_numerical_proposal_accuracy_unresolved' and
                  plan['kind']==PHOTON_CHAIN_FIT+'_plan' and declaration['kind']==PHOTON_CHAIN_FIT+'_declaration' and
                  plan['configuration']==declaration and tid in config['original_trigger_ids'] and
                  value['original_trigger_id']==tid and value['source_mm']==declaration['source_mm'] and
                  value['vertex_count']==declaration['vertex_count'] and
                  declaration['source_mm'] in [row['source_mm'] for row in config['source_points']] and
                  fit['kind']==PHOTON_CHAIN_FIT_CORE and fit['algorithm_identity']==PHOTON_CHAIN_FIT_ALGORITHM and
                  binding['algorithm_identity']==fit['algorithm_identity'] and fit['config']==plan['config']==declaration['config'] and
                  all(binding[key]==declaration[key] for key in ('vertex_count','interaction_order','branch','source_mm',
                      'incident_keV','atom_identity','electron_rest_keV','cells','parameter_scales')) and
                  binding['initial_free_vector']==declaration['start_free_vector'] and
                  binding['bounds']==declaration['free_bounds'] and binding['sigma_V']==plan['sigma_V'] and
                  binding['observed_volts_sha256']==plan['observed_volts_sha256'] and binding['identity']==identity and
                  binding['sample_times_ns_sha256']==observation['sample_times_from_trigger_ns_sha256'] and
                  identity['plan']==value['plan'] and identity['kernel']==declaration['kernel'] and
                  identity['atom_identity']==declaration['atom_identity'] and identity['original_trigger_id']==tid and
                  all(plan['source_sha256'].get('tools/'+name)==digest for name,digest in binding['producer_sha256'].items()),
                  'Bind one declared fixed-N/order/atom/source numerical fit and its exact saved producers; it is not source selection or a likelihood ratio.')
        for item in plan['input_bindings']:_bound(root,item)
        _bound(root,plan['observation']);_bound(root,declaration['kernel'])
        W.require(('saved_native_sources' in declaration)==('saved_native_sources' in plan),
                  'Old native caches are explicit declared inputs, not an implicit fit or matrix source.')
        if 'saved_native_sources' in plan:
            sources=plan['saved_native_sources'];_,reuse=read(value['artifacts']['native-reuse.json'])
            W.require(document['saved_native_sources']==sources==reuse['saved_native_sources']==value['native_reuse']['saved_native_sources'] and
                      [row['completion'] for row in sources]==[row['completion'] for row in declaration['saved_native_sources']],
                      'Retain the actual declared cache completions in the plan, result and native-reuse receipt.')
            authenticated={item['ref']:item for item in plan['input_bindings']}
            for source in sources:
                _,old=read(source['completion']);_,old_plan=read(source['plan'])
                W.require(old['kind']=='gegi_multimode_bounded_native_v1_run' and
                          old['status']=='completed_bounded_native_refinement' and old['plan']==source['plan'] and
                          source['native_response_identity']==old['native_response_identity']==old_plan['native_response_identity']==plan['native_response_identity'] and
                          old_plan['physical_inputs']['geometry']==declaration['geometry'] and
                          source['injection_energy_keV']==plan['injection_energy_keV'] and
                          source['source_producer_sha256']==old_plan['source_sha256'] and
                          all(item==old['artifacts'][name] for name,item in source['files'].items()) and
                          all(authenticated.get(item['ref'])==item for item in
                              [source['completion'],source['plan'],*source['files'].values()]),
                          'Bind the sealed native store/request/ready/progress and historical producer provenance; no old Jacobian, accepted fit or ADC score is imported.')
        W.require(prepared['kind']=='gegi_full_context_latent_integral_v1' and
                  observation['original_trigger_id']==prepared['original_trigger_id']==tid and
                  observation['full_context_prepared']==declaration['full_context_prepared'] and
                  observation['archive']==prepared['original_archive']==config['acquisition']['candidate_archive'] and
                  observation['native_response_identity']==prepared['native_response_identity']==plan['native_response_identity']==
                      original_plan['native_response_identity']==identity['native_response_identity'] and
                  observation==identity['observation_identity'] and
                  observation['native_channels']==plan['native_channels']==original_plan['native_channels'] and
                  [row['id'] for row in plan['native_channels']]==list(range(1,35)) and
                  observation['sample_times_from_trigger_ns']==plan['sample_times_ns']==prepared['sample_time_from_trigger_ns'] and
                  observation['full_shape']==prepared['measurement_contract']['full_shape'] and
                  observation['pre_indices']==prepared['measurement_contract']['pre_signal_indices'] and
                  declaration['onset_support_ns']==prepared['onset_support_ns'] and
                  observation['original_observation_identity']==original_plan['observation'] and
                  declaration['geometry']==original_plan['physical_inputs']['geometry'] and
                  plan['native_request']['sha256']==declaration['native_request']['sha256'] and
                  request['model_sha256']==plan['native_response_identity']['model_sha256'] and
                  request['field_cache']['sha256']==plan['native_response_identity']['field_cache_sha256'] and
                  request['numerics']['field_policy']=='reuse-only' and
                  plan['coordinate_evidence']['status']=='verified_exact_identity' and
                  clock['external_origin']==identity['external_origin']=='original_trigger' and
                  clock['original_trigger_id']==tid and clock['trigger_time_ns']==observation['trigger_time_ns'] and
                  clock['source_to_first_flight_added'] is False and identity['clock_contract']==clock,
                  'Retain every original ADC channel/pre frame, absolute trigger, native/model/kernel identity and relative fit clock.')
        W.require(document['kind']==PHOTON_CHAIN_FIT+'_result' and document['plan']==value['plan'] and
                  checkpoint['kind']==PHOTON_CHAIN_FIT+'_checkpoint' and checkpoint['plan']==value['plan'] and
                  checkpoint['solver_state']==fit and fit['phase']=='finished' and
                  document['scientific_status']=='numerical_proposal_only_accuracy_unresolved' and
                  document['source_posterior_computed'] is False and document['exact_adc_likelihood_computed'] is False and
                  value['source_posterior_computed'] is False and
                  all(value[key]==0 for key in ('new_transport','new_noise','new_exact_adc_scores')) and
                  value['optimization_status']==fit['optimization_status'] and
                  value['clock_contract']==document['clock_contract']==clock and
                  value['accepted_first_interaction_onset_relative_ns']==document['accepted_first_interaction_onset_relative_ns']==fit['accepted_free_vector'][-1] and
                  value['accepted_first_interaction_onset_absolute_ns']==document['accepted_first_interaction_onset_absolute_ns']==
                      observation['trigger_time_ns']+fit['accepted_free_vector'][-1] and
                  value['artifacts']['result.json']==value['result'] and
                  value['artifacts']['checkpoint.json']==document['checkpoint'] and
                  value['artifacts']['native-request.json']==plan['native_request'] and
                  value['artifacts']['accepted-arrays']==checkpoint['arrays'] and
                  fit['linearization_pending']==(fit['current_arrays_sha256']['projected_jacobian'] is None) and
                  fit['accepted_response_status']==('unknown' if fit['current_arrays_sha256']['prediction_volts'] is None else 'available'),
                  'Keep the same accepted point/checkpoint/arrays and exact stopping or pending-derivative state, without promoting it to scientific convergence.')
        for item in value['artifacts'].values():_bound(root,item)
        if 'native_session' in value:
            session=value['native_session'];_,inputs=read(session['inputs']);_,session_plan=read(session['plan'])
            W.require(inputs['kind']==PHOTON_CHAIN_FIT_SESSION+'_case_inputs' and
                      session_plan['kind']==PHOTON_CHAIN_FIT_SESSION+'_plan' and
                      inputs['session_plan']==session['plan'] and inputs['case_plan']==value['plan'] and
                      value['plan'] in session_plan['case_plans'] and
                      inputs['native_signature']==session_plan['native_signature'] and
                      value['artifacts']['native-session-inputs.json']==session['inputs'] and
                      value['native_reuse']['native_session']==session,
                      'Keep the actual shared-session input and sealed earlier-case cache provenance with this independent fit.')
            for source in inputs['sealed_prior_sources']:
                _bound(root,source['case_plan']);_bound(root,source['completion'])
                for item in source['files'].values():_bound(root,item)
        if 'native-ready.json' in value['artifacts']:
            _,ready=read(value['artifacts']['native-ready.json']);native=plan['native_response_identity']
            W.require(ready['request_sha256']==plan['native_request']['sha256'] and ready['new_field_solve'] is False and
                      ready['channels']==plan['native_channels'] and ready['field_cache_sha256']==native['field_cache_sha256'] and
                      all(ready['source_code_sha256'].get(ref)==digest for ref,digest in native['source_sha256'].items()),
                      'The saved fit worker must retain the original reused fields, all34 channels and native arithmetic.')
        else:
            W.require(not value['native_started'],'A fit that started native work must retain its actual readiness evidence.')
        return 'bound'
    if kind == PHOTON_CHAIN_ADC:
        _,declaration=read(value['declaration']);tid=value['original_trigger_id']
        W.require(config.get('source_model') in (PHOTON_CHAIN_MODEL, PASSIVE_PHOTON_MODEL, PASSIVE_ESCAPE_MODEL,
                                               DIRECT_PHOTON_MODEL, DIRECT_ESCAPE_MODEL) and
                  declaration.get('kind')==PHOTON_CHAIN_ADC+'_declaration' and
                  all(value[key]==declaration[key] for key in ('original_trigger_id','full_context_prepared',
                      'native_complete','first_interaction_onset_absolute_ns','onset_support_ns',
                      'quadrature_orders','quadrature_log_tolerance')) and tid in config['original_trigger_ids'] and
                  value['physical_density_applied'] is False and value['prior_factors_applied'] is False and
                  value['source_ratio_computed'] is False,
                  'Bind the one fixed-chain ADC factor and explicit onset without applying a physical density/prior or source normalization.')
        for binding in value['input_bindings']:_bound(root,binding)
        observation=value['observation']
        if observation is None:
            W.require(value['status']=='unknown_original_full_adc_context' and value['arrays'] is None and
                      value['conditional_probability'] is None and value['log_probability'] is None and
                      not value['mean_available'],
                      'An unreadable original full context retains its declared ID and unknown factor without fabricated arrays.')
        else:
            _,prepared=read(value['full_context_prepared']);receipt=value['chain_response']
            contract=value['measurement_contract'];probability=value['conditional_probability']
            W.require(prepared.get('kind')=='gegi_full_context_latent_integral_v1' and
                      prepared['original_trigger_id']==observation['original_trigger_id']==tid and
                      observation['full_context_prepared']==value['full_context_prepared'] and
                      observation['archive']==prepared['original_archive']==config['acquisition']['candidate_archive'] and
                      observation['native_response_identity']==prepared['native_response_identity'] and
                      observation['sample_times_from_trigger_ns']==prepared['sample_time_from_trigger_ns'] and
                      observation['pre_indices']==prepared['measurement_contract']['pre_signal_indices'] and
                      value['onset_support_ns']==prepared['onset_support_ns'] and
                      receipt['identity']['complete']==value['native_complete'] and
                      receipt['identity']['native_response_identity']==observation['native_response_identity'] and
                      receipt['identity']['channels']==observation['native_channels'] and
                      receipt['identity']['first_interaction_onset_absolute_ns']==value['first_interaction_onset_absolute_ns'] and
                      receipt['identity']['trigger_time_ns']==observation['trigger_time_ns'] and
                      receipt['identity']['sample_times_from_trigger_ns_sha256']==observation['sample_times_from_trigger_ns_sha256'] and
                      receipt['identity']['absolute_sample_times_ns_sha256']==observation['absolute_sample_times_ns_sha256'] and
                      contract['kind']=='gegi_all_pre_codes_declared_photon_chain_adc_target_v1' and
                      contract['chain_response_identity']==receipt['identity'] and probability['conditioning']==contract and
                      probability['status']==value['status'] and probability['log_probability']==value['log_probability'] and
                      probability['pre_evidence']==value['pre_evidence'],
                      'Retain the actual complete ADC, original pre/clock/anchor/native identity and the same fixed-chain conditional measure.')
            _bound(root,value['arrays'])
            if receipt['status']=='available_chain_response':
                native_path,native=read(value['native_complete'])
                W.require(value['mean_available'] and _identity(root,config,native,native_path,read)=='bound',
                          'An available chain mean requires the exact authenticated complete native response.')
            else:
                W.require(receipt['status']=='unknown_chain_response' and not value['mean_available'] and
                          value['status']=='unknown_chain_response' and value['log_probability'] is None,
                          'Missing/failed chain native input stays unknown; no zero mean or known factor is substituted.')
        return 'bound'
    if kind in (PHOTON_CHAIN_NATIVE, PASSIVE_PHOTON_NATIVE):
        prepared_path,prepared=read(value['prepared']);_,plan=read(value['plan'])
        _,request=read(value['native_request'])
        prepared_kind = PASSIVE_PHOTON_PREPARED if kind == PASSIVE_PHOTON_NATIVE else PHOTON_CHAIN_PREPARED
        W.require(prepared.get('kind')==prepared_kind and
                  _identity(root,config,prepared,prepared_path,read)=='bound' and
                  plan['kind']==kind+'_plan' and plan['prepared']==value['prepared'] and
                  plan['native_request']==prepared['native_request'] and
                  plan['local_native_request']==value['native_request'] and
                  value['native_request']['sha256']==prepared['native_request']['sha256'] and
                  plan['group']==prepared['native_input']['group'] and
                  value['physical_status']==value['record']['physical_status']==prepared['status'] and
                  value['status']==value['record']['status'],
                  'Bind native collection to the unchanged prepared chain, actual request and separate physical/response states.')
        for name,digest in value['artifacts'].items():
            _bound(root,{'ref':(path.parent/name).relative_to(root).as_posix(),'sha256':digest})
        _bound(root,value['native_store'])
        if plan['group'] is None:
            W.require(not value['record']['native_qualified'] and value['native_ready'] is None and
                      value['native_response_identity'] is None and value['newly_executed_native_groups']==0,
                      'Nonrequestable zero/unknown/unsupported input has no fabricated native response or readiness.')
        else:
            _,ready=read(value['native_ready']);identity=value['native_response_identity'];group=plan['group']
            W.require(value['record']['event_id']==group['event_id'] and value['record']['group_id']==group['group_id'] and
                      value['record']['input_sha256']==plan['input_sha256'] and
                      ready['request_sha256']==value['native_request']['sha256'] and ready['new_field_solve'] is False and
                      ready['channels']==value['native_channels'] and len(ready['channels'])==34 and
                      ready['field_cache_sha256']==identity['field_cache_sha256']==request['field_cache']['sha256'] and
                      identity['model_sha256']==request['model_sha256'] and
                      all(ready['source_code_sha256'].get(key)==digest for key,digest in identity['source_sha256'].items()),
                      'Keep the complete original group, actual reused fields, all34 channels and native producer identity.')
        return 'bound'
    if kind == PASSIVE_PHOTON_PREPARED:
        _, declaration = read(value['declaration'])
        _, context = read(value['physical_context_experiment'])
        _, request = read(value['native_request'])
        branch = value['branch']
        direct = value['passive_mm'] is None
        expected = ({'absorption': DIRECT_PHOTON_MODEL, 'escape': DIRECT_ESCAPE_MODEL} if direct else
                    {'absorption': PASSIVE_PHOTON_MODEL, 'escape': PASSIVE_ESCAPE_MODEL})
        W.require(branch in expected and config.get('source_model') == expected[branch] and
                  declaration.get('kind') == PASSIVE_PHOTON_PREPARED + '_declaration' and
                  value['source_model'] == declaration['source_model'] == expected[branch] and
                  branch == declaration['branch'] == value['history']['branch'] == value['evaluation']['branch'] and
                  (branch != 'escape' or
                   value['escape_direction'] == declaration['escape_direction'] == value['evaluation']['escape_direction']) and
                  all(value[key] == declaration[key] for key in ('source_mm', 'source_id', 'incident_keV',
                      'passive_mm', 'active_vertices_mm', 'physical_context_experiment', 'geometry',
                      'passive_rates', 'native_request', 'horizon_ns')) and
                  value['ge_table_bindings'] == context['physical_inputs']['rate_tables'] and
                  value['geometry'] == context['physical_inputs']['geometry'] and
                  value['source_mm'] in [row['source_mm'] for row in config['source_points']] and
                  value['native_model'] == {'ref': request['model_ref'], 'sha256': request['model_sha256']} and
                  value['vertex_count'] == int(not direct) + len(value['active_vertices_mm']) and
                  value['history']['passive_vertex_count'] == value['evaluation']['passive_vertex_count'] == int(not direct)
                  and value['history']['passive_excluded_vertex_indices'] == ([] if direct else [0]),
                  'Bind the distinct nominal passive chain, complete geometry and exact material inputs.')
        if 'incidence_prepared' in declaration or 'incidence_prepared' in value:
            _, prior = read(value['incidence_prepared'])
            W.require(branch == 'escape' and declaration['incidence_prepared'] == value['incidence_prepared']
                      and prior['kind'] == PASSIVE_PHOTON_PREPARED and prior['source_model'] == expected['absorption']
                      and prior['status'] == 'known_chain_density' and prior['branch'] == 'absorption'
                      and all(prior[k] == value[k] for k in ('source_id', 'source_mm', 'incident_keV', 'geometry',
                          'physical_context_experiment', 'active_vertices_mm', 'passive_mm'))
                      and prior['evaluation']['legs'] == value['evaluation']['legs'][:-1]
                      and prior['evaluation']['compton_vertices'] == value['evaluation']['compton_vertices'][:-1],
                      'Retain the authenticated incoming path and scatters before the new terminal outcome.')
        for item in value['input_bindings']:
            _bound(root, item)
        history, native = value['history'], value['native_input']
        W.require(history['history_id'] == declaration['history_id'] and
                  history['source_id'] == value['source_id'] and
                  history['physical_branch_density'] == value['evaluation'][branch] and
                  history['ledger'] == value['evaluation'][branch+'_ledger'] and
                  history['status'] == value['status'],
                  'Preserve the passive/active physical ledger and unknown density state.')
        group = native['group']
        if group is not None:
            W.require(history['native_requestable'] and native['coordinate_evidence']['status'] == 'verified_exact_identity' and
                      group['event_id'] == declaration['event_id'] and group['group_id'] == declaration['group_id'] and
                      group['horizon_ns'] == value['horizon_ns'] and group['branch'] == branch and
                      group['steps'] == history['native_steps_transport_world_mm'] and
                      group['physical_history_sha256'] == W.digest(history),
                      'Only the declared active Ge steps with actual coordinate proof enter native response.')
        return 'bound'
    if kind == PHOTON_CHAIN_PREPARED:
        _,declaration=read(value['declaration']);_,context=read(value['physical_context_experiment'])
        _,request=read(value['native_request']);_bound(root,value['native_model'])
        W.require(config.get('source_model')==PHOTON_CHAIN_MODEL and
                  declaration.get('kind')==PHOTON_CHAIN_PREPARED+'_declaration' and
                  value['source_model']==PHOTON_CHAIN_MODEL and
                  all(value[key]==declaration[key] for key in ('source_mm','source_id','incident_keV','branch',
                      'atom_index','physical_context_experiment','geometry','native_request','horizon_ns')) and
                  value['ordered_vertices_mm']==declaration['vertices_mm'] and
                  value['vertex_count']==len(declaration['vertices_mm']) and
                  value['source_mm'] in [row['source_mm'] for row in config['source_points']] and
                  value['physical_inputs']==context['physical_inputs'] and
                  value['geometry']==context['physical_inputs']['geometry'] and
                  value['native_model']=={'ref':request['model_ref'],'sha256':request['model_sha256']},
                  'Bind the caller-declared photon chain and its existing physical tables, geometry and native model without borrowing candidate reconstruction.')
        for binding in value['input_bindings']:_bound(root,binding)
        history=value['history'];native=value['native_input']
        W.require(history['source_mm']==value['source_mm'] and history['source_id']==value['source_id'] and
                  history['history_id']==declaration['history_id'] and history['branch']==value['branch'] and
                  history['vertex_count']==value['vertex_count'] and
                  history['physical_branch_density']==value['evaluation'][value['branch']] and
                  value['status']==history['status'],
                  'Retain the full ordered chain, branch density, energy ledger, physical zero/unknown and native-input state.')
        group=native['group']
        if group is not None:
            W.require(history['native_requestable'] and native['coordinate_evidence']['status']=='verified_exact_identity' and
                      group['event_id']==declaration['event_id'] and group['group_id']==declaration['group_id'] and
                      group['horizon_ns']==value['horizon_ns'] and
                      group['steps']==history['native_steps_transport_world_mm'] and
                      group['physical_history_sha256']==hashlib.sha256(json.dumps(history,sort_keys=True,
                          separators=(',',':'),allow_nan=False).encode('utf-8')).hexdigest(),
                      'Only the complete original positive deposit steps with proven native coordinates form a prepared group.')
        return 'bound'
    if kind == PAIRED_LOG_MOMENTS:
        _,declaration=read(value['declaration'])
        source_path,source=read(value['source_result'])
        W.require(declaration.get('kind')==PAIRED_LOG_MOMENTS+'_declaration' and
                  declaration['source_result']==value['source_result'] and
                  source.get('kind')==POPULATION_PROJECTED_NOISE and
                  _identity(root,config,source,source_path,read)=='bound' and
                  value['status']=='numerically_unresolved_stable_paired_log_moments' and
                  value['original_sums_rows_point_unchanged'] is True and
                  value['original_error_preserved_verbatim'] is True and
                  value['original_numerical_error']==source['numerical_error'],
                  'Bind the stable saved-error correction to the original completed projected-noise result and preserve its error snapshot.')
        stable=('plan','source_refinement','observed_cell','observed_cell_admission','target_population','observation',
                'archive','selected_original_trigger_ids','electronic_initial_state','common_measure',
                'common_measure_sha256','source_families','population_count','noise_draws_per_population',
                'noise_proposal_kind','floor_mass','rows','numerator','selection','conditional_diagnostic','concentration')
        W.require(all(value[key]==source[key] for key in stable) and
                  value['selected_original_trigger_ids']==config['original_trigger_ids'] and
                  value['numerical_error']['kind']==PAIRED_LOG_MOMENTS+'_moment' and
                  value['numerical_error']['population_count']==source['population_count'],
                  'Only the paired moment calculation changes; retain every original population, noise factor, sum, point and target.')
        return 'bound'
    if kind == POPULATION_PROJECTED_NOISE:
        _,plan=read(value['plan'])
        saved_path,saved=read(value['observed_cell'])
        _,source=read(value['source_refinement'])
        proposal_kind='gaussian_floor_face_sum_projected_union_shift_v1'
        W.require(plan.get('kind')==POPULATION_PROJECTED_NOISE+'_plan' and
                  value['status']=='numerically_unresolved_projected_noise_selection' and
                  saved.get('kind')==POPULATION_OBSERVED_CELL and
                  saved['status']=='numerically_unresolved_observed_cell_selection' and
                  _identity(root,config,saved,saved_path,read)=='bound' and
                  value['source_refinement']==plan['source_refinement']==saved['source_refinement'] and
                  value['observed_cell']==plan['observed_cell'] and
                  value['observed_cell_admission']==plan['observed_cell_admission']==saved['observed_cell_admission'] and
                  value['source_plan']==plan['source_plan']==source['plan'],
                  'Bind projected-noise results to their own plan and the original successful observed-cell admission.')
        stable=('old_integral_completion','old_integral_result','old_integral_declaration','proposal',
                'target_population','observation','archive','selected_original_trigger_ids','electronic_initial_state',
                'common_measure','common_measure_sha256','source_families','population_count')
        W.require(all(value[key]==plan[key]==source[key] for key in stable) and
                  value['selected_original_trigger_ids']==config['original_trigger_ids'] and
                  value['numerator']==source['numerator'] and value['source_sha256']==plan['source_sha256'] and
                  value['noise_proposal_kind']==plan['noise_proposal_kind']==proposal_kind and
                  value['noise_draws_per_population']==plan['noise_draws_per_population']>0 and
                  value['floor_mass']==plan['floor_mass'] and 0<plan['floor_mass']<1 and
                  plan['source_noise_draws_per_population']==source['noise_draws_per_population'] and
                  plan['noise_domain']==0x50524A4E and plan['rng_kind']=='numpy.random.PCG64' and
                  len(value['rows'])==len(plan['rows'])==source['population_count'],
                  'Keep the original full ADC/quiet target and numerator while explicitly binding the new projected proposal, noise count and streams.')
        identity=('id','population_seed','sample','weight','population_roster','response','mean','numerator',
                  'log_importance_weight','log_weighted_numerator','log_unknown_numerator_upper',
                  'response_specific_common_target_sha256')
        for row,spec,old in zip(value['rows'],plan['rows'],source['rows'],strict=True):
            _,selected=read(row['new_selection']);_,numerator=read(row['numerator'])
            W.require(spec['source_row']==old and spec['id']==row['id'] and
                      all(row[key]==old[key] for key in identity) and
                      row['new_noise_seed']==spec['noise_seed']==selected['noise_seed'] and
                      selected['kind']==POPULATION_PROJECTED_NOISE+'_row' and
                      selected['plan']==value['plan'] and selected['id']==row['id'] and selected['source_row']==old and
                      selected['common_target']==numerator['common_target'] and
                      selected['common_target_sha256']==row['response_specific_common_target_sha256'] and
                      selected['declared_draws']==value['noise_draws_per_population'] and
                      selected['evaluated_draws']==row['new_noise_draws_evaluated']==len(selected['rows']) and
                      selected['proposal']['kind']==proposal_kind and
                      selected['proposal']['floor_mass']==value['floor_mass'] and
                      selected['proposal']['observation']==value['observation'] and selected['proposal']['mean']==row['mean'] and
                      all(row[key]==selected[key] for key in
                          ('log_weighted_selection','log_unknown_selection_upper','weighted_noise_numerical_error')) and
                      row['selected_draws']==selected['selected_count'] and row['unknown_draws']==selected['unknown_count'],
                      'Each new projected stream retains its complete saved population/mean/numerator and the exact original full-channel selector target.')
            if selected['status']=='unknown_complete_joint_factor':
                W.require(not selected['rows'] and row['log_weighted_selection'] is None and
                          row['log_unknown_selection_upper']==row['log_importance_weight'] and
                          selected['outside_cell_weighted_noise']['selection_probability_bounds']==[0.,1.],
                          'Missing native means remain explicit unknown complete responses, without zero waveforms.')
            else:
                W.require(selected['status']=='completed_projected_noise_selection' and
                          selected['evaluated_draws']==selected['declared_draws'],
                          'Reopen only completed projected noise slots with their full declared denominator.')
        return 'bound'
    if kind == POPULATION_ANCHOR_REFINEMENT:
        _,declaration=read(value['declaration'])
        original_path,original=read(value['source_result'])
        certificate_path,certificate=read(value['anchor_ownership'])
        W.require(declaration.get('kind')==POPULATION_ANCHOR_REFINEMENT+'_declaration' and
                  declaration['source_result']==value['source_result'] and
                  declaration['anchor_ownership']==value['anchor_ownership'] and
                  original.get('kind')==POPULATION_NOISE_FACTORIZATION and
                  _identity(root,config,original,original_path,read)=='bound' and
                  certificate.get('kind')==POPULATION_ANCHOR_OWNERSHIP and
                  _identity(root,config,certificate,certificate_path,read)=='bound' and
                  value['status']=='anchor_selection_boundary_refined_numerically_unresolved' and
                  value['point_and_error_unchanged'] is True,
                  'Bind the unknown-bound refinement to the exact saved factorization and metadata-only anchor certificates.')
        stable=('source_refinement','target_population','observation','archive','selected_original_trigger_ids',
                'electronic_initial_state','common_measure','common_measure_sha256','population_count','noise_draws_per_population')
        W.require(all(value[key]==original[key]==certificate[key] for key in stable) and
                  all(value[key]==original[key] for key in ('numerator','numerical_error','concentration',
                      'source_sha256','components','noise_factorization','observed_cell_admission')) and
                  value['selection']['log_known_estimate']==original['selection']['log_known_estimate'] and
                  value['conditional_diagnostic']['log_ratio_known_part']==original['conditional_diagnostic']['log_ratio_known_part'] and
                  len(value['rows'])==len(original['rows'])==value['population_count'],
                  'Known terms, point ratio, original paired error/concentration and all target/factor identities remain unchanged.')
        evidence=value['anchor_refinement']
        W.require(evidence['operator_sha256']==certificate['operator_sha256'] and
                  evidence['certificate_summary']==certificate['summary'] and
                  evidence['original_selection']==original['selection'] and
                  evidence['known_values_and_error_snapshot_unchanged'] is True and
                  evidence['paired_error_source_result']==value['source_result'] and
                  evidence['paired_error_recomputed'] is False and
                  len(evidence['population_rows'])==value['population_count'],
                  'Keep the certificate coverage and historical error snapshot explicit without recomputing them.')
        for row,old,proof in zip(value['rows'],original['rows'],evidence['population_rows'],strict=True):
            W.require(all(row.get(key)==item for key,item in old.items() if key!='log_unknown_selection_upper') and
                      proof['id']==row['id'] and
                      proof['original_log_unknown_selection_upper']==old['log_unknown_selection_upper'] and
                      proof['log_refined_unknown_selection_upper']==row['log_unknown_selection_upper'],
                      'Only a complete population unknown upper may change; retain all saved DP, density and known factor evidence.')
            if proof['unknown_upper_removed']:
                W.require(row['log_unknown_selection_upper'] is None and
                          proof['status']=='entire_unknown_upper_certified_excluded' and
                          proof['complete_native_and_noise_coverage'] and
                          proof['original_unknown_component_slot_count']==proof['certified_false_component_slot_count'] and
                          all(slot['component_certified_false'] for slot in proof['unknown_component_slots']),
                          'Remove an upper only when complete native/noise coverage certifies every original unknown component slot false.')
            else:
                W.require(row['log_unknown_selection_upper']==old['log_unknown_selection_upper'],
                          'Partial, missing or native-unknown evidence retains the original upper.')
        return 'bound'
    if kind == POPULATION_ANCHOR_OWNERSHIP:
        _,declaration=read(value['declaration'])
        source_path,source=read(value['source_refinement'])
        W.require(declaration.get('kind')==POPULATION_ANCHOR_OWNERSHIP+'_declaration' and
                  declaration.get('scope')=='all_saved_population_noise_anchor_decisions' and
                  declaration['source_refinement']==value['source_refinement'] and
                  source.get('kind')==POPULATION_SELECTION_REFINEMENT and
                  _identity(root,config,source,source_path,read)=='bound' and
                  value['status']=='saved_metadata_certificates_only' and
                  value['sealed_scientific_sums_replaced'] is False and value['old_flags_replaced'] is False,
                  'Bind metadata-only anchor certificates to the complete original population refinement without replacing scientific sums or flags.')
        stable=('target_population','observation','archive','selected_original_trigger_ids',
                'electronic_initial_state','common_measure','common_measure_sha256','population_count',
                'noise_draws_per_population')
        W.require(all(value[key]==source[key] for key in stable) and
                  all(declaration[key]==value[key] for key in ('target_population','observation','archive',
                      'selected_original_trigger_ids','electronic_initial_state')) and
                  value['selected_original_trigger_ids']==config['original_trigger_ids'] and
                  len(value['rows'])==value['summary']['population_count']==source['population_count'] and
                  value['operator_sha256']==W.digest(value['operator_contract']),
                  'Keep the complete original-ID group, ADC/quiet target, population/noise denominators and saved proof operator.')
        observation=source['common_measure']['observation']
        original_events={event['original_trigger_id']:event for event in observation['events']}
        for population,old in zip(value['rows'],source['rows'],strict=True):
            _,selected=read(population['selection'])
            W.require(population['id']==old['id'] and population['selection']==old['new_selection'] and
                      population['noise_plan']==selected['plan'] and population['noise_seed']==selected['noise_seed']==old['new_noise_seed'] and
                      all(population[key]==selected[key] for key in ('declared_draws','evaluated_draws')) and
                      population['original_selected_count']==selected['selected_count'] and
                      population['original_unknown_count']==selected['unknown_count'] and
                      len(population['rows'])==len(selected['rows']),
                      'Retain every original population, saved noise draw and selected/unknown/unattempted count.')
            for draw,old_draw in zip(population['rows'],selected['rows'],strict=True):
                W.require(all(draw[key]==old_draw[key] for key in ('draw_ordinal','draw','union_adc_codes_sha256')) and
                          draw['noise_seed']==selected['noise_seed'] and
                          draw['original_selected_at_all_original_anchors'] is old_draw['selected_at_all_original_anchors'] and
                          draw['original_log_noise_importance_weight']==old_draw['log_weight'] and
                          [event['original_trigger_id'] for event in draw['events']]==config['original_trigger_ids'],
                          'The certificate retains the original joint flag, weight, noise seed and complete fixed-anchor group.')
                for event,old_event in zip(draw['events'],old_draw['events'],strict=True):
                    original=original_events[event['original_trigger_id']];certificate=event['certificate']
                    W.require(event['original_trigger_id']==old_event['original_trigger_id'] and
                              event['anchor_index']==old_event['anchor_index']==original['anchor_index'] and
                              event['context_metadata_sha256']==original['context_metadata_sha256'] and
                              event['original_selected_at_original_anchor'] is old_event['selected_at_original_anchor'] and
                              certificate['original_anchor_value'] is old_event['selected_at_original_anchor'] and
                              certificate['decision_sha256']==W.digest(old_event['selection']) and
                              certificate['operator_sha256']==value['operator_sha256'],
                              'Each proof must refer to the exact saved per-anchor decision while preserving its original flag.')
        return 'bound'
    if kind == POPULATION_NOISE_FACTORIZATION:
        _,declaration=read(value['declaration'])
        saved_path,saved=read(value['observed_cell'])
        _,source=read(value['source_refinement'])
        estimator='distinct_original_noise_rows_component_marginals_with_observed_cell'
        W.require(declaration.get('kind')==POPULATION_NOISE_FACTORIZATION+'_declaration' and
                  declaration.get('estimator')==estimator and
                  declaration['observed_cell']==value['observed_cell'] and
                  saved.get('kind')==POPULATION_OBSERVED_CELL and
                  saved['status']=='numerically_unresolved_observed_cell_selection' and
                  _identity(root,config,saved,saved_path,read)=='bound' and
                  value['source_refinement']==declaration['source_refinement']==saved['source_refinement'] and
                  value['observed_cell_admission']==saved['observed_cell_admission'] and
                  value['observed_cell_admission']['observed_union_selected_at_all_original_anchors'] is True,
                  'Bind conditional noise factorization to the exact saved successful observed-cell admission and original refinement.')
        stable=('old_integral_completion','old_integral_result','old_integral_declaration','proposal',
                'target_population','observation','archive','selected_original_trigger_ids','electronic_initial_state',
                'common_measure','common_measure_sha256','source_families','population_count','noise_draws_per_population',
                'plan','floor_mass','guide_scale','maximum_outer_importance_weight','maximum_noise_importance_weight','numerator')
        W.require(all(value[key]==source[key] for key in stable) and
                  all(declaration[key]==value[key] for key in ('target_population','observation',
                      'electronic_initial_state','selected_original_trigger_ids')) and
                  value['selected_original_trigger_ids']==config['original_trigger_ids'] and
                  len(value['rows'])==source['population_count'],
                  'Keep the full ADC/quiet target, proposal, numerator, original populations and noise slots.')
        operator=value['noise_factorization'];components=value['components']
        W.require(operator['component_count']==len(components) and
                  operator['original_noise_count_per_population']==value['noise_draws_per_population'] and
                  operator['estimator']==estimator,
                  'Record component count and original noise count separately from dependent tuple assignments.')
        supported=value['status']=='numerically_unresolved_conditional_noise_factorization'
        if supported:
            observation=value['common_measure']['observation'];m=value['noise_draws_per_population'];k=len(components)
            columns=[col for component in components for col in component['union_columns']]
            windows=[index for component in components for index in component['window_indices']]
            W.require(operator['status']=='supported_conditional_noise_components' and not operator['issues'] and
                      value['formal_target_status'] in ('numerically_unresolved','unavailable_unknown_contributions') and
                      0<k<=m and len({row['id'] for row in components})==k and
                      len(columns)==len(set(columns)) and sorted(columns)==list(range(observation['full_shape'][1])) and
                      sorted(windows)==list(range(len(observation['events']))),
                      'Conditional noise components must partition the original windows and ADC columns without changing the target.')
            for component in components:
                events=[observation['events'][index] for index in component['window_indices']]
                W.require(all(component[key]==[event[event_key] for event in events]
                              for key,event_key in (('original_trigger_ids','original_trigger_id'),
                                  ('anchor_indices','anchor_index'),('context_metadata_sha256','context_metadata_sha256'))) and
                          component['adc_scalar_count']==observation['full_shape'][0]*len(component['union_columns']),
                          'Every component retains its original anchors, covariates and ADC dimensions.')
            changed={'log_weighted_selection','log_unknown_selection_upper','weighted_noise_numerical_error'}
            denominator=math.prod(m-index for index in range(k))
            for row,old in zip(value['rows'],source['rows'],strict=True):
                W.require(all(row.get(key)==item for key,item in old.items() if key not in changed),
                          'Reuse every original population, response, noise binding and numerator without treating tuples as samples.')
                factor=row['noise_factorization'];_,selected=read(old['new_selection'])
                if factor['status']=='unknown_complete_native_response':
                    W.require(factor['original_selection_bounds_preserved'] and not factor['component_draws'] and
                              not selected['rows'] and row['log_unknown_selection_upper']==old['log_unknown_selection_upper'],
                              'An unknown native response retains its original full selection bounds.')
                else:
                    W.require(factor['status']=='computed_saved_marginal_distinct_index_outside_cell' and
                              factor['original_noise_denominator']==m and
                              len(factor['component_draws'])==factor['retained_original_noise_draws']==len(selected['rows']) and
                              factor['outside_cell_u_statistic']['ordered_distinct_index_denominator']==denominator and
                              row['weighted_noise_numerical_error']['status']=='not_estimated_from_dependent_recombined_assignments',
                              'Use all original noise slots and the distinct-index denominator, without iid tuple error estimates.')
                    for evidence,draw in zip(factor['component_draws'],selected['rows'],strict=True):
                        W.require(all(evidence[key]==draw[key] for key in ('draw_ordinal','draw','union_adc_codes_sha256')) and
                                  evidence['saved_global_proposal_component']==draw['proposal_component'] and
                                  [item['component_id'] for item in evidence['component_marginals']]==
                                      [item['id'] for item in components],
                                  'Marginal densities must refer to each exact saved joint noise row and every declared component.')
        else:
            W.require(value['status']=='unsupported_conditional_noise_factorization' and
                      value['formal_target_status']=='unsupported_noise_factorization_conditions' and
                      operator['status']=='unsupported' and operator['issues'] and value['rows']==source['rows'] and
                      all(value[key] is None for key in ('selection','conditional_diagnostic','numerical_error')),
                      'Unsupported component/proposal/count conditions remain explicit without changing the saved factors.')
        return 'bound'
    if kind == POPULATION_OBSERVED_CELL:
        _,declaration=read(value['declaration'])
        source_path,source=read(value['source_refinement'])
        W.require(declaration.get('kind')==POPULATION_OBSERVED_CELL+'_declaration' and
                  declaration.get('admission')=='evaluate_original_observed_union_at_all_fixed_anchors' and
                  declaration['source_refinement']==value['source_refinement'] and
                  source.get('kind')==POPULATION_SELECTION_REFINEMENT and
                  _identity(root,config,source,source_path,read)=='bound',
                  'Bind the observed-cell result to the complete saved population selection refinement.')
        stable=('old_integral_completion','old_integral_result','old_integral_declaration','proposal',
                'target_population','observation','archive','selected_original_trigger_ids',
                'electronic_initial_state','common_measure','common_measure_sha256','source_families',
                'population_count','noise_draws_per_population','plan','floor_mass','guide_scale',
                'maximum_outer_importance_weight','maximum_noise_importance_weight','numerator')
        W.require(all(value[key]==source[key] for key in stable) and
                  all(declaration[key]==value[key] for key in ('target_population','observation',
                      'selected_original_trigger_ids','electronic_initial_state')) and
                  value['selected_original_trigger_ids']==config['original_trigger_ids'] and
                  len(value['rows'])==source['population_count'],
                  'Keep the original ADC union, quiet state, proposal, exact numerator and all population/noise denominators.')
        admission=value['observed_cell_admission'];flag=admission['observed_union_selected_at_all_original_anchors']
        W.require(admission['kind']==POPULATION_OBSERVED_CELL+'_admission' and
                  admission['method']==declaration['admission'] and
                  admission['union_adc_codes_sha256']==source['common_measure']['observation']['union_adc_codes_sha256'] and
                  [row['original_trigger_id'] for row in admission['events']]==config['original_trigger_ids'] and
                  all(row['selected_at_original_anchor'] is True or row['selected_at_original_anchor'] is False or
                      row['selected_at_original_anchor'] is None for row in admission['events']),
                  'Retain the deterministic admission decisions for the original code union and every fixed anchor.')
        supported=value['status']=='numerically_unresolved_observed_cell_selection'
        if supported:
            W.require(flag is True and admission['status']=='supported_observed_cell_subset' and
                      all(row['selected_at_original_anchor'] is True for row in admission['events']) and
                      value['formal_target_status'] in ('numerically_unresolved','unavailable_unknown_contributions'),
                      'Exact-cell selection decomposition requires known-true admission at every original anchor.')
            changed={'log_weighted_selection','log_unknown_selection_upper','weighted_noise_numerical_error','unknown_draws'}
            for row,old in zip(value['rows'],source['rows'],strict=True):
                W.require(all(row.get(key)==item for key,item in old.items() if key not in changed),
                          'Only the saved outside-cell selection estimator may change; retain every original factor and noise binding.')
                cell=row['observed_cell'];_,selected=read(old['new_selection'])
                if cell['status']=='unknown_complete_native_response':
                    W.require(not cell['exact_cell_added'] and cell['original_selection_bounds_preserved'] and
                              not cell['noise_rows'] and not selected['rows'] and
                              row['log_unknown_selection_upper']==old['log_unknown_selection_upper'],
                              'An unknown native response must retain its original unknown selection bounds.')
                else:
                    W.require(cell['status']=='exact_cell_plus_saved_outside_noise' and cell['exact_cell_added'] and
                              cell['original_noise_denominator']==value['noise_draws_per_population'] and
                              len(cell['noise_rows'])==cell['retained_noise_draw_count']==len(selected['rows']),
                              'Keep the exact-cell term and every original weighted outside-cell noise slot.')
                    for evidence,draw in zip(cell['noise_rows'],selected['rows'],strict=True):
                        W.require(all(evidence[key]==draw[key] for key in
                                      ('draw_ordinal','draw','union_adc_codes_sha256')) and
                                  evidence['saved_selected_at_all_original_anchors']==draw['selected_at_all_original_anchors'] and
                                  evidence['log_noise_importance_weight']==draw['log_weight'],
                                  'Reuse the exact saved noise draws, weights and selector decisions without new streams.')
        else:
            W.require(value['status']=='unsupported_observed_union_not_confirmed_selected' and
                      (flag is False or flag is None) and
                      admission['status']=='unsupported_observed_union_not_confirmed_selected' and
                      value['formal_target_status']=='unsupported_observed_cell_subset' and
                      value['rows']==source['rows'] and
                      all(value[key] is None for key in ('selection','conditional_diagnostic','numerical_error')),
                      'False or unknown admission stays unsupported without adding an exact-cell term.')
        return 'bound'
    if kind == POPULATION_ZERO_MARGINAL:
        _,declaration=read(value['declaration'])
        original_path,original=read(value['activity_profile'])
        W.require(declaration.get('kind')==POPULATION_ZERO_MARGINAL+'_declaration' and
                  value.get('status')=='numerically_unresolved_zero_marginal_activity_profile' and
                  original.get('kind')==POPULATION_ACTIVITY_PROFILE and
                  declaration['activity_profile']==value['activity_profile'] and
                  _identity(root,config,original,original_path,read)=='bound',
                  'Bind zero-mark marginalization to its complete saved activity profile.')
        stable=('source_refinement','source_refinement_completion','source_plan','old_integral_completion',
                'old_integral_result','old_integral_declaration','proposal','target_population','observation',
                'archive','selected_original_trigger_ids','electronic_initial_state','common_measure',
                'common_measure_sha256','source_families','population_count','noise_draws_per_population',
                'activity_grid','baseline_grid_index')
        W.require(all(value[key]==original[key] for key in stable) and
                  declaration['source_refinement']==value['source_refinement'] and
                  declaration['target_population']==value['target_population'] and
                  declaration['selected_original_trigger_ids']==value['selected_original_trigger_ids']==
                      config['original_trigger_ids'] and
                  declaration['activity_grid']==value['activity_grid'] and
                  len(value['points'])==len(original['points']),
                  'Keep the original full ADC group, quiet clock, marks, proposal, grid and population/noise denominators.')
        operator=value['zero_marginalization'];proof=operator['proof']
        W.require(operator['kind']=='gegi_physical_zero_poisson_conditioning_v1' and
                  operator['status']=='supported_exact_physical_zero_marginal' and
                  all(key in proof for key in ('code_versions','library_mark_support','guide_support',
                                               'response_invariance','factorization')) and
                  value['grid_pair_covariance']['grid_ids']==[row['id'] for row in value['activity_grid']],
                  'Retain the saved exact zero-Poisson factorization proof and common-population covariance.')
        changed={'log_importance_weight','log_weighted_numerator','log_unknown_numerator_upper',
                 'log_weighted_selection','log_unknown_selection_upper'}
        for point,old in zip(value['points'],original['points'],strict=True):
            W.require(point['status']=='numerically_unresolved_zero_marginal_activity_grid_point' and
                      all(point[key]==old[key] for key in ('id','source_activity_scales','is_baseline',
                          'source_activities_Bq','population_count','noise_draws_per_population')) and
                      len(point['rows'])==len(point['population_rows'])==value['population_count'],
                      'Preserve every declared activity point and complete population census after zero marginalization.')
            for row,old_row in zip(point['rows'],old['rows'],strict=True):
                W.require(all(row.get(key)==item for key,item in old_row.items() if key not in changed),
                          'Zero marginalization must preserve the original saved nonzero response and weighted-noise factors.')
        baseline=value['points'][value['baseline_grid_index']]
        original_baseline=original['points'][original['baseline_grid_index']]
        W.require(all(baseline[key]==original_baseline[key] for key in
                      ('rows','numerator','selection','conditional_diagnostic','numerical_error')),
                  'The all-one baseline preserves the original rows and estimates exactly, without new computation.')
        return 'bound'
    if kind == POPULATION_ACTIVITY_PROFILE:
        _,declaration=read(value['declaration'])
        source_path,source=read(value['source_refinement'])
        _,completion=read(value['source_refinement_completion'])
        W.require(declaration.get('kind')==POPULATION_ACTIVITY_PROFILE+'_declaration' and
                  value.get('status')=='numerically_unresolved_finite_population_activity_profile' and
                  source.get('kind')==POPULATION_SELECTION_REFINEMENT and
                  _identity(root,config,source,source_path,read)=='bound' and
                  completion.get('kind')==POPULATION_SELECTION_REFINEMENT+'_completion' and
                  completion['result']==declaration['source_refinement']==value['source_refinement'] and
                  completion['plan']==source['plan']==value['source_plan'] and
                  declaration['target_population']==source['target_population']==value['target_population'] and
                  declaration['selected_original_trigger_ids']==source['selected_original_trigger_ids']==
                      value['selected_original_trigger_ids']==config['original_trigger_ids'],
                  'Bind an activity grid to the complete saved population refinement and full original ADC/ID group.')
        stable=('old_integral_completion','old_integral_result','old_integral_declaration','proposal','observation',
                'archive','electronic_initial_state','common_measure','common_measure_sha256','source_families',
                'population_count','noise_draws_per_population')
        W.require(all(value[key]==source[key] for key in stable) and
                  value['common_measure_sha256']==W.digest(value['common_measure']) and
                  value['activity_grid']==declaration['activity_grid'] and
                  len(value['points'])==len(value['activity_grid'])>0,
                  'Keep the original marks, geometry, ADC clock/quiet model, proposal and all population/noise denominators.')
        sources={row['family_id'] for row in source['source_families'] if row['family_kind']=='new_parent'}
        baseline=[];grid_ids=set()
        changed={'log_importance_weight','log_weighted_numerator','log_unknown_numerator_upper',
                 'log_weighted_selection','log_unknown_selection_upper'}
        for index,(point,spec) in enumerate(zip(value['points'],value['activity_grid'],strict=True)):
            scales=spec['source_activity_scales']
            W.require(spec['id'] not in grid_ids and point['id']==spec['id'] and
                      point.get('status')=='numerically_unresolved_finite_activity_grid_point' and
                      point['source_activity_scales']==scales and
                      len(scales)==len(sources) and {row['source_id'] for row in scales}==sources and
                      all(type(row['scale']) in (int,float) and math.isfinite(row['scale']) and row['scale']>0
                          for row in scales) and
                      point['population_count']==value['population_count'] and
                      point['noise_draws_per_population']==value['noise_draws_per_population'] and
                      len(point['rows'])==len(point['population_rows'])==value['population_count'],
                      'Every explicit activity point must retain all source components, positive scales and complete saved populations.')
            grid_ids.add(spec['id']);is_baseline=all(row['scale']==1. for row in scales)
            W.require(point['is_baseline'] is is_baseline,'Keep an explicit unmodified all-one activity baseline.')
            if is_baseline:baseline.append(index)
            for row,old in zip(point['rows'],source['rows'],strict=True):
                W.require(all(row.get(key)==item for key,item in old.items() if key not in changed),
                          'Activity reweighting must retain every original population, mean, score and weighted-noise factor.')
        W.require(type(value['baseline_grid_index']) is int and value['baseline_grid_index'] in baseline and
                  value['grid_pair_covariance']['grid_ids']==[row['id'] for row in value['activity_grid']],
                  'Retain the declared exact baseline and common-population covariance in grid order.')
        point=value['points'][value['baseline_grid_index']]
        W.require(all(point[key]==source[key] for key in
                      ('rows','numerator','selection','conditional_diagnostic','numerical_error')),
                  'The baseline must preserve the complete saved rows and estimates exactly, including unknown/error status.')
        return 'bound'
    if kind == POPULATION_SELECTION_REFINEMENT:
        original_path,original=read(value['old_integral_result']);_,plan=read(value['plan'])
        _,complete=read(value['old_integral_completion']);_,declaration=read(value['old_integral_declaration'])
        W.require(original.get('kind')==POPULATION_IMPORTANCE_INTEGRAL and
                  _identity(root,config,original,original_path,read)=='bound' and
                  plan.get('kind')==POPULATION_SELECTION_REFINEMENT+'_plan' and
                  complete.get('kind')=='gegi_population_importance_integral_completion_v1' and
                  complete['result']==plan['old_integral_result']==value['old_integral_result'] and
                  complete['declaration']==plan['old_integral_declaration']==value['old_integral_declaration']==original['declaration'] and
                  complete['execution']==plan['old_execution']==original['execution'] and
                  declaration['execution']==original['execution'] and declaration['proposal']==original['proposal'] and
                  plan['old_integral_completion']==value['old_integral_completion'],
                  'Bind the selection refinement to the complete original saved population integral and its exact execution.')
        stable=('proposal','target_population','observation','archive','selected_original_trigger_ids',
                'electronic_initial_state','common_measure','population_count')
        W.require(all(value[key]==plan[key]==original[key] for key in stable) and
                  value['common_measure_sha256']==original['common_measure_sha256']==W.digest(value['common_measure']) and
                  value['source_families']==original['source_families'] and value['numerator']==original['numerator'] and
                  value['maximum_outer_importance_weight']==original['maximum_importance_weight'] and
                  all(value[key]==plan[key] for key in ('floor_mass','guide_scale','noise_draws_per_population')) and
                  value['status']=='numerically_unresolved_fixed_population_selection_refinement' and
                  len(value['rows'])==len(plan['rows'])==len(original['rows'])==value['population_count'],
                  'Only the inner noise proposal may change; keep the original numerator, outer denominator, source points and quiet ADC target.')
        for row,spec,old in zip(value['rows'],plan['rows'],original['rows'],strict=True):
            W.require(all(row[key]==item for key,item in spec.items()) and
                      all(row[key]==old[key] for key in ('id','population_seed','noise_seed','weight','population_roster',
                          'numerator','selection','response_specific_common_target_sha256','log_importance_weight',
                          'log_weighted_numerator','log_unknown_numerator_upper')) and
                      row['response']==old['population_response'],
                      'Retain every original population, weight, ADC numerator and old-noise binding without selecting a subset.')
            _,old_completion=read(row['old_completion']);_,numerator=read(row['numerator'])
            _,selected=read(row['new_selection'])
            W.require(all(old_completion[key]==row[key] for key in ('id','population_seed','noise_seed','sample','weight',
                          'population_roster','response','mean','numerator','selection')) and
                      selected.get('kind')=='gegi_population_union_noise_importance_selection_v1' and
                      selected['measurement_kind']=='gegi_quiet_start_population_union_adc_target_v1' and
                      selected['common_target']==numerator['common_target'] and
                      selected['common_target_sha256']==row['response_specific_common_target_sha256'] and
                      selected['source_sha256']==numerator['source_sha256'] and
                      selected['algorithm_source_sha256']=={'tools/gegi_population_selection_importance.py':
                          plan['source_sha256']['tools/gegi_population_selection_importance.py']} and
                      selected['selected_original_trigger_ids']==value['selected_original_trigger_ids'] and
                      selected['noise_seed']==row['new_noise_seed'] and
                      selected['declared_draws']==value['noise_draws_per_population'] and
                      selected['evaluated_draws']==row['new_noise_draws_evaluated'] and
                      selected['floor_mass']==value['floor_mass'] and selected['guide_scale']==value['guide_scale'],
                      'New weighted noise must use the same complete response and every original anchor on new declared streams.')
            weighted=selected['weighted_selection'];logw=row['log_importance_weight']
            known=weighted['log_known_estimate'];upper=weighted['log_unknown_upper_estimate']
            expected_upper=(logw if selected['status']=='unknown_complete_joint_factor' else
                            None if upper is None else logw+upper)
            W.require(row['log_weighted_selection']==(None if known is None else logw+known) and
                      row['log_unknown_selection_upper']==expected_upper,
                      'Selection uses the saved noise-weighted mean, never an unweighted K/M fraction.')
        return 'bound'
    if kind == POPULATION_IMPORTANCE_INTEGRAL:
        _,proposal=read(value['proposal']);_,execution=read(value['execution'])
        _,target=read(value['target_population']);_,observation=read(value['observation'])
        _,parents=read(target['parent_population']);ids=config['original_trigger_ids']
        quiet=value['electronic_initial_state'];measure=value['common_measure']
        W.require(config.get('source_model')==POPULATION_IMPORTANCE_MODEL and
                  proposal.get('kind')=='gegi_inventory_population_palm_proposal_v1' and
                  target.get('kind')=='gegi_initial_inventory_and_parent_population_model_v1' and
                  parents.get('kind')=='gegi_finite_parent_population_model_v1' and
                  execution.get('kind')=='gegi_predeclared_population_importance_integral_execution_v1' and
                  observation.get('kind')=='gegi_original_adc_union_observation_v1' and
                  observation['status']=='available_original_adc_union' and
                  value['status']=='numerically_unresolved_finite_importance_diagnostic' and
                  value['selected_original_trigger_ids']==proposal['selected_original_trigger_ids']==
                      target['selected_original_trigger_ids']==execution['selected_original_trigger_ids']==
                      observation['selected_original_trigger_ids']==ids and
                  execution['proposal']==value['proposal'] and
                  execution['target_population']==proposal['target_population']==value['target_population'] and
                  execution['observation']==proposal['observation']==value['observation'] and
                  execution['archive']==value['archive']==observation['archive'] and
                  execution['electronic_initial_state']==target['electronic_initial_state']==
                      observation['electronic_initial_state']==quiet and quiet['kind']=='quiet_zero_at_t0' and
                  _archive_identity(config,{'candidate_archive':value['archive']}),
                  'Bind the full original-ID joint population model, raw ADC archive, predeclared execution and independent quiet-clock state.')
        W.require(measure['kind']=='gegi_quiet_start_population_union_adc_target_v1' and
                  measure['observation']==observation and measure['electronic_initial_state']==quiet and
                  measure['physical_target_population']==value['target_population'] and
                  measure['observation_binding']==value['observation'] and
                  measure['population_operator']['clock']=='acquisition_absolute_ns' and
                  measure['population_operator']['full_shape']==observation['full_shape'] and
                  measure['population_operator']['absolute_sample_times_ns_sha256']==observation['absolute_sample_times_ns_sha256'] and
                  W.digest(measure)==value['common_measure_sha256'],
                  'Keep every original union sample, fixed per-window selector covariate and shared population ADC operator bound.')
        expected=[];points={}
        for family_kind,specs in (('new_parent',parents['sources']),('initial_inventory',target['inventories'])):
            for spec in specs:
                _,library=read(spec['library'])
                expected.append(dict(family_kind=family_kind,family_id=spec['id'],library=spec['library'],
                    source_id=library['source_contract']['id'],source_position_global_mm=library['source_position_global_mm'],
                    initial_mark_count=library['initial_parent_count'],specification=spec))
                if family_kind=='new_parent':points[str(spec['id'])]=library['source_position_global_mm']
                else:
                    W.require(spec['associated_cs_source_id'] in points and
                              points[spec['associated_cs_source_id']]==library['source_position_global_mm'],
                              'Initial Ba stock belongs to its declared Cs source point, not an extra independent source.')
        W.require(value['source_families']==expected and len(config['source_points'])==len(points) and
                  {str(row['id']):row['source_mm'] for row in config['source_points']}==points,
                  'Keep both original Cs/Co source points and their full libraries; do not replace them with an old Co-only configuration.')
        rows=value['rows'];specs=execution['rows']
        W.require(value['population_count']==execution['population_count']==len(rows)==len(specs) and
                  value['noise_draws_per_population']==execution['noise_draws_per_population'] and
                  [row['id'] for row in rows]==[row['id'] for row in specs],
                  'Preserve every independent population row and its separate inner-noise denominator.')
        for row,spec in zip(rows,specs,strict=True):
            W.require(all(row[key]==spec[key] for key in ('population_seed','noise_seed')) and
                      all(row[key]['ref']==spec[key+'_ref'] for key in ('weight','numerator','selection')),
                      'Keep all predeclared population/noise seeds and factor paths.')
            _,weight=read(row['weight']);_,num=read(row['numerator']);_,sel=read(row['selection'])
            contract=num['common_target'];summary=contract['population_response_summary']
            signature={key:copy.deepcopy(item) for key,item in contract.items() if key not in
                {'population_response','population_response_identity_sha256','population_response_summary','population_response_available'}}
            signature.update(population_operator={key:copy.deepcopy(summary[key]) for key in
                ('kind','clock','full_shape','absolute_sample_times_ns_sha256','native_response_identity')},
                physical_target_population=value['target_population'],observation_binding=value['observation'],
                factor_source_sha256=num['source_sha256'])
            W.require(weight.get('kind')=='gegi_marked_population_importance_v1_weight' and
                      weight['status']=='completed_unlabelled_palm_mixture_density_ratio' and
                      weight['proposal']==value['proposal'] and weight['target_population']==value['target_population'] and
                      weight['population_roster']==row['population_roster'] and
                      weight['log_importance_weight']==row['log_importance_weight'] and
                      num['kind']=='gegi_given_population_joint_adc_factor_v1_numerator' and
                      sel['kind']=='gegi_given_population_joint_adc_factor_v1_selection' and
                      num['measurement_kind']==sel['measurement_kind']==measure['kind'] and
                      num['selected_original_trigger_ids']==sel['selected_original_trigger_ids']==ids and
                      num['common_target']==sel['common_target'] and
                      num['common_target_sha256']==sel['common_target_sha256']==W.digest(contract)==row['response_specific_common_target_sha256'] and
                      contract['population_response']==row['population_response'] and signature==measure and
                      sel['noise_seed']==row['noise_seed'] and sel['declared_draws']==row['declared_noise_draws']==value['noise_draws_per_population'] and
                      sel['evaluated_draws']==row['evaluated_noise_draws'] and sel['selected_count']==row['selected_count'] and
                      sel['unknown_count']==row['unknown_count'],
                      'Numerator and selection must retain the same complete weighted population, ADC union and paired-noise evidence.')
            _bound(root,row['population_roster']);_bound(root,row['population_response'])
        return 'bound'
    if kind == PARENT_ARRIVAL_ANCHOR:
        source_path,source=read(value['source_result']);_,certificate=read(value['anchor_ownership'])
        W.require(source.get('kind')==PARENT_ARRIVAL_RESULT and
                  _identity(root,config,source,source_path,read)=='bound' and
                  value['original_result']==value['source_result'] and value['point_and_error_unchanged'] is True and
                  certificate.get('kind')=='gegi_saved_arrival_anchor_ownership_certificates_v1' and
                  certificate['result']==value['source_result'] and certificate['plan']==source['plan'] and
                  certificate['archive']==source['archive'] and
                  certificate['original_trigger_id']==source['original_trigger_id'] and
                  certificate['selected_original_trigger_ids']==source['selected_original_trigger_ids'],
                  'Bind this saved selection-bound refinement to its original arrival target and exact ownership certificates.')
        declaration=value['derivation_declaration']
        W.require(declaration.get('kind')==PARENT_ARRIVAL_ANCHOR+'_declaration' and
                  declaration['source_result']==value['source_result'] and declaration['anchor_ownership']==value['anchor_ownership'],
                  'Keep the embedded saved derivation declaration bound to its source result and certificates.')
        W.require(all(value[key]==source[key] for key in ('plan','draw_plan','fixed_plan','library','archive',
                  'original_trigger_id','selected_original_trigger_ids','uncovered_original_trigger_ids','source_mm',
                  'common_target','common_target_sha256','measurement_kind','arrival_prior','conditioning_frame_definition',
                  'initial_parent_count','zero_reuse','numerical_error','source_sha256')) and
                  value['summary']['numerator']==source['summary']['numerator'] and
                  value['summary']['selection']['log_known_weighted_sum']==source['summary']['selection']['log_known_weighted_sum'] and
                  value['summary']['conditional_diagnostic']['log_conditional_estimate']==
                      source['summary']['conditional_diagnostic']['log_conditional_estimate'],
                  'Refining selection unknown bounds cannot change the original known ratio, paired MCSE, source law or observation.')
        W.require(len(value['rows'])==len(source['rows'])==len(certificate['rows']),
                  'Preserve every original arrival row and noise denominator in the derived result.')
        for row,original,proof in zip(value['rows'],source['rows'],certificate['rows'],strict=True):
            refinement=row['anchor_refinement']
            W.require(row['row_id']==original['row_id']==proof['row_id'] and row['selection']==original['selection']==proof['selection'] and
                      all(row[key]==item for key,item in original.items()) and
                      refinement['original_unknown_count']==proof['original_unknown_count'] and
                      refinement['proved_not_anchor_count']==proof['proved_not_anchor_count'] and
                      refinement['remaining_unknown_count']==proof['remaining_unknown_count'],
                      'Keep original saved factors and only the explicitly certified unknown-to-not-anchor exclusions.')
        if value.get('declaration'):
            _,declaration=read(value['declaration'])
            W.require(declaration.get('kind')==PARENT_ARRIVAL_ANCHOR+'_declaration' and
                      declaration['source_result']==value['source_result'] and
                      declaration['anchor_ownership']==value['anchor_ownership'],
                      'Keep the explicitly saved arrival refinement declaration bound.')
        return 'bound'
    if kind == PARENT_SOURCE_MIXTURE:
        _,declaration=read(value['declaration']);ids=config['original_trigger_ids']
        W.require(declaration.get('kind')==PARENT_SOURCE_MIXTURE+'_declaration' and
                  declaration.get('weight_measure')==value.get('weight_measure')==
                      'explicit_relative_initial_parent_prior_weights_before_pre_codes' and
                  declaration['selected_original_trigger_ids']==value['selected_original_trigger_ids']==ids and
                  ('acquisition' not in declaration or declaration['acquisition']==config['acquisition']) and
                  ('source_points' not in declaration or declaration['source_points']==config['source_points']),
                  'Keep the full original-ID group and initial-parent priors before pre-code evidence.')
        specs=declaration['components'];indexed={row['id']:row for row in specs}
        W.require(len(indexed)==len(specs)>=2 and len(value['components'])==len(specs) and all(
                  all(component.get(key)==spec.get(key) for key in ('id','initial_parent_weight','results','status','reason'))
                  for spec,component in zip(specs,value['components'],strict=True)) and
                  [event['original_trigger_id'] for event in value['events']]==ids,
                  'Preserve every explicitly declared source component, positive parent prior and original event slot.')
        found=False
        if declaration.get('acquisition'):
            found=_archive_identity(config,{'acquisition':declaration['acquisition']['report'],
                'candidate_archive':declaration['acquisition']['candidate_archive']})
        laws={}
        for event in value['events']:
            tid=event['original_trigger_id']
            W.require([row['id'] for row in event['components']]==[row['id'] for row in specs],
                      'Every event must retain the same complete declared source-component order.')
            for row in event['components']:
                spec=indexed[row['id']];expected=spec.get('results',{}).get(str(tid))
                W.require(row['initial_parent_weight']==spec['initial_parent_weight'], 'An event changed its declared parent prior.')
                if row['status']!='bound_saved_parent_result':
                    W.require(row['status'] in ('unsupported','missing','unsupported_or_unavailable_input') and
                              (row['status']!='missing' or expected is None) and
                              (row['status']!='unsupported' or spec.get('status')=='unsupported') and
                              (row.get('result') is None or row['result']==expected),
                              'Unsupported or missing component evidence must remain explicit, without an invented factor.')
                    continue
                W.require(row['result']==expected, 'A source component changed its declared per-original-ID result binding.')
                original_path,original=read(expected)
                W.require(original.get('kind')==PARENT_HISTORY and _identity(root,config,original,original_path,read)=='bound' and
                          original['original_trigger_id']==tid and row['plan']==original['plan'] and
                          row['library']==original['library'] and row['source_mm']==original['source_mm'] and
                          row['onset_measure']==original['onset_measure'] and row['complete_component_target']==original['common_target'] and
                          row['physical_source']==original['common_target']['physical_source'] and row['summary']==original['summary'],
                          'The source mixture must retain its authenticated complete-parent target and saved known/unknown terms.')
                if spec.get('source_study'):
                    _,source_study=read(spec['source_study'])
                    W.require(source_study['acquisition']==config['acquisition'] and
                              source_study['acquisition']['selected_original_trigger_ids']==ids and
                              (any(all(item.get(key)==expected[key] for key in ('ref','sha256'))
                                   for item in source_study.get('artifacts',[])) or
                               any(item.get('kind')=='parent_history_diagnostic' and item.get('output_ref')==expected['ref'] and
                                   item.get('inputs',{}).get('plan')==original['plan'] for item in source_study.get('stages',[]))),
                              'A selected source component changed its registered parent study or declared result slot.')
                if spec.get('library'):
                    _,library=read(row['library'])
                    W.require(spec['library']==row['library'] and spec.get('source_mm')==row['source_mm'] and
                              spec.get('onset_measure')==row['onset_measure'] and
                              spec.get('physical_library_sha256')==library['provenance']['transport_inputs']['truth.lh5']['sha256'],
                              'Keep each selected physical library, source position and fixed onset unchanged.')
                law=(row['library'],row['source_mm'],row['onset_measure'])
                W.require(row['id'] not in laws or laws[row['id']]==law,
                          'One source component cannot change its library, position or fixed onset across original IDs.')
                laws[row['id']]=law;found=True
        return 'bound' if found else 'unbound'
    if kind in (PARENT_ARRIVAL_DRAWS,PARENT_ARRIVAL_RESULT):
        _,plan=read(value['plan']);_,reference=read(plan['fixed_plan']);_,library=read(plan['library'])
        ids=config['original_trigger_ids'];target=plan['common_target'];physical=target['physical_source']
        expected=copy.deepcopy(reference['common_target'])
        expected['kind']=PARENT_ARRIVAL_MEASUREMENT;expected['onset_measure']=plan['arrival_prior']
        W.require(plan.get('kind')==PARENT_ARRIVAL and plan['measurement_kind']==PARENT_ARRIVAL_MEASUREMENT and
                  reference.get('kind')=='gegi_finite_parent_history_evaluation_v1' and
                  plan['selected_original_trigger_ids']==reference['selected_original_trigger_ids']==ids and
                  plan['original_trigger_id']==reference['original_trigger_id'] in ids and
                  plan['library']==reference['library']==physical['library'] and
                  plan['archive']==reference['archive']==target['observation']['archive'] and
                  target==expected and W.digest(target)==plan['common_target_sha256'] and
                  plan['conditioning_frame_definition']==reference['common_target']['conditioning_frame_definition'],
                  'Keep the arrival prior separate from the unchanged original ADC, pre frames and complete-parent source law.')
        W.require(library.get('kind')=='gegi_declared_forward_parent_history_library_v1' and
                  library['source_contract']['position_global_mm']==plan['source_mm']==reference['source_mm'] and
                  plan['source_mm'] in [row['source_mm'] for row in config['source_points']] and
                  physical['source_contract']==library['source_contract'] and
                  physical['initial_parent_count']==library['initial_parent_count']==plan['initial_parent_count'] and
                  physical['model_contract']==library['model_contract'] and
                  physical['coordinate_transform']==library['coordinate_transform'] and
                  _archive_identity(config,{'candidate_archive':plan['archive']}),
                  'The arrival target must retain its complete independent source library and selected observation archive.')
        draw=value
        if kind==PARENT_ARRIVAL_RESULT:
            _,draw=read(value['draw_plan'])
            W.require(value['measurement_kind']==PARENT_ARRIVAL_MEASUREMENT and
                      value['selected_original_trigger_ids']==ids and value['original_trigger_id']==plan['original_trigger_id'] and
                      value['uncovered_original_trigger_ids']==[tid for tid in ids if tid!=value['original_trigger_id']] and
                      all(value[key]==plan[key] for key in ('fixed_plan','library','archive','source_mm','common_target',
                          'common_target_sha256','arrival_prior','conditioning_frame_definition','initial_parent_count','zero_reuse')) and
                      [row['row_id'] for row in value['rows']]==[row['row_id'] for row in draw['rows']],
                      'Keep every saved parent-arrival row, explicit zero reuse and uncovered original ID in the result.')
        W.require(draw.get('kind')==PARENT_ARRIVAL_DRAWS and draw['plan']==value['plan'] and
                  draw['arrival_prior']==plan['arrival_prior'] and
                  len(draw['proposal_models'])==len(draw['onset_draw_bindings'])==len(plan['nonzero_parent_ids']) and
                  [(row['parent_id'],row['onset_draw_ordinal']) for row in draw['rows'] if not row['zero_time_integral']]==
                      [(pid,ordinal) for pid in plan['nonzero_parent_ids'] for ordinal in range(plan['onset_samples_per_parent'])] and
                  sum(row['zero_time_integral'] for row in draw['rows'])==int(plan['zero_aggregate']['count']>0),
                  'Retain all original nonzero parents and their declared fixed-count onset draws, plus the positive-mass zero aggregate.')
        return 'bound'
    if kind == PARENT_HISTORY:
        _, plan = read(value['plan'])
        _, library = read(value['library'])
        ids = config['original_trigger_ids']
        target = value['common_target']
        observation = target['observation']
        physical = target['physical_source']
        W.require(plan.get('kind') == 'gegi_finite_parent_history_evaluation_v1' and
                  plan['measurement_kind'] == value['measurement_kind'] == PARENT_MEASUREMENT and
                  plan['selected_original_trigger_ids'] == value['selected_original_trigger_ids'] == ids and
                  plan['original_trigger_id'] == value['original_trigger_id'] in ids and
                  plan['library'] == value['library'] == physical['library'] and
                  plan['archive'] == value['archive'] == observation['archive'] and
                  plan['common_target'] == target and
                  W.digest(target) == value['common_target_sha256'],
                  'Keep the complete parent-library target, original IDs, observation and fixed onset bound.')
        W.require(library.get('kind') == 'gegi_declared_forward_parent_history_library_v1' and
                  library['source_contract']['position_global_mm'] == plan['source_mm'] == value['source_mm'] and
                  value['source_mm'] in [row['source_mm'] for row in config['source_points']] and
                  physical['source_contract'] == library['source_contract'] and
                  physical['initial_parent_count'] == library['initial_parent_count'] and
                  physical['model_contract'] == library['model_contract'] and
                  physical['coordinate_transform'] == library['coordinate_transform'],
                  'The finite parent model must retain its complete independent source library and original position.')
        W.require(_archive_identity(config, {'candidate_archive':value['archive']}),
                  'The complete parent result must bind the selected original observation archive.')
        W.require(value['uncovered_original_trigger_ids'] == [tid for tid in ids if tid != value['original_trigger_id']] and
                  [row['atom_id'] for row in value['rows']] == [row['atom_id'] for row in plan['atoms']],
                  'Keep every declared parent atom, positive-mass zero aggregate and unmodeled original ID.')
        return 'bound'
    if kind == FINITE_BACKGROUND_MIXTURE:
        _, declaration = read(value['declaration'])
        ids = config['original_trigger_ids']
        W.require(declaration.get('kind') == 'gegi_finite_background_history_mixture_declaration_v1' and
                  declaration.get('weight_measure') == value.get('weight_measure') ==
                      'explicit_relative_background_prior_weights_before_pre_codes' and
                  declaration['selected_original_trigger_ids'] == value['selected_original_trigger_ids'] == ids and
                  ('acquisition' not in declaration or declaration['acquisition'] == config['acquisition']) and
                  ('source_points' not in declaration or declaration['source_points'] == config['source_points']),
                  'The finite background library must retain its complete selected group and explicit priors before pre-code evidence.')
        if declaration.get('source_study'):
            _, source = read(declaration['source_study'])
            W.require(source.get('acquisition') == config['acquisition'] and source.get('source_points') == config['source_points'],
                      'The background library changed its explicitly bound source study.')
        specs = declaration['components']
        W.require(len(specs) == len(value['components']) and all(
                  all(component.get(key) == spec[key] for key in ('id','prior_weight','input_kind','result'))
                  for spec,component in zip(specs,value['components'],strict=True)),
                  'Preserve every explicitly declared background case, prior and input kind.')
        found = False
        if declaration.get('acquisition'):
            found = _archive_identity(config, {'acquisition':declaration['acquisition']['report'],
                'candidate_archive':declaration['acquisition']['candidate_archive']})
        common = value['common_measure']
        original_id = value['original_trigger_id']
        W.require(original_id is None or original_id in ids, 'The finite background result uses an unselected original ID.')
        W.require(value['uncovered_original_trigger_ids'] == [tid for tid in ids if tid != original_id],
                  'Retain all original IDs not covered by this single-case background library.')
        if common is not None:
            W.require(common['original_trigger_id'] == original_id and
                      common['source_position_mm'] in [row['source_mm'] for row in config['source_points']] and
                      _archive_identity(config, {'candidate_archive':common['archive']}),
                      'The background library changed its original archive or declared source position.')
        issues = {row['component_id'] for row in value['unavailable_components_or_identity']}
        for spec,component in zip(specs,value['components'],strict=True):
            if 'complete_component_target' not in component:
                W.require(component['status'] == 'unavailable_component_evidence' and component['id'] in issues,
                          'Absent background evidence must remain explicitly unavailable.')
                continue
            case_path,case = read(spec['result']);target = component['complete_component_target']
            W.require(case['common_target'] == target and W.digest(target) == case['common_target_sha256'] and
                      _target_identity(config,target), 'A background component changed its bound original ADC/source target.')
            if spec['input_kind'] == 'known_history_pair':
                W.require(case.get('kind') == KNOWN_HISTORY_PAIR and _identity(root,config,case,case_path,read) == 'bound' and
                          component['background_identity']['same_declared_background_contract'] == case['same_declared_background_contract'],
                          'Keep the known-history case on its same new numerator/selection/background target.')
                state = target['conditional_state_measure']
                flat = state['same_declared_background_contract']['residual_state_measure']
                W.require(flat == 'Flat Lebesgue measure on the two residual homogeneous pole coefficients in first-two-pre-time coordinates; the known history is a fixed offset and is not included again in those coefficients.',
                          'The finite background library needs the explicit common flat residual state measure.')
            else:
                W.require(spec['input_kind'] == 'legacy_zero_external_current_two_pole' and case.get('kind') == NORMALIZATION,
                          'Use only the explicitly declared supported legacy zero-external-current adapter.')
                state = target['conditional_state_measure']
                W.require(state['amplitude_measure'] == 'Flat Lebesgue measure on both homogeneous pole amplitudes; the same measure in numerator and denominator.',
                          'The legacy case must preserve its explicit flat two-pole measure.')
            found = True
            normalized = physical_target_signature(target)
            normalized.pop('conditional_state_measure')
            normalized['measurement_contract'].pop('kind');normalized['measurement_contract'].pop('rule')
            normalized['finite_response_operator'].pop('kind')
            normalized['finite_response_operator']['sources'].pop('tools/gegi_known_history_context.py',None)
            normalized['physical_and_adc_producers'].pop('tools/gegi_known_history_context.py',None)
            same = common is not None and normalized == common['source_target'] and all(
                state[key] == common['state_coordinate_contract'][key] for key in
                ('pre_signal_indices','pre_signal_times_ns','pre_mean_coordinate_indices','pre_mean_coordinate_times_ns',
                 'pole_taus_ns','noise_sigma_V','lsb_V','onset_support_ns'))
            W.require(same or component['id'] in issues,
                      'Different ADC/source/flat-coordinate targets must remain an explicitly unavailable background mixture.')
            evidence = component['pre_evidence']
            if evidence['status'] == 'available_saved_pre_evidence':
                _, score = read(evidence['source_score'])
                row = score['rows'][evidence['source_ordinal']]
                contacts = row['response']['per_contact']
                W.require(any(batch['score'] == evidence['source_score'] and batch['plan'] == evidence['source_plan']
                          for batch in component['lane_bindings']['numerator']) and
                          row['history_id'] == evidence['source_history_id'] and
                          row['response']['conditioning'] == target['conditional_state_measure'] and
                          [item['contact_id'] for item in contacts] == list(range(1,35)) and
                          [item['pre_signal_integral'] for item in contacts] == evidence['contact_integrals'] and
                          [item['pre_signal_integral']['log_probability'] for item in contacts] == evidence['contact_log_integrals'],
                          'Preserve the directly saved all34-contact pre-code evidence without recomputing it.')
            else:
                W.require(evidence['status'] == 'unknown_pre_evidence' and
                          component['conditional_library_weight_after_pre'] is None and
                          component['conditional_library_log_weight_after_pre'] is None,
                          'Unknown pre evidence cannot receive a fabricated zero or finite posterior library weight.')
        return 'bound' if found else 'unbound'
    if kind == KNOWN_HISTORY_PAIR:
        _, plan = read(value['plan'])
        target = value['common_target']; contract = value['same_declared_background_contract']
        W.require(plan.get('kind') == KNOWN_HISTORY_EVALUATION and
                  plan['measurement_kind'] == value['measurement_kind'] == KNOWN_HISTORY_MEASUREMENT and
                  plan['common_target'] == target and W.digest(target) ==
                      plan['common_target_sha256'] == value['common_target_sha256'] and
                  plan['original_trigger_id'] == value['original_trigger_id'] == target['original_trigger_id'] and
                  plan['selection_event'] == value['selection_event'] and
                  plan['same_declared_background_contract'] == contract ==
                      target['conditional_state_measure']['same_declared_background_contract'] and
                  plan['conditional_state_measure'] == target['conditional_state_measure'],
                  'The new known-history numerator and selector must retain the exact same physical/ADC/background target.')
        W.require(_archive_identity(config, {'candidate_archive':plan['archive']}) and
                  _target_identity(config, target),
                  'The known-history single-case diagnostic changed its original archive, selected ID or source point.')
        identity = plan['known_history_identity']
        W.require(contract['kind'] == 'gegi_same_declared_known_background_contract_v1' and
                  contract['measurement_kind'] == KNOWN_HISTORY_MEASUREMENT and
                  contract['known_history'] == identity and identity['declaration'] == plan['known_history_declaration'] and
                  identity['clock'] == 'acquisition_absolute_ns' and identity['role'] == 'fixed_external_history_excludes_trial' and
                  identity['trigger_time_ns'] == plan['trigger_time_ns'] == target['observation']['bindings']['trigger_time_ns'] and
                  identity['sample_times_from_trigger_ns_sha256'] == plan['conditional_state_measure']['sample_times_ns_sha256'] and
                  identity['full_shape'] == target['measurement_contract']['full_shape'] and
                  identity['native_response_identity'] == target['native_response_identity'] and
                  identity['channels'] == target['native_channels'] and
                  plan['known_history_status'] == value['known_history_status'] == identity['status'],
                  'The fixed known history changed its original native identity, absolute clock or observation window.')
        _, history = read(plan['known_history_declaration'])
        W.require(history.get('kind') == 'gegi_declared_known_native_history_v1' and
                  history['clock'] == identity['clock'] and history['role'] == identity['role'] and
                  len(history['components']) == len(identity['components']) and all(
                  all(saved.get(key) == field for key,field in original.items())
                  for original,saved in zip(history['components'],identity['components'],strict=True)),
                  'Preserve each explicitly declared original native group and absolute onset of the fixed history.')
        W.require(plan['old_scores_reused'] is False and plan['old_selection_or_noise_reused'] is False and
                  value['old_scores_or_normalization_reused'] is False and
                  value['numerical_independence'] == plan['numerical_independence'],
                  'The changed known-history target must retain its new numerator/selection evidence and stream declaration.')
        for lane in ('numerator','selection'):
            _, result = read(value[lane])
            W.require(result.get('kind') == KNOWN_HISTORY_EVALUATION+'_'+lane and
                      result['measurement_kind'] == KNOWN_HISTORY_MEASUREMENT and
                      result['bindings'] == {'plan':value['plan'],'lane':lane,'measurement_kind':KNOWN_HISTORY_MEASUREMENT} and
                      result['same_declared_background_contract'] == contract and
                      len(result['rows']) == plan['lanes'][lane]['physical_histories'] and
                      all(row['ordinal'] == ordinal for ordinal,row in enumerate(result['rows'])) and
                      sum(result['summary']['status_counts'].values()) == len(result['rows']),
                      'The known-history diagnostic must bind both new lanes with all original row denominators.')
            if lane == 'selection':
                W.require(result['selection_event'] == value['selection_event'] and result['old_noise_reused'] is False,
                          'The new selector must retain its original fixed anchor and newly drawn noise.')
            for row in result['rows']:
                if row.get('response') is not None:
                    W.require(row['response']['same_declared_background_contract'] == contract,
                              'A new lane response changed the common known-history conditioning contract.')
        return 'bound'
    if kind == FRACTION_PROFILE:
        _, declaration = read(value['declaration']);ids = config['original_trigger_ids']
        W.require(declaration.get('kind')=='gegi_two_source_photon_fraction_profile_declaration_v1' and
                  declaration.get('model_kind')==value.get('model_kind')==INDEPENDENT_MODEL and
                  ('acquisition' not in declaration or declaration['acquisition']==config['acquisition']) and
                  ('source_points' not in declaration or declaration['source_points']==config['source_points']) and
                  ('selected_original_trigger_ids' not in declaration or declaration['selected_original_trigger_ids']==ids) and
                  value.get('selected_original_trigger_ids')==ids and
                  all(declaration.get(key)==value.get(key) for key in
                      ('component_ids','photon_fraction_grid','independent_event_likelihood')),
                  'The fraction grid must retain its declared model, ordered components and full original-ID group.')
        joint_path,joint=read(declaration['independent_event_likelihood'])
        if declaration.get('source_study'):
            _,original=read(declaration['source_study'])
            W.require(original.get('acquisition')==config['acquisition'] and original.get('source_points')==config['source_points'] and
                      any(all(row.get(key)==declaration['independent_event_likelihood'][key] for key in ('ref','sha256'))
                          for row in original.get('artifacts',[])),
                      'The fraction profile changed its explicitly bound source-study input.')
        W.require(joint.get('kind')==INDEPENDENT_EVENTS and
                  _identity(root,config,joint,joint_path,read)=='bound' and
                  all(value.get(key)==joint.get(key) for key in ('selected_original_trigger_ids','per_event_mixture','observation_partition')),
                  'The fraction profile must retain its authenticated original independent-event model and ADC observations.')
        _,mixture=read(value['per_event_mixture']);components={row['id']:row for row in mixture['components']}
        order=value['component_ids'];grid=value['photon_fraction_grid']
        W.require(len(order)==2 and len(set(order))==2 and set(order)==set(components) and
                  value['components']==[components[key] for key in order] and
                  grid and grid[0]==0 and grid[-1]==1 and all(a<b for a,b in zip(grid,grid[1:])) and
                  value['fraction_definition']['first_component']==order[0] and value['fraction_definition']['second_component']==order[1],
                  'The profile changed an original component, exact endpoint or explicit grid order.')
        W.require(value['full_profile']['original_trigger_ids']==ids and
                  value['modeled_subset_profile']['original_trigger_ids']==joint['modeled_subset']['original_trigger_ids'] and
                  value['modeled_subset_profile']['excluded_original_trigger_ids']==
                      [tid for tid in ids if tid not in joint['modeled_subset']['original_trigger_ids']],
                  'The modeled subset must remain separate from the complete selected group, including unavailable factors.')
        for profile in (value['full_profile'],value['modeled_subset_profile']):
            W.require([row['fraction_first_component'] for row in profile['curve']]==grid and
                      all(row['original_trigger_ids']==profile['original_trigger_ids'] for row in profile['curve']),
                      'Every grid point must retain the same declared original-ID group.')
        return 'bound'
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


def _summary(value, declaration=None, observation_partition=None, per_event_mixture=None, known_history_inputs=None, arrival_inputs=None, refinement_source=None, projected_plan=None, chain_prepared=None, chain_fit=None, chain_proposal=None, chain_integral=None, chain_initialization=None, chain_fit_session=None):
    kind = value.get('kind')
    result = _pick(value, ('kind', 'status', 'scope', 'original_trigger_id', 'source_mm', 'units'))
    if kind == PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION:
        plan,model,source,basis,packet=chain_proposal
        result.update(_pick(value,('plan','declaration','model','model_status','model_reason','source_model','source_preparation',
            'site_basis_complete','full_context_prepared','position_time_samples','proposal_samples','proposal_source_kind',
            'stratum','target_family','original_trigger_id','onset_prior','seed','joint_energy_seed','original_position_time_seed',
            'original_stratum_denominator','declared_draw_count','retained_sample_count','records','position_time_source_packet',
            'random_stream_exclusion','measure_contract','execution_counts_this_activation','completed_scientific_steps',
            'saved_phase_elapsed_seconds','input_bindings','source_sha256','new_native','new_adc_scores','new_noise',
            'new_position_time_draws','source_posterior_computed','scope')))
        result.update(_pick(plan,('configuration','observation_identity','prepare_status')))
        result['position_time_model']=_pick(model,('kind','status','source_kind','source_model','dimension','source_dimension',
            'parameter_order','parameter_units','retained_source_indices','removed_coordinate','guidance_only','target_model_eligible',
            'old_model_rebuilt','mixture_mass_rule','future_joint_rule'))
        result['position_time_components']=[_pick(row,('component_index','model','alpha','logalpha','numerical_weight',
            'status','family','source_kind','marginalization_rule','reason')) for row in model.get('components',[])]
        result['target_status_counts']=dict(Counter(row['target_status'] for row in value['records']))
        result['weight_status_counts']=dict(Counter(row['weight_status'] for row in value['records']))
        result['native_status_counts']=dict(Counter(row['native_status'] for row in value['records']))
        result.update(source_mm=copy.deepcopy(value['target_family']['source_mm']),
            basis_provenance=_pick(basis,('plan','preparation_result','native_store','native_request','native_ready',
                'native_response_identity','native_channels','linearity_contract')),
            execution_status='completed_saved_native_energy_joint_preparation',
            scientific_status='numerically_unresolved_numerical_proposal_only',
            analysis_scope='one_declared_complete_atom_joint_energy_preparation_no_adc_factor_or_source_likelihood',
            comparison_reuse_design='Same original position/time coordinates; new joint atom/energy draws are not an independent repeat of the spatial experiment.',
            counter_scope='Actual preparation stages are in completed_scientific_steps and execution_counts_this_activation; zero native/ADC/noise counters do not mean zero model/sampling/target work.')
    elif kind == PHOTON_CHAIN_NATIVE_ENERGY:
        plan,joint,basis,prepared,_=chain_integral
        result.update(_pick(value,('plan','result','preparation_result','source_preparation','site_basis_complete','original_trigger_id',
            'original_stratum_denominator','evaluated_sample_count','execution_counts_this_activation','completed_scientific_steps',
            'saved_phase_elapsed_seconds','new_native','new_transport','new_target_evaluations','new_guide_fits','new_joint_draws',
            'preparation_science_reexecuted','source_posterior_computed','phase_helpers','completion_activation_counts',
            'reused_saved_integral_result','execution_count_scope')))
        result.update(_pick(joint,('status','scientific_status','model','proposal_samples','target_family','stratum','seed',
            'joint_energy_seed','original_position_time_seed','position_time_samples','source_model','full_context_prepared',
            'onset_prior','measure_contract','proposal_density_measure','selection_design','retained_sample_count','rows',
            'numerator','selection','conditional_diagnostic','numerical_error','noise_draws_evaluated_in_evidence',
            'source_sha256','execution_elapsed_seconds_this_activation','estimator','scope','reason')))
        result.update(_pick(plan,('declaration','configuration','preparation_status','observation_identity','observation',
            'input_bindings','phase_helpers')))
        saved=value['completed_scientific_steps']
        result.update(new_adc_scores=saved['conditional_factor_calls'],new_noise=saved['noise_draws'],
            new_selector_evaluations=saved['selector_evaluations'],basis_compositions=saved['basis_compositions'],
            preparation_completed_scientific_steps=copy.deepcopy(prepared.get('completed_scientific_steps')),
            preparation_saved_phase_elapsed_seconds=copy.deepcopy(prepared.get('saved_phase_elapsed_seconds')),
            pure_core_arithmetic_counters=_pick(joint,('new_native','new_noise','new_adc_scores')),
            source_mm=copy.deepcopy(prepared['target_family']['source_mm']),
            basis_provenance=_pick(basis,('plan','preparation_result','native_store','native_request','native_ready',
                'native_response_identity','native_channels','linearity_contract')),
            execution_status='completed_saved_native_energy_joint_execution',
            analysis_scope='one_declared_complete_atom_joint_terminal_energy_conditional_diagnostic',
            comparison_reuse_design='Same original position/time coordinates; new conditional atom/energy and score noise do not create independent spatial repeats.',
            counter_scope='Whole scoring-job counts come from completed_scientific_steps; preparation counts and pure-core arithmetic-only counters remain separate.')
    elif kind == PHOTON_CHAIN_ATOM_MARGINAL:
        plan,joint,basis,prepared,_=chain_integral
        result.update(_pick(value,('plan','preparation_result','site_basis_complete','result','original_trigger_id',
            'original_stratum_denominator','completed_atom_records','atom_noise_policy','execution_counts_this_activation',
            'new_native','new_transport','source_posterior_computed','scope')))
        result.update(_pick(joint,('status','scientific_status','target_family','atom_measure','onset_prior','selection_design',
            'retained_sample_count','original_roster_atom_count','unknown_sample_ids','numerator','selection',
            'conditional_diagnostic','numerical_error','estimator','arithmetic_helpers','completed_scientific_steps',
            'saved_phase_elapsed_seconds','scope')))
        result.update(_pick(plan,('declaration','configuration','observation_identity','observation','retained_continuous_slots',
            'declared_atom_records','noise_seed_rule','input_bindings','source_sha256')))
        result['rows']=[_pick(row,('sample_index','sample_id','seed','source_record','roster_binding','roster_sha256',
            'roster_status','roster_complete','original_atom_count','known_zero_atom_count','unknown_atom_indices','status',
            'log_joint_numerator_term','log_joint_selection_term','log_unknown_numerator_upper_term','log_unknown_selection_upper_term',
            'numerator_unknown','selection_unknown','numerator_unknown_bound_unavailable','selection_unknown_bound_unavailable','unknown_reasons'))
            for row in joint['rows']]
        result.update(source_mm=copy.deepcopy(joint['target_family']['source_mm']),full_atom_ledger_result=copy.deepcopy(value['result']),
            atom_record_kind=PHOTON_CHAIN_ATOM_MARGINAL_EXECUTION+'_atom_record',
            basis_provenance=_pick(basis,('plan','native_store','native_request','native_ready','native_response_identity','native_channels','linearity_contract')),
            evidence_read_scope='Authenticated saved summary and per-slot atom bindings; no per-atom science is re-executed.',
            comparison_reuse_design='Same saved continuous coordinate draws; atom enumeration adds no independent outer samples.',
            execution_status='completed_saved_complete_atom_marginal_execution',
            analysis_scope='one_declared_atom_marginal_family_outer_continuous_N_only')
    elif kind == PHOTON_CHAIN_FIT_SESSION:
        plan,document,cases=chain_fit_session
        result.update(_pick(document,('scientific_status','case_plans','case_count','native_worker_loads_this_call',
            'native_load_seconds_this_call','new_native_groups_this_call','elapsed_seconds_this_call',
            'new_transport','new_noise','new_exact_adc_scores','scope')))
        result.update(_pick(plan,('declaration','native_signature','source_sha256','case_order_rule','cache_rule','store_rule')))
        result.update(plan=copy.deepcopy(value['plan']),result=copy.deepcopy(value['result']),cases=cases,
            execution_status='completed_saved_serial_shared_native_fit_session',
            analysis_scope='independent_fixed_chain_numerical_fits_shared_native_worker_only')
    elif kind == PHOTON_CHAIN_INITIALIZATION:
        plan,document,events=chain_initialization
        result.update(_pick(document,('scientific_status','selected_original_trigger_ids','site_counts','config',
            'candidate_acquisition','candidate_archive','center_calibration','clock_contract','center_projection_scope',
            'completed_hypotheses','topology_selection_performed','site_count_inferred','native_started',
            'new_native','new_noise','new_scores','scope')))
        result.update(_pick(plan,('declaration','configuration','center_calibration_identity','input_bindings',
            'source_sha256','runtime','units','direct_grid_used')))
        result.update(plan=copy.deepcopy(value['plan']),result=copy.deepcopy(value['result']),events=events,
            execution_status='completed_saved_measured_center_initialization',
            analysis_scope='declared_finite_N_center_initialization_only_full_original_adc_bound')
    elif kind == PHOTON_CHAIN_INTEGRAL:
        plan,joint,native,prepared,guide=chain_integral
        result.update(_pick(value,('plan','preparation_result','original_trigger_id','declared_draw_count',
            'evaluated_sample_count','result','artifacts','execution_counts_this_score_activation',
            'noise_draws_in_saved_evidence','source_posterior_computed')))
        result.update(_pick(joint,('status','scientific_status','fit_complete','saved_case_complete','proposal_source_kind','model','proposal_samples','stratum',
            'onset_prior','measure_contract','seed','original_stratum_denominator','selection_design','retained_sample_count',
            'rows','numerator','selection','conditional_diagnostic','numerical_error','model_status','model_reason','reason',
            'evaluation_bindings','source_sha256','noise_draws_evaluated_in_evidence','estimator','scope')))
        result.update(_pick(joint,('target_family','atom_measure','proposal_seed','atom_seed','atom_uniforms',
            'continuous_proposal_samples','saved_continuous_samples','continuous_proposal_model_semantic_sha256',
            'continuous_sampling_mode','reference_target_model','guidance_reference','mixture_model')))
        result.update(_pick(plan,('declaration','configuration','observation_identity','observation',
            'native_request','original_native_request','native_response_identity','native_channels',
            'coordinate_evidence','input_bindings','preparation_status','unavailable_reason')))
        if joint['stratum'] is not None:result['source_mm']=copy.deepcopy(joint['stratum']['source_mm'])
        result.update(proposal_source_kind=joint.get('proposal_source_kind') or 'chain_fit_complete',
            execution_plan=value['plan'],preparation_plan=joint['plan'],preparation_declaration=joint['declaration'],
            prepared_original_trigger_id=joint['original_trigger_id'],execution_scope=plan['scope'],
            native_collection=None if native is None else _pick(native,('status','native_store','native_ready','records',
                'native_started','newly_executed_native_groups','new_field_solve','load_seconds','elapsed_seconds')),
            execution_status='completed_saved_fixed_stratum_joint_integral_execution',
            analysis_scope='one_fixed_stratum_joint_adc_selection_diagnostic_only')
        if joint['kind']==PHOTON_CHAIN_ATOM_INTEGRAL_RESULT:
            result.update(_pick(prepared,('atom_guidance','atom_guidance_model_status','saved_atom_preparation',
                'roster_source_preparation','atom_uniform_source_plan','atom_uniforms_regenerated','saved_rosters_reused_count',
                'old_selected_atoms_or_targets_reused')))
            if guide is not None:result['atom_guidance_model']=_atom_guidance_summary(guide)
            result.update(preparation_kind=PHOTON_CHAIN_ATOM_PREPARATION,
                execution_status='completed_saved_complete_atom_joint_integral_execution',
                analysis_scope='one_declared_complete_current_original_atom_family_joint_adc_selection_diagnostic_only')
    elif kind == PHOTON_CHAIN_ATOM_PREPARATION:
        plan,model,physical,guide=chain_proposal
        result.update(_pick(value,('plan','declaration','model','model_status','model_reason','mixture_model',
            'reference_target_model','guidance_reference','proposal_source_kind','target_family','stratum','atom_measure',
            'original_trigger_id','proposal_samples','continuous_proposal_samples','atom_uniforms','saved_continuous_samples',
            'continuous_proposal_model_semantic_sha256','continuous_sampling_mode','onset_prior','target_log_onset_density_per_ns',
            'seed','proposal_seed','atom_seed','declared_draw_count','original_stratum_denominator','retained_sample_count',
            'records','measure_contract','target_status_counts','weight_status_counts','native_status_counts',
            'input_bindings','source_sha256','artifacts','new_native','new_transport','new_adc_scores','new_noise','source_posterior_computed','scope')))
        result.update(_pick(value,('atom_guidance','atom_guidance_model_status','saved_atom_preparation',
            'roster_source_preparation','atom_uniform_source_plan','atom_uniforms_regenerated','saved_rosters_reused_count',
            'old_selected_atoms_or_targets_reused')))
        if guide is not None:result['atom_guidance_model']=_atom_guidance_summary(guide)
        result.update(source_mm=copy.deepcopy(value['target_family']['source_mm']),physical_context=physical,
            execution_status='completed_saved_complete_atom_proposal_preparation',
            analysis_scope='one_declared_complete_current_original_atom_family_preparation_only')
    elif kind == PHOTON_CHAIN_PROPOSAL_PREPARATION:
        plan,model,physical,_=chain_proposal
        result.update(_pick(value,('plan','declaration','fit_complete','saved_case_complete','proposal_source_kind','mixture_model',
            'target_model','target_provenance','component_model_bindings','model','model_status','model_reason',
            'proposal_samples','stratum','original_trigger_id','onset_prior','target_log_onset_density_per_ns',
            'measure_contract','declared_draw_count','seed','retained_sample_count','original_stratum_denominator',
            'records','target_status_counts','weight_status_counts','native_status_counts','input_bindings',
            'source_sha256','artifacts','new_native','new_transport','new_adc_scores','new_noise','source_posterior_computed')))
        result.update(_pick(model,('df','scale_multiplier','center','gaussian_inverse_curvature','student_t_scale_matrix',
            'local_metric_diagnostics','fit_optimization_status','fit_stop_reason','fit_accepted_response_status',
            'fit_native_failure','linearization_pending','original_fit_status_preserved','continuous_measure',
            'proposal_support','scale_definition','student_t_covariance_factor','student_t_covariance_definition',
            'center_definition','parameter_order','parameter_units','original_fit_bounds','metric_origin',
            'coordinate_mapping','source_fit_status','source_inputs','construction_declaration')))
        if model['kind'] in (PHOTON_CHAIN_PROPOSAL_MIXTURE,PHOTON_CHAIN_PHYSICAL_MIXTURE):
            result.update(_pick(model,('target_model_status','compatibility_contract','component_cdf','weight_normalization',
                'weight_normalization_reason','component_weights_are_physical_priors','target_evaluations_per_draw','target_shape_required')))
            result['numerical_components']=[]
            for row in model['components']:
                component=_pick(row,('component_index','model','numerical_weight','alpha','logalpha',
                    'status','reason','model_status','guidance_origin','donor_only','target_model_eligible','component_family'))
                if (row.get('component_model') or {}).get('kind')==PHOTON_CHAIN_PHYSICAL_PROPOSAL:
                    component['physical_proposal']=_pick(row['component_model'],('target_model','target_provenance',
                        'box_binding','coverage_contract','measure_contract','onset_support_ns','q_atom','density_rule','input_bindings'))
                result['numerical_components'].append(component)
        if value['stratum'] is not None:result['source_mm']=copy.deepcopy(value['stratum']['source_mm'])
        result.update(proposal_source_kind=value.get('proposal_source_kind','chain_fit_complete'),
            physical_context=physical,onset_model_rule=plan['onset_model_rule'],
            native_event_id_policy=plan['native_event_id_policy'],
            execution_status='completed_saved_fixed_stratum_proposal_preparation',
            analysis_scope='one_fixed_stratum_physical_target_proposal_preparation_only')
    elif kind == PHOTON_CHAIN_FIT:
        plan,document,checkpoint=chain_fit;fit=document['result']
        result.update(_pick(value,('plan','result','original_trigger_id','source_mm','vertex_count',
            'optimization_status','clock_contract','accepted_first_interaction_onset_relative_ns',
            'accepted_first_interaction_onset_absolute_ns','native_reuse','native_started',
            'native_load_seconds','elapsed_seconds','artifacts','new_transport','new_noise',
            'new_exact_adc_scores','source_posterior_computed','native_session')))
        result.update(_pick(plan,('declaration','configuration','config','observation_identity','observation',
            'native_request','native_response_identity','native_channels','coordinate_evidence','input_bindings',
            'source_sha256','scope','atom_rule','sigma_V','injection_energy_keV','initialization_source','saved_native_sources')))
        result.update(_pick(fit,('algorithm_identity','optimization_status','stop_reason','accepted_free_vector',
            'accepted_point5N','attempted_steps','accepted_steps','accepted_response_status','linearization_pending',
            'native_failure','current_arrays_sha256','native_objective_chi2','native_weighted_residual_rms',
            'final_native_gradient','parameter_order','parameter_units','observation_shape','embedding_metadata')))
        result.update(checkpoint=document['checkpoint'],accepted_arrays=checkpoint['arrays'],
            scientific_status=document['scientific_status'],exact_adc_likelihood_computed=False,
            execution_status='completed_saved_fixed_chain_numerical_proposal_fit',
            analysis_scope='one_fixed_N_order_atom_source_numerical_proposal_local_fit_only')
    elif kind == PHOTON_CHAIN_ADC:
        result.update(_pick(value,('declaration','original_trigger_id','full_context_prepared','native_complete',
            'first_interaction_onset_absolute_ns','onset_support_ns','quadrature_orders','quadrature_log_tolerance',
            'observation','chain_response','chain_history_metadata','mean_available','arrays','measurement_contract',
            'conditional_probability','log_probability','pre_evidence','unavailable_components','physical_density_applied',
            'prior_factors_applied','source_ratio_computed','input_bindings','source_sha256','new_transport','new_native',
            'new_noise','new_draws','declared_fixed_chain_factors','new_fixed_chain_adc_factors','numpy_version')))
        result['execution_status']='completed_explicit_fixed_chain_factor_evaluation'
        result['analysis_scope']='one_fixed_chain_original_full_adc_conditional_factor_only'
    elif kind in (PHOTON_CHAIN_NATIVE, PASSIVE_PHOTON_NATIVE):
        result.update(_pick(value,('prepared','plan','record','physical_status','native_input_status',
            'native_response_identity','native_channels','native_ready','native_store','native_request',
            'newly_executed_native_groups','reused_saved_native_groups','native_started','new_field_solve',
            'load_seconds','elapsed_seconds','new_transport','new_noise','new_adc')))
        result.update(_pick(chain_prepared,('source_mm','source_id','source_model','incident_keV','vertex_count',
            'ordered_vertices_mm','passive_mm','active_vertices_mm','branch','escape_direction','atom_index','history','native_input')))
        result['execution_status']='completed_saved_chain_native_response'
        result['analysis_scope']='fixed_order_photon_chain_native_response_no_observed_adc_inference'
    elif kind == PHOTON_CHAIN_SITE_BASIS:
        result.update(_pick(value,('plan','preparation_result','original_stratum_denominator','target_family','slots','basis_records',
            'store_seal','native_store','native_request','native_ready','native_response_identity','native_channels','coordinate_evidence',
            'linearity_contract','native_qualified_basis_nodes','native_unknown_basis_nodes','newly_executed_native_groups',
            'reused_saved_native_groups','native_started','new_field_solve','load_seconds','elapsed_seconds','new_transport',
            'new_target_evaluations','new_adc_scores','new_noise','artifacts','scope')))
        result.update(_pick(chain_prepared,('declaration','configuration','original_preparation_plan','original_trigger_id',
            'retained_continuous_slots','proposal_seed','atom_seed','onset_prior','geometry','native_model','original_native_request',
            'basis_energy_keV','horizon_ns','nodes','coordinate_error','deduplication_rule','input_bindings','source_sha256')))
        result.update(execution_status=value['status'],analysis_scope='independent_native_site_basis_only_no_atom_or_adc_integral')
    elif kind == INCIDENT_SITE_FIT:
        result.update(_pick(value, ('declaration','phase_result','site_basis','summary','fits')))
        result.update(status=value['summary']['status'],execution_status='completed_incident_site_fit',
                      analysis_scope='projected_voltage_metric_only_no_source_estimate')
    elif kind in (INCIDENT_INPUTS, INCIDENT_INTEGRAL, INCIDENT_PHASE):
        result.update(_pick(value, ('declaration', 'prepared', 'plan', 'summary', 'sources','dependence')))
        result.update(status=value['summary']['status'], execution_status='completed_incident_path_stage',
                      analysis_scope='fixed_three_active_sites_source_inference_unresolved')
    elif kind == PASSIVE_TERMINAL_INTEGRAL:
        result.update(_pick(value, ('declaration', 'source_model', 'source_id', 'plan', 'terminal_result',
            'anchor_index', 'anchor_admission', 'summary', 'rows')))
        result.update(execution_status='completed_fixed_terminal_integral',
                      analysis_scope='fixed_incident_path_onset_and_original_anchor')
    elif kind == PASSIVE_TERMINAL_RESPONSE:
        result.update(_pick(value, ('declaration', 'source_model', 'source_id', 'incident_keV', 'vertex_count',
            'first_active_absolute_ns', 'reference_time_ns', 'sample_times_from_reference_ns', 'full_shape',
            'channel_ids', 'nodes', 'unknown_response_indices', 'unknown_density_indices', 'source_sha256')))
        result.update(execution_status='completed_shared_clock_analog_sampling',
                      analysis_scope='separate_terminal_responses_no_observed_event_inference')
    elif kind == PASSIVE_ESCAPE_ENERGY:
        result.update(_pick(value, ('declaration', 'directed_prepared', 'source_model', 'source_id',
            'incident_keV', 'vertex_count', 'history_id', 'outgoing_keV', 'terminal_recoil_keV',
            'scatter_cosine', 'jacobian_per_keV', 'azimuth_points', 'known_points', 'unknown_indices',
            'reused_exit_points', 'log_survival_bounds', 'log_density_bounds', 'log_density_per_emitted_photon',
            'density_unit', 'quadrature_error', 'software', 'source_sha256')))
        result.update(execution_status='completed_fixed_recoil_azimuth_quadrature',
                      analysis_scope='fixed_emission_and_recoil_no_observed_event_inference')
    elif kind == PASSIVE_PHOTON_PREPARED:
        result.update(_pick(value, ('declaration', 'source_model', 'source_id', 'incident_keV', 'vertex_count',
            'passive_mm', 'active_vertices_mm', 'branch', 'escape_direction', 'incidence_prepared',
            'physical_context_experiment', 'ge_table_bindings',
            'passive_rates', 'geometry', 'geometry_identity', 'rate_identity', 'native_request', 'native_model',
            'horizon_ns', 'evaluation', 'history', 'native_input', 'input_bindings', 'source_sha256',
            'new_transport', 'new_native', 'new_adc', 'new_random_draws')))
        result['execution_status'] = 'completed_declared_passive_chain_preparation'
        result['analysis_scope'] = 'nominal_passive_active_physical_input_only_no_observed_event_inference'
    elif kind == PHOTON_CHAIN_PREPARED:
        result.update(_pick(value,('declaration','source_model','source_id','incident_keV','vertex_count',
            'ordered_vertices_mm','branch','atom_index','physical_context_experiment','physical_inputs','physical_context',
            'geometry','native_request','native_model','horizon_ns','evaluation','history','native_input','input_bindings',
            'source_sha256','numpy_version','new_transport','new_native','new_adc','new_random_draws')))
        result['execution_status']='completed_declared_density_history_native_group_preparation'
        result['analysis_scope']='fixed_order_single_photon_input_preparation_no_observed_adc_inference'
    elif kind == POPULATION_ANCHOR_OWNERSHIP:
        result.update(_pick(value,('declaration','source_refinement','target_population','observation','archive',
            'selected_original_trigger_ids','electronic_initial_state','common_measure','common_measure_sha256',
            'population_count','noise_draws_per_population','operator_contract','operator_sha256','operator_source_evidence',
            'summary','rows','new_noise','new_scores','new_native','new_selector_evaluations',
            'sealed_scientific_sums_replaced','old_flags_replaced')))
        result['original_numerator']=copy.deepcopy(refinement_source['numerator'])
        result['original_selection']=copy.deepcopy(refinement_source['selection'])
        result['original_conditional_diagnostic']=copy.deepcopy(refinement_source['conditional_diagnostic'])
        result['original_numerical_error']=copy.deepcopy(refinement_source['numerical_error'])
        result['execution_status']='completed_saved_metadata_certificates'
        result['analysis_scope']='original_population_noise_anchor_certificates_only'
        result['scientific_estimate_changed']=False
    elif kind in (POPULATION_PROJECTED_NOISE, PAIRED_LOG_MOMENTS):
        result.update(_pick(value,('plan','source_refinement','source_plan','observed_cell','observed_cell_admission',
            'old_integral_completion','old_integral_result','old_integral_declaration','proposal','target_population',
            'observation','archive','selected_original_trigger_ids','electronic_initial_state','common_measure',
            'common_measure_sha256','source_families','population_count','noise_draws_per_population','floor_mass',
            'noise_proposal_kind','formal_target_status','numerator','selection','conditional_diagnostic',
            'numerical_error','concentration','rows','evaluated_noise_draws','new_noise','new_population_draws',
            'new_transport','new_native','new_numerator_scores','new_scores','new_selector_evaluations',
            'new_anchor_admissions','old_noise_draws_reweighted','source_result','original_numerical_error',
            'original_sums_rows_point_unchanged','original_error_preserved_verbatim','numerical_error_provenance',
            'derivation_source_sha256','original_computation_counts','new_saved_paired_moment_calculations')))
        result.update(_pick(projected_plan,('source_noise_draws_per_population','noise_domain','rng_kind',
                                           'numpy_version','batch_size')))
        result['execution_status']=('completed_saved_paired_log_moment_correction' if kind==PAIRED_LOG_MOMENTS
                                    else 'completed_new_projected_noise_streams')
        result['analysis_scope']=('stable_paired_error_only_original_sums_rows_and_point_unchanged' if kind==PAIRED_LOG_MOMENTS
                                 else 'same_complete_populations_new_full_vector_projected_noise_proposal')
        result['selection_estimator']='exact_observed_cell_plus_new_weighted_outside_noise_mean'
    elif kind in (POPULATION_OBSERVED_CELL, POPULATION_NOISE_FACTORIZATION, POPULATION_ANCHOR_REFINEMENT):
        result.update(_pick(value,('declaration','source_refinement','plan','old_integral_completion',
            'old_integral_result','old_integral_declaration','proposal','target_population','observation','archive',
            'selected_original_trigger_ids','electronic_initial_state','common_measure','common_measure_sha256',
            'source_families','population_count','noise_draws_per_population','floor_mass','guide_scale',
            'maximum_outer_importance_weight','maximum_noise_importance_weight','formal_target_status',
            'observed_cell_admission','numerator','rows','selection','conditional_diagnostic','numerical_error',
            'concentration','estimator','new_anchor_evaluations','new_population_draws','new_transport',
            'new_native','new_noise','new_numerator_scores','old_normalizations_recomputed',
            'observed_cell','components','noise_factorization','saved_component_density_calculations',
            'observed_cell_result_recomputed','source_result','anchor_ownership','point_and_error_unchanged',
            'anchor_refinement','derivation_source_sha256','new_selector_evaluations',
            'new_marginal_density_calculations','new_dynamic_programs')))
        factorized=kind in (POPULATION_NOISE_FACTORIZATION, POPULATION_ANCHOR_REFINEMENT)
        result['execution_status']=('completed_saved_anchor_bound_refinement' if kind==POPULATION_ANCHOR_REFINEMENT else
                                    'completed_saved_conditional_noise_factorization' if factorized
                                    else 'completed_saved_observed_union_admission')
        result['analysis_scope']=('saved_anchor_certificates_refine_only_unknown_bounds' if kind==POPULATION_ANCHOR_REFINEMENT else
                                 'same_fixed_population_conditional_noise_distinct_index_products' if factorized
                                 else 'same_fixed_population_observed_cell_selection_decomposition')
        result['selection_estimator']=('exact_observed_cell_plus_distinct_index_component_marginal_u_statistic' if factorized
                                      else 'exact_observed_cell_plus_saved_weighted_outside_noise_mean')
    elif kind in (POPULATION_ACTIVITY_PROFILE, POPULATION_ZERO_MARGINAL):
        result.update(_pick(value,('declaration','source_refinement','source_refinement_completion','source_plan',
            'old_integral_completion','old_integral_result','old_integral_declaration','proposal','target_population',
            'observation','archive','selected_original_trigger_ids','electronic_initial_state','common_measure',
            'common_measure_sha256','source_families','population_count','noise_draws_per_population',
            'activity_grid','baseline_grid_index','grid_pair_covariance','activity_measure',
            'new_population_draws','new_transport','new_native','new_noise','new_scores','new_normalizations',
            'activity_profile','proof','zero_marginalization','old_full_profile_recomputed')))
        result['points']=[]
        for point in value['points']:
            summary=_pick(point,('id','source_activity_scales','is_baseline','source_activities_Bq','population_count',
                'noise_draws_per_population','population_rows','numerator','selection','conditional_diagnostic',
                'numerical_error','concentration','unknown_contributions_present','status',
                'associated_inventory','baseline_values_reused_verbatim','zero_marginal_operator'))
            summary['weighted_population_rows']=[_pick(row,('id','log_importance_weight','log_weighted_numerator',
                'log_unknown_numerator_upper','log_weighted_selection','log_unknown_selection_upper',
                'new_noise_draws_evaluated','weighted_noise_numerical_error')) for row in point['rows']]
            result['points'].append(summary)
        result['execution_status']=('completed_saved_zero_marginal_arithmetic' if kind==POPULATION_ZERO_MARGINAL
                                    else 'completed_saved_activity_grid_arithmetic')
        result['analysis_scope']=('finite_activity_grid_zero_poisson_marginal_same_saved_nonzero_factors'
                                 if kind==POPULATION_ZERO_MARGINAL
                                 else 'finite_activity_grid_same_saved_complete_population_factors')
        result['selection_estimator']='same_weighted_inner_noise_mean_not_K_over_M'
    elif kind == POPULATION_SELECTION_REFINEMENT:
        result.update(_pick(value,('plan','old_integral_completion','old_integral_result','old_integral_declaration',
            'proposal','target_population','observation','archive','selected_original_trigger_ids','electronic_initial_state',
            'common_measure','common_measure_sha256','source_families','population_count','noise_draws_per_population',
            'floor_mass','guide_scale','maximum_outer_importance_weight','maximum_noise_importance_weight',
            'numerator','selection','conditional_diagnostic','numerical_error','rows','evaluated_new_noise_draws',
            'new_population_draws','new_transport','new_native','new_numerator_scores','estimator')))
        result['execution']=copy.deepcopy(refinement_source['execution'])
        result['original_numerator']=copy.deepcopy(refinement_source['numerator'])
        result['original_selection']=copy.deepcopy(refinement_source['selection'])
        result['original_conditional_diagnostic']=copy.deepcopy(refinement_source['conditional_diagnostic'])
        result['original_numerical_error']=copy.deepcopy(refinement_source['numerical_error'])
        result['selection_estimator']='weighted_inner_noise_mean_not_K_over_M'
        result['execution_status']='completed_saved_weighted_noise_factors'
        result['analysis_scope']='same_fixed_population_weighted_noise_selection_refinement'
    elif kind == POPULATION_IMPORTANCE_INTEGRAL:
        result.update(_pick(value,('proposal','execution','target_population','observation','archive','selected_original_trigger_ids',
            'electronic_initial_state','common_measure','common_measure_sha256','source_families','population_count',
            'noise_draws_per_population','evaluated_noise_draws','maximum_importance_weight','log_maximum_importance_weight',
            'estimator','numerator','selection','conditional_diagnostic','numerical_error','rows',
            'new_population_draws','new_transport','new_native','new_noise','new_scores')))
        result['execution_status']='completed_saved_population_factors'
        result['analysis_scope']='finite_inventory_parent_joint_adc_importance_integral'
    elif kind in (PARENT_ARRIVAL_DRAWS,PARENT_ARRIVAL_RESULT,PARENT_ARRIVAL_ANCHOR):
        plan,draw,models,certificate=arrival_inputs
        result.update(_pick(plan,('measurement_kind','original_trigger_id','selected_original_trigger_ids','source_mm',
            'library','archive','arrival_prior','conditioning_frame_definition','initial_parent_count','onset_samples_per_parent',
            'onset_seed')))
        result['noise']=_pick(plan['noise'],('draws_per_arrival','noise_seed_base','batch_size'))
        result.update(_pick(value,('status','plan','draw_plan','fixed_plan','uncovered_original_trigger_ids','common_target',
            'common_target_sha256','summary','numerical_error','new_transport','new_native','new_noise','reused_zero_noise_draws',
            'new_scores','new_onset_draws','scope')))
        result['analysis_scope']='per_original_id_finite_complete_parent_arrival_no_joint_product'
        result['proposal_count']=len(models)
        result['proposal_status_counts']=dict(Counter(model['status'] for model in models))
        result['proposal_kind_counts']=dict(Counter(model['proposal']['kind'] for model in models))
        result['nonzero_parent_count']=len(plan['nonzero_parent_ids'])
        result['arrival_row_count']=len(draw['rows'])
        result['nonzero_arrival_row_count']=sum(not row['zero_time_integral'] for row in draw['rows'])
        result['zero_aggregate']=_pick(plan['zero_aggregate'],('count','prior_mass','log_prior_mass'))
        result['zero_reuse']=(_pick(plan['zero_reuse'],('result','selection_noise_seed','selection_noise_draws','proof'))
                              if plan['zero_reuse'] else None)
        if kind==PARENT_ARRIVAL_ANCHOR:
            result.update(_pick(value,('original_result','source_result','anchor_ownership','point_and_error_unchanged',
                'derivation_source_sha256','anchor_refinement','original_computation_counts',
                'reused_saved_noise_draws','new_selector_evaluations')))
            result['anchor_ownership_summary']=copy.deepcopy(certificate['summary'])
            result['selection_remaining_unknown']=certificate['summary']['remaining_unknown_noise_draws']
            result['source_inference_status']='accuracy_and_coverage_unresolved'
            result['interaction_reconstruction_status']='unchanged_not_an_M1_recovery'
        if kind==PARENT_ARRIVAL_DRAWS:result['status']='saved_onset_proposals_and_draws_not_evaluated'
    elif kind == PARENT_SOURCE_MIXTURE:
        result.update(_pick(value,('weight_measure','selected_original_trigger_ids','covered_original_trigger_ids',
            'missing_original_trigger_ids','unknown_original_trigger_ids','log_initial_parent_weight_total',
            'declaration','new_transport','new_native','new_noise','new_scores')))
        result['components']=[_pick(row,('id','initial_parent_weight','normalized_initial_parent_share',
            'source_study','library','library_id','physical_library_sha256','source_mm','onset_measure','results','status','reason'))
            for row in value['components']]
        result['events']=[]
        for event in value['events']:
            item=_pick(event,('original_trigger_id','status','unavailable_components_or_identity','numerator','selection',
                'conditional_diagnostic','numerical_error','normalized_initial_parent_unknown_mass'))
            item['components']=[_pick(row,('id','initial_parent_weight','normalized_initial_parent_share','status','reason',
                'result','plan','library','source_mm','onset_measure','saved_scientific_status','summary')) for row in event['components']]
            result['events'].append(item)
        result['analysis_scope']='per_original_id_saved_complete_parent_source_mixture_no_joint_product'
    elif kind == PARENT_HISTORY:
        result.update(_pick(value, ('measurement_kind','selected_original_trigger_ids',
            'uncovered_original_trigger_ids','plan','library','archive','common_target','common_target_sha256',
            'summary','noise','numerical_error','new_native','new_noise','new_scores')))
        result['analysis_scope'] = 'single_case_finite_complete_parent_library'
        result['atom_count'] = len(value['rows'])
    elif kind == FINITE_BACKGROUND_MIXTURE:
        result.update(_pick(value, ('weight_measure','selected_original_trigger_ids','uncovered_original_trigger_ids',
            'common_measure','formula','numerator','selection','conditional_diagnostic','numerical_error',
            'unavailable_components_or_identity','declaration','new_physical_histories','new_native','new_noise',
            'new_scores','new_normalizations')))
        result['analysis_scope'] = 'single_case_finite_declared_background_library'
        result['components'] = []
        for row in value['components']:
            component = _pick(row, ('id','prior_weight','input_kind','result','status','reason',
                'log_effective_weight','conditional_library_log_weight_after_pre',
                'conditional_library_weight_after_pre','weight_interpretation'))
            if row.get('pre_evidence') is not None:
                component['pre_evidence'] = _pick(row['pre_evidence'], ('status','log_scaled_evidence','reason',
                    'source_score','source_plan','source_history_id','source_ordinal','completed_consistent_vectors',
                    'scale','quadrature_scope'))
            if row.get('background_identity') is not None:
                background=row['background_identity']
                component['background_identity'] = _pick(background, ('kind','known_history_status','external_current','compatibility_adapter'))
                contract=background.get('same_declared_background_contract')
                if contract is not None:
                    identity=contract['known_history']
                    component['background_identity'].update(_pick(identity, ('declaration','clock','role','trigger_time_ns','mean_V_sha256','status','unavailable_components')),
                        components=[_pick(item, ('id','native_store','native_request','native_ready','event_id','group_id',
                            'input_sha256','onset_absolute_ns','status')) for item in identity['components']],
                        residual_state_measure=contract['residual_state_measure'])
            if row.get('numerator_summary') is not None:
                component['numerator_summary'] = _mass_summary(row['numerator_summary'])
                component['selection_summary'] = _mass_summary(row['selection_summary'])
            result['components'].append(component)
    elif kind == KNOWN_HISTORY_PAIR:
        plan,numerator,selection = known_history_inputs
        diagnostic = value['conditional_diagnostic']
        reasons=[]
        if selection['summary']['log_known_mc_numerator'] is None:
            reasons.append('No positive known selection estimate. Zero selected finite noise draws do not establish a true zero selection probability.')
        if numerator['summary']['log_known_mc_numerator'] is None:
            reasons.append('No positive known numerator estimate is available.')
        if diagnostic['first_order_log_ratio_mcse'] is None:
            reasons.append('The saved positive-estimate/numerical-stream evidence does not provide a ratio MCSE.')
        result.update(_pick(value, ('measurement_kind','plan','common_target_sha256','known_history_status',
            'conditional_diagnostic','numerical_independence','numerator','selection',
            'old_scores_or_normalization_reused','new_native')))
        result.update(status='unavailable_conditional_ratio' if diagnostic['log_conditional_estimate'] is None else 'single_case_conditional_diagnostic',
            analysis_scope='single_case_fixed_known_history_diagnostic',unavailability_reasons=reasons,
            source_mm=copy.deepcopy(value['common_target']['source_mm']),
            conditional_ratio_scope='New fixed-history target for this original ID/source only; not the full selected-population background or source likelihood.')
        identity=plan['known_history_identity']
        result['fixed_known_history']=dict(_pick(identity, ('declaration','role','clock','trigger_time_ns',
            'sample_times_from_trigger_ns_sha256','absolute_sample_times_ns_sha256','full_shape','mean_V_sha256',
            'status','unavailable_components','composition','partial_sum_policy')),
            onset_support_ns=copy.deepcopy(value['common_target']['onset_support_ns']),
            components=[_pick(row, ('id','native_store','native_request','native_ready','event_id','group_id',
                'input_sha256','onset_absolute_ns','native_status','status','terminal_contacts_complete',
                'signed_native_waveforms_sha256','last_native_knot_absolute_ns')) for row in identity['components']])
        result['new_lanes']={lane:dict(status=document['status'],physical_histories=len(document['rows']),
            summary=_mass_summary(document['summary']),row_status_counts=dict(Counter(row['status'] for row in document['rows'])))
            for lane,document in (('numerator',numerator),('selection',selection))}
        responses=[row['response'] for row in selection['rows']]
        result['new_selection_noise']=dict(settings=copy.deepcopy(plan['noise']),old_noise_reused=selection['old_noise_reused'],
            evaluated_draws=sum(row['evaluated_draws'] for row in responses),
            selected_draws=sum(row['selected_count'] for row in responses),
            unknown_draws=sum(row['unknown_count'] for row in responses),
            not_sampled_draws=sum(row['not_sampled_count'] for row in responses))
    elif kind == FRACTION_PROFILE:
        result.update(_pick(value, ('model_kind','model_definition','selected_original_trigger_ids',
            'component_ids','photon_fraction_grid','fraction_definition','unavailable_factor_evidence',
            'full_profile','modeled_subset_profile','independent_event_likelihood','per_event_mixture',
            'observation_partition','declaration','new_physical_histories','new_native','new_noise',
            'new_scores','new_normalizations')))
        result['components']=[dict(_pick(row,('id',)),
            **_pick(row.get('physical_model') or {},('source_mm','incident_lines_keV','line_masses')))
            for row in value['components']]
    elif kind == INDEPENDENT_EVENTS:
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
    read=_reader(root)
    if key not in identities:
        identities[key] = _identity(root, config, value, path, read)
    identity = identities[key]
    declaration = (_document(_bound(root, value['declaration']))
                   if value.get('kind') in (SPATIAL_MIXTURE,INDEPENDENT_EVENTS,FRACTION_PROFILE,FINITE_BACKGROUND_MIXTURE) else None)
    partition = (_document(_bound(root, value['observation_partition']))
                 if value.get('kind') == INDEPENDENT_EVENTS else None)
    mixture = (_document(_bound(root, value['per_event_mixture']))
               if value.get('kind') == INDEPENDENT_EVENTS else None)
    known_inputs = (tuple(_document(_bound(root, value[key])) for key in ('plan','numerator','selection'))
                    if value.get('kind') == KNOWN_HISTORY_PAIR else None)
    arrival_inputs=None
    if value.get('kind') in (PARENT_ARRIVAL_DRAWS,PARENT_ARRIVAL_RESULT,PARENT_ARRIVAL_ANCHOR):
        plan=_document(_bound(root,value['plan']))
        draw=value if value['kind']==PARENT_ARRIVAL_DRAWS else _document(_bound(root,value['draw_plan']))
        models=[_document(_bound(root,binding))['model'] for binding in draw['proposal_models']]
        certificate=(_document(_bound(root,value['anchor_ownership'])) if value['kind']==PARENT_ARRIVAL_ANCHOR else None)
        arrival_inputs=(plan,draw,models,certificate)
    refinement_source=(_document(_bound(root,value['old_integral_result']))
                       if value.get('kind')==POPULATION_SELECTION_REFINEMENT else
                       _document(_bound(root,value['source_refinement']))
                       if value.get('kind')==POPULATION_ANCHOR_OWNERSHIP else None)
    projected_plan=(_document(_bound(root,value['plan']))
                    if value.get('kind') in (POPULATION_PROJECTED_NOISE,PAIRED_LOG_MOMENTS) else None)
    chain_prepared=(_document(_bound(root,value['prepared'])) if value.get('kind') in (PHOTON_CHAIN_NATIVE, PASSIVE_PHOTON_NATIVE) else None)
    if value.get('kind')==PHOTON_CHAIN_SITE_BASIS:chain_prepared=_document(_bound(root,value['plan']))
    chain_fit=None
    if value.get('kind')==PHOTON_CHAIN_FIT:
        fit_plan=_document(_bound(root,value['plan']));fit_document=_document(_bound(root,value['result']))
        chain_fit=(fit_plan,fit_document,_document(_bound(root,fit_document['checkpoint'])))
    chain_proposal=None
    if value.get('kind')==PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION:
        chain_proposal=(read(value['plan'])[1],read(value['model'])[1],read(value['source_preparation'])[1],
            read(value['site_basis_complete'])[1],read(value['proposal_samples'])[1])
    if value.get('kind') in (PHOTON_CHAIN_PROPOSAL_PREPARATION,PHOTON_CHAIN_ATOM_PREPARATION):
        proposal_plan=_document(_bound(root,value['plan']));proposal_model=_document(_bound(root,value['model']))
        physical=(_document(_bound(root,value['artifacts']['physical-context']))
                  if 'physical-context' in value['artifacts'] else None)
        guide=(_document(_bound(root,value['atom_guidance']['model'])) if value.get('atom_guidance') else None)
        chain_proposal=(proposal_plan,proposal_model,physical,guide)
    chain_integral=None
    if value.get('kind') in (PHOTON_CHAIN_INTEGRAL,PHOTON_CHAIN_ATOM_MARGINAL,PHOTON_CHAIN_NATIVE_ENERGY):
        execution_plan=_document(_bound(root,value['plan']));joint=_document(_bound(root,value['result']))
        native=(_document(_bound(root,value['site_basis_complete'])) if value['kind'] in (PHOTON_CHAIN_ATOM_MARGINAL,PHOTON_CHAIN_NATIVE_ENERGY) else
                _document(_bound(root,value['artifacts']['native-complete.json'])) if 'native-complete.json' in value['artifacts'] else None)
        prepared=_document(_bound(root,value['preparation_result']))
        guide=(_document(_bound(root,prepared['atom_guidance']['model'])) if prepared.get('atom_guidance') else None)
        chain_integral=(execution_plan,joint,native,prepared,guide)
    chain_initialization=(_chain_initialization(root,value,_reader(root))
                          if value.get('kind')==PHOTON_CHAIN_INITIALIZATION else None)
    chain_fit_session=None
    if value.get('kind')==PHOTON_CHAIN_FIT_SESSION:
        session_plan=_document(_bound(root,value['plan']));session_result=_document(_bound(root,value['result']))
        cases=[dict(copy.deepcopy(row),fit=_artifact(root,row['completion'],config)['summary']) for row in session_result['cases']]
        chain_fit_session=(session_plan,session_result,cases)
    summary = _summary(value, declaration, partition, mixture, known_inputs, arrival_inputs, refinement_source, projected_plan, chain_prepared, chain_fit, chain_proposal, chain_integral, chain_initialization, chain_fit_session)
    return dict(key=binding.get('key', path.name), title=binding.get('title', path.name),
        role=binding.get('role'), kind=value.get('kind'), ref=binding['ref'],
        sha256=digest, binding_status=identity,
        execution_status='unsupported' if identity == 'unbound' else 'completed',
        scientific_status=summary.get('status'), summary=summary)


def stage_result(root, config, row):
    """Resolve one declared stage with the same output/hash/identity rules."""
    root = Path(root)
    stage = _pick(row, ('key', 'kind', 'output_ref', 'unsupported_reason'))
    path = W.safe_path(root, row['output_ref']) if row.get('output_ref') else None
    artifact = None
    if row.get('status') == 'unsupported' or row['kind'] not in STAGE_KINDS:
        stage['status'] = 'unsupported'
    elif path is not None and path.is_file():
        binding = dict(key=row['key'], title=row.get('title', row['key']), ref=row['output_ref'],
                       kind=STAGE_KINDS[row['kind']])
        if row.get('output_sha256'):
            binding['sha256'] = row['output_sha256']
        artifact = _artifact(root, binding, config)
        stage.update(status=artifact['execution_status'], scientific_status=artifact['scientific_status'])
    else:
        stage['status'] = 'prepared'
    return stage, artifact


def results(root, config):
    """Return small summaries of existing files, keeping execution/science states separate."""
    root = Path(root)
    artifacts = [_artifact(root, row, config) for row in config.get('artifacts', [])]
    stages = []
    for row in config.get('stages', []):
        stage, artifact = stage_result(root, config, row)
        if artifact is not None:
            artifacts.append(artifact)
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
    fraction_profile = next((row['summary'] for row in artifacts
        if row['kind'] == FRACTION_PROFILE and row['binding_status'] == 'bound'), None)
    known_history = next((row['summary'] for row in artifacts
        if row['kind'] == KNOWN_HISTORY_PAIR and row['binding_status'] == 'bound'), None)
    background_mixture = next((row['summary'] for row in artifacts
        if row['kind'] == FINITE_BACKGROUND_MIXTURE and row['binding_status'] == 'bound'), None)
    parent_histories = [row['summary'] for row in artifacts
        if row['kind'] == PARENT_HISTORY and row['binding_status'] == 'bound']
    parent_history = parent_histories[0] if parent_histories else None
    parent_arrivals=[row['summary'] for row in artifacts
        if row['kind']==PARENT_ARRIVAL_RESULT and row['binding_status']=='bound']
    parent_arrival_refinements=[row['summary'] for row in artifacts
        if row['kind']==PARENT_ARRIVAL_ANCHOR and row['binding_status']=='bound']
    population_integral=next((row['summary'] for row in artifacts
        if row['kind']==POPULATION_IMPORTANCE_INTEGRAL and row['binding_status']=='bound'),None)
    population_refinement=next((row['summary'] for row in artifacts
        if row['kind']==POPULATION_SELECTION_REFINEMENT and row['binding_status']=='bound'),None)
    population_activity=next((row['summary'] for row in artifacts
        if row['kind']==POPULATION_ACTIVITY_PROFILE and row['binding_status']=='bound'),None)
    population_zero_marginal=next((row['summary'] for row in artifacts
        if row['kind']==POPULATION_ZERO_MARGINAL and row['binding_status']=='bound'),None)
    population_observed_cell=next((row['summary'] for row in artifacts
        if row['kind']==POPULATION_OBSERVED_CELL and row['binding_status']=='bound'),None)
    population_noise_factorization=next((row['summary'] for row in artifacts
        if row['kind']==POPULATION_NOISE_FACTORIZATION and row['binding_status']=='bound'),None)
    population_anchor_ownership=next((row['summary'] for row in artifacts
        if row['kind']==POPULATION_ANCHOR_OWNERSHIP and row['binding_status']=='bound'),None)
    population_anchor_refinement=next((row['summary'] for row in artifacts
        if row['kind']==POPULATION_ANCHOR_REFINEMENT and row['binding_status']=='bound'),None)
    population_projected_noise=next((row['summary'] for row in artifacts
        if row['kind']==POPULATION_PROJECTED_NOISE and row['binding_status']=='bound'),None)
    paired_log_moments=next((row['summary'] for row in artifacts
        if row['kind']==PAIRED_LOG_MOMENTS and row['binding_status']=='bound'),None)
    photon_chain_preparation=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_PREPARED and row['binding_status']=='bound'),None)
    passive_photon_preparation=next((row['summary'] for row in artifacts
        if row['kind']==PASSIVE_PHOTON_PREPARED and row['binding_status']=='bound'),None)
    passive_escape_energy=next((row['summary'] for row in artifacts
        if row['kind']==PASSIVE_ESCAPE_ENERGY and row['binding_status']=='bound'),None)
    passive_terminal_response=next((row['summary'] for row in artifacts
        if row['kind']==PASSIVE_TERMINAL_RESPONSE and row['binding_status']=='bound'),None)
    passive_terminal_integral=next((row['summary'] for row in artifacts
        if row['kind']==PASSIVE_TERMINAL_INTEGRAL and row['binding_status']=='bound'),None)
    incident_paths=next((row['summary'] for kind in (INCIDENT_SITE_FIT, INCIDENT_PHASE, INCIDENT_INTEGRAL, INCIDENT_INPUTS) for row in artifacts
        if row['kind']==kind and row['binding_status']=='bound'),None)
    photon_chain_native=next((row['summary'] for row in artifacts
        if row['kind'] in (PHOTON_CHAIN_NATIVE, PASSIVE_PHOTON_NATIVE) and row['binding_status']=='bound'),None)
    photon_chain_site_basis=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_SITE_BASIS and row['binding_status']=='bound'),None)
    photon_chain_adc=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_ADC and row['binding_status']=='bound'),None)
    photon_chain_fit=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_FIT and row['binding_status']=='bound'),None)
    photon_chain_fit_session=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_FIT_SESSION and row['binding_status']=='bound'),None)
    photon_chain_initialization=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_INITIALIZATION and row['binding_status']=='bound'),None)
    photon_chain_proposal_preparation=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_PROPOSAL_PREPARATION and row['binding_status']=='bound'),None)
    photon_chain_atom_preparation=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_ATOM_PREPARATION and row['binding_status']=='bound'),None)
    photon_chain_integral=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_INTEGRAL and row['binding_status']=='bound'),None)
    photon_chain_atom_marginal=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_ATOM_MARGINAL and row['binding_status']=='bound'),None)
    photon_chain_native_energy_preparation=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION and row['binding_status']=='bound'),None)
    photon_chain_native_energy=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_NATIVE_ENERGY and row['binding_status']=='bound'),None)
    parent_source_mixture=next((row['summary'] for row in artifacts
        if row['kind']==PARENT_SOURCE_MIXTURE and row['binding_status']=='bound'),None)
    unknown = comparison.get('unresolved_original_trigger_ids', [])
    if comparison.get('kind') == SOURCE_COMPARISON:
        unknown = [tid for tid in config['original_trigger_ids'] if any(
            tid in row['unknown_original_trigger_ids'] or tid in row['missing_original_trigger_ids']
            for row in comparison['sources'])]
    if spatial_mixture is not None:
        unknown = spatial_mixture['retained_unresolved_original_ids']
    if independent_events is not None:
        unknown = independent_events['unavailable_factor_original_ids']
    if fraction_profile is not None:
        missing={tid for row in fraction_profile['full_profile']['curve'] for tid in row['missing_factor_original_ids']}
        unknown=[tid for tid in config['original_trigger_ids'] if tid in missing]
    if known_history is not None:
        unknown=[tid for tid in config['original_trigger_ids'] if tid != known_history['original_trigger_id'] or
                 known_history['conditional_diagnostic']['log_conditional_estimate'] is None or
                 known_history['conditional_diagnostic']['unknown_contributions_present']]
    if background_mixture is not None:
        diagnostic=background_mixture['conditional_diagnostic']
        unknown=[tid for tid in config['original_trigger_ids'] if tid in background_mixture['uncovered_original_trigger_ids'] or
                 diagnostic is None or diagnostic['log_conditional_estimate'] is None or diagnostic['unknown_contributions_present']]
    active_arrivals=parent_arrival_refinements or parent_arrivals
    current = passive_photon_preparation or photon_chain_native_energy or photon_chain_native_energy_preparation or photon_chain_atom_marginal or photon_chain_integral or photon_chain_site_basis or photon_chain_atom_preparation or photon_chain_proposal_preparation or photon_chain_fit_session or photon_chain_fit or photon_chain_adc or photon_chain_initialization or photon_chain_native or photon_chain_preparation or paired_log_moments or population_projected_noise or population_anchor_refinement or population_anchor_ownership or population_noise_factorization or population_observed_cell or population_zero_marginal or population_activity or population_refinement or population_integral or (active_arrivals[0] if active_arrivals else None) or parent_source_mixture or parent_history or background_mixture or known_history or fraction_profile or independent_events or spatial_mixture or comparison
    current = incident_paths or passive_terminal_integral or passive_terminal_response or passive_escape_energy or current
    summary = dict(title=config.get('title', config['run_name']), run_name=config['run_name'],
        selected_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
        source_points=copy.deepcopy(config.get('source_points', [])), source_model=config.get('source_model'),
        binding_status='bound' if current else 'no_bound_source_comparison',
        scientific_status=(background_mixture['status'] if background_mixture else known_history['status'] if known_history else fraction_profile['status'] if fraction_profile else
            independent_events['full_joint']['status'] if independent_events else current.get('status')),
        scope=current.get('scope'),
        hypotheses=copy.deepcopy(comparison.get('compared_source_hypotheses_mm',
            {str(row['id']): row['source_mm'] for row in comparison.get('source_points', [])})),
        modeled_original_trigger_ids=([background_mixture['original_trigger_id']] if background_mixture and
            background_mixture['conditional_diagnostic'] is not None and background_mixture['conditional_diagnostic']['log_conditional_estimate'] is not None
            else [] if background_mixture else [known_history['original_trigger_id']] if known_history and
            known_history['conditional_diagnostic']['log_conditional_estimate'] is not None else [] if known_history else
            fraction_profile['modeled_subset_profile']['original_trigger_ids'] if fraction_profile else
            independent_events['modeled_subset']['original_trigger_ids'] if independent_events else
            [row['original_trigger_id'] for row in spatial_mixture['events']
            if row['log_mixture_known_part'] is not None] if spatial_mixture else
            copy.deepcopy(comparison.get('modeled_original_trigger_ids', comparison.get('common_modeled_original_trigger_ids', [])))),
        unresolved_original_trigger_ids=copy.deepcopy(unknown),
        numeric_error=(background_mixture['numerical_error'] if background_mixture else
            _pick(known_history['conditional_diagnostic'], ('first_order_log_ratio_mcse','first_order_relative_mcse',
            'unknown_contributions_present','error_method')) if known_history else
            fraction_profile['full_profile']['numerical_error'] if fraction_profile else
            independent_events['full_joint']['numerical_error'] if independent_events else
            _pick(comparison, ('first_order_independent_mcse', 'finite_mc_unknown_contrast_envelope', 'contrasts',
                                        'numerical_error_evidence'))))
    if known_history is not None:
        summary.update(covered_original_trigger_ids=[known_history['original_trigger_id']],
            missing_original_trigger_ids=[tid for tid in config['original_trigger_ids'] if tid!=known_history['original_trigger_id']],
            analysis_scope=known_history['analysis_scope'],
            full_selected_population_status=('unavailable_missing_original_cases' if
                any(tid!=known_history['original_trigger_id'] for tid in config['original_trigger_ids']) else
                'single_case_diagnostic_not_population_inference'))
    if background_mixture is not None:
        summary.update(covered_original_trigger_ids=[] if background_mixture['original_trigger_id'] is None else [background_mixture['original_trigger_id']],
            missing_original_trigger_ids=copy.deepcopy(background_mixture['uncovered_original_trigger_ids']),
            analysis_scope=background_mixture['analysis_scope'],
            full_selected_population_status='single_case_library_not_population_background_inference')
    if parent_history is not None:
        # Keep this finite whole-parent model separate from legacy photon diagnostics.
        covered={row['original_trigger_id'] for row in parent_histories}
        modeled={row['original_trigger_id'] for row in parent_histories
            if row['summary']['conditional_diagnostic'].get('log_conditional_estimate') is not None}
        unresolved={row['original_trigger_id'] for row in parent_histories
            if row['summary']['conditional_diagnostic'].get('log_conditional_estimate') is None or
            row['summary']['conditional_diagnostic'].get('unknown_contributions_present') or
            row['summary']['unknown_prior_mass'] > 0}
        ids=config['original_trigger_ids'];missing=[tid for tid in ids if tid not in covered]
        summary.update(scientific_status='per_event_parent_models_no_joint_likelihood',
            covered_original_trigger_ids=[tid for tid in ids if tid in covered],missing_original_trigger_ids=missing,
            modeled_original_trigger_ids=[tid for tid in ids if tid in modeled],
            unresolved_original_trigger_ids=[tid for tid in ids if tid in unresolved or tid in missing],
            numeric_error=[dict(original_trigger_id=row['original_trigger_id'],source_mm=row['source_mm'],
                **copy.deepcopy(row['numerical_error'])) for row in parent_histories],
            analysis_scope='per_event_finite_complete_parent_library_no_joint_assumption',
            full_selected_population_status='per_event_models_only_no_joint_parent_independence_declared')
    if parent_source_mixture is not None:
        summary.update(scientific_status=parent_source_mixture['status'],
            covered_original_trigger_ids=copy.deepcopy(parent_source_mixture['covered_original_trigger_ids']),
            missing_original_trigger_ids=copy.deepcopy(parent_source_mixture['missing_original_trigger_ids']),
            modeled_original_trigger_ids=copy.deepcopy(parent_source_mixture['covered_original_trigger_ids']),
            unresolved_original_trigger_ids=copy.deepcopy(parent_source_mixture['unknown_original_trigger_ids']),
            numeric_error=[dict(original_trigger_id=row['original_trigger_id'],**copy.deepcopy(row['numerical_error']))
                           for row in parent_source_mixture['events']],
            analysis_scope=parent_source_mixture['analysis_scope'],
            full_selected_population_status='per_original_id_source_mixtures_only_no_joint_parent_product')
    if active_arrivals:
        # A finite arrival prior is a different measurement target from fixed onset.
        ids=config['original_trigger_ids'];covered={row['original_trigger_id'] for row in active_arrivals}
        modeled={row['original_trigger_id'] for row in active_arrivals
            if row['summary']['conditional_diagnostic']['log_conditional_estimate'] is not None}
        unresolved={row['original_trigger_id'] for row in active_arrivals
            if row['summary']['conditional_diagnostic']['log_conditional_estimate'] is None or
            row['summary']['conditional_diagnostic']['unknown_contributions_present']}
        missing=[tid for tid in ids if tid not in covered]
        summary.update(scientific_status=('per_event_anchor_selection_bounds_refined_accuracy_unresolved' if parent_arrival_refinements else
                                          'per_event_parent_arrival_models_no_joint_likelihood'),
            covered_original_trigger_ids=[tid for tid in ids if tid in covered],missing_original_trigger_ids=missing,
            modeled_original_trigger_ids=[tid for tid in ids if tid in modeled],
            unresolved_original_trigger_ids=[tid for tid in ids if tid in unresolved or tid in missing],
            numeric_error=[dict(original_trigger_id=row['original_trigger_id'],source_mm=row['source_mm'],
                **copy.deepcopy(row['numerical_error'])) for row in active_arrivals],
            analysis_scope='per_original_id_finite_complete_parent_arrival_no_joint_product',
            full_selected_population_status='separate_arrival_models_only_no_joint_parent_independence_declared')
        if parent_arrival_refinements:
            summary.update(selection_remaining_unknown=sum(row['selection_remaining_unknown'] for row in parent_arrival_refinements),
                source_inference_status='accuracy_and_coverage_unresolved',
                interaction_reconstruction_status='unchanged_not_an_M1_recovery',
                point_and_error_unchanged=all(row['point_and_error_unchanged'] for row in parent_arrival_refinements))
    population_result=population_refinement or population_integral
    if population_result is not None:
        ids=config['original_trigger_ids'];ratio=population_result['conditional_diagnostic']['log_ratio_known_part']
        summary.update(scientific_status=population_result['status'],execution_status=population_result['execution_status'],
            covered_original_trigger_ids=copy.deepcopy(ids),missing_original_trigger_ids=[],
            modeled_original_trigger_ids=copy.deepcopy(ids) if ratio is not None else [],
            unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=ratio is not None,
            unknown_contributions_present=population_result['conditional_diagnostic']['unknown_contributions_present'],
            numeric_error=copy.deepcopy(population_result['numerical_error']),
            analysis_scope=population_result['analysis_scope'],scope=population_result['scope'],
            full_selected_population_status='joint_finite_window_importance_diagnostic_numerically_unresolved',
            source_inference_status='numerically_unresolved_not_validated')
        if population_refinement is not None:summary['selection_estimator']=population_refinement['selection_estimator']
    activity_result=population_zero_marginal or population_activity
    if activity_result is not None:
        ids=config['original_trigger_ids'];points=activity_result['points']
        ratios=[dict(id=row['id'],available=row['conditional_diagnostic']['log_ratio_known_part'] is not None,
                     log_ratio_known_part=row['conditional_diagnostic']['log_ratio_known_part']) for row in points]
        summary.update(scientific_status=activity_result['status'],execution_status=activity_result['execution_status'],
            covered_original_trigger_ids=copy.deepcopy(ids),missing_original_trigger_ids=[],
            modeled_original_trigger_ids=copy.deepcopy(ids) if all(row['available'] for row in ratios) else [],
            unresolved_original_trigger_ids=copy.deepcopy(ids),activity_point_count=len(points),activity_point_ratios=ratios,
            unknown_contributions_present=any(row['unknown_contributions_present'] for row in points),
            numeric_error=dict(points=[dict(id=row['id'],numerical_error=copy.deepcopy(row['numerical_error'])) for row in points],
                               grid_pair_covariance=copy.deepcopy(activity_result['grid_pair_covariance'])),
            analysis_scope=activity_result['analysis_scope'],scope=activity_result['scope'],
            source_inference_status='numerically_unresolved_not_validated',
            full_selected_population_status='joint_finite_window_activity_grid_numerically_unresolved',
            selection_estimator=activity_result['selection_estimator'])
    cell_result=paired_log_moments or population_projected_noise or population_anchor_refinement or population_noise_factorization or population_observed_cell
    if cell_result is not None:
        ids=config['original_trigger_ids'];cell=cell_result
        diagnostic=cell['conditional_diagnostic']
        ratio=diagnostic['log_ratio_known_part'] if diagnostic is not None else None
        summary.update(scientific_status=cell['status'],execution_status=cell['execution_status'],
            covered_original_trigger_ids=copy.deepcopy(ids),missing_original_trigger_ids=[],
            modeled_original_trigger_ids=copy.deepcopy(ids) if ratio is not None else [],
            unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=ratio is not None,
            unknown_contributions_present=diagnostic['unknown_contributions_present'] if diagnostic is not None else None,
            numeric_error=copy.deepcopy(cell['numerical_error']),formal_target_status=cell['formal_target_status'],
            observed_union_selected_at_all_original_anchors=cell['observed_cell_admission']['observed_union_selected_at_all_original_anchors'],
            analysis_scope=cell['analysis_scope'],scope=cell['scope'],
            full_selected_population_status=cell['formal_target_status'],
            source_inference_status='numerically_unresolved_not_validated',selection_estimator=cell['selection_estimator'])
        if population_anchor_refinement is not None and population_projected_noise is None and paired_log_moments is None:
            summary.update(point_and_error_unchanged=True,paired_error_recomputed=False,
                           paired_error_is_historical_snapshot=True)
        if paired_log_moments is not None:
            summary.update(original_sums_rows_point_unchanged=True,original_error_preserved_verbatim=True,
                           numerical_error_is_precision_or_convergence_evidence=False)
    if population_anchor_ownership is not None and population_anchor_refinement is None and population_projected_noise is None and paired_log_moments is None:
        ids=config['original_trigger_ids'];certificate=population_anchor_ownership
        original=certificate['original_conditional_diagnostic']
        summary.update(scientific_status=certificate['status'],execution_status=certificate['execution_status'],
            covered_original_trigger_ids=copy.deepcopy(ids),missing_original_trigger_ids=[],
            modeled_original_trigger_ids=[],unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=False,
            original_log_ratio_known_part=original['log_ratio_known_part'],
            unknown_contributions_present=original['unknown_contributions_present'],
            numeric_error=copy.deepcopy(certificate['original_numerical_error']),
            anchor_certificate_summary=copy.deepcopy(certificate['summary']),
            analysis_scope=certificate['analysis_scope'],scope=certificate['scope'],scientific_estimate_changed=False,
            full_selected_population_status='certificate_only_original_scientific_sums_unchanged',
            source_inference_status='unchanged_numerically_unresolved')
    if passive_photon_preparation is not None:
        passive = passive_photon_preparation
        summary.update(scientific_status=passive['status'], execution_status=passive['execution_status'],
            covered_original_trigger_ids=[], modeled_original_trigger_ids=[],
            missing_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
            unresolved_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']), ratio_available=False,
            original_id_role='context_provenance_only_no_observed_event_reconstruction',
            vertex_count=passive['vertex_count'], native_input_status=passive['native_input']['status'],
            analysis_scope=passive['analysis_scope'], scope=passive['scope'],
            required_material_energies=copy.deepcopy(passive['evaluation'].get('required_material_energies', [])),
            missing_material_energies=copy.deepcopy(passive['evaluation'].get('missing_material_energies', [])),
            full_selected_population_status='not_an_observed_event_analysis',
            source_inference_status='not_evaluated_prepared_physical_input_only')
    if passive_escape_energy is not None:
        summary.update(_pick(passive_escape_energy, ('execution_status', 'analysis_scope', 'outgoing_keV',
            'terminal_recoil_keV', 'azimuth_points', 'known_points', 'unknown_indices', 'log_density_bounds',
            'density_unit', 'quadrature_error', 'scope')))
        summary.update(scientific_status=passive_escape_energy['status'], ratio_available=False,
            covered_original_trigger_ids=[], modeled_original_trigger_ids=[],
            missing_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
            unresolved_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
            full_selected_population_status='not_an_observed_event_analysis',
            source_inference_status='not_evaluated_fixed_recoil_only')
    if passive_terminal_response is not None:
        summary.update(_pick(passive_terminal_response, ('execution_status', 'analysis_scope', 'nodes',
            'full_shape', 'unknown_response_indices', 'unknown_density_indices', 'scope')))
        summary.update(scientific_status=passive_terminal_response['status'], ratio_available=False,
            covered_original_trigger_ids=[], modeled_original_trigger_ids=[],
            missing_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
            unresolved_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
            full_selected_population_status='not_an_observed_event_analysis',
            source_inference_status='not_evaluated_forward_voltages_only')
    if passive_terminal_integral is not None:
        terminal = passive_terminal_integral
        summary.update(_pick(terminal, ('execution_status', 'analysis_scope', 'original_trigger_id', 'scope')))
        summary.update(scientific_status=terminal['status'], ratio_available=False,
            terminal_factor=copy.deepcopy(terminal['summary']),
            covered_original_trigger_ids=[terminal['original_trigger_id']],
            modeled_original_trigger_ids=[terminal['original_trigger_id']],
            missing_original_trigger_ids=[i for i in config['original_trigger_ids'] if i != terminal['original_trigger_id']],
            unresolved_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
            full_selected_population_status='single_fixed_incident_path_only',
            source_inference_status='numerically_unresolved')
    if incident_paths is not None:
        summary.update(_pick(incident_paths, ('execution_status','analysis_scope','scope')))
        summary.update(scientific_status=incident_paths['status'], ratio_available=False,
            incident_path_summary=copy.deepcopy(incident_paths['summary']),
            covered_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
            unresolved_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
            source_inference_status='numerically_unresolved' if incident_paths['kind'] in (INCIDENT_INTEGRAL, INCIDENT_PHASE, INCIDENT_SITE_FIT)
                else 'not_evaluated_incident_inputs_only')
    chain_result=photon_chain_native or photon_chain_preparation
    if chain_result is not None:
        chain=chain_result
        summary.update(scientific_status=chain['status'],execution_status=chain['execution_status'],
            covered_original_trigger_ids=[],modeled_original_trigger_ids=[],missing_original_trigger_ids=[],
            unresolved_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),ratio_available=False,
            original_id_role='context_provenance_only_no_observed_event_reconstruction',
            vertex_count=chain['vertex_count'],native_input_status=chain['native_input']['status'],
            analysis_scope=chain['analysis_scope'],scope=chain['scope'],
            full_selected_population_status='not_an_observed_event_analysis',
            source_inference_status='not_evaluated_prepared_physical_input_only' if photon_chain_native is None else 'not_evaluated_native_response_only')
        if photon_chain_native is not None:
            summary.update(native_response_status=chain['record']['status'],native_qualified=chain['record']['native_qualified'],
                           physical_density_status=chain['physical_status'])
    if photon_chain_initialization is not None:
        starts=photon_chain_initialization;ids=config['original_trigger_ids']
        summary.update(scientific_status=starts['scientific_status'],execution_status=starts['execution_status'],
            covered_original_trigger_ids=[],modeled_original_trigger_ids=[],missing_original_trigger_ids=copy.deepcopy(ids),
            unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=False,numeric_error={},
            selected_original_trigger_ids=copy.deepcopy(starts['selected_original_trigger_ids']),
            site_counts=copy.deepcopy(starts['site_counts']),completed_hypotheses=starts['completed_hypotheses'],
            topology_selection_performed=False,site_count_inferred=False,
            clock_contract=copy.deepcopy(starts['clock_contract']),center_projection_scope=starts['center_projection_scope'],
            analysis_scope=starts['analysis_scope'],scope=starts['scope'],
            original_id_role='measured_center_initialization_only_not_reconstructed_coverage',
            full_selected_population_status='initialization_only_no_group_likelihood',
            source_inference_status='not_evaluated_measured_numerical_initialization_only')
    if photon_chain_adc is not None:
        factor=photon_chain_adc;tid=factor['original_trigger_id'];available=factor['log_probability'] is not None
        ids=config['original_trigger_ids'];covered=[tid] if factor['observation'] is not None else []
        summary.update(scientific_status=factor['status'],execution_status=factor['execution_status'],
            covered_original_trigger_ids=covered,modeled_original_trigger_ids=[tid] if available else [],
            missing_original_trigger_ids=[value for value in ids if value not in covered],
            unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=False,fixed_chain_factor_available=available,
            log_fixed_chain_conditional_probability=factor['log_probability'],mean_available=factor['mean_available'],
            analysis_scope=factor['analysis_scope'],scope=factor['scope'],
            full_selected_population_status='single_fixed_chain_factor_only_no_group_product',
            source_inference_status='not_evaluated_fixed_chain_factor_only')
    if photon_chain_fit is not None:
        fit=photon_chain_fit;tid=fit['original_trigger_id'];ids=config['original_trigger_ids']
        summary.update(scientific_status=fit['scientific_status'],execution_status=fit['execution_status'],
            covered_original_trigger_ids=[tid],modeled_original_trigger_ids=[],
            missing_original_trigger_ids=[value for value in ids if value!=tid],
            unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=False,numeric_error={},
            declared_fit_original_trigger_id=tid,optimization_status=fit['optimization_status'],
            accepted_response_status=fit['accepted_response_status'],linearization_pending=fit['linearization_pending'],
            stop_reason=fit['stop_reason'],native_failure=copy.deepcopy(fit['native_failure']),
            checkpoint=fit['checkpoint'],accepted_arrays=fit['accepted_arrays'],
            initialization_source=copy.deepcopy(fit.get('initialization_source')),
            native_session=copy.deepcopy(fit.get('native_session')),
            saved_native_sources=copy.deepcopy(fit.get('saved_native_sources',[])),
            clock_contract=copy.deepcopy(fit['clock_contract']),
            accepted_first_interaction_onset_relative_ns=fit['accepted_first_interaction_onset_relative_ns'],
            accepted_first_interaction_onset_absolute_ns=fit['accepted_first_interaction_onset_absolute_ns'],
            analysis_scope=fit['analysis_scope'],scope=fit['scope'],
            original_id_role='one_declared_observation_for_fixed_chain_numerical_proposal_only',
            full_selected_population_status='single_fixed_chain_local_fit_no_group_likelihood',
            source_inference_status='not_evaluated_fixed_chain_numerical_proposal_fit_only')
    if photon_chain_fit_session is not None:
        session=photon_chain_fit_session;ids=config['original_trigger_ids']
        covered=[tid for tid in ids if any(row['original_trigger_id']==tid for row in session['cases'])]
        summary.update(scientific_status=session['scientific_status'],execution_status=session['execution_status'],
            covered_original_trigger_ids=covered,modeled_original_trigger_ids=[],
            missing_original_trigger_ids=[tid for tid in ids if tid not in covered],
            unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=False,numeric_error={},
            case_count=session['case_count'],cases=copy.deepcopy(session['cases']),
            native_worker_loads_this_call=session['native_worker_loads_this_call'],
            native_load_seconds_this_call=session['native_load_seconds_this_call'],
            new_native_groups_this_call=session['new_native_groups_this_call'],
            analysis_scope=session['analysis_scope'],scope=session['scope'],
            original_id_role='independent_declared_observations_for_numerical_proposal_fits_only',
            full_selected_population_status='independent_fixed_chain_fits_no_group_likelihood',
            source_inference_status='not_evaluated_shared_worker_numerical_proposals_only')
    if photon_chain_proposal_preparation is not None:
        proposal=photon_chain_proposal_preparation;tid=proposal['original_trigger_id'];ids=config['original_trigger_ids']
        covered=[tid] if proposal['model_status'] in ('available_numerical_student_t_proposal',
            'available_numerical_continuous_proposal') and tid is not None else []
        summary.update(scientific_status=proposal['status'],execution_status=proposal['execution_status'],
            covered_original_trigger_ids=covered,modeled_original_trigger_ids=[],
            missing_original_trigger_ids=[value for value in ids if value not in covered],
            unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=False,numeric_error={},
            declared_proposal_original_trigger_id=tid,
            model_status=proposal['model_status'],model_reason=proposal['model_reason'],
            proposal_source_kind=proposal['proposal_source_kind'],saved_case_complete=proposal.get('saved_case_complete'),
            mixture_model=copy.deepcopy(proposal.get('mixture_model')),target_model=copy.deepcopy(proposal.get('target_model')),
            target_provenance=copy.deepcopy(proposal.get('target_provenance')),
            component_model_bindings=copy.deepcopy(proposal.get('component_model_bindings')),
            numerical_components=copy.deepcopy(proposal.get('numerical_components')),
            declared_draw_count=proposal['declared_draw_count'],retained_sample_count=proposal['retained_sample_count'],
            original_stratum_denominator=proposal['original_stratum_denominator'],
            target_status_counts=copy.deepcopy(proposal['target_status_counts']),
            weight_status_counts=copy.deepcopy(proposal['weight_status_counts']),
            native_status_counts=copy.deepcopy(proposal['native_status_counts']),onset_prior=copy.deepcopy(proposal['onset_prior']),
            measure_contract=copy.deepcopy(proposal['measure_contract']),analysis_scope=proposal['analysis_scope'],scope=proposal['scope'],
            original_id_role='one_declared_observation_guides_fixed_stratum_proposal_only',
            full_selected_population_status='single_stratum_preparation_no_adc_factor_or_group_likelihood',
            source_inference_status='not_evaluated_physical_target_proposal_preparation_only')
    if photon_chain_atom_preparation is not None:
        proposal=photon_chain_atom_preparation;tid=proposal['original_trigger_id'];ids=config['original_trigger_ids']
        covered=[tid] if proposal['retained_sample_count'] and tid is not None else []
        summary.update(scientific_status=proposal['status'],execution_status=proposal['execution_status'],
            covered_original_trigger_ids=covered,modeled_original_trigger_ids=[],
            missing_original_trigger_ids=[value for value in ids if value not in covered],
            unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=False,numeric_error={},
            target_family=copy.deepcopy(proposal['target_family']),atom_measure=proposal['atom_measure'],
            reference_target_model=copy.deepcopy(proposal['reference_target_model']),
            guidance_reference=copy.deepcopy(proposal['guidance_reference']),proposal_seed=proposal['proposal_seed'],atom_seed=proposal['atom_seed'],
            continuous_sampling_mode=proposal['continuous_sampling_mode'],
            continuous_proposal_samples=copy.deepcopy(proposal['continuous_proposal_samples']),atom_uniforms=copy.deepcopy(proposal['atom_uniforms']),
            declared_draw_count=proposal['declared_draw_count'],retained_sample_count=proposal['retained_sample_count'],
            original_stratum_denominator=proposal['original_stratum_denominator'],
            target_status_counts=copy.deepcopy(proposal['target_status_counts']),weight_status_counts=copy.deepcopy(proposal['weight_status_counts']),
            native_status_counts=copy.deepcopy(proposal['native_status_counts']),analysis_scope=proposal['analysis_scope'],scope=proposal['scope'],
            original_id_role='original_observation_guidance_for_declared_complete_atom_family_only',
            full_selected_population_status='complete_current_atoms_only_no_source_N_line_decay_or_event_product',
            source_inference_status='not_evaluated_complete_atom_family_preparation_only')
        summary.update(_pick(proposal,('atom_guidance','atom_guidance_model_status','atom_guidance_model',
            'saved_atom_preparation','roster_source_preparation','atom_uniform_source_plan','atom_uniforms_regenerated',
            'saved_rosters_reused_count','old_selected_atoms_or_targets_reused')))
        if proposal.get('saved_atom_preparation'):
            summary['comparison_reuse_design']='Same saved continuous coordinates and atom uniforms; not an independent replicate.'
    if photon_chain_site_basis is not None:
        basis=photon_chain_site_basis;ids=config['original_trigger_ids']
        summary.update(scientific_status='site_basis_only_accuracy_unresolved',execution_status=basis['execution_status'],
            covered_original_trigger_ids=[],modeled_original_trigger_ids=[],missing_original_trigger_ids=copy.deepcopy(ids),
            unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=False,numeric_error={},
            target_family=copy.deepcopy(basis['target_family']),original_stratum_denominator=basis['original_stratum_denominator'],
            retained_continuous_slots=basis['retained_continuous_slots'],
            native_qualified_basis_nodes=basis['native_qualified_basis_nodes'],native_unknown_basis_nodes=basis['native_unknown_basis_nodes'],
            newly_executed_native_groups=basis['newly_executed_native_groups'],linearity_contract=copy.deepcopy(basis['linearity_contract']),
            analysis_scope=basis['analysis_scope'],scope=basis['scope'],original_id_role='provenance_for_independent_native_site_bases_only',
            full_selected_population_status='site_basis_only_no_atom_or_continuous_integral',
            source_inference_status='not_evaluated_independent_site_basis_only')
    if photon_chain_integral is not None:
        joint=photon_chain_integral;tid=joint['original_trigger_id'];ids=config['original_trigger_ids']
        covered=[tid] if joint['observation_identity'] is not None and joint['retained_sample_count'] else []
        diagnostic=joint['conditional_diagnostic']
        available=diagnostic is not None and diagnostic['status']=='available_fixed_stratum_finite_estimate'
        summary.update(scientific_status=joint['status'],execution_status=joint['execution_status'],
            covered_original_trigger_ids=covered,modeled_original_trigger_ids=[],
            missing_original_trigger_ids=[value for value in ids if value not in covered],
            unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=False,
            fixed_stratum_conditional_ratio_available=available,
            proposal_source_kind=joint['proposal_source_kind'],saved_case_complete=joint.get('saved_case_complete'),
            log_fixed_stratum_conditional_ratio=None if diagnostic is None else diagnostic['log_ratio'],
            conditional_diagnostic=copy.deepcopy(diagnostic),numeric_error=copy.deepcopy(joint['numerical_error']),
            declared_draw_count=joint['declared_draw_count'],retained_sample_count=joint['retained_sample_count'],
            original_stratum_denominator=joint['original_stratum_denominator'],selection_design=copy.deepcopy(joint['selection_design']),
            numerator=copy.deepcopy(joint['numerator']),selection=copy.deepcopy(joint['selection']),
            analysis_scope=joint['analysis_scope'],scope=joint['scope'],
            original_id_role='one_original_adc_fixed_stratum_conditional_diagnostic_only',
            full_selected_population_status='single_fixed_stratum_not_group_or_full_source_likelihood',
            source_inference_status='not_full_source_inference_fixed_stratum_only')
        if joint.get('preparation_kind')==PHOTON_CHAIN_ATOM_PREPARATION:
            available=diagnostic is not None and diagnostic['status']=='available_complete_atom_family_finite_estimate'
            summary.update(target_family=copy.deepcopy(joint['target_family']),atom_measure=joint['atom_measure'],
                proposal_seed=joint['proposal_seed'],atom_seed=joint['atom_seed'],
                reference_target_model=copy.deepcopy(joint['reference_target_model']),guidance_reference=copy.deepcopy(joint['guidance_reference']),
                fixed_stratum_conditional_ratio_available=False,log_fixed_stratum_conditional_ratio=None,
                complete_atom_family_conditional_ratio_available=available,
                log_complete_atom_family_conditional_ratio=None if diagnostic is None else diagnostic['log_ratio'],
                original_id_role='one_original_adc_declared_complete_atom_family_conditional_diagnostic_only',
                full_selected_population_status='complete_current_atoms_only_not_complete_source_N_line_decay_or_event_product',
                source_inference_status='not_full_source_inference_complete_atom_family_only')
            summary.update(_pick(joint,('atom_guidance','atom_guidance_model_status','atom_guidance_model',
                'saved_atom_preparation','roster_source_preparation','atom_uniform_source_plan','atom_uniforms_regenerated',
                'saved_rosters_reused_count','old_selected_atoms_or_targets_reused')))
            if joint.get('saved_atom_preparation'):
                summary['comparison_reuse_design']='Same saved continuous coordinates and atom uniforms; not an independent replicate.'
    if photon_chain_atom_marginal is not None:
        marginal=photon_chain_atom_marginal;ids=config['original_trigger_ids'];tid=marginal['original_trigger_id']
        diagnostic=marginal['conditional_diagnostic']
        summary.update(scientific_status=marginal['status'],execution_status=marginal['execution_status'],
            covered_original_trigger_ids=[tid],modeled_original_trigger_ids=[],missing_original_trigger_ids=[value for value in ids if value!=tid],
            unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=False,
            target_family=copy.deepcopy(marginal['target_family']),original_stratum_denominator=marginal['original_stratum_denominator'],
            retained_continuous_slots=marginal['retained_continuous_slots'],completed_atom_records=marginal['completed_atom_records'],
            original_roster_atom_count=marginal['original_roster_atom_count'],atom_noise_policy=marginal['atom_noise_policy'],
            atom_marginal_family_conditional_ratio_available=diagnostic['status']=='available_finite_atom_marginal_estimate',
            log_atom_marginal_family_conditional_ratio=diagnostic['log_ratio'],conditional_diagnostic=copy.deepcopy(diagnostic),
            numerator=copy.deepcopy(marginal['numerator']),selection=copy.deepcopy(marginal['selection']),numeric_error=copy.deepcopy(marginal['numerical_error']),
            execution_counts_this_activation=copy.deepcopy(marginal['execution_counts_this_activation']),
            completed_scientific_steps=copy.deepcopy(marginal.get('completed_scientific_steps')),
            saved_phase_elapsed_seconds=copy.deepcopy(marginal.get('saved_phase_elapsed_seconds')),
            new_native=marginal['new_native'],new_transport=marginal['new_transport'],
            comparison_reuse_design=marginal['comparison_reuse_design'],analysis_scope=marginal['analysis_scope'],scope=marginal['scope'],
            original_id_role='one_original_adc_complete_atom_marginal_family_only_outer_N_unchanged',
            full_selected_population_status='finite_atom_marginal_only_not_complete_continuous_source_or_event_product',
            source_inference_status='not_full_source_inference_atom_marginal_family_only')
    if photon_chain_native_energy_preparation is not None:
        proposal=photon_chain_native_energy_preparation;ids=config['original_trigger_ids'];tid=proposal['original_trigger_id']
        summary.update(scientific_status='numerically_unresolved_numerical_proposal_only',
            execution_status=proposal['execution_status'],covered_original_trigger_ids=[tid],modeled_original_trigger_ids=[],
            missing_original_trigger_ids=[value for value in ids if value!=tid],unmodeled_original_trigger_ids=[value for value in ids if value!=tid],
            unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=False,
            target_family=copy.deepcopy(proposal['target_family']),original_stratum_denominator=proposal['original_stratum_denominator'],
            retained_sample_count=proposal['retained_sample_count'],joint_energy_seed=proposal['joint_energy_seed'],
            original_position_time_seed=proposal['original_position_time_seed'],measure_contract=copy.deepcopy(proposal['measure_contract']),
            target_status_counts=copy.deepcopy(proposal['target_status_counts']),weight_status_counts=copy.deepcopy(proposal['weight_status_counts']),
            execution_counts_this_activation=copy.deepcopy(proposal['execution_counts_this_activation']),
            completed_scientific_steps=copy.deepcopy(proposal.get('completed_scientific_steps')),
            saved_phase_elapsed_seconds=copy.deepcopy(proposal.get('saved_phase_elapsed_seconds')),
            new_native=proposal['new_native'],new_adc_scores=proposal['new_adc_scores'],new_noise=proposal['new_noise'],
            native_energy_joint_conditional_ratio_available=False,log_native_energy_joint_conditional_ratio=None,
            comparison_reuse_design=proposal['comparison_reuse_design'],analysis_scope=proposal['analysis_scope'],scope=proposal['scope'],
            original_id_role='one_original_adc_bound_joint_proposal_preparation_only',
            full_selected_population_status='joint_proposal_preparation_only_no_adc_or_selection_factor',
            source_inference_status='not_evaluated_native_joint_proposal_preparation_only')
    if photon_chain_native_energy is not None:
        joint=photon_chain_native_energy;ids=config['original_trigger_ids'];tid=joint['original_trigger_id'];diagnostic=joint.get('conditional_diagnostic')
        summary.update(scientific_status=joint['status'],execution_status=joint['execution_status'],
            covered_original_trigger_ids=[tid],modeled_original_trigger_ids=[],
            missing_original_trigger_ids=[value for value in ids if value!=tid],unmodeled_original_trigger_ids=[value for value in ids if value!=tid],
            unresolved_original_trigger_ids=copy.deepcopy(ids),ratio_available=False,
            target_family=copy.deepcopy(joint['target_family']),original_stratum_denominator=joint['original_stratum_denominator'],
            retained_sample_count=joint['retained_sample_count'],joint_energy_seed=joint['joint_energy_seed'],
            original_position_time_seed=joint['original_position_time_seed'],measure_contract=copy.deepcopy(joint['measure_contract']),
            native_energy_joint_conditional_ratio_available=diagnostic is not None and diagnostic['status']=='available_native_energy_joint_finite_estimate',
            log_native_energy_joint_conditional_ratio=None if diagnostic is None else diagnostic['log_ratio'],
            conditional_diagnostic=copy.deepcopy(diagnostic),numerator=copy.deepcopy(joint.get('numerator')),
            selection=copy.deepcopy(joint.get('selection')),numeric_error=copy.deepcopy(joint.get('numerical_error')),
            execution_counts_this_activation=copy.deepcopy(joint['execution_counts_this_activation']),
            completion_activation_counts=copy.deepcopy(joint.get('completion_activation_counts')),
            execution_count_scope=joint.get('execution_count_scope'),
            completed_scientific_steps=copy.deepcopy(joint['completed_scientific_steps']),
            saved_phase_elapsed_seconds=copy.deepcopy(joint['saved_phase_elapsed_seconds']),
            preparation_completed_scientific_steps=copy.deepcopy(joint['preparation_completed_scientific_steps']),
            new_native=joint['new_native'],new_transport=joint['new_transport'],new_adc_scores=joint['new_adc_scores'],
            new_noise=joint['new_noise'],new_selector_evaluations=joint['new_selector_evaluations'],
            comparison_reuse_design=joint['comparison_reuse_design'],analysis_scope=joint['analysis_scope'],scope=joint['scope'],
            original_id_role='one_original_adc_native_guided_joint_atom_energy_family_only',
            full_selected_population_status='one_joint_family_not_complete_continuous_source_or_event_product',
            source_inference_status='not_full_source_inference_native_joint_energy_family_only')
    return dict(summary=summary, artifacts=artifacts, stages=stages, source_comparison=source_comparison,
                population_importance_integral=population_integral,
                population_selection_refinement=population_refinement,
                population_activity_profile=population_activity,
                population_zero_marginal=population_zero_marginal,
                population_observed_cell=population_observed_cell,
                population_noise_factorization=population_noise_factorization,
                population_anchor_ownership=population_anchor_ownership,
                population_anchor_refinement=population_anchor_refinement,
                population_projected_noise=population_projected_noise,
                paired_log_moments=paired_log_moments,
                photon_chain_preparation=photon_chain_preparation,
                passive_photon_preparation=passive_photon_preparation,
                passive_escape_energy=passive_escape_energy,
                passive_terminal_response=passive_terminal_response,
                passive_terminal_integral=passive_terminal_integral,
                incident_paths=incident_paths,
                photon_chain_native=photon_chain_native,
                photon_chain_site_basis=photon_chain_site_basis,
                photon_chain_adc=photon_chain_adc,
                photon_chain_fit=photon_chain_fit,
                photon_chain_fit_session=photon_chain_fit_session,
                photon_chain_initialization=photon_chain_initialization,
                photon_chain_proposal_preparation=photon_chain_proposal_preparation,
                photon_chain_atom_preparation=photon_chain_atom_preparation,
                photon_chain_integral=photon_chain_integral,
                photon_chain_atom_marginal=photon_chain_atom_marginal,
                photon_chain_native_energy_preparation=photon_chain_native_energy_preparation,
                photon_chain_native_energy=photon_chain_native_energy,
                spatial_photon_mixture=spatial_mixture,
                independent_event_likelihood=independent_events,
                photon_fraction_profile=fraction_profile,
                known_history_diagnostic=known_history,
                finite_background_mixture=background_mixture,
                parent_history_diagnostics=parent_histories,
                parent_arrival_diagnostics=parent_arrivals,
                parent_arrival_anchor_refinements=parent_arrival_refinements,
                parent_source_mixture=parent_source_mixture,
                m4=[row['summary'] for row in artifacts if row['kind'] == HOLDOUT], m5=source_models())
