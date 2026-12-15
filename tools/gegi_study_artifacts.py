"""Read explicit saved source-study bindings without importing scientific solvers."""
from __future__ import annotations

import copy
from collections import Counter
import gzip
import hashlib
from itertools import combinations
import json
import math
import struct
from pathlib import Path

import scenario_workflow as W
from gegi_source_comparison import KIND as SOURCE_COMPARISON, legacy_summary, physical_target_signature

KIND = 'gegi_source_study_v1'
COMPARISON = 'gegi_fixed_modeled_pair_two_point_comparison_v1'
HOLDOUT = 'gegi_six_cell_interaction_holdout_completion_v1'
SOURCE_HOLDOUT = 'gegi_source_position_holdout_v1'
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
POPULATION_RATE_SELECTION = 'gegi_saved_population_rate_selection_v1'
POPULATION_EMPTY_START = 'gegi_population_empty_start_v1'
EMPTY_START_POSITIONS = 'gegi_empty_start_positions_v1'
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
MEASURED_POSITION = 'gegi_measured_position_onset_fit_v1'
CLUSTER_CONES = 'gegi_measured_cluster_cones_v1'
CLUSTER_SENSITIVITY = 'gegi_clustered_source_sensitivity_v1'
CLUSTER_RESPONSE = 'gegi_clustered_escape_response_v1'
CLUSTER_READOUT = 'gegi_clustered_readout_v1'
CLUSTER_HISTORY = 'gegi_clustered_history_v1'
CLUSTER_LINEAR = 'gegi_clustered_linear_response_v1'
TWO_CELL_UNION = 'gegi_measured_two_cell_union_v1'
TWO_CELL_ADC = 'gegi_measured_two_cell_adc_v1'
TWO_CELL_TRANSFER = 'gegi_two_cell_transfer_v1'
QUIET_CLOCK = 'gegi_quiet_clock_v1'
QUIET_TRIGGER = 'gegi_quiet_trigger_v1'
TWO_CELL_PREDICTIONS = 'gegi_two_cell_predictions_v1'
TWO_CELL_RECOIL = 'gegi_two_cell_recoil_v1'
TWO_CELL_TERMINAL = 'gegi_two_cell_terminal_v1'
MIXED_POSITION_ACTIVITY = 'gegi_mixed_position_activity_v1'
PROMPT_MIXED_POSITION = 'gegi_prompt_mixed_position_v1'
STRIP_ACTIVITY_PROFILE = 'gegi_strip_activity_profile_v1'
TWO_POSE_DISTANCE = 'gegi_two_pose_distance_v1'
THREE_POSE_LOCATION = 'gegi_three_pose_location_v1'
EQUAL_TIME_LOCATION = 'gegi_equal_time_location_v1'
CONTINUOUS_POSE_READOUT = 'gegi_continuous_pose_readout_v1'
MIXED_POSE_READOUT = 'gegi_mixed_pose_readout_v1'
INVENTORY_POSE_READOUT = 'gegi_inventory_pose_readout_v1'
INVENTORY_LOCATION = 'gegi_initial_inventory_location_v1'
SINGLE_PARENT_MATRIX = 'gegi_single_parent_matrix_v1'
PARENT_RESPONSE_SETS = 'gegi_parent_response_sets_v1'
PARENT_MARK_LIKELIHOOD = 'gegi_parent_mark_likelihood_v1'
ARCHIVE_COBALT_MARKS = 'gegi_archive_cobalt_marks_v1'
FIRST_INTERACTION_MAP = 'gegi_first_interaction_map_v1'
PHOTON_STRIP_CONTRAST = 'gegi_photon_strip_contrast_v1'
LINE_POSE_PROJECTION = 'gegi_line_pose_projection_v1'
POSE_LEAKAGE_BOUND = 'gegi_pose_leakage_bound_v1'
COBALT_INCIDENCE = 'gegi_cobalt_incidence_v1'
COBALT_CONTACT_RESPONSE = 'gegi_cobalt_contact_response_v1'
COBALT_DIRECT_PARENT = 'gegi_cobalt_direct_parent_v1'
POSE_RANGE_RESPONSE = 'gegi_pose_range_response_v1'
POSE_RANGE_PROFILE = 'gegi_pose_range_profile_v1'
POSE_RANGE_INFORMATION = 'gegi_pose_range_information_v1'
MARKED_POSE_RANGE = 'gegi_marked_pose_range_v1'
MEASURED_MARK_RANGE = 'gegi_measured_mark_range_v1'
INTERIOR_MEASUREMENT = 'gegi_interior_pose_v1_result'
INTERIOR_STREAM = 'gegi_interior_stream_v1'
STREAM_MARK_RANGE = 'gegi_stream_mark_range_v1'
PAIRED_RANGE_COMPARISON = 'gegi_paired_range_comparison_v1'
PAIRED_PREFIX = 'gegi_paired_prefix_v1'
POSITION_MARK_RESPONSE = 'gegi_position_mark_response_v1'
MATCHED_CROSS_RESPONSE = 'gegi_matched_cross_response_v1'
POSITION_PAIR = 'gegi_position_pair_v1'
ALIGNED_COBALT_RESPONSE = 'gegi_aligned_cobalt_response_v1'
MIDPOINT = 'gegi_midpoint_v1'
BACKGROUND_CONTROLS = 'gegi_background_controls_v1'
POOLED_POSE_RESPONSE = 'gegi_pooled_pose_response_v1'
CONTINUOUS_SOURCE_CLOCK = 'gegi_continuous_source_clock_v1'
WEIGHTED_SOURCE_CLOCK = 'gegi_weighted_source_clock_v1'
CONTINUOUS_POSE_RANK = 'gegi_continuous_pose_rank_v1'
CONTINUOUS_RATE_PROFILE = 'gegi_continuous_rate_profile_v1'
CONTINUOUS_SPECTRA = 'gegi_continuous_spectra_v1'
CLOCK_SPECTRA = 'gegi_clock_spectra_v1'
LINE_TOPOLOGIES = 'gegi_measured_line_topologies_v1'
ORDERED_LINE_GEOMETRY = 'gegi_ordered_line_geometry_v1'
STRIP_FOOTPRINT = 'gegi_strip_footprint_v1'
STRIP_RAY_BANDS = 'gegi_strip_ray_bands_v1'
STRIP_PULSES = 'gegi_strip_pulses_v1'
THREE_VIEW_PATTERNS = 'gegi_three_view_strip_patterns_v1'
MARKED_POSE_LIKELIHOOD = 'gegi_marked_pose_likelihood_v1'
COUNT_STOP_MIXTURE = 'gegi_count_stop_mixture_v1'
SINGLE_OUTCOME = 'gegi_single_acquisition_outcome_v1'
READOUT_REGION = 'gegi_common_readout_region_v1'
LINE_SUPPORT = 'gegi_common_line_support_v1'
INVENTORY_SUPPORT = 'gegi_common_inventory_support_v1'
LINE_VALIDATION = 'gegi_common_line_validation_v1'
WINDOW_CONTRIBUTIONS = 'gegi_mixed_window_contributions_v1'
CASCADE_SUPPORT = 'gegi_common_cascade_support_v1'
COUNT_STOP_HOLDOUT = 'gegi_count_stop_holdout_v1'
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
INCIDENT_ENERGY_PROFILE = 'gegi_measured_incident_energy_profile_v1'
INCIDENT_PASSIVE_WITNESS = 'gegi_incident_passive_witness_v1'
INCIDENT_PASSIVE_TRANSFER = 'gegi_measured_passive_transfer_v1'
INCIDENT_ENERGY_INTEGRAL = 'gegi_energy_incidence_integral_v1'
INCIDENT_SOURCE = 'gegi_measured_incident_common_source_v1'
INCIDENT_FINITE_SOURCE = 'gegi_measured_incident_finite_source_v1'
POPULATION_POSITION = 'gegi_joint_population_source_position_v1'
KNOWN_SITE = 'conditional_joint_population_at_known_position_only'
MISSING_SITE = 'unavailable_joint_population_at_known_position'
KNOWN_RATES = 'conditional_discrete_rates_at_known_position_only'
POPULATION_POSITION_MODEL = 'designated_family_joint_population_position'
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
               'population_rate_selection': POPULATION_RATE_SELECTION,
               'population_empty_start': POPULATION_EMPTY_START,
               'empty_start_positions': EMPTY_START_POSITIONS,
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
               'measured_position_onset': MEASURED_POSITION,
               'clustered_source_geometry': CLUSTER_CONES,
               'clustered_source_sensitivity': CLUSTER_SENSITIVITY,
               'clustered_escape_response': CLUSTER_RESPONSE,
               'clustered_readout': CLUSTER_READOUT,
               'clustered_history': CLUSTER_HISTORY,
               'clustered_linear': CLUSTER_LINEAR,
               'two_cell_union': TWO_CELL_UNION,
               'two_cell_adc': TWO_CELL_ADC,
               'two_cell_transfer': TWO_CELL_TRANSFER,
               'quiet_clock': QUIET_CLOCK,
               'quiet_trigger': QUIET_TRIGGER,
               'two_cell_predictions': TWO_CELL_PREDICTIONS,
               'two_cell_recoil': TWO_CELL_RECOIL,
               'two_cell_terminal': TWO_CELL_TERMINAL,
               'mixed_position_activity': MIXED_POSITION_ACTIVITY,
               'prompt_mixed_position': PROMPT_MIXED_POSITION,
               'strip_activity_profile': STRIP_ACTIVITY_PROFILE,
               'two_pose_distance': TWO_POSE_DISTANCE,
               'three_pose_location': THREE_POSE_LOCATION,
               'equal_time_location': EQUAL_TIME_LOCATION,
               'continuous_pose_readout': CONTINUOUS_POSE_READOUT,
               'mixed_pose_readout': MIXED_POSE_READOUT,
               'inventory_pose_readout': INVENTORY_POSE_READOUT,
               'inventory_location': INVENTORY_LOCATION,
               'single_parent_matrix': SINGLE_PARENT_MATRIX,
               'parent_response_sets': PARENT_RESPONSE_SETS,
               'parent_mark_likelihood': PARENT_MARK_LIKELIHOOD,
               'archive_cobalt_marks': ARCHIVE_COBALT_MARKS,
               'first_interaction_map': FIRST_INTERACTION_MAP,
               'photon_strip_contrast': PHOTON_STRIP_CONTRAST,
               'line_pose_projection': LINE_POSE_PROJECTION,
               'pose_leakage_bound': POSE_LEAKAGE_BOUND,
               'cobalt_incidence': COBALT_INCIDENCE,
               'cobalt_contact_response': COBALT_CONTACT_RESPONSE,
               'cobalt_direct_parent': COBALT_DIRECT_PARENT,
               'pose_range_response': POSE_RANGE_RESPONSE,
               'pose_range_profile': POSE_RANGE_PROFILE,
               'pose_range_information': POSE_RANGE_INFORMATION,
               'marked_pose_range': MARKED_POSE_RANGE,
               'measured_mark_range': MEASURED_MARK_RANGE,
               'interior_measurement': INTERIOR_MEASUREMENT,
               'interior_stream': INTERIOR_STREAM,
               'stream_mark_range': STREAM_MARK_RANGE,
               'paired_range_comparison': PAIRED_RANGE_COMPARISON,
               'paired_prefix': PAIRED_PREFIX,
               'position_mark_response': POSITION_MARK_RESPONSE,
               'matched_cross_response': MATCHED_CROSS_RESPONSE,
               'position_pair': POSITION_PAIR,
               'aligned_cobalt_response': ALIGNED_COBALT_RESPONSE,
               'midpoint': MIDPOINT,
               'background_controls': BACKGROUND_CONTROLS,
               'pooled_pose_response': POOLED_POSE_RESPONSE,
               'continuous_source_clock': CONTINUOUS_SOURCE_CLOCK,
               'weighted_source_clock': WEIGHTED_SOURCE_CLOCK,
               'continuous_pose_rank': CONTINUOUS_POSE_RANK,
               'continuous_rate_profile': CONTINUOUS_RATE_PROFILE,
               'continuous_spectra': CONTINUOUS_SPECTRA,
               'clock_spectra': CLOCK_SPECTRA,
               'line_topologies': LINE_TOPOLOGIES,
               'ordered_line_geometry': ORDERED_LINE_GEOMETRY,
               'strip_footprint': STRIP_FOOTPRINT,
               'strip_ray_bands': STRIP_RAY_BANDS,
               'strip_pulses': STRIP_PULSES,
               'three_view_strip_patterns': THREE_VIEW_PATTERNS,
               'marked_pose_likelihood': MARKED_POSE_LIKELIHOOD,
               'count_stop_mixture': COUNT_STOP_MIXTURE,
               'single_acquisition_outcome': SINGLE_OUTCOME,
               'common_readout_region': READOUT_REGION,
               'common_line_support': LINE_SUPPORT,
               'common_inventory_support': INVENTORY_SUPPORT,
               'common_line_validation': LINE_VALIDATION,
               'mixed_window_contributions': WINDOW_CONTRIBUTIONS,
               'common_cascade_support': CASCADE_SUPPORT,
               'count_stop_holdout': COUNT_STOP_HOLDOUT,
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
               'measured_incident_energy_profile': INCIDENT_ENERGY_PROFILE,
               'measured_incident_passive_witness': INCIDENT_PASSIVE_WITNESS,
               'measured_passive_transfer': INCIDENT_PASSIVE_TRANSFER,
               'measured_energy_incidence': INCIDENT_ENERGY_INTEGRAL,
               'measured_incident_common_source': INCIDENT_SOURCE,
               'measured_incident_finite_source': INCIDENT_FINITE_SOURCE,
               'joint_population_source_position': POPULATION_POSITION,
               'source_position_holdout': SOURCE_HOLDOUT,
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
                        'Conditional terminal factors use each original ADC clock. Unknown terms stay visible.',
                        'Common-source hypotheses retain detector-relative distances and paired numerical error status.',
                        'Explicit finite support permits conditional inference with a selected-group prior and independent numerical evidence.'],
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
        dict(id=POPULATION_POSITION_MODEL, title='Source location and rates on a joint population readout',
             status='requires_separate_position_libraries_and_independent_saved_evidence',
             units=dict(positions='world mm',activity='Bq',external_emission='photons/s',time='ns'),
             supported=['Compare one family or a declared group of isotopes at separately simulated common positions.',
                        'Infer rates at one independently supplied location with an explicit rate prior.',
                        'Keep the Cs-linked Ba inventory with its parent and all other locations fixed.',
                        'Report joint position and activity sets on the original readout and optional model deposit coincidences.',
                        'Retain missing alternatives, complete population denominators and unresolved numerical comparisons.'],
             unsupported=['Repositioning a waveform, assigning measured triggers to histories or assuming trigger independence.',
                          'Continuous position or distance coverage and calibrated source precision.']),
        dict(id=POPULATION_IMPORTANCE_MODEL, title='Joint finite-population importance model',
             status='finite_importance_inference_numerically_unresolved',
             units=dict(positions='mm', time='ns', activity='Bq',external_emission='photons/s',
                        parent_mark_mass='1 / all original library roots'),
             supported=['Declared complete Cs/Co parent populations and separate initial Ba inventory with their original source libraries, clocks and zero marks.',
                        'One quiet-start ADC union for the full selected original-ID group and shared finite-anchor selection.',
                        'Fresh full-support Palm importance proposals and saved paired-population numerator/selection arithmetic, with unknown contributions and MCSE.',
                        'Explicit finite activity grids from saved complete populations, with associated initial inventory, zero marks and shared-sample numerical covariance retained.',
                        'Separate monoenergetic photon rates on a joint target that already includes the complete background libraries.',
                        'Saved zero-mark Poisson marginalization when the complete proposal and ADC factor admit that exact factorization; all zero census and nonzero unknowns remain bound.',
                        'Saved observed-ADC-cell selection decomposition only after the original fixed anchors explicitly admit the original code union.',
                        'Conditional noise products over disjoint ADC components using distinct saved noise rows, retaining complete populations as the independent outer units.'],
             unsupported=['Adding an absent photon source by reweighting an isotope-only calculation.',
                          'Resolved source position/distance, calibrated source probabilities or uncertainty coverage.',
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
    """Reuse documents and sealed binary bindings within one study read."""
    documents = {}
    files = {}
    def read(binding, *, binary=False):
        if binary:
            key = (binding['ref'], binding['sha256'])
            if key not in files:
                files[key] = _bound(root, binding)
            return files[key]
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


def _measured_profile(item, read, *, active_slots=None):
    """Read sealed numerical coordinates independently of any physical branch or source."""
    W.require(set(item)=={'ref','sha256'} and item['sha256'],'Bind the measured completion by reference and SHA256.')
    _,complete=read(item)
    W.require(complete['kind']==MEASURED_POSITION and complete['status']=='completed_measured_profile_unresolved',
              'The position and onset input must be a completed measured profile.')
    _,plan=read(complete['plan'])
    _,doc=read(complete['result'])
    _,checkpoint=read(doc['checkpoint'])
    state=doc['result']
    config=plan['configuration']
    tid=config['original_trigger_id']
    order=config['interaction_order']
    anchor=config['anchor']
    clock=plan['clock_contract']
    init=plan['initialization_source']
    obs=plan['observation_identity']
    W.require(plan['kind']==MEASURED_POSITION+'_plan' and config['kind']==MEASURED_POSITION+'_declaration'
              and doc['kind']==MEASURED_POSITION+'_result' and checkpoint['kind']==MEASURED_POSITION+'_checkpoint'
              and state['kind']==MEASURED_POSITION and state['phase']=='finished'
              and doc['plan']==checkpoint['plan']==state['plan']==complete['plan']
              and checkpoint['solver_state']==state and complete['result']==complete['artifacts']['result.json']
              and complete['artifacts']['checkpoint.json']==doc['checkpoint']
              and complete['artifacts']['accepted-arrays']==checkpoint['arrays']
              and complete['optimization_status']==state['optimization_status'] and complete['energy_face']==state['energy_face']
              and complete['source_posterior_computed'] is False and doc['exact_adc_likelihood_computed'] is False,
              'Use the sealed result, final checkpoint and accepted arrays for this measured case.')
    W.require(type(tid) is int and tid==complete['original_trigger_id']==anchor['original_trigger_id']
              ==obs['original_trigger_id']==clock['original_trigger_id'] and tid in init['selected_original_trigger_ids']
              and config['vertex_count']==complete['vertex_count']==3
              and all(type(i) is int for i in order) and sorted(order)==[0,1,2]
              and config['native_request']['sha256']==plan['native_request']['sha256']
              and plan['native_response_identity']==obs['native_response_identity']
              and plan['native_channels']==obs['native_channels']
              and anchor['full_context_prepared']==obs['full_context_prepared']
              and clock==doc['clock_contract']==complete['clock_contract'] and clock['external_origin']=='original_trigger'
              and clock['source_to_first_flight_added'] is False and clock['trigger_time_ns']==obs['trigger_time_ns']
              and clock['first_active_onset_unit']=='ns' and clock['onset_prior_applied'] is False,
              'Keep the measured ID, complete ordered slots, detector, anchor and original trigger clock.')
    point=state['accepted_free_vector']
    available=state['accepted_response_status']=='available'
    onset=point[-1] if available else None
    absolute=clock['trigger_time_ns']+onset if available else None
    W.require(len(point)==10 and all(type(v) in (int,float) and math.isfinite(v) for v in point)
              and hashlib.sha256(struct.pack('<10d',*point)).hexdigest()==state['current_arrays_sha256']['free_vector']
              and complete['accepted_first_interaction_onset_relative_ns']==doc['accepted_first_interaction_onset_relative_ns']==onset
              and complete['accepted_first_interaction_onset_absolute_ns']==doc['accepted_first_interaction_onset_absolute_ns']==absolute,
              'Use the original first active arrival relative to this trigger without adding flight time.')
    face=state['energy_face']
    stop=state['optimization_status']
    reason=None
    if not available or state['native_failure'] is not None:
        reason=stop
    elif face['status']!='regular_energy_face' or face['rank']!=3:
        reason=face['status']
    elif active_slots is None and (face['held_sites'] or face['positive_sites']!=[0,1,2]):
        reason='inactive_site_coordinates_held'
    elif active_slots is not None and sorted(order[j] for j in face['positive_sites'])!=active_slots:
        reason='requested_slots_do_not_match_active_sites'
    elif stop not in ('stopped_local_face_stationary_unresolved','stopped_small_step_unresolved',
                      'stopped_no_decrease_unresolved','stopped_max_steps_unresolved'):
        reason=stop
    else:
        energy=state['accepted_energies_keV']
        W.require(len(energy)==3 and all(math.isfinite(v) and v>=0. for v in energy)
                  and [j for j,v in enumerate(energy) if v>0.]==face['positive_sites']
                  and [j for j,v in enumerate(energy) if v==0.]==face['held_sites']
                  and plan['rail_codes']==0 and state['current_arrays_sha256']['residual'] is not None,
                  'Only positive-energy slots can supply measured coordinates.')
    source=dict(completion=item,
                plan=complete['plan'],result=complete['result'],checkpoint=doc['checkpoint'],arrays=checkpoint['arrays'],
                original_trigger_id=tid,anchor=anchor,initialization_source=init,optimization_status=stop,
                accepted_response_status=state['accepted_response_status'],accepted_steps=state['accepted_steps'],
                native_failure=state['native_failure'],linearization_pending=state['linearization_pending'],
                energy_face_status=None if face is None else face['status'],held_sites=None if face is None else face['held_sites'])
    return source,plan,point if reason is None else None,reason


def measured_chain_start(declaration, read):
    """Read a completed measured profile as positional guidance for one declared chain."""
    spec=declaration['saved_position_onset']
    branch=declaration['branch']
    order=declaration['interaction_order']
    tid=declaration['original_trigger_id']
    escape=branch=='escape'
    W.require(not {'cells','start_free_vector','saved_initialization'}.intersection(declaration)
              and type(spec) is dict and set(spec)==({'completion','last_deposit_keV'} if escape else {'completion'})
              and branch in ('absorption','escape') and type(tid) is int and declaration['vertex_count']==3
              and all(type(i) is int for i in order) and sorted(order)==[0,1,2],
              'Bind one measured completion, its physical order and a separate last deposit for escape only.')
    if escape:
        last=spec['last_deposit_keV']
        W.require(type(last) in (float,int) and math.isfinite(last) and last>0.,
                  'The escape branch requires an independently declared positive last Ge deposit in keV.')
    source,plan,point,reason=_measured_profile(spec['completion'],read)
    config=plan['configuration']
    W.require(tid==source['original_trigger_id'] and order==config['interaction_order']
              and config['geometry']==declaration['geometry']
              and config['native_request']['sha256']==declaration['native_request']['sha256']
              and declaration['full_context_prepared']==source['anchor']['full_context_prepared']
              and declaration['onset_support_ns']==source['anchor']['onset_support_ns'],
              'Keep the measured ID, ordered slots, detector and original trigger clock.')
    # The physical fitter takes coordinates in flight order, unlike the incident proposal.
    start=None if point is None else point[:9]+([last] if escape else [])+[point[-1]]
    mapping=dict(status='numerical_initialization_only' if reason is None else 'unavailable_measured_start',
                 reason=reason,vertex_count=3,interaction_order=order,branch=branch,
                 cells=config['cells'],start_free_vector=start)
    source.update(kind=PHOTON_CHAIN_FIT+'_saved_position_onset',mapping=mapping,
                  scope='Ordered positions and relative first arrival only. No profile energy, derivative, score or source probability is transferred.')
    return source,plan


def _position_start_identity(root,config,raw,plan,read):
    """Recover the same numerical start and distinguish a shared native reference from its actual ADC."""
    source,profile=measured_chain_start(raw,read)
    path,complete=read(source['completion'])
    W.require(_identity(root,config,complete,path,read)=='bound' and source==plan['initialization_source']
              and source['mapping']['status']=='numerical_initialization_only'
              and all(source[key] in plan['input_bindings'] for key in ('completion','plan','result','checkpoint','arrays'))
              and profile['observed_volts_sha256']==plan['observed_volts_sha256']
              and profile['sample_times_ns']==plan['sample_times_ns']
              and profile['sigma_V']==plan['sigma_V'] and profile['injection_energy_keV']==plan['injection_energy_keV'],
              'Keep the original measured profile, numerical stop and complete ADC evidence with this physical fit.')
    anchor=source['anchor']
    _,admission=read(anchor['anchor_admission'])
    obs=profile['observation_identity']
    event=admission['selection_event']
    W.require(anchor['anchor_admission'] in plan['input_bindings']
              and admission['original_trigger_id']==obs['original_trigger_id']
              and event['kind']=='fixed_original_trigger_anchor' and event['original_observed_passes'] is True
              and event['anchor_index']==obs['anchor_index'],
              'The measured initialization must preserve admission of the same original anchor.')
    if admission['kind']=='gegi_full_context_anchor_selection_mass_v1':
        W.require(plan['observation_identity']==obs and admission['measurement_contract']==obs['original_measurement_contract'],
                  'Keep the direct original-context observation unchanged.')
        return False
    W.require(admission['kind']=='gegi_finite_parent_history_evaluation_v1',
              'Use a saved original-anchor admission with a known observation contract.')
    _,hypothesis=read(source['initialization_source']['hypothesis'])
    _,center=read(hypothesis['observation'])
    full=center['full_context_identity']
    target=admission['common_target']
    saved=target['observation']
    frames=target['conditioning_frame_definition']
    _,reference=read(anchor['full_context_prepared'])
    channel_plan=admission['original_native_channel_plan']
    expected=dict(obs,native_plan=channel_plan,sample_times_from_trigger_ns_sha256=full['sample_times_from_trigger_ns_sha256'])
    W.require(plan['observation_identity']==expected and admission['common_target_sha256']==W.digest(target)
              and channel_plan in reference['input_bindings'] and channel_plan in plan['input_bindings']
              and saved['reference']==obs['reference']==admission['observation_reference']
              and saved['reference']['original_trigger_id']==reference['original_trigger_id']
              and saved['full_context_prepared']==admission['full_context_prepared']==anchor['full_context_prepared']
              and saved['observed']==obs['observed']==admission['observed'] and saved['observed'] in plan['input_bindings']
              and all(saved[key]==obs[key] for key in ('archive','original_trigger_id','trigger_time_ns',
                  'original_archive_adc_sha256','original_archive_record_sha256','full_shape','selected_original_trigger_ids'))
              and saved['sample_time_from_trigger_ns']==obs['sample_times_from_trigger_ns']==plan['sample_times_ns']
              and frames['pre_indices']==obs['pre_indices'] and frames['onset_support_ns']==anchor['onset_support_ns']
              and target['selection_event']==event and target['native_channels']==obs['native_channels']
              and target['native_response_identity']==obs['native_response_identity'],
              'Use the reference only for detector provenance. The actual event supplies all codes, times and pre frames.')
    return True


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


def _incident_profile(root,read,spec,request,center_plan,event,anchor,group,choice):
    """Map an ordered measured point back to the original three numerical slots."""
    item=request['completion']
    if item is None:
        return None,dict(completion=None,reason='missing_measured_completion')
    slots=request.get('active_slots')
    try:
        source,profile,point,reason=_measured_profile(item,read,active_slots=slots)
        _bound(root,source['arrays'])
        _,decl=read(profile['declaration'])
    except FileNotFoundError as exc:
        return None,dict(completion=item,reason='missing_measured_input',
                         missing_ref=Path(exc.filename).relative_to(root).as_posix())
    _,experiment=read(spec['physical_context_experiment'])
    init=source['initialization_source']
    selected=dict(hypothesis_result=request['hypothesis_result'],alternative_index=request['alternative_index'])
    order=decl['interaction_order']
    start=[v for slot in order for v in choice['positions_mm'][slot]]+[choice['onset_relative_to_trigger_ns']]
    saved=event['observation']['full_context_identity']
    obs=profile['observation_identity']
    calibration=center_plan['center_calibration_identity']
    times=profile['sample_times_ns']
    W.require(source['original_trigger_id']==event['original_trigger_id']==request['original_trigger_id']
              and source['anchor']==anchor and decl['initialization']==spec['initialization']
              and init['selected_original_trigger_ids']==spec['selected_original_trigger_ids']
              and init['group']==group['result'] and init['hypothesis']==selected['hypothesis_result']
              and init['alternative_index']==selected['alternative_index'] and decl['saved_initialization']==selected
              and profile['configuration']==dict(decl,cells=choice['cells'],start_free_vector=start,vertex_count=3)
              and profile['observation']==event['observation']['arrays']
              and obs['archive']==center_plan['candidate_archive'] and obs['trigger_time_ns']==saved['trigger_time_ns']
              and obs['original_archive_adc_sha256']==saved['archive_adc_sha256']
              and obs['original_archive_record_sha256']==saved['archive_record_sha256']
              and obs['full_shape']==saved['full_shape']==[34,len(times)] and obs['sample_times_from_trigger_ns']==times
              and hashlib.sha256(struct.pack(f'<{len(times)}d',*times)).hexdigest()==saved['sample_times_from_trigger_ns_sha256']
              and obs['native_channels']==calibration['channels']
              and obs['native_response_identity']==calibration['native_response_identity']
              and decl['geometry']==experiment['physical_inputs']['geometry']
              and profile['coordinate_evidence']['status']=='verified_exact_identity'
              and profile['coordinate_evidence']['positions_copied_without_transform'] is True,
              'Bind this exact measured start, slot assignment, original ADC, detector frame and clock.')
    receipt=dict(completion=item,reason=reason,interaction_order=order,
                 **{k:source[k] for k in ('optimization_status','accepted_response_status','accepted_steps',
                     'linearization_pending','energy_face_status','held_sites','native_failure')})
    if slots is not None:
        receipt.update(active_slots=slots,center_only_slots=[j for j in range(3) if j not in slots])
    if point is None:
        return None,receipt
    # order[j] is a slot index, not a strip pair. Repeated cells stay distinct.
    positions=list(choice['positions_mm'])
    for j,slot in enumerate(order):
        if slots is None or slot in slots:
            positions[slot]=point[3*j:3*j+3]
    return positions,receipt


def incident_guides(root,spec,read,center_plan,events):
    """Retain one equally weighted component per original alternative, in its saved order."""
    requests={}
    if 'measured_position_guides' in spec:
        declared=spec['measured_position_guides']
        W.require(type(declared) is list and declared,'Explicitly list each requested measured position update.')
        for req in declared:
            W.require(set(req)-{'active_slots'}=={'original_trigger_id','hypothesis_result','alternative_index','completion'}
                      and type(req['original_trigger_id']) is int and type(req['alternative_index']) is int
                      and req['alternative_index']>=0 and set(req['hypothesis_result'])=={'ref','sha256'},
                      'Use a bound hypothesis, its original ID, a zero-based alternative and a measured completion.')
            if 'active_slots' in req:
                slots=req['active_slots']
                W.require(type(slots) is list and 0<len(slots)<3 and all(type(j) is int and 0<=j<3 for j in slots)
                          and slots==sorted(set(slots)),'Name the positive original slots for a partial numerical guide.')
            key=(req['original_trigger_id'],req['hypothesis_result']['ref'],req['alternative_index'])
            W.require(key not in requests,'An alternative can have only one declared position update.')
            requests[key]=req
    rosters={}
    updates=[]
    for event,anchor in zip(events,spec['anchors'],strict=True):
        tid=event['original_trigger_id']
        group,=[g for g in event['groups'] if g['summary']['site_count']==3]
        guides=[]
        for row,h in zip(group['summary']['hypotheses'],group['hypotheses'],strict=True):
            index=h['hypothesis']['hypothesis_index']
            for i,choice in enumerate(h['initialization']['alternatives']):
                guide=dict(hypothesis_index=index,alternative_index=i,positions_mm=choice['positions_mm'])
                req=requests.pop((tid,row['result']['ref'],i),None)
                if req is not None:
                    W.require(req['hypothesis_result']==row['result'] and choice['cells']==h['hypothesis']['cells'],
                              'Keep the original hypothesis hash and the complete strip-slot assignment.')
                    positions,receipt=_incident_profile(root,read,spec,req,center_plan,event,anchor,group,choice)
                    guide.update(center_positions_mm=choice['positions_mm'],positions_mm=positions,profile=receipt)
                    updates.append(dict(original_trigger_id=tid,guide_index=len(guides),hypothesis_index=index,
                                        alternative_index=i,completion=receipt['completion'],reason=receipt['reason'],
                                        optimization_status=receipt.get('optimization_status')))
                    if 'active_slots' in req:
                        updates[-1]['active_slots']=req['active_slots']
                guides.append(guide)
        W.require(tid==anchor['original_trigger_id'] and tid not in rosters and
                  len(guides)==group['summary']['alternative_count']>0,
                  'Require the full measured guide set for every original ID.')
        rosters[tid]=guides
    W.require(not requests and list(rosters)==spec['selected_original_trigger_ids'],
              'Every requested guide must match one saved alternative in this original group.')
    if not updates:
        return rosters,None
    unavailable=[v for v in updates if v['reason'] is not None]
    summary=dict(status='unavailable_measured_guidance' if unavailable else 'measured_positions_only',
                 unavailable_count=len(unavailable),updates=updates,
                 scope='Only spatial proposal means change. The full uniform mixture, six permutations and independent time law remain.')
    if 'measured_component' in spec['proposal']:
        summary.update(measured_component=spec['proposal']['measured_component'],
                       scope='Full spatial mixture over all six permutations. Only measured slots use the fitted component scale. The time law is unchanged.')
    return rosters,summary


def check_incident_guides(root,spec,plan,read):
    """Reopen the actual mixture without drawing, evaluating q or calling the native solver."""
    if 'measured_position_guides' not in spec:
        W.require('position_guidance' not in plan and all('profile' not in g for e in plan['events'] for g in e['guides']),
                  'A center-only declaration cannot acquire measured profile updates.')
        return
    _,complete=read(spec['initialization'])
    center,_,events=_chain_initialization(root,complete,read)
    rosters,summary=incident_guides(root,spec,read,center,events)
    W.require(summary==plan['position_guidance'] and summary['unavailable_count']==0
              and center['candidate_archive']==plan['archive'] and complete['selected_original_trigger_ids']==list(rosters)
              and [e['original_trigger_id'] for e in plan['events']]==list(rosters)
              and all(e['guides']==rosters[e['original_trigger_id']] and e['anchor']==a
                      and e['archive_adc_sha256']==raw['observation']['full_context_identity']['archive_adc_sha256']
                      and e['archive_record_sha256']==raw['observation']['full_context_identity']['archive_record_sha256']
                      and e['trigger_time_ns']==raw['observation']['full_context_identity']['trigger_time_ns']
                      for e,a,raw in zip(plan['events'],spec['anchors'],events,strict=True)),
              'Preserve the complete position proposal and every requested measured update on reopening.')


def incident_profile_inputs(root,read,cfg):
    """Keep original slot identities. Centre-only slots remain explicit geometry hypotheses."""
    _,guide=read(cfg['position_guide'])
    _,inputs=read(guide['inputs'])
    _,base=read(inputs['basis_declaration'])
    spec=dict(base,measured_position_guides=inputs['measured_position_guides'])
    events=guide['events']
    W.require(cfg['kind']==INCIDENT_ENERGY_PROFILE+'_declaration' and base['source_model']==INCIDENT_MODEL
              and base['time_reference']=='first_active' and cfg['selected_original_trigger_ids']==base['selected_original_trigger_ids']
              and guide['active_draws']==0 and cfg['clock']=='saved_first_active_relative_ns',
              'Use one fixed measured coordinate hypothesis per original trigger on its own clock.')
    check_incident_guides(root,spec,dict(guide,archive=events[0]['archive']),read)
    choices=[]
    for event,entry in zip(events,cfg['cases'],strict=True):
        index=entry['guide_index']
        W.require(entry['original_trigger_id']==event['original_trigger_id'] and type(index) is int
                  and 0<=index<len(event['guides']),'Bind each ordered original ID and guide index.')
        choice=event['guides'][index]
        profile=choice['profile']
        W.require(profile['completion']==entry['completion'] and not profile['reason']
                  and profile.get('center_only_slots',[])==entry['hypothetical_center_slots'],
                  'Declare each held slot explicitly as a hypothetical centre only.')
        choices.append(choice)
    return events,spec,choices


def incident_source_inputs(root,phase_item,read,config=None):
    """Authenticate the two saved estimators and the detector frame without running a producer."""
    W.require(set(phase_item)=={'ref','sha256'} and phase_item['sha256'],'Bind a sealed incident phase result.')
    _,phase=read(phase_item)
    W.require(phase['kind']==INCIDENT_PHASE,'Use a period-summed result with its bound original integral.')
    _,original=read(phase['original'])
    _,prepared=read(phase['prepared'])
    _,plan=read(prepared['plan'])
    spec=plan['configuration']
    ids=spec['selected_original_trigger_ids']
    points=spec['source_points']
    if config is None:
        config=dict(original_trigger_ids=ids,source_points=points,source_model=spec['source_model'],
                    acquisition=dict(candidate_archive=plan['archive']))
    W.require(_incident_identity(root,config,phase,read)=='bound'
              and phase['source_model']==original['source_model']==INCIDENT_MODEL
              and spec['time_reference']=='first_active' and phase['summary']['original_outer_count_unchanged'] is True
              and phase['summary']['old_noise_reused'] is True and len(set(ids))==len(ids)>0
              and len({p['id'] for p in points})==len(points)>0,
              'Preserve the same ADC group, incident model, source roster and original numerical draws.')
    geometry=plan['geometry_identity']
    _,asset=read(geometry['asset'])
    _bound(root,geometry['geometry'])
    origin=geometry['coordinate_transform']['translation_global_mm']
    W.require(geometry['coordinate_frame']=='canonical_transport_world_mm' and geometry['length_unit']=='mm'
              and geometry['canonical_gdml_sha256']==geometry['geometry']['sha256']
              and asset['coordinate_convention'].startswith('Canonical crystal centre is global origin')
              and origin==[0,0,0] and all(len(p['source_mm'])==3 and all(type(v) in (int,float) and math.isfinite(v)
                    for v in p['source_mm']) for p in points),
              'Require the declared world coordinates in mm and the bound crystal centre.')
    if 'source_grid_origin' in spec:
        _bound(root,spec['source_grid_origin'])
    identity=dict(original=phase['original'],phase_result=phase_item,prepared=phase['prepared'],plan=prepared['plan'],
                  archive=plan['archive'],selected_original_trigger_ids=ids,source_model=INCIDENT_MODEL,
                  source_points=points,source_grid_origin=spec.get('source_grid_origin'),
                  coordinate_frame=geometry['coordinate_frame'],crystal_center_mm=origin,geometry=geometry['geometry'],
                  detector_asset=geometry['asset'],original_draws_per_event=spec['proposal']['count_per_event'],
                  position_guidance=plan.get('position_guidance'))
    return identity,plan,prepared,dict(original=original,period_sum=phase)


def _incident_source_identity(root,config,value,read):
    identity,_,_,stages=incident_source_inputs(root,value['inputs']['phase_result'],read,config)
    ids=identity['selected_original_trigger_ids']
    n=identity['original_draws_per_event']
    summary=value['summary']
    terms={}
    for r in stages['original']['rows']:
        terms.setdefault((r['source_id'],r['original_trigger_id'],r['sample_index']),[]).append(r['index'])
    W.require(identity==value['inputs'] and value['status']==summary['status']=='numerically_unresolved'
              and [row['source'] for row in value['hypotheses']]==identity['source_points']
              and summary['original_draws_per_event']==n and summary['original_ids']==ids
              and summary['tested_distances_mm']==sorted({h['distance_from_crystal_center_mm'] for h in value['hypotheses']})
              and summary['position_guidance']==identity['position_guidance']
              and summary['joint_status_by_estimator']=={label:{row['source']['id']:row['joint']['status']
                  for row in parent['sources']} for label,parent in stages.items()}
              and all(summary[k] is None for k in ('source_position_mm','source_distance_mm','uncertainty'))
              and summary['ranked'] is False and summary['uncertainty_status']=='unavailable'
              and all(value[k]==0 for k in ('new_native','new_transport','new_adc','new_draws','new_selection')),
              'Keep the tested source coordinates separate from any inferred position or statistical interval.')
    for index,h in enumerate(value['hypotheses']):
        W.require(h['distance_from_crystal_center_mm']==math.dist(h['source']['source_mm'],identity['crystal_center_mm']),
                  'Use the original crystal-centred distance in mm.')
        for label,parent in stages.items():
            saved=parent['sources'][index]
            data=h[label]
            W.require(data['dependence']==parent['dependence'] and data['joint']==saved['joint']
                      and data['events']==saved['events'] and [e['original_trigger_id'] for e in data['events']]==ids
                      and [e['original_trigger_id'] for e in data['paired_errors']]==ids
                      and ((n>1 and saved['joint']['log_ratio'] is not None) or
                           (data['joint_error']['log_ratio_mcse'] is None and data['joint_error']['ln_log_ratio_mcse'] is None)),
                      'Keep each saved original and period-summed event, dependence status and joint result.')
            for error,event in zip(data['paired_errors'],data['events'],strict=True):
                W.require(error['population_count']==n and len(error['outer_terms'])==n
                          and [v['sample_index'] for v in error['outer_terms']]==list(range(n))
                          and all(v['term_indices']==terms[h['source']['id'],event['original_trigger_id'],v['sample_index']]
                                  for v in error['outer_terms'])
                          and sum(len(v['term_indices']) for v in error['outer_terms'])==event['term_count']
                          and ((n>1 and event['ratio_available']) or error['first_order_log_ratio_mcse'] is None),
                          'Retain the original outer denominator and missing error status.')
    for (a,b),pair in zip(combinations(value['hypotheses'],2),value['paired_source_contrasts'],strict=True):
        W.require(pair['source_ids']==[a['source']['id'],b['source']['id']],'Preserve the declared source pair order.')
        for label in stages:
            row=pair[label]
            error=row['numerical_error']
            x,y=a[label]['joint']['log_ratio'],b[label]['joint']['log_ratio']
            available=error['status']=='empirical_first_order_only'
            W.require([e['original_trigger_id'] for e in row['event_errors']]==ids
                      and all(e['population_count']==n for e in row['event_errors'])
                      and (not available or (n>1 and x is not None and y is not None
                           and all(e['status']=='available_first_order_empirical_log_moment' for e in row['event_errors'])))
                      and row['conditional_log_difference']==(x-y if available else None)
                      and (available or (error['log_ratio_mcse'] is None and error['ln_log_ratio_mcse'] is None)),
                      'Require paired event evidence before exposing a numerical source contrast.')
    return 'bound'


def _finite_source_identity(root,config,value,read):
    """Bind the two saved runs and the complete discrete support without deriving a posterior on reopen."""
    _,decl=read(value['declaration'])
    W.require(value['kind']==INCIDENT_FINITE_SOURCE and decl['kind']==INCIDENT_FINITE_SOURCE+'_declaration'
              and decl['primary']==value['primary'] and decl['independent_check']==value['independent_check']
              and all(value[k]==0 for k in ('new_native','new_transport','new_adc','new_draws','new_selection')),
              'Keep the original finite source declaration and existing evidence only.')
    report=value['summary']
    checks=value['checks']
    inputs=value['inputs']
    points=inputs['source_points']
    ids=inputs['selected_original_trigger_ids']
    eligible=value['status']=='conditional_finite_source_only'
    W.require(value['status']==report['status'] and report['original_ids']==ids and report['ranked'] is False
              and report['quadrature_bias']=='unassessed_fixed_rule' and report['calibrated_coverage'] is False
              and report['unresolved_pairs']==[c['source_ids'] for c in checks['contrasts'] if not c['separated']],
              'Retain every original event and the actual conditional model status.')
    for lane in ('primary','independent_check'):
        item=decl[lane]
        if item is None:
            W.require(lane=='independent_check' and checks[lane] is None and not eligible,
                      'An unavailable independent check cannot support a posterior.')
            continue
        _,run=read(item)
        _,phase=read(run['inputs']['phase_result'])
        _,plan=read(run['inputs']['plan'])
        _,scores=read(phase['scores'])
        _,noise=read(scores['declaration'])
        _,columns=read(scores['columns'])
        _,rule=read(columns['declaration'])
        start=noise['first_noise_seed']
        streams=checks[lane]['streams']
        W.require(run['kind']==INCIDENT_SOURCE and _incident_source_identity(root,config if lane=='primary' else None,run,read)=='bound'
                  and all(checks[lane][k]==run['inputs'][k] for k in ('phase_result','prepared','plan'))
                  and checks[lane]['scores']==phase['scores'] and streams['outer_seed']==plan['configuration']['proposal']['seed']
                  and streams['outer_count']==run['inputs']['original_draws_per_event']
                  and streams['draws_per_node']==noise['draws_per_node']
                  and streams['noise_seed_range']==[start,start+(rule['energy_order']+1)*len(phase['rows'])]
                  and (lane!='primary' or run['inputs']==inputs),
                  'Each estimate must come from the exact bound common-source evidence.')
        if eligible:
            W.require(all(run['inputs'][k]==inputs[k] for k in ('source_model','source_points','selected_original_trigger_ids',
                      'archive','geometry','crystal_center_mm','detector_asset')) and run['inputs']['original_draws_per_event']>1
                      and all(h['period_sum']['dependence']=='isolated_independent_photons'
                              and h['period_sum']['joint']['log_ratio'] is not None
                              and h['period_sum']['joint_error']['status']=='empirical_first_order_only'
                              and all(e['ratio_available'] and not e['unbounded_pre_indices']
                                      and not e['numerator_unknown_indices'] and not e['selection_unknown_indices']
                                      for e in h['period_sum']['events']) for h in run['hypotheses']),
                      'A quantitative result requires both complete joint models on the same support.')
    if not eligible:
        W.require(value['status']=='unavailable_finite_source' and report['reasons']
                  and report['uncertainty_status']=='unavailable'
                  and all(report[k] is None for k in ('source_position_mm','source_distance_mm','uncertainty','distance_distribution')),
                  'An unsupported finite model cannot supply a position or interval.')
        return 'bound'
    left,right=checks['primary'],checks['independent_check']
    a,b=left['streams'],right['streams']
    lo,hi=a['noise_seed_range']
    low,high=b['noise_seed_range']
    W.require(checks['same_target'] is True and checks['disjoint_streams'] is True
              and left['target_sha256']==right['target_sha256'] and a['outer_seed']!=b['outer_seed']
              and (hi<=low or high<=lo) and all(left[k]['sha256']!=right[k]['sha256'] for k in ('phase_result','prepared','scores'))
              and [e['source_id'] for e in checks['joint']]==[p['id'] for p in points]
              and [(e['source_id'],e['original_trigger_id']) for e in checks['events']]==[(p['id'],i) for p in points for i in ids]
              and [c['source_ids'] for c in checks['contrasts']]==[[p['id'],q['id']] for p,q in combinations(points,2)]
              and all(e['within_two_mcse'] and e['mcse_at_most_one'] for group in ('events','joint','contrasts') for e in checks[group]),
              'Preserve the disjoint numerical streams and all source, event and paired contrast checks.')
    if 'contrast_reference_id' in checks:
        ref=points[0]['id']
        W.require(checks['contrast_reference_id']==ref and all(
            [event['original_trigger_id'] for event in c[lane]]==ids
            for c in checks['contrasts'] if c['source_ids'][0]==ref for lane in ('primary_events','check_events')),
            'Use one reference position with both complete original trigger rosters.')
        parts=report['uncertainty']['numerical_integration']['mean_comparison']['trigger_components']
        for lane,design in (('primary',a),('independent_check',b)):
            if parts[lane] is not None:
                W.require([(r['original_trigger_id'],r['draw_count']) for r in parts[lane]]
                          ==[(tid,design['outer_count']) for tid in ids],
                          'Keep contributions on their original independent trigger streams.')
    paths=report.get('incident_paths')
    if paths:
        _,source_plan=read(inputs['plan'])
        law=source_plan['configuration']
        energies=law['incident_lines_keV']
        W.require([e['original_trigger_id'] for e in paths['events']]==ids
                  and [(l['incident_keV'],l['mass']) for l in paths['emitted_lines']]
                  ==list(zip(energies,law['line_masses'],strict=True)),
                  'Keep the original triggers and the declared mixture per emitted photon.')
        def recover_position(location,rows,field,yes,no):
            if location.get('status')!='conditional_on_group_path':
                return
            on,off=(location[state]['positions'] for state in ('present','absent'))
            W.require(all(x['id']==y['id']==p['id'] and x['source_mm']==y['source_mm']==p['source_mm']
                          and math.isclose(math.exp(yes+x[field])+math.exp(no+y[field]),math.exp(p[field]),
                                           rel_tol=0.,abs_tol=1.e-12)
                          for x,y,p in zip(on,off,rows,strict=True)),
                      'Mix the two alternatives back to the same position distribution.')
        partition=paths.get('group_paths')
        lines=paths.get('group_lines')
        if lines:
            W.require(len(ids)>1 and len(energies)>1 and [r['incident_keV'] for r in lines['uniform']]==energies,
                      'Keep the original emission lines in the whole-group partition.')
        if partition is not None:
            names={'direct_absorbed','passive_only','escape_only','same_photon'}
            if len(ids)>1:
                names.add('distinct_photons_only')
            W.require(set(partition)==names,'Keep the group paths allowed by the original photon count.')
        for lane,field in (('primary','log_probability'),('independent_check','independent_log_probability')):
            if paths['events'][0].get('energy'):
                records=[e['energy'][lane]['components'] for e in paths['events']]
                if len(ids)>1:
                    group=paths['group_energy'][lane]['components']
                    W.require(all(math.isclose(math.fsum(r[k][stage] for r in records),group[k][stage],
                                              rel_tol=1.e-11,abs_tol=1.e-10)
                                  for k in group for stage in ('after_selection','after_readout')),
                              'Keep the energy of each original trigger in the group total.')
                for record in records:
                    for stage in ('after_selection','after_readout'):
                        total=math.fsum(record[k][stage] for k in ('active_deposited_keV','passive_deposited_keV','outgoing_keV'))
                        W.require(math.isclose(record['incident_keV'][stage],total,rel_tol=1.e-11,abs_tol=1.e-10),
                                  'Retain passive recoil and escaped energy alongside active Ge deposits.')
            if lines:
                contrast=lines['mixed']
                recover_position(contrast['locations'],value['positions'],field,*contrast[lane]['readout_log_masses'])
                for stage in ('selection_log_masses','readout_log_masses'):
                    terms=[r['estimate'][lane][stage][0] for r in lines['uniform']]
                    terms.append(contrast[lane][stage][0])
                    W.require(math.isclose(math.fsum(math.exp(x) for x in terms if x is not None),
                                          1.,abs_tol=1.e-12,rel_tol=0.),'Keep every single-line and mixed-line group.')
            for key in ('at_least_one_passive','at_least_one_escape','passive_and_escape'):
                if key in paths:
                    pair=paths[key]
                    recover_position(pair.get('locations',{}),value['positions'],field,*pair[lane]['readout_log_masses'])
            if partition is None:
                continue
            both=paths['passive_and_escape']
            for stage in ('selection_log_masses','readout_log_masses'):
                def probability(row):
                    z=row[lane][stage][0]
                    return math.exp(z) if z is not None else 0.
                mass={key:probability(row) for key,row in partition.items()}
                together=mass['same_photon']+mass.get('distinct_photons_only',0.)
                share=both.get('same_given_both',{}).get(lane)
                if share and share['status']=='conditional_empirical_only':
                    term=share[stage.removesuffix('_log_masses')]
                    W.require(math.isclose(together*math.exp(term['log_probability']),mass['same_photon'],
                                           rel_tol=0.,abs_tol=1.e-12),
                              'The conditional shared-photon probability uses all groups with both processes.')
                W.require(all(math.isclose(x,y,rel_tol=0.,abs_tol=1.e-12) for x,y in (
                          (math.fsum(mass.values()),1.),(together,probability(both)),
                          (together+mass['passive_only'],probability(paths['at_least_one_passive'])),
                          (together+mass['escape_only'],probability(paths['at_least_one_escape'])))),
                          'The exclusive photon paths must reproduce the joint and both marginal masses.')
            if both.get('photon_locations',{}).get('status')=='conditional_on_group_path':
                total=both[lane]['readout_log_masses'][0]
                within=[partition[k][lane]['readout_log_masses'][0]-total for k in ('same_photon','distinct_photons_only')]
                recover_position(both['photon_locations'],both['locations']['present']['positions'],field,*within)
        for event in paths['events']:
            families,terminals=event['paths'],event['terminals']
            joint={(c['family'],c['terminal']):c['estimate'] for c in event['joint']}
            W.require(set(families)=={'direct','G4_Al','G4_AIR'} and set(terminals)=={'absorption','escape'}
                      and [l['incident_keV'] for l in event['lines']]==(energies if len(energies)>1 else [])
                      and all([(c['family'],c['terminal']) for c in l['joint']]==list(joint) for l in event['lines'])
                      and len(event['joint'])==6 and set(joint)=={(f,b) for f in families for b in terminals},
                      'Keep each incident path and terminal branch together once.')
            for lane in ('primary','independent_check'):
                for stage in ('selection_log_masses','readout_log_masses'):
                    def mass(item):
                        z=item[lane][stage][0]
                        return 0. if z is None else math.exp(z)
                    cells={key:mass(item) for key,item in joint.items()}
                    def close(x,y):
                        return math.isclose(x,y,rel_tol=0.,abs_tol=1.e-14)
                    W.require(close(math.fsum(cells.values()),1.)
                              and all(close(mass(item),math.fsum(v for k,v in cells.items() if name in k))
                                      for name,item in (*families.items(),*terminals.items())),
                              'Retain both marginals of the same conditional path distribution.')
                    if event['lines']:
                        by_line=[[mass(c['estimate']) for c in line['joint']] for line in event['lines']]
                        W.require(all(close(math.fsum(row),mass(line['estimate']))
                                      for row,line in zip(by_line,event['lines'],strict=True))
                                  and all(close(math.fsum(col),v)
                                          for col,v in zip(zip(*by_line,strict=True),cells.values(),strict=True)),
                                  'Sum the joint line and path probabilities over the original emission support.')
    return _discrete_identity(value,decl['conditioned_prior'],'exhaustive_positions_given_selected_group_and_pre_frames')


def distance_distribution(rows,*,include_prior=False):
    """Group the positions by radius once, in the declared position order."""
    groups={}
    for row in rows:
        groups.setdefault(row['distance_mm'],[]).append(row)
    result=[]
    for d,group in sorted(groups.items()):
        p=math.fsum(r['probability'] for r in group)
        row=dict(distance_mm=d,ids=[r['id'] for r in group],probability=p)
        if include_prior:
            mass=math.fsum(r['prior_mass'] for r in group)
            row.update(prior_mass=mass,log_probability_change=math.log(p)-math.log(mass) if len(groups)>1 else 0.)
        result.append(row)
    return result


def position_comparison(rows,contrasts):
    """Use direct contrasts with the primary mode, without transitive decisions."""
    points={p['id']:p for p in rows}
    top=max(rows,key=lambda p:p['log_probability'])
    ref=top['id']
    pairs=[]
    for c in contrasts:
        left,right=c['source_ids']
        if ref not in (left,right):
            continue
        other=points[right if ref==left else left]
        sign=1. if ref==left else -1.
        a=top['log_probability']-other['log_probability']
        b=(top['independent_log_probability']-other['independent_log_probability']
           if 'independent_log_probability' in top else a+sign*c['log_check_minus_primary'])
        prior=math.log(top['prior_mass'])-math.log(other['prior_mass'])
        ea,eb=c['primary_mcse'],c['check_mcse']
        pairs.append(dict(alternative_id=other['id'],primary_log_odds=a,check_log_odds=b,
                          prior_log_odds=prior,observation_log_change=a-prior,primary_mcse=ea,check_mcse=eb,
                          separated=a>2.*ea and b>2.*eb))
    unresolved=[c['alternative_id'] for c in pairs if not c['separated']]
    return dict(reference_id=ref,status='undecided' if unresolved else 'separated',
                competing_ids=unresolved,contrasts=pairs)


def radial_status(radii,contrasts):
    if len(radii)==1:
        return 'fixed'
    top=max(r['probability'] for r in radii)
    unique=sum(r['probability']==top for r in radii)==1
    return 'separated' if unique and all(c['separated'] for c in contrasts) else 'undecided'


def _mean_error_identity(error,constant,field):
    status=error['status']
    se=error[field]
    logse=error['ln_'+field]
    if constant:
        valid=status=='constant_on_declared_support' and se==0. and logse is None
    elif status=='first_order_empirical_only':
        valid=se is not None and math.isfinite(se) and se>0. and math.isfinite(logse)
    elif status in ('linear_underflow','linear_overflow'):
        valid=se is None and logse is not None and math.isfinite(logse)
    else:
        valid=status=='unavailable_zero_empirical_variance' and se is None and logse is None
    W.require(valid,'Keep unavailable sampling errors distinct from a mean fixed by the support.')


def _discrete_identity(value,prior,kind):
    inputs=value['inputs']
    points=inputs['source_points']
    report=value['summary']
    rows=value['positions']
    W.require(not report['reasons'] and report['uncertainty_status']=='conditional_discrete_posterior_only'
              and prior['kind']==kind
              and 0.<report['uncertainty']['credible_mass']==prior['credible_mass']<=1.
              and math.isclose(math.fsum(m['mass'] for m in prior['points']),1.,rel_tol=0.,abs_tol=1.e-14)
              and len(rows)==len(points)==len(prior['points']) and len(points)>1
              and len({tuple(p['source_mm']) for p in points})==len(points)
              and all(r['id']==p['id']==m['id'] and r['source_mm']==p['source_mm']==m['source_mm']
                      and r['prior_mass']==m['mass']>0. and r['probability']>0.
                      and r['distance_mm']==math.dist(p['source_mm'],inputs['crystal_center_mm'])
                      for r,p,m in zip(rows,points,prior['points'],strict=True))
              and math.isclose(math.fsum(r['probability'] for r in rows),1.,rel_tol=0.,abs_tol=1.e-14)
              and report['distance_distribution']==distance_distribution(rows,include_prior='log_probability_change' in rows[0]),
              'Bind the complete position law and the probability of each radius.')
    radii=report['distance_distribution']
    if 'position_comparison' in report:
        W.require(report['position_comparison']==position_comparison(rows,value['checks']['contrasts']),
                  'Keep position choices tied to the same prior and both paired integrations.')
    interval=report['uncertainty'].get('distance_interval_mm')
    numerical=report['uncertainty'].get('numerical_integration')
    if numerical is not None:
        ids=[r['id'] for r in rows]
        incident=value['kind']==INCIDENT_FINITE_SOURCE
        coupling='shared_positions_within_original_trigger' if incident else value['checks']['numerical_coupling']
        def expected_streams(lane):
            if incident:
                count=value['checks'][lane]['streams']['outer_count']
                return [dict(stream=tid,source_ids=ids,original_count=count) for tid in inputs['selected_original_trigger_ids']]
            if coupling=='paired_by_population':
                return [dict(stream='joint_population',source_ids=ids,original_count=value['hypotheses'][0][lane]['population_count'])]
            return [dict(stream=h['source']['id'],source_ids=[h['source']['id']],original_count=h[lane]['population_count'])
                    for h in value['hypotheses']]
        W.require(numerical['kind']=='primary_posterior_mean_integration_error'
                  and numerical['coupling']==coupling and numerical['streams']==expected_streams('primary')
                  and numerical['reference_id']==max(rows,key=lambda r:r['log_probability'])['id']
                  and set(numerical['coordinates'])=={'x','y','z','distance'},
                  'Retain the actual primary numerical groups and the four distinct posterior means.')
        for k,name in enumerate(('x','y','z','distance')):
            constant=len({(*r['source_mm'],r['distance_mm'])[k] for r in rows})==1
            _mean_error_identity(numerical['coordinates'][name],constant,'mcse_mm')
            second=numerical.get('mean_comparison',{}).get('coordinates')
            if second:
                item=second[name]
                W.require(item['primary_mm']==[*report['source_position_mm'],report['source_distance_mm']][k]
                          and item['difference_mm']==item['independent_mm']-item['primary_mm'],
                          'Keep the two position estimates and their signed difference in world mm.')
                _mean_error_identity(item['independent_error'],constant,'mcse_mm')
        for lane in (numerical,numerical.get('mean_comparison'),report.get('forward_library_error')):
            if lane and 'mean_covariance' in lane:
                pairs=lane['mean_covariance']
                W.require([p['axes'] for p in pairs]==[list(k) for k in combinations(('x','y','z','distance'),2)]
                          and all((p['sign'] in (-1,1))==(p['ln_abs_covariance_mm2'] is not None)
                                  and (p['correlation'] is None or -1.<=p['correlation']<=1.) for p in pairs),
                          'Keep all six signed cross terms of the coordinate and radius means.')
        comparison=numerical.get('distance_comparison')
        if comparison:
            ref=max(radii,key=lambda r:r['probability'])['distance_mm']
            support=[r['distance_mm'] for r in radii]
            W.require(comparison['reference_mm']==ref and comparison['independent_streams']==expected_streams('independent_check')
                      and comparison['status']==radial_status(radii,comparison['contrasts'])
                      and [c['alternative_mm'] for c in comparison['contrasts']]==[d for d in support if d!=ref],
                      'Bind both numerical runs to the original radii and sample counts.')
            for lane in (comparison['primary'],comparison['independent_check'],
                         (report.get('forward_library_error') or {}).get('distance_errors',[])):
                if not lane:
                    continue
                W.require([r['distance_mm'] for r in lane]==support,'Keep each radius in its original units and order.')
                for item,radius in zip(lane,radii,strict=True):
                    W.require([m['id'] for m in item['positions']]==radius['ids'],'Keep the directions at their original radius.')
                    for member in item['positions']:
                        _mean_error_identity(member['log_probability_error'],False,'standard_error')
                        _mean_error_identity(member['within_radius_error'],len(radius['ids'])==1,'standard_error')
                        if 'log_odds_error' in member:
                            _mean_error_identity(member['log_odds_error'],False,'standard_error')
                    _mean_error_identity(item['log_probability_error'],len(support)==1,'standard_error')
                    if item['distance_mm']!=ref:
                        _mean_error_identity(item['log_odds_error'],False,'standard_error')
    if interval is not None:
        a,b=interval['lower_mm'],interval['upper_mm']
        by_radius={r['distance_mm']:r['probability'] for r in radii}
        tail=(1.-prior['credible_mass'])/2.
        W.require(interval['kind']=='central_discrete_distance_interval' and a in by_radius and b in by_radius and a<=b
                  and interval['mass']==math.fsum(p for d,p in by_radius.items() if a<=d<=b)
                  and interval['lower_tail_mass']==math.fsum(p for d,p in by_radius.items() if d<a)<=tail
                  and interval['upper_tail_mass']==math.fsum(p for d,p in by_radius.items() if d>b)<=tail
                  and math.fsum(p for d,p in by_radius.items() if d<=a)>=tail-1.e-14
                  and math.fsum(p for d,p in by_radius.items() if d>=b)>=tail-1.e-14,
                  'Keep the central distance bounds on the actual support and both omitted tails.')
    for key,field,group in (('position_set','id',rows),('distance_set_mm','distance_mm',radii)):
        credible=report['uncertainty'][key]
        selected=[r for r in group if r[field] in credible['values']]
        W.require(selected and credible['values']==[r[field] for r in selected]
                  and math.fsum(r['probability'] for r in selected)==credible['mass']
                  and credible['mass']>=prior['credible_mass']-1.e-14,
                  'Preserve each discrete credible set and the original mass it covers.')
    for error in (numerical,report.get('forward_library_error')):
        if error and 'region_mass_errors' in error:
            regions=report['uncertainty']
            full=dict(position_set=len(regions['position_set']['values'])==len(rows),
                      distance_set_mm=len(regions['distance_set_mm']['values'])==len(radii),
                      distance_interval_mm=(interval['lower_mm']==radii[0]['distance_mm']
                                            and interval['upper_mm']==radii[-1]['distance_mm']))
            for key,fixed in full.items():
                item=error['region_mass_errors'][key]
                W.require(item['mass']==regions[key]['mass'],'Keep each error with its own region probability.')
                _mean_error_identity(item,fixed,'standard_error')
    return 'bound'


def _incident_identity(root, config, value, read):
    if value['kind']==INCIDENT_ENERGY_INTEGRAL:
        _,cfg=read(value['declaration'])
        _,plan=read(value['plan'])
        _,prepared=read(cfg['inputs'])
        _,prep=read(prepared['declaration'])
        _,phase=read(value['phase'])
        ids=config['original_trigger_ids']
        sm=value['summary']
        W.require(cfg['kind']==INCIDENT_ENERGY_INTEGRAL+'_declaration' and plan['declaration']==value['declaration']
                  and prepared['kind']==INCIDENT_ENERGY_INTEGRAL+'_inputs' and prepared['phase']==prep['phase']==value['phase']
                  and phase['kind']==INCIDENT_PHASE and _incident_identity(root,config,phase,read)=='bound'
                  and cfg['passive_rates']==plan['rate_identity']['passive_receipts']
                  and prep['geometry']==plan['geometry']['geometry']==plan['rate_identity']['geometry']
                  and value['source_model']==phase['source_model'] and value['dependence']==phase['dependence']
                  and value['source_points']==phase['source_points']==[p['source'] for p in value['sources']]
                  and value['selected_original_trigger_ids']==ids==prep['selected_original_trigger_ids']
                  and all([e['original_trigger_id'] for e in p['events']]==ids for p in value['sources'])
                  and sm['original_draws_per_event']==phase['summary']['original_draws_per_event']
                  and sm['new_noise']==sm['new_native']==sm['new_spatial_draws']==0 and sm['source_ranking_available'] is False,
                  'Keep the original measured population, clocks, conditional model and material tables.')
        for item in plan['rate_identity']['input_bindings']:
            read(item,binary=True)
        rows=value['rows']
        direct=[r for r in phase['rows'] if r['family']=='direct']
        offset=len(direct)
        W.require(rows[:offset]==[dict(r,index=i,direct_index=r['index']) for i,r in enumerate(direct)]
                  and offset==sm['counts']['direct_reused'] and len(rows)==sm['term_count']==offset*(1+cfg['energy_order']**2),
                  'Retain every direct term once and every energy pair in its own measure.')
        for group in prepared['groups']:
            for k in range(len(group['pairs'])):
                evidence=rows[offset]['evidence']
                read(evidence,binary=True)
                for index in group['direct_indices']:
                    ref=phase['rows'][index]
                    r=rows[offset]
                    W.require((r['group'],r['pair'],r['index'],r['direct_index'])==(group['index'],k,offset,index)
                              and r['evidence']==evidence and r['family']=='upstream_energy'
                              and all(r[f]==ref[f] for f in ('sample','sample_index','order','incident_keV','original_trigger_id','source_id')),
                              'Keep each shared readout with its own original order, line and source.')
                    offset+=1
        W.require(offset==len(rows),'Keep all energy pairs, including empty angular support.')
        return 'bound'
    if value['kind']==INCIDENT_FINITE_SOURCE:
        return _finite_source_identity(root,config,value,read)
    if value['kind']==INCIDENT_SOURCE:
        return _incident_source_identity(root,config,value,read)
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
                  and summary.get('position_guidance')==parent['summary'].get('position_guidance')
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
                  and value['summary'].get('position_guidance')==parent['summary'].get('position_guidance')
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
                read(factor['evidence'],binary=True)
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
    check_incident_guides(root,spec,plan,read)
    W.require(value['summary'].get('position_guidance')==prepared['summary'].get('position_guidance')==plan.get('position_guidance'),
              'Preserve each measured proposal update and its originating numerical status.')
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
        if 'position_guidance' in plan and draw['proposal'] is not None:
            proposal=draw['proposal']
            W.require(0<=proposal['guide_index']<len(plan['events'][k//n]['guides'])
                      and len(proposal['order_logq_per_mm9'])==6 and proposal['log_order_sum_q_per_mm9'] is not None,
                      'Keep the original component index and all six permutation densities for a guided draw.')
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


def _holdout_acquisition(root,item,read):
    """The acquisition source configuration supplies truth only after estimation."""
    W.require(set(item)=={'ref','sha256'} and item['sha256'],'Bind the original acquisition report by digest.')
    path,report=read(item)
    identity=report['identity']
    cfg=identity['source_config']
    adc=report['readout']['adc_digest']
    W.require(report['kind']=='gegi_candidate_acquisition_v1' and report['status']=='completed'
              and report['verification']['status']=='verified_exact' and identity['kind']=='gegi_streaming_acquisition_v1'
              and cfg['kind']=='gegi_streaming_source_config_v1' and adc['kind']=='gegi_fixed_adc_block_chain_v1'
              and adc['chain_sha256'] and cfg['acquisition_id']
              and all(type(cfg[k]) is int for k in ('seed','clock_seed')),
              'Use an original completed streaming acquisition with the recorded parent, clock and ADC identities.')
    archive=dict(ref=(path.parent/'compton-candidates.sqlite').relative_to(root).as_posix(),
                 sha256=report['artifacts']['compton-candidates.sqlite']['sha256'])
    read(archive,binary=True)
    sources=cfg['sources']
    W.require(sources and all(type(s['activity_Bq']) in (float,int) and math.isfinite(s['activity_Bq'])
              and s['activity_Bq']>=0 and len(s['position_global_mm'])==3
              and all(type(x) in (float,int) and math.isfinite(x) for x in s['position_global_mm']) for s in sources),
              'Keep the original activities and three-dimensional world coordinates in mm.')
    # Do not infer a unique emitting parent from a nearby input-group link.
    # Include configured initial daughters even if their parent activity is zero.
    initial=cfg['initial_state'].get('initial_daughter_populations',{})
    active=[s for s in sources if s['activity_Bq']>0 or initial]
    positions={tuple(s['position_global_mm']) for s in active}
    return dict(acquisition_id=cfg['acquisition_id'],archive=archive,adc_chain_sha256=adc['chain_sha256'],
                transport_seed=cfg['seed'],clock_seed=cfg['clock_seed'],
                source_history_sha256=W.digest({k:v for k,v in cfg.items() if k!='acquisition_id'}),
                sources=sources,truth_position_mm=list(next(iter(positions))) if len(positions)==1 else None,
                truth_status='one_configured_position' if len(positions)==1 else 'no_unique_configured_position')


def moving_families(family_id,companions):
    """Keep distinct parent families at one declared position on the same readout."""
    group={family_id:None}
    W.require(type(companions) is list,'List the source families sharing this location.')
    for child in companions:
        W.require(type(child) is dict and set(child)=={'family_id','source_id'}
                  and type(child['family_id']) is str and child['family_id'].strip()
                  and child['family_id'] not in group
                  and child['source_id'] in ('cs137_point_decay_v1','co60_point_decay_v1'),
                  'Name each additional parent once with its acquisition isotope.')
        group[child['family_id']]=child['source_id']
    return group


def _moving_truth(sources,group,fixed):
    """Use configured nuclei only. The fitted grid never supplies a truth location."""
    active=Counter((s['id'],tuple(s['position_global_mm'])) for s in sources
                   if s['activity_Bq']>0 and s['id'] in group.values())
    backgrounds=Counter(fixed.values())
    # The same isotope can occur at several sites. If fixed families can
    # account for all its occurrences, no designated position is certified.
    if active<=backgrounds:
        return None
    matches=[]
    for position in {xyz for _,xyz in active}:
        moving=Counter((isotope,position) for isotope in group.values())
        if moving<=active and active-moving<=backgrounds:
            matches.append(position)
    return list(matches[0]) if len(matches)==1 else None


def source_holdout_inputs(root,declaration,read):
    """Bind a predeclared roster to a complete ordered vector of sealed outcomes."""
    W.require(set(declaration)=={'ref','sha256'} and declaration['sha256'],'Bind the sealed holdout declaration.')
    _,spec=read(declaration)
    W.require(spec.get('kind')==SOURCE_HOLDOUT+'_declaration' and spec.get('estimates_sealed_before_truth') is True
              and spec.get('roster',{}).get('sha256'),'Choose a holdout declaration with sealed estimates and failures.')
    _,roster=read(spec['roster'])
    cases=roster['cases']
    prior=roster['conditioned_prior']
    site=roster.get('known_position')
    designated=roster.get('designated_source')
    companions=roster.get('co_located_sources',[])
    fixed={}
    confidence=roster.get('coverage_confidence')
    if confidence is not None:
        W.require(type(confidence) in (int,float) and 0.<confidence<1.
                  and roster.get('independent_acquisitions_given_frozen_protocol') is True,
                  'Sampling bounds require an explicit confidence level and independent fixed-protocol acquisitions.')
    W.require(designated is not None or (roster.get('joint_rate_prior') is None and not companions and not roster.get('fixed_parents')),
              'A population rate law and shared location require a designated source on the joint readout.')
    if designated is not None:
        W.require(type(designated) is dict and set(designated)=={'family_id','source_id'}
                  and type(designated['family_id']) is str and designated['family_id'].strip()
                  and designated['source_id'] in ('cs137_point_decay_v1','co60_point_decay_v1'),
                  'Freeze one named population family and its acquisition isotope before unblinding.')
        group=moving_families(designated['family_id'],companions)
        group[designated['family_id']]=designated['source_id']
        for f in roster.get('fixed_parents',[]):
            key=f['family_id']
            W.require(set(f)=={'family_id','source_id','source_mm'} and type(key) is str and key.strip()
                      and key not in group and key not in fixed
                      and f['source_id'] in ('cs137_point_decay_v1','co60_point_decay_v1')
                      and len(f['source_mm'])==3 and all(type(x) in (float,int) and math.isfinite(x) for x in f['source_mm']),
                      'Freeze each fixed nuclear family once with its isotope and world coordinates in mm.')
            fixed[key]=(f['source_id'],tuple(f['source_mm']))
    prior_kind=('exhaustive_positions_given_joint_anchor_selection' if designated is not None else
                'exhaustive_positions_given_selected_group_and_pre_frames')
    if site is not None:
        W.require(designated and prior is None and set(site)=={'position_id','source_mm','credible_mass'}
                  and type(site['position_id']) is str and site['position_id'].strip()
                  and len(site['source_mm'])==3 and all(type(x) in (int,float) and math.isfinite(x) for x in site['source_mm'])
                  and type(site['credible_mass']) in (float,int) and 0.<site['credible_mass']<=1.
                  and roster.get('joint_rate_prior'),'Freeze the known location and rate law independently of truth.')
        points=[dict(id=site['position_id'],source_mm=site['source_mm'])]
        law=roster['joint_rate_prior']
        components=law['components']
        support=[_pick(p,('id','source_activities_Bq','photon_rates')) for p in components if 'base_rate_id' not in p]
        _joint_rate_law(law,support,None,moving=())
        order=[p['source_id'] for p in components[0]['source_activities_Bq']]
        W.require(len(order)==len(set(order)) and set(order)==set(group)|set(fixed) and all(
                  [r['source_id'] for r in p['source_activities_Bq']]==order
                  and all(r['activity_Bq']>0 for r in p['source_activities_Bq']) for p in support),
                  'Keep all known parent locations and the same family order throughout the rate grid.')
    else:
        points=prior['points']
        W.require(prior['kind']==prior_kind and type(prior['credible_mass']) in (float,int)
                  and 0.<prior['credible_mass']<=1. and len(points)>1
                  and len({r['id'] for r in points})==len({tuple(r['source_mm']) for r in points})==len(points)
                  and all(len(r['source_mm'])==3 and all(type(x) in (int,float) and math.isfinite(x) for x in r['source_mm'])
                          and type(r['mass']) in (int,float) and 0.<r['mass']<=1. for r in points)
                  and math.isclose(math.fsum(r['mass'] for r in points),1.,rel_tol=0.,abs_tol=1.e-14),
                  'Freeze one normalized conditional prior and coordinate roster before scoring.')
    W.require(roster['kind']==SOURCE_HOLDOUT+'_roster' and roster['held_out_from_development'] is True
              and roster['coordinate_frame']=='canonical_transport_world_mm' and roster['crystal_center_mm']==[0,0,0]
              and cases and [c['case_id'] for c in cases]==[r['case_id'] for r in spec['outcomes']]
              and all(type(c['case_id']) is str and c['case_id'].strip() for c in cases)
              and len({c['case_id'] for c in cases})==len(cases),
              'Keep one original outcome per held-out case, including every unavailable reconstruction.')
    keys=('acquisition_id','adc_chain_sha256','transport_seed','clock_seed')
    used={k:set() for k in (*keys,'archive_sha256')}
    def reserve(acq,development=False):
        for k in used:
            token=acq[k] if k in keys else acq['archive']['sha256']
            W.require(development or token not in used[k],
                      'Shared acquisition, history, clock or readout cannot count as an independent case: '+k)
            used[k].add(token)
    for item in roster['development_acquisitions']:
        reserve(_holdout_acquisition(root,item,read),True)
    originals={}
    records=[]
    forward_seeds={}
    for case,outcome in zip(cases,spec['outcomes'],strict=True):
        ids=case['selected_original_trigger_ids']
        W.require(type(ids) is list and all(type(i) is int and i>0 for i in ids) and len(ids)==len(set(ids)),
                  'Preserve the original selected group for every case.')
        acq=_holdout_acquisition(root,case['acquisition'],read)
        repeat=case['repeat_of']
        if repeat is None:
            reserve(acq)
            originals[case['case_id']]=acq
        else:
            W.require(repeat in originals and originals[repeat]['source_history_sha256']==acq['source_history_sha256'],
                      'Identify each repeated history by its preceding original acquisition.')
        binding=outcome['finite_source']
        reason=outcome['unavailable_reason']
        result=None
        if binding is None:
            W.require(type(reason) is str and reason.strip(),'Retain each missing reconstruction and its reason.')
        else:
            W.require(reason is None and binding['sha256'],'Bind the exact saved estimate, even if unavailable.')
            _,result=read(binding)
            if designated is None:
                W.require(result['kind']==INCIDENT_FINITE_SOURCE and _finite_source_identity(root,None,result,read)=='bound',
                          'An isolated-photon holdout requires its own sealed finite-source result.')
            else:
                W.require(result['kind']==POPULATION_POSITION
                          and result['inputs'].get('known_position')==(_pick(site,('position_id','credible_mass')) if site else None)
                          and _population_position_identity(root,None,result,read)=='bound'
                          and result['inputs']['family_id']==designated['family_id']
                          and result['inputs'].get('co_located_sources',[])==companions
                          and result['inputs'].get('joint_rate_prior')==roster.get('joint_rate_prior'),
                          'Only a sealed comparison of the designated family can score a joint population holdout.')
                for hypothesis in result['hypotheses']:
                    for lane in ('primary','independent_check'):
                        record=hypothesis[lane]
                        if record['status']=='missing':
                            continue
                        _,population=read(record['binding']['result'])
                        for family in population['source_families']:
                            _,library=read(family['library'])
                            seed=library.get('seed')
                            if type(seed) is int:
                                forward_seeds.setdefault(seed,{})[family['library']['sha256']]=family['library']
                            else:
                                unknown=acq.setdefault('unidentified_forward_streams',[])
                                if family['library'] not in unknown:
                                    unknown.append(family['library'])
                        matches={r['id']:r['source_id'] for r in record['physical_sources']
                                 if r['id'] in group and r['unit']=='activity_Bq'
                                 and r['source_mm']==hypothesis['source']['source_mm']}
                        W.require(matches==group,'Keep the declared parent isotopes at their common position.')
                        if fixed:
                            others={s['id']:(s['source_id'],tuple(s['source_mm'])) for s in record['physical_sources']
                                    if s['unit']=='activity_Bq' and s['id'] not in group}
                            W.require(others==fixed,'Each fixed parent must retain its declared position in both integrations.')
            _,model=read(result['declaration'])
            x=result['inputs']
            W.require(x['archive']==acq['archive'] and x['selected_original_trigger_ids']==ids
                      and x['coordinate_frame']==roster['coordinate_frame'] and x['crystal_center_mm']==roster['crystal_center_mm']
                      and [(p['id'],p['source_mm']) for p in x['source_points']]==[(p['id'],p['source_mm']) for p in points]
                      and (model['conditioned_prior']==prior or
                           (model['conditioned_prior'] is None and result['status'] in ('unavailable_finite_source','unavailable_joint_position'))),
                      'Preserve this case’s acquisition, original IDs, detector frame, support and prior.')
        if designated is not None and site is None:
            # Truth is the position of the designated source in the acquisition.
            # No trigger, track or energy is associated to that source here.
            position=_moving_truth(acq['sources'],group,fixed)
            common=position is not None
            acq.update(designated_source=designated,whole_acquisition_truth_status=acq['truth_status'],
                       truth_status='one_active_designated_source' if common else 'no_unique_active_designated_source',
                       truth_position_mm=position)
            if companions:
                acq.update(co_located_sources=companions,
                           truth_status='common_designated_position' if common else 'no_unique_common_position')
        records.append((dict(case,**acq,finite_source=binding,unavailable_reason=reason),result))
    W.require(originals,'Declare at least one independent original case.')
    # A library used for any case can contain the same simulation history
    # as another held-out acquisition. Preserve the report and withhold its
    # independence claim when the original transport stream is ambiguous.
    for item,_ in records:
        overlaps=forward_seeds.get(item['transport_seed'])
        if overlaps:
            item['forward_library_seed_overlap']=list(overlaps.values())
    return spec['roster'],roster,records


def parent_activity_fractions(items):
    """Normalize original parent rates once per physical vector, preserving ties."""
    from fractions import Fraction
    totals={}
    for isotope,value in items:
        if value>0:
            totals[isotope]=totals.get(isotope,0)+Fraction(value)
    total=sum(totals.values())
    shares={key:float(x/total) for key,x in totals.items()}
    if len(shares)>1 and any(not 0.<x<1. for x in shares.values()):
        return None
    return shares


def rate_coordinates(components,families):
    """Read rates in physical units and form parent-activity shares per vector."""
    axes=[]
    for group,unit in (('source_activities_Bq','activity_Bq'),('photon_rates','emitted_photons_per_second')):
        for i,source in enumerate(components[0][group]):
            meta=dict(source_id=source['source_id'],unit=unit,energy_keV=source.get('energy_keV'))
            axes.append((meta,[r[group][i][unit] for r in components]))
    owners={f['family_id']:f['source_id'] for f in families if f['family_kind']=='new_parent'}
    groups={}
    for i,a in enumerate(components[0]['source_activities_Bq']):
        groups.setdefault(owners[a['source_id']],[]).append(i)
    if len(groups)<2:
        return axes,'single_or_no_parent_isotope'
    # Initial daughters already follow their associated parent. Photons/s,
    # detected-event counts and daughter inventories never enter this sum.
    rows=[parent_activity_fractions((owners[s['source_id']],s['activity_Bq'])
                                            for s in c['source_activities_Bq']) for c in components]
    if any(row is None for row in rows):
        return axes,'fraction_outside_numeric_range'
    if not all(rows):
        return axes,'undefined_share_without_active_parent'
    for isotope,indices in groups.items():
        meta=dict(source_id=isotope,unit='parent_activity_fraction',
                  family_ids=[components[0]['source_activities_Bq'][i]['source_id'] for i in indices])
        axes.append((meta,[r.get(isotope,0.) for r in rows]))
    return axes,'conditional_parent_activity_shares'


def pooled_activity_axes(components,owners):
    """Sum nuclear activities inside each rate vector, excluding inventories and external photons."""
    ids=[s['source_id'] for s in components[0]['source_activities_Bq']]
    if len(ids)<2 or set(ids)!=set(owners):
        return []
    groups={}
    for index,key in enumerate(ids):
        groups.setdefault(owners[key],[]).append(index)
    if len(groups)>1:
        groups[None]=list(range(len(ids)))
    totals=[]
    for isotope,indices in groups.items():
        if len(indices)<2:
            continue
        meta=dict(source_id=isotope,family_ids=[ids[i] for i in indices],unit='activity_Bq',aggregate=True)
        totals.append((meta,[math.fsum(c['source_activities_Bq'][i]['activity_Bq'] for i in indices)
                             for c in components]))
    return totals


def rate_outputs(strength):
    return strength['sources']+strength['isotope_shares']+strength.get('activity_totals',[])


def rate_marginal(components,joint):
    """Sum the position axis once for every declared rate vector."""
    columns={c['id']:[] for c in components}
    for cell in joint:
        columns[cell['rate_id']].append(cell['probability'])
    return [dict(id=c['id'],prior_mass=c['mass'],probability=math.fsum(columns[c['id']])) for c in components]


def parent_presence_axes(ids,isotopes,support):
    """One axis per optional isotope and one per switchable repeated-isotope family."""
    for isotope in dict.fromkeys(isotopes):
        indices=[i for i,k in enumerate(isotopes) if k==isotope]
        axes=[('presence_'+isotope,indices)]
        if len(indices)>1:
            axes.extend(('family_presence_'+ids[i],[i]) for i in indices)
        for name,group in axes:
            on=[any(vector[i]>0 for i in group) for vector in support]
            if any(on) and not all(on):
                yield name,on


def rate_blocks(marginal,composition,components):
    ids=[r['id'] for r in marginal]
    blocks={'complete_rates':[[key] for key in ids]}
    def split(name,present):
        if 0<len(present)<len(ids):
            blocks[name]=[[key for key in ids if (key in present)==active] for active in (False,True)]
    if composition:
        grid=composition['distribution']
        if 1<len(grid)<len(ids):
            blocks['parent_activities']=[r['component_ids'] for r in grid]
        for name,on in parent_presence_axes(composition['family_ids'],composition['isotope_ids'],[r['value'] for r in grid]):
            split(name,{key for row,active in zip(grid,on,strict=True) if active for key in row['component_ids']})
    for i,photon in enumerate(components[0]['photon_rates']):
        split('emission_'+photon['source_id'],{c['id'] for c in components
              if c['photon_rates'][i]['emitted_photons_per_second']>0.})
    return blocks


def parent_activity_grid(axes,marginal,families):
    """Group the same ordered parent vector across external photon settings."""
    nuclear=[(meta['source_id'],v) for meta,v in axes if meta['unit']=='activity_Bq']
    if not nuclear:
        return None
    owners={f['family_id']:f['source_id'] for f in families if f['family_kind']=='new_parent'}
    names,columns=zip(*nuclear,strict=True)
    groups={}
    for vector,entry in zip(zip(*columns,strict=True),marginal,strict=True):
        groups.setdefault(vector,[]).append(entry)
    return dict(family_ids=list(names),isotope_ids=[owners[k] for k in names],
                distribution=[dict(value=list(v),component_ids=[e['id'] for e in entries],
                                   probability=math.fsum(e['probability'] for e in entries))
                              for v,entries in groups.items()])


def spatial_coverage_targets(roster):
    """Determine the comparison family from the frozen design alone."""
    targets=['position','distance','distance_interval']
    law=roster.get('joint_rate_prior')
    if law:
        vectors={tuple(s['activity_Bq'] for s in c['source_activities_Bq']) for c in law['components']}
        if len(vectors)>1:
            targets.append('position_activity')
            radii={math.dist(p['source_mm'],roster['crystal_center_mm']) for p in roster['conditioned_prior']['points']}
            if len(radii)>1:
                targets.append('distance_activity')
            if len(law['components'][0]['source_activities_Bq'])>1:
                targets.append('joint_activity')
    return targets


def _choice_identity(choice):
    vectors=choice['vectors']
    top=choice['reference_index']
    return (top==max(range(len(vectors)),key=lambda i:vectors[i]['probability'])
            and [r['alternative_index'] for r in choice['contrasts']]==[i for i in range(len(vectors)) if i!=top]
            and choice['competing_indices']==[r['alternative_index'] for r in choice['contrasts'] if not r['separated']])


def spatial_activity_cells(joint,vectors,field):
    groups={}
    for cell in joint:
        key=(cell[field],*vectors[cell['rate_id']])
        groups.setdefault(key,[]).append(cell)
    return groups


def population_rate_support(profile):
    """Keep the physical units, not just scale factors relative to unspecified rates."""
    return [dict(id=p['id'],
                 source_activities_Bq=[_pick(r,('source_id','activity_Bq')) for r in p['source_activities_Bq']],
                 photon_rates=[_pick(r,('source_id','energy_keV','emitted_photons_per_second')) for r in p.get('photon_rates',[])])
            for p in profile['points']]


def inactive_sources(row):
    return [r['source_id'] for group,unit in (('source_activities_Bq','activity_Bq'),
            ('photon_rates','emitted_photons_per_second')) for r in row[group]
            if type(r[unit]) in (int,float) and r[unit]==0.]


def inactive_rate_vector(base,key,inactive):
    """Switch off explicit families while retaining all other physical rates."""
    parents=base['source_activities_Bq']
    photons=base['photon_rates']
    W.require(type(inactive) is list and inactive and all(type(s) is str for s in inactive)
              and len(set(inactive))==len(inactive) and set(inactive)<={r['source_id'] for r in parents+photons},
              'Select distinct parent or external photon families to switch off.')
    return dict(base,id=key,base_rate_id=base['id'],
                source_activities_Bq=[dict(r,activity_Bq=0.) if r['source_id'] in inactive else r for r in parents],
                photon_rates=[dict(r,emitted_photons_per_second=0.) if r['source_id'] in inactive else r for r in photons])


def _joint_rate_law(prior,support,existing,*,moving):
    W.require(type(prior) is dict and set(prior)=={'kind','components'}
              and prior['kind']=='common_joint_rate_prior_before_anchor_selection'
              and type(prior['components']) is list and len(prior['components'])>=max(2,len(support)),
              'Supply the common pre-selection law over the complete saved grid.')
    original={p['id']:p for p in support}
    points=list(support)
    added={}
    for row in prior['components'][len(support):]:
        base=original[row['base_rate_id']]
        inactive=inactive_sources(row)
        W.require(set(inactive).isdisjoint(moving),
                  'Keep the sources being localized active at every candidate position.')
        point=inactive_rate_vector(base,row['id'],inactive)
        nuclear=tuple(s['activity_Bq'] for s in point['source_activities_Bq'])
        photons=tuple(s['emitted_photons_per_second'] for s in point['photon_rates'])
        group=added.setdefault(nuclear,{})
        W.require(photons not in group,'Include a distinct physical vector for each zero-activity alternative.')
        group[photons]=point['id']
        points.append(point)
    weights={}
    for row,point in zip(prior['components'],points,strict=True):
        W.require(type(row) is dict and set(row)==set(point)|{'mass'}
                  and type(row['id']) is str and row['id'].strip()
                  and all(row[k]==v for k,v in point.items()) and type(row['mass']) in (int,float)
                  and 0.<row['mass']<=1. and row['id'] not in weights,
                  'Give the same ordered activities in Bq, photon rates, energies and positive masses at every position.')
        weights[row['id']]=row['mass']
    W.require(math.isclose(math.fsum(weights.values()),1.,rel_tol=0.,abs_tol=1.e-14),
              'Declare normalized masses without omitting any rate hypothesis.')
    if existing is not None:
        groups=[target['component_ids'] for target in existing['points']]
        external=[tuple(s['emitted_photons_per_second'] for s in original[k]['photon_rates']) for k in groups[0]]
        for entries in added.values():
            W.require(set(entries)==set(external),'Retain every external rate for each zero-activity alternative.')
            groups.append([entries[key] for key in external])
        for ids in groups:
            group=[weights[k] for k in ids]
            total=math.fsum(group)
            W.require(all(math.isclose(w/total,c['mass'],rel_tol=1.e-12,abs_tol=0.)
                          for w,c in zip(group,existing['prior']['components'],strict=True)),
                      'The conditional external-rate law must retain the existing pre-observation prior exactly once.')


def population_known_position(decl):
    """A fixed physical coordinate is supplied independently of the readout."""
    if 'known_position' not in decl:
        return None
    site=decl['known_position']
    estimate=decl.get('joint_rate_prior') is not None
    W.require(type(site) is dict and set(site)==({'position_id','credible_mass'} if estimate else {'position_id'})
              and len(decl['positions'])==1 and site['position_id']==decl['positions'][0]['id']
              and (type(site['credible_mass']) in (int,float) and 0.<site['credible_mass']<=1. if estimate
                   else decl.get('deposit_coincidences') or decl.get('readout_timing'))
              and decl['conditioned_prior'] is None
              and decl.get('numerical_coupling','disjoint')=='disjoint',
              'Choose one known position. Supply a rate grid and credible mass or request saved history information.')
    return site


def deposit_families(families):
    """Separate occurrences of a new source and its initial inventory."""
    return [dict(family_kind=f['family_kind'],family_id=f['family_id'],source_id=f['source_id'],
                 associated_cs_source_id=f['specification'].get('associated_cs_source_id'),
                 alone=f'only_family_{i}',shared=f'with_family_{i}',all_windows=f'family_in_all_windows_{i}')
            for i,f in enumerate(families)]


def deposit_windows(observation):
    clock=observation['shared_clock_and_adc_operator']
    phase,period=clock['adc_phase_ns'],clock['sample_period_ns']
    return [(e['first_sample_index']*period+phase,(e['stop_sample_index']-1)*period+phase)
            for e in observation['events']]


def population_position_inputs(root,config,binding,read):
    """Resolve declared alternatives, never look for missing studies or infer a family from truth."""
    def sealed(item):
        W.require(type(item) is dict and set(item)=={'ref','sha256'} and item['sha256'],
                  'Bind every saved joint population input by file and digest.')
        return read(item)
    _,decl=sealed(binding)
    W.require(decl['kind']==POPULATION_POSITION+'_declaration' and
              set(decl)-{'numerical_coupling','joint_rate_prior','library_sampling_law','co_located_sources',
                         'deposit_coincidences','readout_timing','known_position'}==
                  {'kind','family_id','observation','positions','anchor_admission','conditioned_prior'}
              and all(type(decl.get(k,False)) is bool for k in ('deposit_coincidences','readout_timing'))
              and decl.get('library_sampling_law') in (None,'independent_uniform_complete_mark_libraries')
              and decl.get('numerical_coupling','disjoint') in ('disjoint','paired_by_population')
              and type(decl['family_id']) is str and decl['family_id'].strip(),
              'Name one physical source family and its complete original observation.')
    group=moving_families(decl['family_id'],decl.get('co_located_sources',[]))
    _,obs=sealed(decl['observation'])
    ids=obs['selected_original_trigger_ids']
    W.require(obs['kind']=='gegi_original_adc_union_observation_v1' and obs['status']=='available_original_adc_union'
              and not obs['unavailable_original_trigger_ids'] and len(set(ids))==len(ids)>0
              and [e['original_trigger_id'] for e in obs['events']]==ids
              and obs['electronic_initial_state']['kind']=='quiet_zero_at_t0',
              'Keep the full, deduplicated quiet-start ADC union and all original anchor IDs.')
    read(obs['archive'],binary=True)
    slots=decl['positions']
    W.require(decl.get('joint_rate_prior') is None or any(
                  'result' in slot[lane] for slot in slots for lane in ('primary','independent_check')),
              'A joint rate prior requires at least one complete saved grid.')
    points=[_pick(p,('id','source_mm')) for p in slots]
    W.require(type(slots) is list and slots and all(set(p)=={'id','source_mm','primary','independent_check'}
              and type(p['id']) is str and p['id'].strip() and type(p['source_mm']) is list and len(p['source_mm'])==3
              and all(type(x) in (int,float) and math.isfinite(x) for x in p['source_mm']) for p in slots)
              and len({p['id'] for p in points})==len({tuple(p['source_mm']) for p in points})==len(points),
              'List each distinct source hypothesis and XYZ coordinate in world mm once.')
    population_known_position(decl)
    if config is not None:
        W.require(config['source_model']==POPULATION_POSITION_MODEL and config['source_points']==points
                  and config['original_trigger_ids']==ids and _archive_identity(config,{'candidate_archive':obs['archive']}),
                  'Keep the declared position alternatives separate from the simultaneous physical sources.')
    cache={}
    def population(item,allowed):
        path,result=sealed(item)
        W.require(result['kind'] in allowed and result['observation']==decl['observation']
                  and result['archive']==obs['archive'] and result['selected_original_trigger_ids']==ids,
                  'Each result must describe this same ADC union with all original IDs.')
        if path not in cache:
            physical=[dict(id=r['family_id'],source_mm=r['source_position_global_mm'])
                      for r in result['source_families'] if r['family_kind']=='new_parent']
            model=dict(source_model=POPULATION_IMPORTANCE_MODEL,source_points=physical,original_trigger_ids=ids,
                       acquisition=dict(candidate_archive=obs['archive']))
            W.require(_identity(root,model,result,path,read)=='bound','Use a bound whole-population result.')
            cache[path]=result
        return result
    admission=None if decl['anchor_admission'] is None else population(decl['anchor_admission'],(POPULATION_OBSERVED_CELL,))
    evidence=[]
    for p in slots:
        lanes={}
        for lane in ('primary','independent_check'):
            spec=p[lane]
            if set(spec)=={'unavailable_reason'}:
                W.require(type(spec['unavailable_reason']) is str and spec['unavailable_reason'].strip(),
                          'Preserve the reason for each missing whole-population calculation.')
                lanes[lane]=None
                continue
            integrate=decl.get('joint_rate_prior') is not None
            W.require((set(spec)=={'result','integrate_rates'} and spec['integrate_rates'] is True) if integrate else
                      set(spec) in ({'result'},{'result','rate_point_id'},{'result','background_marginal_id'}),
                      'Use one common joint rate prior for all lanes, or select explicit fixed results.')
            profile=len(spec)==2
            result=population(spec['result'],(POPULATION_ACTIVITY_PROFILE,POPULATION_ZERO_MARGINAL,POPULATION_RATE_SELECTION) if profile else
                              (POPULATION_IMPORTANCE_INTEGRAL,POPULATION_SELECTION_REFINEMENT,POPULATION_PROJECTED_NOISE,PAIRED_LOG_MOMENTS))
            families=result['source_families']
            named=[f for f in families if f['family_kind']=='new_parent' and f['family_id'] in group]
            W.require(len(named)==len(group) and {f['family_id'] for f in named}==set(group)
                      and all(f['source_position_global_mm']==p['source_mm']
                              and group[f['family_id']] in (None,f['source_id'])
                              and (len(group)==1 or 'activity_Bq' in f['specification']) for f in named),
                      'Each moving parent needs its own forward library at this exact position.')
            data=result
            moment=data.get('numerical_error')
            streams=result
            if profile:
                _,streams=sealed(result['stable_selection'] if result['kind']==POPULATION_RATE_SELECTION else result['source_refinement'])
            if integrate:
                _joint_rate_law(decl['joint_rate_prior'],population_rate_support(result),result.get('background_marginal'),
                                moving=() if 'known_position' in decl else group)
                # The original all-one point provides the unchanged population
                # order. Only the explicit position command forms the mixture.
                data=result['points'][result['baseline_grid_index']]
                moment=None
            elif profile:
                marginal='background_marginal_id' in spec
                grid=result['background_marginal'] if marginal else result
                key=spec['background_marginal_id'] if marginal else spec['rate_point_id']
                matches=[(i,row) for i,row in enumerate(grid['points']) if row['id']==key]
                W.require(len(matches)==1,'Choose a recorded rate point without dropping other background components.')
                index,data=matches[0]
                moments=grid['grid_pair_covariance'].get('paired_moments')
                moment=moments[index] if moments else data.get('numerical_error')
            W.require(data['population_count']==streams['population_count']==len(data['rows']) and
                      [r['id'] for r in data['rows']]==[r['id'] for r in streams['rows']],
                      'The selected estimate must retain the complete original population order.')
            libraries=[]
            for family in families:
                _,lib=sealed(family['library'])
                W.require(lib['source_position_global_mm']==lib['source_contract']['position_global_mm']==family['source_position_global_mm']
                          and lib['source_contract']['id']==family['source_id']
                          and lib['role']=='independently_declared_forward_source_library'
                          and lib['selection']=='all_initial_source_parents_before_detector_readout'
                          and lib['initial_parent_count']==family['initial_mark_count']>0,
                          'Keep all complete marks at their original positions, including zeros and failures.')
                read(lib['records'],binary=True)
                libraries.append(lib)
            lanes[lane]=(result,data,moment,streams,libraries)
        evidence.append(lanes)
    return decl,obs,points,admission,evidence


def population_ratio_terms(profile,estimate,moment):
    """Return signed log terms on the absolute population scale before comparing sites."""
    relative=moment.get('relative_log_ratio_terms')
    if relative is not None:
        # Grid differences within a site omit both baseline peaks. Across
        # sites their difference matters, including for a rate mixture.
        baseline=profile['points'][profile['baseline_grid_index']]['rows']
        def peak(key):
            return max(r[key] for r in baseline if r[key] is not None)
        return [peak('log_weighted_numerator'),-peak('log_weighted_selection'),*relative]
    if moment.get('normalization'):
        norm=moment['normalization']
        return [sign*norm[lane][key] for lane,sign in (('numerator',1),('denominator',-1))
                for key in ('max_log_row','ln_relative_sum')]
    # Historical unshifted results have only the original lane estimates.
    return [estimate['numerator']['log_known_estimate'],-estimate['selection']['log_known_estimate']]


def _population_position_identity(root,config,value,read):
    decl,obs,points,admission,evidence=population_position_inputs(root,config,value['declaration'],read)
    report=value['summary']
    checks=value['checks']
    inputs=value['inputs']
    site=decl.get('known_position')
    eligible=value['status']==(KNOWN_SITE if site else 'conditional_joint_population_position_only')
    if site:
        W.require(inputs.get('known_position')==site and value['positions']==[]
                  and report['uncertainty_status']=='known_coordinate_input'
                  and all(report[k] is None for k in ('source_position_mm','source_distance_mm','distance_distribution','uncertainty')),
                  'Known geometry supplies no inferred position, spatial region or coverage measurement.')
    else:
        W.require('known_position' not in inputs,'The location mode must match the declaration.')
    requested=decl.get('deposit_coincidences',False)
    timing=decl.get('readout_timing',False)
    W.require(inputs.get('deposit_coincidences',False)==requested and inputs.get('readout_timing',False)==timing
              and (requested or timing)==('deposit_coincidences' in report),
              'Retain the declared scope of the complete-history readout.')
    if requested or timing:
        events=report['deposit_coincidences']
        timing_status=events.get('readout_timing',{}).get('status')
        missing=timing and not requested and timing_status=='unavailable_saved_response'
        ids=obs['selected_original_trigger_ids'] if eligible and not missing else []
        expected='unavailable_saved_response' if missing else 'saved_history_diagnostic_only'
        if not eligible:
            expected='unavailable_population_evidence' if site else 'unavailable_position'
        W.require(events['status']==expected and events.get('include_deposits',True)==requested
                  and ('readout_timing' in events)==timing
                  and events['original_trigger_ids']==obs['selected_original_trigger_ids']
                  and events['numerical_coupling']==checks['numerical_coupling']
                  and [w['original_trigger_id'] for w in events['windows']]==ids
                  and events.get('group',{}).get('original_trigger_ids',[])==(ids if len(ids)>1 else []),
                  'Deposit histories must keep the whole original observation and its unresolved status.')
        def partition(block,names):
            for lane in ('primary','independent_check'):
                parts=[block['features'][k][lane]['support_by_position'] for k in names]
                W.require(all(sum(p['matching_rows'] for p in group)==group[0]['positive_rows']
                              for group in zip(*parts,strict=True)),
                          'Count every contributing population once in each declared partition.')
        def conditional_pair(block,key,matched):
            for lane in ('primary','independent_check'):
                row=block['features'][key][lane]
                d=row['log_condition_probability']
                q=row['log_probability']
                terms=[block['features'][name][lane]['log_probability'] for name in matched]
                W.require((d is not None or row['probability'] is None)
                          and math.isclose(0. if q is None else math.exp(d+q),
                                           math.fsum(math.exp(x) for x in terms if x is not None),
                                           rel_tol=0.,abs_tol=1.e-12),
                          'Recover the shared-parent mass from the actual coincidence denominator.')
        if timing_status=='saved_sample_timing_only':
            columns=events['readout_timing']['anchor_columns']
            signals=events['readout_timing'].get('voltage_products',{})
            if 'blocks' in signals:
                families=evidence[0]['primary'][0]['source_families']
                W.require(signals['families']==[[f['family_kind'],f['family_id']] for f in families]
                          and [b['original_trigger_id'] for b in signals['blocks']]==ids+([None] if len(ids)>1 else []),
                          'Retain the declared voltage families, original windows and unique sample union.')
            W.require(events['readout_timing']['sample_count']==len(obs['union_sample_indices'])
                      and [obs['union_sample_indices'][k] for k in columns]==[event['anchor_index'] for event in obs['events']],
                      'Retain the original integer anchors and the deduplicated union clock.')
            for block in events['windows']:
                partition(block,events['readout_timing']['anchor_states'])
                if 'drift_start_states' in events['readout_timing']:
                    partition(block,events['readout_timing']['drift_start_states'])
            if 'drift_deposit_states' in events['readout_timing']:
                W.require(requested and events['readout_timing']['trigger_times_ns']==[e['trigger_time_ns'] for e in obs['events']],
                          'Use the original trigger times for the same-occurrence comparison.')
                for block in events['windows']:
                    partition(block,events['readout_timing']['drift_deposit_states'])
        if 'deposit_families' in events:
            roster=events['deposit_families']
            W.require(requested and all(roster==deposit_families(e[0]['source_families'])
                      for lanes in evidence for e in lanes.values()),'Retain each physical family on both integrations.')
            for block in events['windows']+([events['group']] if 'group' in events else []):
                partition(block,['no_deposit','multiple_deposit_families',*(r['alone'] for r in roster)])
        if 'designated_families' in events:
            owners=moving_families(decl['family_id'],decl.get('co_located_sources',[]))
            blocks=events['windows']+([events['group']] if 'group' in events else [])
            W.require(requested and events['designated_families']==list(owners)
                      and all('designated_source_deposit' in b['features'] for b in blocks)
                      and ('designated_locations' in events)==(site is None),
                      'Use the same designated group across the whole observation and keep known locations fixed.')
        for section in ('designated_locations','pair_locations'):
            for name,location in events.get(section,{}).items():
                if 'present_minus_absent' not in location:
                    continue
                complete=events.get('group',events['windows'][-1])
                W.require(site is None and complete['features'][name]['status']=='conditional_empirical_only'
                          and all([(p['id'],p['source_mm']) for p in location[k]['positions']]==
                                  [(p['id'],p['source_mm']) for p in points] for k in ('absent','present')),
                          'Both deposit states must retain the full spatial support.')
        for rate in events.get('rate_deposits',[]):
            if 'inactive' not in rate:
                continue
            # A population can have support under both rates. The exclusive
            # states partition probability, never the raw supporting row counts.
            for block in events['windows']+([events['group']] if 'group' in events else []):
                states=[rate['inactive'],block['features'][rate['active_without_deposit']],
                        block['features'][rate['feature']]]
                for lane in ('primary','independent_check'):
                    mass=math.fsum(math.exp(r[lane]['log_probability']) for r in states if r[lane]['log_probability'] is not None)
                    W.require(math.isclose(mass,1.,abs_tol=1.e-12,rel_tol=0.),
                              'Keep zero rate, active without a deposit and active with deposits on one measure.')
        if 'cesium' in events:
            cs=events['cesium']
            spans=deposit_windows(obs)
            first_end=min(hi for _,hi in spans)
            later=[i for i,(lo,_) in enumerate(spans) if first_end<lo]
            later.sort(key=lambda i:spans[i][0])
            W.require(requested and cs['source_id']=='cs137_point_decay_v1'
                      and all(any(f['source_id']==cs['source_id'] for f in e[0]['source_families'])
                              for lanes in evidence for e in lanes.values())
                      and [tuple(w['sample_span_ns']) for w in events['windows']]==spans
                      and cs['later_trigger_ids']==[ids[i] for i in later]
                      and bool(cs['ordered_links'])==bool(later),
                      'Keep Cs-137 links on the original strictly separated sample spans.')
            if 'conditional_pair' in cs:
                for block in [*(events['windows'][i] for i in later),events['group']]:
                    conditional_pair(block,cs['conditional_pair'],['cs_then_ba_same_occurrence'])
        pair=events.get('cobalt_line_pair')
        if pair and pair.get('lines'):
            contracts=[lib['source_contract'] for lanes in evidence for lane in lanes.values()
                       for lib in lane[4] if lib['source_contract']['id']==pair['source_id']]
            W.require(contracts and pair['source_id']=='co60_point_decay_v1'
                      and all(c['diagnostic_lines']==pair['lines'] for c in contracts),
                      'Use the same cobalt birth-energy windows throughout the position comparison.')
            for block in events['windows']+([events['group']] if 'group' in events else []):
                partition(block,pair['patterns'])
                if 'conditional_pair' in pair:
                    conditional_pair(block,pair['conditional_pair'],['same_parent_only','same_and_different_parents'])
        for block in events['windows']+([events['group']] if 'group' in events else []):
            energy=block.get('deposited_energy',[])
            if not energy:
                continue
            families=evidence[0]['primary'][0]['source_families']
            W.require(requested and [r['family_id'] for r in energy if r['family_kind']!='total']
                      ==[f['family_id'] for f in families],'Keep the original energy contributions in family order.')
            for item in energy:
                pieces=energy[:-1] if item['family_kind']=='total' else item.get('branches',{}).values()
                if not pieces:
                    continue
                for lane in ('primary','independent_check'):
                    values=[r[lane]['mean_keV'] for r in pieces]
                    total=item[lane]['mean_keV']
                    if total is not None and None not in values:
                        W.require(math.isclose(math.fsum(values),total,rel_tol=1.e-11,abs_tol=1.e-12),
                                  'Use disjoint branch energies and count each family once in the total.')
    assumption=decl.get('library_sampling_law')
    W.require(inputs.get('library_sampling_law')==assumption and
              ('forward_library_error' in report)==(assumption is not None),
              'Only an explicitly declared independent library design supports sampling error propagation.')
    if assumption:
        error=report['forward_library_error']
        W.require(error['kind']=='finite_library_first_order_mean_error','Keep library uncertainty separate.')
        if error['status']=='unavailable':
            W.require(error['reason'] and not error['streams'] and error['coordinates'] is None,
                      'Do not fill an unavailable library error.')
        else:
            W.require(eligible and error['status']=='conditional_empirical_library_error_only'
                      and error['law']==assumption and error['coupling']=='shared_forward_libraries'
                      and (error['coordinates'] is None if site else set(error['coordinates'])=={'x','y','z','distance'}),
                      'Report only conditional first-order empirical errors for a supported position.')
            groups={}
            for point,lanes in zip(points,evidence,strict=True):
                for f in lanes['primary'][0]['source_families']:
                    sha=f['library']['sha256']
                    entry=groups.setdefault(sha,dict(stream=sha,source_ids=[],original_count=f['initial_mark_count']))
                    if point['id'] not in entry['source_ids']:
                        entry['source_ids'].append(point['id'])
            W.require(error['streams']==list(groups.values()),
                      'Keep each complete mark library once with every position to which it contributes.')
    law=decl.get('joint_rate_prior')
    if law is not None:
        strength=report['joint_strength']
        grid=[r['id'] for r in law['components']]
        names=[p['id'] for p in points]
        W.require([r['position_id'] for r in strength['checks']]==(names if eligible else []),
                  'Check the conditional rate law at every numerically eligible position.')
        for row in strength['checks']:
            W.require([r['rate_id'] for r in row['components']]==grid
                      and [r['rate_ids'] for r in row['contrasts']]==[list(t) for t in combinations(grid,2)]
                      and row['qualified']==all(r['qualified'] for r in row['components']+row['contrasts'])
                      and all(not r['qualified'] or (r['within_two_mcse'] and r['mcse_at_most_one'])
                              for r in row['components']+row['contrasts'])
                      and all(not r['qualified'] or min(r['primary_ess'],r['check_ess'])>1. for r in row['components']),
                      'Keep each numerical check and contrast within the common source-rate law.')
        if strength['status']==(KNOWN_RATES if site else 'conditional_discrete_position_and_rates_only'):
            joint=strength['joint']
            marginal=strength['marginal']
            expected=[(s['source_id'],unit,s.get('energy_keV')) for group,unit in (
                ('source_activities_Bq','activity_Bq'),('photon_rates','emitted_photons_per_second'))
                for s in law['components'][0][group]]
            W.require(eligible and strength['reason'] is None and all(r['qualified'] for r in strength['checks'])
                      and [(r['source_id'],r['unit'],r['energy_keV']) for r in strength['sources']]==expected
                      and [(r['position_id'],r['rate_id']) for r in joint]==[(name,k) for name in names for k in grid]
                      and all(0.<r['probability']<=1. for r in joint)
                      and marginal==rate_marginal(law['components'],joint),'Retain every position, rate and unit.')
            if 'share_status' in strength:
                families=evidence[0]['primary'][0]['source_families']
                axes,status=rate_coordinates(law['components'],families)
                W.require(status==strength['share_status'],'Keep the declared parent activity measure.')
                model=strength.get('joint_parent_activities_Bq')
                if 'rate_choices' in strength:
                    choices=strength['rate_choices']
                    by_id={r['id']:r for r in marginal}
                    for name,blocks in rate_blocks(marginal,model,law['components']).items():
                        if name.startswith('family_presence_') and name not in choices:
                            continue  # Previously sealed grids contain only pooled isotope choices.
                        selected=choices[name]
                        vectors=selected['vectors']
                        W.require(_choice_identity(selected) and [r['component_ids'] for r in vectors]==blocks
                                  and all(r[k]==math.fsum(by_id[i][k] for i in r['component_ids'])
                                          for r in vectors for k in ('probability','prior_mass')),
                                  'Retain every rate vector and unresolved comparison, including the pooled photon rates.')
                if model:
                    expected=parent_activity_grid(axes,marginal,families)
                    W.require(expected and all(model[k]==v for k,v in expected.items()),
                              'Keep joint parent vectors in the original family and isotope order.')
                    if 'spatial_spread' in model:
                        centres=model['spatial_spread']['conditional']
                        W.require(not site and [r['value'] for r in centres]==[v['value'] for v in expected['distribution']]
                                  and all(math.isclose(r['primary']['probability'],v['probability'],rel_tol=1.e-13)
                                          for r,v in zip(centres,expected['distribution'],strict=True)),
                                  'Conditional positions must use the complete parent vectors and their pooled masses.')
                    for name,field in (('position_set','position_id'),('distance_set_mm','distance_mm')):
                        choice=model.get(name,{}).get('choice')
                        if choice:
                            by_rate={k:r['value'] for r in model['distribution'] for k in r['component_ids']}
                            cells=spatial_activity_cells(joint,by_rate,field)
                            W.require(not site and _choice_identity(choice)
                                      and [(tuple(v['value']),v['probability']) for v in choice['vectors']]
                                          ==[(key,math.fsum(c['probability'] for c in rows)) for key,rows in cells.items()],
                                      'Keep the full joint support after pooling photon rates and tied distances.')
                    if 'updates_by_position' in model:
                        support=[v['value'] for v in model['distribution']]
                        sites=model['updates_by_position']
                        positions=names
                        if 'position_marginal_update' in model:
                            sites=[*sites,model['position_marginal_update']]
                            positions=[*names,None]
                        for name,update in zip(positions,sites,strict=True):
                            vectors=update['vectors']
                            laws=('selected_log_probability','posterior_log_probability',
                                  'independent_selected_log_probability','independent_posterior_log_probability')
                            W.require(update['position_id']==name and [v['value'] for v in vectors]==support
                                      and update['qualified']==all(v[k]['qualified'] for v in vectors for k in ('selection','readout'))
                                      and all(math.isclose(math.fsum(math.exp(v[key]) for v in vectors),1.,abs_tol=1.e-14,rel_tol=0.)
                                              for key in laws),
                                      'Keep both complete activity laws at the same position before looking up truth.')
                            for key,field in (('position_set','id'),('distance_set_mm','distance_mm')):
                                if key in vectors[0]:
                                    coords=list(dict.fromkeys(p[field] for p in value['positions']))
                                    W.require(name is None and all([c['coordinate'] for c in v[key]]==coords and
                                              all(math.isclose(math.fsum(math.exp(c[lane]) for c in v[key]),
                                                              math.exp(v[lane]),abs_tol=1.e-14,rel_tol=0.) for lane in laws)
                                              for v in vectors),'Spatial activity masses must recover each complete vector.')
                if 'activity_totals' in strength:
                    owners={f['family_id']:f['source_id'] for f in families if f['family_kind']=='new_parent'}
                    axes.extend(pooled_activity_axes(law['components'],owners))
                for source,(meta,values) in zip(rate_outputs(strength),axes,strict=True):
                    support=set(values)
                    W.require(all(source[k]==v for k,v in meta.items()),'Retain source identities and rate units.')
                    W.require([r['value'] for r in source['distribution']]==sorted(support)
                              and ('forward_library_error' in source)==bool(assumption),
                              'Keep the physical rate support and declared library design.')
                    outputs=[(source,len(support)==1)]
                    if 'spatial_covariance' in source:
                        cross=source['spatial_covariance']
                        W.require(not site and len(support)>1 and set(cross)=={'x','y','z','distance'}
                                  and cross['distance']['primary']['covariance']==source['covariance_with_distance_in_rate_unit_mm'],
                                  'Joint coordinate moments require a variable rate and a spatial estimate.')
                        for i,name in enumerate(('x','y','z','distance')):
                            fixed=len({p['distance_mm'] if i==3 else p['source_mm'][i] for p in value['positions']})==1
                            outputs.append((cross[name],fixed))
                            if 'independent_check' in cross[name]:
                                _mean_error_identity(cross[name]['independent_error'],fixed,'standard_error')
                    region=source['credible_set']
                    if region:
                        outputs.append((region,set(region['values'])==support))
                    for output,fixed in outputs:
                        _mean_error_identity(output['numerical_integration'],fixed,'standard_error')
                        if not assumption:
                            continue
                        lib_error=output['forward_library_error']
                        if report['forward_library_error']['status']=='unavailable':
                            W.require(lib_error['status']=='unavailable' and lib_error['standard_error'] is None
                                      and lib_error['reason']==report['forward_library_error']['reason'],
                                      'Keep the original library uncertainty limitation.')
                        else:
                            _mean_error_identity(lib_error,fixed,'standard_error')
            locations=[dict(distance_mm=math.dist(points[0]['source_mm'],[0,0,0]),probability=1.)] if site else value['positions']
            for i,position in enumerate(locations):
                cells=joint[i*len(grid):(i+1)*len(grid)]
                W.require(all(r['distance_mm']==position['distance_mm'] and r['probability']==math.exp(r['log_probability'])
                              for r in cells) and math.isclose(math.fsum(r['conditional_on_position'] for r in cells),
                              1.,abs_tol=1.e-14,rel_tol=0.) and math.isclose(math.fsum(r['probability'] for r in cells),
                              position['probability'],abs_tol=1.e-14,rel_tol=0.),
                          'Summing over rates must reproduce the original position probabilities.')
        else:
            W.require(strength['status']=='unavailable_joint_rates' and strength['reason']
                      and not any(strength[k] for k in ('joint','marginal','sources')),
                      'Keep unresolved source strengths unavailable, including all numerically failed alternatives.')
    else:
        W.require('joint_strength' not in report,'No rate posterior without an explicit common rate law.')
    paired=decl.get('numerical_coupling','disjoint')=='paired_by_population'
    group=moving_families(decl['family_id'],decl.get('co_located_sources',[]))
    W.require(inputs['source_model']==POPULATION_POSITION_MODEL and inputs['archive']==obs['archive']
              and inputs.get('co_located_sources',[])==decl.get('co_located_sources',[])
              and inputs.get('joint_rate_prior')==decl.get('joint_rate_prior')
              and inputs['observation']==decl['observation'] and inputs['anchor_admission']==decl['anchor_admission']
              and inputs['selected_original_trigger_ids']==obs['selected_original_trigger_ids']==report['original_ids']
              and inputs['family_id']==decl['family_id']==report['family_id'] and inputs['source_points']==points
              and checks['numerical_coupling']==decl.get('numerical_coupling','disjoint')
              and inputs['coordinate_frame']=='canonical_transport_world_mm' and inputs['crystal_center_mm']==[0,0,0]
              and report['status']==value['status'] and report['calibrated_coverage'] is False and report['ranked'] is False
              and [r['source'] for r in value['hypotheses']]==points
              and [r['source_id'] for r in checks['joint']]==[p['id'] for p in points]
              and [r['source_ids'] for r in checks['contrasts']]==[[a['id'],b['id']] for a,b in combinations(points,2)]
              and report['unresolved_pairs']==[c['source_ids'] for c in checks['contrasts'] if not c['separated']]
              and all(value[k]==0 for k in ('new_population_draws','new_noise','new_native','new_transport','new_scores','new_selector_evaluations')),
              'Keep one source, one observation, every declared alternative and each joint comparison.')
    designs=set()
    seeds=set()
    layout={}
    rosters=set()
    histories=set()
    for row,slot,lanes in zip(value['hypotheses'],decl['positions'],evidence,strict=True):
        W.require(row['distance_from_crystal_center_mm']==math.dist(row['source']['source_mm'],inputs['crystal_center_mm']),
                  'Retain the original detector-centred distance for each tested position.')
        for key,source in lanes.items():
            saved=row[key]
            W.require(saved['binding']==slot[key],'Retain primary and numerical check in declared order.')
            if source is None:
                W.require(not eligible and saved['status']=='missing' and saved['log_ratio'] is None and saved['mcse'] is None,
                          'A missing source alternative cannot yield a quantitative estimate.')
                continue
            record,estimate,error,streams,libs=source
            if decl.get('joint_rate_prior') is not None:
                estimate=saved['rate_marginal']
                error=estimate['numerical_error']
                ids=[r['id'] for r in streams['rows']]
                unknown=list(dict.fromkeys(estimate['numerator']['unknown_population_ids']+
                                           estimate['selection']['unknown_population_ids']))
                W.require(estimate['joint_rate_prior']==decl['joint_rate_prior']==saved['rates']['joint_rate_prior']
                          and estimate['component_ids']==[p['id'] for p in decl['joint_rate_prior']['components']]
                          and estimate['population_count']==error['population_count']==len(ids)
                          and [r['id'] for r in estimate['rows']]==[r['id'] for r in estimate['population_rows']]==ids
                          and all(math.isfinite(r['log_mixture_density_ratio']) for r in estimate['population_rows'])
                          and all(p[k]['unknown_population_ids']==estimate[k]['unknown_population_ids']
                                  for p in record['points'] for k in ('numerator','selection'))
                          and error['unknown_population_ids']==unknown
                          and estimate['unknown_contributions_present']==bool(unknown)
                          and ('rows' not in error or [r['row_ordinal'] for r in error['rows']]==list(range(len(ids)))),
                          'Retain the whole rate prior, all shared populations and their signed influences.')
            else:
                W.require('rate_marginal' not in saved,'A fixed rate lane cannot carry an undeclared mixture.')
            physical=[dict(id=f['family_id'],source_id=f['source_id'],source_mm=f['source_position_global_mm'],
                           unit='emitted_photons_per_second' if f['source_id']=='gegi_mono_gamma_v1' else 'activity_Bq',
                           baseline_rate=f['specification'].get('activity_Bq',f['specification'].get('emitted_photons_per_second')))
                      for f in record['source_families'] if f['family_kind']=='new_parent']
            rows=streams['rows']
            ids=[r['id'] for r in rows]
            expected=[r['population_seed'] for r in rows]+[r.get('new_noise_seed',r.get('noise_seed')) for r in rows]
            diag=estimate['conditional_diagnostic']
            W.require(saved['kind']==record['kind'] and saved['target_population']==record['target_population']
                      and saved['physical_sources']==physical
                      and saved['population_count']==len(ids) and saved['population_ids']==ids and saved['seeds']==expected
                      and saved['roster_sha256']==[r['population_roster']['sha256'] for r in rows]
                      and saved['numerator']==estimate['numerator'] and saved['selection']==estimate['selection']
                      and saved['log_ratio']==diag['log_ratio_known_part']
                      and saved['unknown_completion_bounds']==[diag['log_unknown_envelope_lower'],diag['log_unknown_envelope_upper']]
                      and saved['mcse']==(error or {}).get('first_order_log_ratio_mcse')
                      and saved['noise_draws_per_population']==record['noise_draws_per_population'],
                      'Keep both saved means, unknown bounds, samples and numerical errors at the same position.')
            moving=[(f,l) for f,l in zip(record['source_families'],libs,strict=True)
                    if (f['family_id'] if f['family_kind']=='new_parent' else f['specification']['associated_cs_source_id']) in group]
            W.require(len(saved['moving_libraries'])==len(moving)>0
                      and all(m['library']==f['library'] and m['records']==lib['records'] and m['family_id']==f['family_id']
                              and m['position_mm']==lib['source_position_global_mm']==slot['source_mm']
                              and m['truth']==lib['provenance']['transport_inputs']['truth.lh5']
                              and m['initial_mark_count']==lib['initial_parent_count']
                              for m,(f,lib) in zip(saved['moving_libraries'],moving,strict=True)),
                      'Keep the source and associated inventory at their own forward-simulated position.')
            if eligible:
                if 'log_ratio_terms' in saved:
                    W.require(saved['log_ratio_terms']==population_ratio_terms(record,estimate,error),
                              'Keep both position-specific baseline peaks with the signed rate terms.')
                if paired and key in layout:
                    W.require(layout[key]==(ids,expected,saved['noise_draws_per_population'])
                              and [v['row_ordinal'] for v in error['rows']]==list(range(len(ids))),
                              'Paired position alternatives must use the original row order, seeds and noise counts.')
                else:
                    W.require(seeds.isdisjoint(expected),'Keep the two numerical integrations independent.')
                    layout[key]=(ids,expected,saved['noise_draws_per_population'])
                W.require(not saved['issues'] and saved['log_ratio']<=0. and 0.<saved['mcse']<=1.
                          and error['status']=='available_first_order_empirical_log_moment'
                          and all(not estimate[k]['unknown_population_ids'] and
                                  saved['effective_sample_size'][k]==estimate['concentration'][k]['effective_sample_size']>1.
                                  for k in ('numerator','selection'))
                          and not diag['unknown_contributions_present'] and len(set(expected))==2*len(ids)
                          and rosters.isdisjoint(saved['roster_sha256']) and len(set(saved['roster_sha256']))==len(ids)
                          and row['primary']['moving_libraries']==row['independent_check']['moving_libraries'],
                          'Do not promote unknown contributions, concentrated results or reused numerical samples.')
                seeds.update(expected)
                rosters.update(saved['roster_sha256'])
                designs.add(saved['design_sha256'])
        if eligible:
            current={m[k]['sha256'] for m in row['primary']['moving_libraries'] for k in ('library','truth','records')}
            W.require(current.isdisjoint(histories),'Keep separate physical histories at different positions.')
            histories.update(current)
    if not eligible:
        W.require(value['status']==(MISSING_SITE if site else 'unavailable_joint_position') and report['reasons']
                  and report['uncertainty_status']==('known_coordinate_input' if site else 'unavailable')
                  and all(report[k] is None for k in ('source_position_mm','source_distance_mm','distance_distribution','uncertainty')),
                  'Keep all unsupported estimates and intervals unavailable.')
        return 'bound'
    W.require(admission is not None and admission['observed_cell_admission']['observed_union_selected_at_all_original_anchors'] is True
              and checks['anchor_admitted'] and checks['same_design'] and len(designs)==1
              and not checks['overlapping_streams'] and not checks['incompatible_pairs']
              and all((not paired and not c['paired_errors']) or (paired
                      and c['paired_errors']['primary']['first_order_log_contrast_mcse']==c['primary_mcse']
                      and c['paired_errors']['independent_check']['first_order_log_contrast_mcse']==c['check_mcse'])
                      for c in checks['contrasts'])
              and all(c['within_two_mcse'] and c['mcse_at_most_one'] for group in ('joint','contrasts') for c in checks[group]),
              'Require the same accepted ADC union and independent numerical agreement for every contrast.')
    if site:
        return 'bound'
    return _discrete_identity(value,decl['conditioned_prior'],'exhaustive_positions_given_joint_anchor_selection')


def _rate_moment_identity(value,prior=None):
    grid=value['grid_pair_covariance']
    if 'paired_moments' not in grid:
        W.require(not any(p.get('photon_rates') for p in value['points']),
                  'Joint photon-rate estimates require the complete paired population evidence.')
        return  # Historical nuclear-only grids retain their original covariance.
    ids=grid['population_ids']
    size=len(value['points'])
    W.require(len(ids)==len(set(ids))==value['population_count']
              and grid['grid_ids']==[p['id'] for p in value['points']]
              and len(grid['paired_moments'])==size==len(grid['signed_log_covariance'])==len(grid['covariance_matrix'])
              and [(p['left_id'],p['right_id']) for p in grid['grid_pair_contrasts']]==list(combinations(grid['grid_ids'],2)),
              'Preserve each original population and rate contrast once.')
    for point,moment,linear,signed in zip(value['points'],grid['paired_moments'],grid['covariance_matrix'],
                                         grid['signed_log_covariance'],strict=True):
        unknown=list(dict.fromkeys(point['numerator']['unknown_population_ids']+point['selection']['unknown_population_ids']))
        W.require(moment['grid_id']==point['id'] and moment['population_count']==len(ids)
                  and ids==[r['id'] for r in point['rows']]==[r['id'] for r in point['population_rows']]
                  and moment['unknown_population_ids']==unknown
                  and ('rows' not in moment or [r['row_ordinal'] for r in moment['rows']]==list(range(len(ids))))
                  and len(linear)==len(signed)==size and linear==[v['linear'] if v else None for v in signed],
                  'Bind the signed covariance and unknowns to their original row order.')
    mixed=value.get('background_marginal')
    W.require((mixed is None)==(prior is None),'Retain the explicit background prior only when declared.')
    if mixed is None:
        return
    W.require(mixed['prior']==prior and mixed['status']=='numerically_unresolved_external_rate_marginal'
              and prior['kind']=='common_external_rate_prior_before_observation'
              and len(prior['components'])>=2 and all(c['mass']>0. for c in prior['components'])
              and math.isclose(math.fsum(c['mass'] for c in prior['components']),1.,rel_tol=0.,abs_tol=1.e-14)
              and mixed['population_count']==len(ids) and mixed['grid_pair_covariance']['population_ids']==ids
              and 'background_marginal' not in mixed and 'paired_moments' in mixed['grid_pair_covariance'],
              'Keep the pre-observation rate law and original shared population denominator.')
    original={p['id']:p for p in value['points']}
    W.require(Counter(k for group in mixed['points'] for k in group['component_ids'])==Counter(original.keys()),
              'Retain every declared rate point exactly once.')
    for target in mixed['points']:
        group=[original[key] for key in target['component_ids']]
        W.require([p['photon_rate_scales'] for p in group]==[c['photon_rate_scales'] for c in prior['components']]
                  and all(p['source_activities_Bq']==target['source_activities_Bq']
                          and p['associated_inventory']==target['associated_inventory']
                          and all(p[k]['unknown_population_ids']==target[k]['unknown_population_ids']
                                  for k in ('numerator','selection')) for p in group),
                  'Keep all external rates at each fixed isotope activity and preserve unknowns in both lanes.')
    _rate_moment_identity(mixed)


def _identity(root, config, value, path, read):
    kind = value.get('kind')
    if kind==CASCADE_SUPPORT:
        _,cfg=read(value['declaration'])
        _,archive=read(cfg['archive'])
        _,lines=read(cfg['line_support'])
        data=value['support']
        W.require(cfg['line_support']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                             if a.get('role')=='common_line_support'),None)
                  and archive['source_mm']==data['position_mm'] and data['parents']==sum(b['parents'] for b in value['blocks'])
                  and data['two_lines']==sum(len(b['rows']) for b in value['blocks'])
                  and data['original']==lines['support']['co_law'][cfg['position']]['cascade']['capable'],
                  'Keep the matched archive separate from the smaller empirical estimator.')
        return 'bound'
    if kind==WINDOW_CONTRIBUTIONS:
        _,cfg=read(value['declaration'])
        _,validation=read(cfg['validation'])
        _,source=read(validation['declaration'])
        _,single=read(source['single'])
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')}
        c=value['comparison']
        ids=[r['id'] for r in c['rows']]
        W.require(cfg['validation']==refs['common_line_validation']
                  and validation['region']==refs['common_readout_region']
                  and source['single']==refs['single_acquisition_outcome']
                  and source['archive']==config['acquisition']['candidate_archive']
                  and c['status']=='simulation_truth_only' and ids==single['outcome']['candidate_ids']
                  and sorted(ids+c['unavailable'])==single['outcome']['trigger_ids']
                  and c['total']==len(ids)+len(c['unavailable'])
                  and set(c['sources'])==set(validation['comparison']['by_source']),
                  'Match simulated voltage contributions to the original recorded windows.')
        return 'bound'
    if kind==LINE_VALIDATION:
        _,cfg=read(value['declaration'])
        _,region=read(value['region'])
        _,report=read(cfg['acquisition'])
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')}
        comparison=value['comparison']
        totals=comparison['by_source'].values()
        W.require(cfg['single']==refs['single_acquisition_outcome']==region['single']
                  and cfg['line_support']==refs['common_line_support'] and value['region']==refs['common_readout_region']
                  and cfg['execution']==region['execution'] and cfg['acquisition']==config['acquisition']['report']
                  and cfg['archive']==config['acquisition']['candidate_archive']
                  and comparison['status']=='simulation_truth_only'
                  and sum(v['parents'] for v in totals)==report['source']['initial_parents']
                  and sum(v['active_groups'] for v in totals)==report['source']['complete_native_groups']
                  and sum(v['delayed_groups'] for v in totals)==report['source']['delayed_groups_after_acquisition'],
                  'Display simulated truth separately alongside the matching sealed result.')
        return 'bound'
    if kind==INVENTORY_SUPPORT:
        _,cfg=read(value['declaration'])
        _,lines=read(cfg['line_support'])
        _,batch=read(cfg['batch'])
        _,native=read(cfg['native'])
        _,clock=read(batch['schedule'])
        data=value['support']
        views=[v for v in clock['views'].values() if v['start']['contract']['position_global_mm']==data['position_mm']]
        W.require(cfg['line_support']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                             if a.get('role')=='common_line_support'),None)
                  and read(native['plan'])[1]['library']==cfg['batch']
                  and data['deaths']==sum(len(v['births_ns']) for v in views)
                  and data['positive']==len(value['first_delays_ns'])
                  and data['assignments'].keys()==lines['support']['assignments'].keys(),
                  'Keep the matched initial inventory separate from the observed recording.')
        return 'bound'
    if kind==LINE_SUPPORT:
        _,cfg=read(value['declaration'])
        _,plan=read(cfg['plan'])
        _,single=read(cfg['single'])
        _,report=read(cfg['acquisition'])
        data=value['support']
        W.require(cfg['single']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                        if a.get('role')=='single_acquisition_outcome'),None)
                  and cfg['acquisition']==config['acquisition']['report']
                  and data['live_ns']==report['live_time_ns']
                  and data['last_birth_ns']==data['live_ns']-report['identity']['readout_tail_ns']
                  and data['n']==report['source']['initial_parents']
                  and data['references']==len(value['paired'])==len(plan['clocks'])
                  and data['co_law'].keys()==plan['positions_mm'].keys()==single['outcome']['positions_mm'].keys()
                  and {k:v['fraction'] for k,v in data['assignments'].items()}==plan['anchors'],
                  'Keep the forward line contributions with their original clock, whole-parent banks and positions.')
        return 'bound'
    if kind==READOUT_REGION:
        _,execution=read(value['execution'])
        _,plan=read(execution['plan'])
        _,decl=read(plan['declaration'])
        _,done=read(value['readout'])
        read(done['store'],binary=True)
        result=value['outcome']
        single=next((_pick(a,('ref','sha256')) for a in config['artifacts']
                     if a.get('role')=='single_acquisition_outcome'),None)
        W.require(single==decl['single']==value['single'] and done['execution']==value['execution']
                  and result['positions_mm']==plan['positions_mm']==read(single)[1]['outcome']['positions_mm']
                  and result['columns'].keys()==value['columns'].keys()==plan['positions_mm'].keys()
                  and result['observations']==plan['counts'] and result['new']==done['completed']==execution['needed']
                  and result['reused']==done['reused']==execution['reused']
                  and result['complete_through']==execution['complete_through']==result['unresolved'][0]['level']
                  and result['references']==len(plan['clocks'])==19 and result['pure_cs']['cobalt_position_mm'] is None,
                  'Keep the fraction analysis with its original recording, paired clocks and unresolved signals.')
        for k,item in value['columns'].items():
            _,record=read(item)
            column=result['columns'][k]
            W.require(record['key']==k and record['execution']==value['execution']
                      and record['bands']==column['bands'] and record['ranks'][0][1]==column['pure_co_rank']
                      and record['ranks'][-1][0]==result['complete_through'] and len(record['ranks'])==column['cells'],
                      'Use the saved intervals and count ranks at this position.')
        return 'bound'
    if kind==SINGLE_OUTCOME:
        from gegi_single_acquisition import assemble
        _,cfg=read(value['declaration'])
        W.require(cfg['archive']==config['acquisition']['candidate_archive']
                  and cfg['acquisition']==config['acquisition']['report']
                  and value['outcome']['candidate_ids']==config['original_trigger_ids']
                  and value['outcome']==assemble(cfg,lambda ref:read(ref)[1]),
                  'Keep the original acquisition, measured IDs and sealed model outcomes.')
        return 'bound'
    if kind==THREE_VIEW_PATTERNS:
        _,cfg=read(value['declaration'])
        _,spectra=read(value['spectra'])
        W.require(value['spectra']==cfg['spectra']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='continuous_spectra'),None)
            and [r['case_id'] for r in value['cases']]==[r['case_id'] for r in spectra['cases']]
            and value['status']=='conditional_three_view_patterns','Use the same observed and calibration exposures.')
        return 'bound'
    if kind==STRIP_PULSES:
        _,cfg=read(value['declaration'])
        _,native=read(value['native'])
        W.require(value['bands']==cfg['preparation_result']==native['preparation_result']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='strip_ray_bands'),None)
            and value['archive']==cfg['archive'] and value['original_ids']==native['target_family']['original_ids']
            and len(value['paths'])==len(native['slots']) and value['status']=='conditional_strip_waveform_comparison',
            'Keep the original ADC archive, strip witnesses and native results together.')
        return 'bound'
    if kind==STRIP_RAY_BANDS:
        _,cfg=read(value['declaration'])
        _,fp=read(value['footprint'])
        W.require(value['footprint']==cfg['footprint']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='strip_footprint'),None)
            and [r['parallel_key'] for r in value['rays']]==[k for k,v in fp['views'].items() if v['parallel']]
            and value['status']=='conditional_open_radial_families',
            'Use the original strip paths and incident rays.')
        return 'bound'
    if kind==STRIP_FOOTPRINT:
        _,cfg=read(value['declaration'])
        _,previous=read(value['ordered_geometry'])
        W.require(value['ordered_geometry']==cfg['ordered_geometry']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='ordered_line_geometry'),None)
            and [r['id'] for r in value['events']]==[r['id'] for r in previous['events']]
            and value['status']=='conditional_strip_footprint_geometry',
            'Use the matching ordered geometry and measured strip set.')
        return 'bound'
    if kind==ORDERED_LINE_GEOMETRY:
        _,cfg=read(value['declaration'])
        _,top=read(value['topologies'])
        W.require(value['topologies']==cfg['topologies']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                                                if a.get('role')=='line_topologies'),None)
                  and [r['id'] for r in value['events']]==[r['id'] for r in top['events'] if 'topology' in r]
                  and value['status']=='conditional_measured_center_geometry',
                  'Use the same measured strip assignments and original events.')
        return 'bound'
    if kind==LINE_TOPOLOGIES:
        _,cfg=read(value['declaration'])
        _,spectra=read(value['spectra'])
        _,single=read(value['single'])
        W.require(value['spectra']==cfg['spectra']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                                        if a.get('role')=='continuous_spectra'),None)
                  and spectra['single']==value['single'] and
                  [(r['id'],r['candidate'],r['energy_keV']) for r in single['cards']]==
                  [(r['id'],r['candidate'],r['energy_keV']) for r in value['events']],
                  'Keep measured energies and every accepted trigger in recorded order.')
        for row in value['events']:
            if 'topology' in row:
                _,done=read(row['topology']['complete'])
                W.require(done['selected_original_trigger_ids']==[row['id']]
                          and done['site_counts']==[row['topology']['site_count']],
                          'Use the declared topology for this candidate.')
        return 'bound'
    if kind==CLOCK_SPECTRA:
        _,cfg=read(value['declaration'])
        _,spectra=read(value['spectra'])
        _,clock=read(value['clock'])
        W.require(value['spectra']==cfg['spectra']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                                        if a.get('role')=='continuous_spectra'),None)
                  and clock['declaration']==value['declaration'] and value['original']==spectra['original']
                  and value['positions_mm']==spectra['positions_mm']
                  and clock['rates_Bq']=={k:r['rates_Bq'] for k,r in value['assignments'].items()}
                  and all(row['records'].keys()==value['positions_mm'].keys() for row in value['assignments'].values()),
                  'Bind every assignment to the count-stop spectrum, parent clock and position roster.')
        return 'bound'
    if kind==CONTINUOUS_SPECTRA:
        _,cfg=read(value['declaration'])
        _,study=read(value['inventory'])
        _,stage=read(value['calibration'])
        _,original=read(value['single'])
        W.require(value['inventory']==cfg['inventory']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                                        if a.get('role')=='inventory_pose_readout'),None)
                  and value['declaration']==stage['declaration'] and value['original']==original['summary']
                  and cfg['archive']==original['archive'] and cfg['report']==original['report']
                  and value['positions_mm']==study['positions_mm']
                  and value['views'].keys()==stage['records'].keys()==study['recordings'].keys()
                  and all(r['record']==study['recordings'][k]['record'] for k,r in value['views'].items())
                  and [r['views'] for r in value['cases']]==[r['views'] for r in study['cases']],
                  'Connect each continuous spectrum to its recorded exposure and keep the original archive separate.')
        return 'bound'
    if kind==CONTINUOUS_RATE_PROFILE:
        _,prior=read(value['comparison'])
        _,cfg=read(value['declaration'])
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        W.require(value['clock']==prior['clock']==refs.get('continuous_source_clock')
                  and value['comparison']==refs.get('continuous_pose_rank') and cfg['reference']==prior['reference']
                  and value['positions_mm']==prior['positions_mm']
                  and [(c['case_id'],c['example']) for c in value['cases']]==
                      [(c['case_id'],c['example']) for c in prior['cases']]
                  and all(c['fits'].keys()==value['positions_mm'].keys() for c in value['cases']),
                  'Keep every source candidate and the original continuous reference model.')
        return 'bound'
    if kind==WEIGHTED_SOURCE_CLOCK:
        _,base=read(value['clock'])
        _,cfg=read(value['declaration'])
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        clock_ref=refs.get('continuous_source_clock')
        if clock_ref!=value['clock']:
            _,clock=read(clock_ref)
            W.require(clock['base_clock']==value['clock'] and clock['weighted_inputs']==refs['weighted_source_clock'],
                      'Use the derived clock for these weighted inputs.')
        expected={(k,p,t['bank']) for k,v in base['views'].items() for p,t in v['cobalt'].items()
                  if t['bank'] in value['banks']}
        W.require(cfg['clock']==value['clock'] and cfg['native_plan']==value['native_plan']
                  and len(value['updates'])==len(expected)
                  and {(u['view'],u['point'],u['bank']) for u in value['updates']}==expected
                  and all(not base['co'][k]['marks'] for k in value['banks']),
                  'Retain the entire original off-axis roster and clock.')
        return 'bound'
    if kind==CONTINUOUS_POSE_RANK:
        _,clock=read(value['clock'])
        _,batch=read(value['reference'])
        if 'weighted_inputs' in clock:
            _,prior=read(value['prior_rank'])
            _,arrivals=read(batch['arrivals'])
            W.require(arrivals['weighted_inputs']==clock['weighted_inputs']
                      and batch['prior_rank']==value['prior_rank'] and prior['clock']==clock['base_clock']
                      and prior['reference']==batch['original']==arrivals['reference']
                      and value['changed']+value['reused']==sum(len(rows)*len(value['positions_mm'])
                          for rows in batch['parts'].values()),
                      'Keep the original comparison and every reused or changed acquisition.')
        W.require(value['clock']==batch['clock']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='continuous_source_clock'),None)
            and value['positions_mm']==clock['positions_mm']
            and {k for c in value['cases'] for k in c['views']}==set(clock['views'])
            and all(f['denominator']==batch['replicates']+1 for c in value['cases'] for f in c['by_point'].values()),
            'Keep the complete reference ensemble and measured clock at each pose.')
        return 'bound'
    if kind==CONTINUOUS_SOURCE_CLOCK:
        _,cfg=read(value['declaration'])
        _,study=read(value['inventory'])
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        W.require(value['inventory']==cfg['inventory']==refs.get('inventory_pose_readout')
            and value['matrix']==cfg['matrix']==refs.get('single_parent_matrix')
            and cfg['spectra']==refs.get('continuous_spectra') and value['live_ns']==study['live_time_ns']
            and value['views'].keys()==study['recordings'].keys()
            and all(r['observation']['record']==study['recordings'][k]['record'] for k,r in value['views'].items()),
            'Retain the original acquisition cutoffs, committed cards and independent calibration.')
        return 'bound'
    if kind==POSE_RANGE_INFORMATION:
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        _,calibration=read(value['calibration'])
        _,response=read(value['response'])
        W.require(value['response']==refs.get('pose_range_response') and calibration['matrix']==response['matrix']
                  and value['pooled']==calibration['pooled']==refs.get('pooled_pose_response')
                  and [(r['side'],r['segment']) for r in value['results']]==
                      [(k,i) for k,p in response['profiles'].items() for i in range(len(p['nodes'])-1)],
                  'Bind each range segment to the original detector and measured background calibration.')
        return 'bound'
    if kind==MARKED_POSE_RANGE:
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        _,cal=read(value['calibration'])
        _,original=read(value['matrix'])
        _,cfg=read(value['declaration'])
        _,response=read(value['response'])
        W.require(cal['declaration']==value['declaration'] and cal['producer']==value['producer']
                  and value['response']==refs.get('pose_range_response')==cfg['response']
                  and value['matrix']==refs.get('single_parent_matrix')==response['matrix']
                  and cal['profiles']==response['profiles']
                  and {c['case']:c['views'] for c in value['cases']}==original['roster'],
                  'Bind the original held-out three-view combinations and geometric response.')
        for c in value['cases']:
            cols=[original['reserved'][k] for k in c['views']]
            W.require(c['totals']['observed']==c['marked']['observed']==[sum(v['marks'].values()) for v in cols]
                      and c['totals']['unknown']==c['marked']['unknown']==[v['unknown'] for v in cols],
                      'Use the same reserved parents for both distance estimates.')
        return 'bound'
    if kind==MEASURED_MARK_RANGE:
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        _,count=read(value['count_fit'])
        _,original=read(refs['marked_pose_range'])
        _,measurement=read(value['observation'])
        views=[measurement['views'][k] for k in ('a','b_minus','b_plus')]
        W.require(value['count_fit']==refs.get('interior_measurement')
                  and value['calibration']==original['calibration'] and value['source_mm']==count['source_mm']
                  and measurement['seconds']==count['seconds']==value['seconds']
                  and [len(v['triggers']) for v in views]==value['profile']['observed']==[sum(c[:-1]) for c in count['counts']]
                  and [v['unknown'] for v in views]==value['profile']['unknown']==[c[-1] for c in count['counts']],
                  'Compare marked and count estimates from the same isolated exposure.')
        return 'bound'
    if kind==BACKGROUND_CONTROLS:
        _,cfg=read(value['declaration'])
        _,ref=read(value['reference'])
        _,matrix=read(cfg['matrix'])
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        _,aligned=read(refs['aligned_cobalt_response'])
        W.require(value['reference']==cfg['reference'] and value['calibration']==ref['calibration']==aligned['calibration']
                  and [c['case_id'] for c in value['cases']]==[c['case_id'] for c in matrix['cases']],
                  'Preserve the original exposures and the separate finite Ba reference.')
        for c in value['cases']:
            _,obs=read(c['observation'])
            test=c['result']
            views=[obs['views'][k] for k in ('a','b_minus','b_plus')]
            W.require(test['observation_sha256']==c['observation']['sha256'] and test['producer']==ref['producer']
                      and test['observed']==[len(v['triggers']) for v in views]
                      and test['unknown']==[v['unknown'] for v in views],'Keep every positive control record.')
        return 'bound'
    if kind==MIDPOINT:
        _,inputs=read(value['inputs'])
        _,cfg=read(inputs['declaration'])
        _,cal=read(value['region'])
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        _,aligned=read(refs['aligned_cobalt_response'])
        W.require(cal['source']==value['calibration']==cfg['calibration']==aligned['calibration']
                  and cfg['region']==value['region'] and [c['side'] for c in value['cases']]==[None,'left','right'],
                  'Keep the three registered controls with the frozen response and joint bounds.')
        for c in value['cases']:
            _,fit=read(c['estimate'])
            _,obs=read(c['observation'])
            views=[obs['views'][k] for k in ('a','b_minus','b_plus')]
            W.require(fit['observation']==c['observation'] and c['source_mm']==cfg['source_mm'].get(c['side'])
                      and c['point']==_pick(fit['point'],('observed','unknown','best','status'))
                      and c['region']==_pick(fit['region'],('status','regions','confidence'))
                      and c['point']['observed']==[len(v['triggers']) for v in views]
                      and c['point']['unknown']==[v['unknown'] for v in views],
                      'Keep the measured view records, both rays and all boundary outcomes.')
        return 'bound'
    if kind==ALIGNED_COBALT_RESPONSE:
        _,cfg=read(value['declaration'])
        _,cal=read(value['calibration'])
        _,base=read(value['baseline'])
        required={k for k,c in base['columns'].items() if c['source']=='pilot'}
        W.require(cfg['baseline']==value['baseline'] and cal['aligned']==value['declaration']
                  and cfg['native']==value['native'] and required==value['columns'].keys()==value['records'].keys()
                  and cal['matched']==base['matched']==value['matched']==next((_pick(a,('ref','sha256'))
                      for a in config['artifacts'] if a['role']=='matched_cross_response'),None),
                  'Keep the original matched calibration and the three derived columns.')
        for k,v in value['columns'].items():
            W.require(v['triggers']==len(cal['columns'][k]['marks']) and cal['columns'][k]['source']=='guided'
                      and v['parents']==cal['columns'][k]['n']==v['zeros']+len(value['records'][k]),
                      'Keep the complete aligned parent counts.')
        return 'bound'
    if kind==POSITION_PAIR:
        _,inputs=read(value['inputs'])
        _,cfg=read(inputs['declaration'])
        _,cal=read(value['calibration'])
        W.require(value['calibration']==cfg['calibration'] and [c['side'] for c in value['cases']]==['left','right']
                  and cal['matched']==value['matched']==next((_pick(a,('ref','sha256'))
                  for a in config['artifacts'] if a['role']=='matched_cross_response'),None),
                  'Use the original matched calibration with the declared pair.')
        for c in value['cases']:
            _,fit=read(c['fit'])
            _,obs=read(c['observation'])
            views=[obs['views'][k] for k in ('a','b_minus','b_plus')]
            W.require(cfg['source_mm'][c['side']]==c['source_mm'] and fit['observation']==c['observation']
                      and fit['calibration']==value['calibration'] and fit['best']==c['best']
                      and fit.get('completion')==c['completion'] and fit['status']==c['status']
                      and fit['observed']==c['observed']==[len(v['triggers']) for v in views]
                      and fit['unknown']==c['unknown']==[v['unknown'] for v in views],
                      'Keep the paired measured outcomes and both position fits.')
        return 'bound'
    if kind==MATCHED_CROSS_RESPONSE:
        _,cfg=read(value['declaration'])
        _,original=read(value['response'])
        W.require(cfg['response']==value['response']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a['role']=='position_mark_response'),None)
            and cfg['native']==value['native'] and set(value['order'])==value['columns'].keys()==value['banks'].keys()
            and cfg['pairs']==[[r['first'],r['second']] for r in value['contrasts']],
            'Use the original response with its matched cross-position observations.')
        for key,row in value['columns'].items():
            W.require(row['position_mm']==original['columns'][key]['position_mm']
                      and row['parents']==row['zeros']+len(value['banks'][key]),
                      'Preserve the local coordinates and the full calibration denominator.')
        return 'bound'
    if kind==POSITION_MARK_RESPONSE:
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        _,cfg=read(value['declaration'])
        _,control=read(refs['marked_pose_range'])
        _,cal=read(cfg['calibration'])
        _,guided=read(cfg['guided'])
        _,archive=read(cfg['archive'])
        W.require(cfg['calibration']==control['calibration'] and cfg['archive']==refs.get('archive_cobalt_marks')
                  and set(value['order'])==value['columns'].keys()==cal['positions'].keys()
                  and [[r['anchor'],r['target']] for r in value['comparisons']]==cfg['pairs'],
                  'Use the original calibration positions and paired comparisons.')
        for key,c in value['columns'].items():
            expected=(archive['column']['n'] if key==archive['position'] else
                      guided['banks'][key]['parents'] if key in guided['banks'] else cal['train'][key]['n'])
            W.require(c['parents']==expected and c['position_mm']==cal['positions'][key]
                      and c['offset']==cal['offsets'][key],'Keep the entire local calibration denominator.')
        return 'bound'
    if kind==PAIRED_PREFIX:
        _,cfg=read(value['declaration'])
        _,pair=read(value['comparison'])
        _,cal=read(value['calibration'])
        W.require(value['comparison']==cfg['comparison']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a['role']=='paired_range_comparison'),None)
            and value['calibration']==cfg['calibration'] and value['horizon']==cfg['horizon']
            and value['horizon']['open'] and len(value['prefix']['records'])==len(cal['poses'][0]['rows']),
            'Keep the common open horizon and every original A reference.')
        for side in ('left','right'):
            row=value['results'][side]
            _,full=read(row['original'])
            W.require(row['original']==pair[side]['continuous_fit'] and full['status']=='open_observation'
                      and full['calibration']==value['calibration'] and row['views']==full['views']
                      and row['truth_mm']==pair[side]['truth_mm'] and row['views'][0]['count'] is None
                      and min(x['onset_ns'] for x in row['views'][0]['missing'])==value['horizon']['watermark_ns'],
                      'Keep the original open counts separate from the conditional fit.')
        return 'bound'
    if kind==PAIRED_RANGE_COMPARISON:
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        _,pair=read(value['declaration'])
        left,right=value['left'],value['right']
        W.require(left['truth_mm']==pair['source_mm'] and right['transport']==pair['right']
                  and right['count_fit']==refs.get('interior_measurement')
                  and right['marked_fit']==refs.get('measured_mark_range')
                  and right['continuous_fit']==refs.get('stream_mark_range'),
                  'Preserve the matched right-side results in the same study.')
        for case in (left,right):
            _,count=read(case['count_fit'])
            _,marked=read(case['marked_fit'])
            _,continuous=read(case['continuous_fit'])
            W.require(marked['count_fit']==case['count_fit'] and marked['calibration']==pair['marked']
                      and case['truth_mm']==count['source_mm']==marked['source_mm']==continuous['source_mm']
                      and case['continuous_counts']==[r['count'] for r in continuous['views']]
                      and case['isolated_unknown']==marked['profile']['unknown'],
                      'Retain both source positions, unknowns and continuous readout status.')
        return 'bound'
    if kind==STREAM_MARK_RANGE:
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        _,cal=read(value['calibration'])
        _,stream=read(value['recording'])
        _,isolated=read(refs['interior_measurement'])
        _,weighted=read(cal['weighted'])
        _,prepared=read(cal['prepared'])
        W.require(cal['kind']=='gegi_stream_mark_calibration_v1' and cal['response']==refs.get('pose_range_response')
                  and weighted['clock']==cal['clock'] and stream['live_time_ns']==cal['live_ns']
                  and value['recording']==refs.get('interior_stream') and value['source_mm']==isolated['source_mm']
                  and sum(len(p['rows']) for p in cal['poses'])==len(prepared['rows'])+len(prepared['pending'])
                  and (not any(r['count'] is None for r in stream['recordings'].values())
                       or (value['status']=='open_observation' and not value['best'])),
                  'Retain the continuous clock, weighted reference and every open observation.')
        return 'bound'
    if kind==INTERIOR_STREAM:
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        _,fit=read(refs['interior_measurement'])
        _,measurement=read(fit['measurement'])
        _,schedule=read(value['schedule'])
        _,cfg=read(schedule['declaration'])
        W.require(cfg['transport']==measurement['transport'] and value['producer']==schedule['producer']
                  and value['native']=={k:measurement[k+'_native'] for k in ('co','ba')}
                  and set(value['recordings'])==set(measurement['views'])==set(schedule['order'])
                  and value['live_time_ns']==schedule['exposure_ns']+schedule['tail_ns'],
                  'Compare the same interior clocks and current stores in both readouts.')
        for key,row in value['recordings'].items():
            _,view=read(row['record'])
            rec=view['recording']
            W.require(view['view']==key and view['native']==value['native'] and view['schedule']==value['schedule']
                      and view['producer']==value['producer'] and rec['committed']==len(rec['cards'])
                      and all(rec[k]==row[k] for k in ('status','count','committed','missing'))
                      and row['committed_candidates']==sum(c['candidate'] for c in rec['cards'])
                      and rec['count']==(None if rec['missing'] else rec['committed']),
                      'Keep closed trigger counts separate from unresolved readout prefixes.')
        return 'bound'
    if kind==INTERIOR_MEASUREMENT:
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        _,measurement=read(value['measurement'])
        _,transport=read(measurement['transport'])
        _,declaration=read(transport['declaration'])
        _,calibration=read(value['calibration'])
        W.require(value['response']==declaration['response']==refs.get('pose_range_response')
                  and value['calibration']==declaration['calibration']
                  and calibration['pooled']==refs.get('pooled_pose_response')
                  and measurement['counts']==value['counts'] and measurement['fields']==value['fields']==calibration['fields']
                  and value['source_mm']==declaration['source_mm'] and value['seconds']==measurement['seconds']
                  and all(set(measurement['views']).isdisjoint(d) for d in calibration['donors']),
                  'Use only the new interior observation and its independent calibration.')
        return 'bound'
    if kind==POSE_RANGE_PROFILE:
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        _,p=read(value['pooled'])
        W.require(value['pooled']==refs.get('pooled_pose_response')
                  and value['response']==refs.get('pose_range_response')
                  and [(c['case_id'],c['unknown']) for c in value['cases']]==
                      [(c['case_id'],c['unknown']) for c in p['cases']],
                  'Preserve the isolated observations, unknowns and calibrated pose response.')
        return 'bound'
    if kind==POSE_RANGE_RESPONSE:
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        _,cfg=read(value['declaration'])
        _,matrix=read(value['matrix'])
        W.require(value['matrix']==refs.get('single_parent_matrix')
                  and value['direct']==cfg['direct']==refs.get('cobalt_direct_parent')
                  and value['maps']==cfg['maps']==refs.get('first_interaction_map')
                  and {k for p in value['profiles'].values() for k in p['endpoints']}==matrix['positions_mm'].keys(),
                  'Preserve the two registered source rays, geometric responses and endpoint IDs.')
        return 'bound'
    if kind==POOLED_POSE_RESPONSE:
        _,cfg=read(value['declaration'])
        _,regions=read(value['regions'])
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        W.require(value['matrix']==cfg['matrix']==regions['matrix']==refs.get('single_parent_matrix')
            and value['direct']==cfg['direct']==refs.get('cobalt_direct_parent')
            and value['regions']==cfg['regions']==refs.get('parent_response_sets')
            and [(r['case_id'],r['original_retained']) for r in value['cases']]==
                [(r['case_id'],r['retained']) for r in regions['cases']],
            'Preserve the original cases and unrestricted regions with the measured calibration.')
        return 'bound'
    if kind==COBALT_DIRECT_PARENT:
        _,cfg=read(value['declaration'])
        _,source=read(value['incidence'])
        _,maps=read(source['maps'])
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        W.require(value['incidence']==cfg['incidence']==refs.get('cobalt_incidence')
            and value['matrix']==cfg['matrix']==refs.get('single_parent_matrix') and value['positions_mm']==maps['positions_mm']
            and value['parents']==source['summary']['parents'] and len(value['parts'])==len(source['parts']),
            'Use the same emission population at the original eight local positions.')
        return 'bound'
    if kind==COBALT_CONTACT_RESPONSE:
        _,cfg=read(value['declaration'])
        _,incidence=read(value['incidence'])
        _,marks=read(value['marks'])
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        W.require(cfg['incidence']==value['incidence']==refs.get('cobalt_incidence')
                  and value['marks']==refs.get('archive_cobalt_marks') and cfg['marks']==marks['declaration']
                  and value['source_mm']==incidence['source_mm']
                  and sum(c['n'] for c in value['crossings'].values())==incidence['summary']['parents']==marks['column']['n']
                  and sum(c['unknown'] for c in value['crossings'].values())==marks['column']['unknown'],
                  'Match the complete parent geometry and independent contact response.')
        return 'bound'
    if kind==COBALT_INCIDENCE:
        _,cfg=read(value['declaration'])
        _,plan=read(value['plan'])
        _,maps=read(value['maps'])
        W.require(value['maps']==cfg['maps']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='first_interaction_map'),None)
            and value['plan']==cfg['plan'] and value['source_mm']==plan['source_mm']
            and value['source_mm'] in maps['positions_mm'].values()
            and value['summary']['parents']==plan['parents'] and len(value['parts'])==len(plan['blocks']),
            'Retain every original cobalt block and the source in detector coordinates.')
        return 'bound'
    if kind==POSE_LEAKAGE_BOUND:
        _,cfg=read(value['declaration'])
        _,prior=read(value['projection'])
        W.require(value['projection']==cfg['projection']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='line_pose_projection'),None)
            and value['matrix']==cfg['matrix']==prior['matrix']
            and [(r['case_id'],r['original_retained']) for r in value['cases']]==
                [(r['case_id'],r['retained']) for r in prior['cases']],
            'Keep the unrestricted projection and disjoint background response.')
        return 'bound'
    if kind==LINE_POSE_PROJECTION:
        _,cfg=read(value['declaration'])
        _,prior=read(value['regions'])
        refs={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        W.require(value['first_interaction_map']==cfg['first_interaction_map']==refs.get('first_interaction_map')
            and value['regions']==cfg['regions']==refs.get('parent_response_sets')
            and value['matrix']==cfg['matrix']==prior['matrix']==refs.get('single_parent_matrix')
            and [(c['case_id'],c['original_retained']) for c in value['cases']]==
                [(c['case_id'],c['retained']) for c in prior['cases']],
            'Use the original combined observations and keep the whole-parent position regions.')
        return 'bound'
    if kind==PHOTON_STRIP_CONTRAST:
        _,cfg=read(value['declaration'])
        _,maps=read(value['first_interaction_map'])
        W.require(value['first_interaction_map']==cfg['first_interaction_map']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='first_interaction_map'),None)
            and {r['key']:r['emitted'] for r in value['summary']}=={r['key']:r['emitted'] for r in maps['comparison']},
            'Keep the two original irradiations and the declared first-interaction profiles.')
        return 'bound'
    if kind==FIRST_INTERACTION_MAP:
        _,cfg=read(value['declaration'])
        _,matrix=read(value['sources'])
        W.require(value['sources']==cfg['sources']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='single_parent_matrix'),None)
            and value['positions_mm']==(matrix['positions_mm'] | matrix['local_positions_mm'])
            and value['poses_mm']==matrix['poses'] and value['rotation_y_deg']==matrix['rotation']
            and value['rows'].keys()==value['positions_mm'].keys()
            and all([r['energy_keV'] for r in rows]==cfg['lines_keV'] for rows in value['rows'].values()),
            'Bind the direct photon sensitivity to the original local positions, poses and exact lines.')
        return 'bound'
    if kind==ARCHIVE_COBALT_MARKS:
        _,cfg=read(value['declaration'])
        _,plan=read(cfg['plan'])
        W.require(value['matrix']==cfg['matrix']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='single_parent_matrix'),None)
            and value['column']['n']==plan['parents'] and value['status']=='single_position_archive_benchmark'
            and value['position']==read(cfg['archive'])[1]['case'],'Require the full independent local response.')
        return 'bound'
    if kind==PARENT_MARK_LIKELIHOOD:
        _,cfg=read(value['declaration'])
        _,prior=read(value['regions'])
        W.require(value['regions']==cfg['regions']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='parent_response_sets'),None)
            and value['matrix']==cfg['matrix']==prior['matrix'] and value['positions_mm']==prior['positions_mm']
            and [(c['case_id'],c['retained']) for c in value['cases']]==[(c['case_id'],c['retained']) for c in prior['cases']],
            'Retain the all-completion regions and the measured marked response.')
        return 'bound'
    if kind==PARENT_RESPONSE_SETS:
        _,cfg=read(value['declaration'])
        _,matrix=read(value['matrix'])
        W.require(value['matrix']==cfg['matrix']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='single_parent_matrix'),None)
            and value['status']=='isolated_joint_response_regions' and value['positions_mm']==matrix['positions_mm']
            and [r['case_id'] for r in value['cases']]==[r['case_id'] for r in matrix['cases']],
            'Keep the calibration matrix and its original isolated observations.')
        return 'bound'
    if kind==SINGLE_PARENT_MATRIX:
        _,cfg=read(value['declaration'])
        _,prior=read(value['inventory_location'])
        W.require(value['inventory_location']==cfg['inventory_location']==next(
            (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='inventory_location'),None)
            and value['status']=='isolated_response_columns' and value['positions_mm']==prior['positions_mm']
            and [(r['views'],r['donors']) for r in value['cases']]==[(r['views'],r['donors']) for r in prior['cases']],
            'Bind the measured response columns to the isolated exposure and calibration partition.')
        return 'bound'
    if kind==INVENTORY_LOCATION:
        _,cfg=read(value['declaration'])
        _,study=read(value['inventory'])
        _,stage=read(value['readout'])
        W.require(cfg['inventory']==value['inventory']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                                       if a.get('role')=='inventory_pose_readout'),None)
                  and stage['native']==study['native'] and stage['declaration']==value['declaration']
                  and value['positions_mm']==study['positions_mm'] and value['confidence']==cfg['confidence']
                  and [r['views'] for r in value['cases']]==[r['views'] for r in study['cases']]
                  and all(set(r['views']).isdisjoint(k for group in r['donors'] for k in group)
                          for r in value['cases']),'Bind the original cases and independent barium calibration.')
        return 'bound'
    if kind in (MIXED_POSE_READOUT,INVENTORY_POSE_READOUT):
        first=kind==MIXED_POSE_READOUT
        key,role,count,status=(('continuous','continuous_pose_readout','initial_source_parents','mixed_view_response_only')
                               if first else ('empty','mixed_pose_readout','deaths','inventory_view_response_only'))
        _,clock=read(value['schedule'])
        _,cfg=read(clock['declaration'])
        _,native=read(value['native'])
        _,prior=read(value['prior'])
        W.require(value['prior']==cfg[key]==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                                      if a.get('role')==role),None)
                  and native['initial_parent_count']==value['summary'][count]
                  and clock['live_time_ns']==value['live_time_ns']==prior['live_time_ns']
                  and value['positions_mm']==prior['positions_mm'] and value['poses']==prior['poses']
                  and value['recordings'].keys()==prior['recordings'].keys()
                  and all(v['prior']==prior['recordings'][k]['record'] for k,v in value['recordings'].items())
                  and value['status']==status,
                  'Bind each mixed recording to its own original view and the common source clock.')
        return 'bound'
    if kind==COUNT_STOP_HOLDOUT:
        _,cfg=read(value['declaration'])
        _,fixed=read(cfg['model'])
        _,physical=read(cfg['independent'])
        _,stage=read(value['readout'])
        W.require(cfg['model']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                      if a.get('role')=='count_stop_mixture'),None)
                  and stage['declaration']==value['declaration'] and value['producer']==stage['producer']
                  and value['positions_mm']==fixed['positions_mm']
                  and [(r['case_id'],r['configured'],r['continuous_status']) for r in value['cases']]==
                      [(r['case_id'],r['configured_position'],r['status']) for r in physical['rows']]
                  and value['status']=='isolated_count_stop_holdout',
                  'Retain the configured independent source roster and separate isolated outcomes.')
        return 'bound'
    if kind==COUNT_STOP_MIXTURE:
        _,cfg=read(value['declaration'])
        _,src=read(cfg['strip'])
        _,marks=read(value['delayed'])
        links={a.get('role'):_pick(a,('ref','sha256')) for a in config['artifacts']}
        W.require(cfg['strip']==links.get('strip_activity_profile') and cfg['prompt']==links.get('prompt_mixed_position')
                  and cfg['activity']==links.get('mixed_position_activity') and cfg['acquisition']==config['acquisition']['report']
                  and marks['declaration']==value['declaration'] and marks['producer']==value['producer']
                  and value['positions_mm']==src['positions_mm'] and value['summary'].keys()==src['positions_mm'].keys()
                  and value['observed_counts'][0]==src['observed']['counts'][8]
                  and sum(value['observed_counts'][:2])==len(src['cards'])
                  and value['finite_positions']==src['finite_calibration']['retained']
                  and value['status']=='fixed_bank_single_view_count_stop',
                  'Bind the single-view likelihood to its actual clock, complete cards and reference responses.')
        return 'bound'
    if kind==MARKED_POSE_LIKELIHOOD:
        _,cfg=read(value['declaration'])
        _,old=read(cfg['reference'])
        W.require(cfg['reference']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                          if a.get('role')=='equal_time_location'),None)
                  and cfg['fixed']==old['fixed'] and value['positions_mm']==old['positions_mm']
                  and value['exposure_seconds']==old['exposure_seconds'] and value['confidence']==old['confidence']
                  and all(r['views']==s['views'] and r['example']==s['example'] and r['order_set']==s['retained']
                          and r['by_position'].keys()==old['positions_mm'].keys()
                          for r,s in zip(value['cases'],old['cases'],strict=True))
                  and value['status']=='isolated_marked_poisson_profile',
                  'Keep the isolated input, original position sets and separate profile estimates.')
        return 'bound'
    if kind==CONTINUOUS_POSE_READOUT:
        _,cfg=read(value['declaration'])
        _,old=read(value['reference'])
        W.require(value['reference']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                            if a.get('role')=='equal_time_location'),None)
                  and cfg['report']==config['acquisition']['report'] and old['schedule']==cfg['schedule']
                  and cfg['calibration']==old['fixed'] and value['positions_mm']==old['positions_mm']
                  and value['poses']==old['poses'] and value['recordings'].keys()==old['census'].keys()
                  and all(row['isolated_retained']==prior['retained'] and row['views']==prior['views']
                          and row['example']==prior['example'] for row,prior in zip(value['cases'],old['cases'],strict=True))
                  and value['status']=='exploratory_continuous_pose_transfer',
                  'Preserve both descriptions of the same source clocks.')
        return 'bound'
    if kind==EQUAL_TIME_LOCATION:
        _,clock=read(value['schedule'])
        _,cfg=read(clock['declaration'])
        _,fixed=read(value['fixed'])
        _,stage=read(value['readout'])
        W.require(cfg['fixed']==value['fixed']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                                     if a.get('role')=='three_pose_location'),None)
                  and value['positions_mm']==fixed['positions_mm'] and value['poses']==fixed['poses']
                  and value['exposure_seconds']==cfg['exposure_seconds'] and stage['schedule']==value['schedule']
                  and stage['native']==value['native'] and stage['producer']==value['producer']
                  and {r['id']:r['n'] for r in clock['exposures']}=={k:r['n'] for k,r in value['census'].items()}
                  and [(r['case_id'],r['example'],r['views']) for r in value['cases']]==
                      [(c['id'],c['world_id'],[v['id'] for v in c['views']]) for c in cfg['cases']]
                  and value['status']=='isolated_independent_poisson_views',
                  'Keep the original calibration, independent exposures and every outcome.')
        return 'bound'
    if kind==THREE_POSE_LOCATION:
        _,cfg=read(value['declaration'])
        _,two=read(cfg['known_rays'])
        _,stage=read(value['readout'])
        W.require(cfg['known_rays']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                            if a.get('role')=='two_pose_distance'),None)
                  and stage['declaration']==value['declaration'] and stage['native']==value['native']
                  and stage['producer']==value['producer'] and value['positions_mm']==two['positions_mm']
                  and value['poses']==cfg['poses'] and value['rotation_about_y_degrees']==cfg['rotation_about_y_degrees']
                  and value['local_positions_mm']=={p['id']:p['source_mm'] for p in cfg['cases']}
                  and value['status']=='matched_three_pose_isolated_grid',
                  'Bind all positions to the same three detector poses and original detector responses.')
        return 'bound'
    if kind==TWO_POSE_DISTANCE:
        _,cfg=read(value['declaration'])
        _,co=read(cfg['cobalt'])
        _,mixed=read(cfg['mixed'])
        _,base=read(mixed['declaration'])
        W.require(cfg['kind']==kind+'_declaration' and base['cobalt']==cfg['cobalt']
                  and base['acquisition']==config['acquisition']['report']
                  and co['positions_mm']==value['positions_mm']==mixed['positions_mm']
                  and cfg['rotation_to_second']==value['rotation_to_second']==[[-1,0,0],[0,1,0],[0,0,-1]]
                  and [_pick(c,('near','far','centre_b_mm','example_a','example_b')) for c in value['cases']]==cfg['poses']
                  and value['status']=='retrospective_two_point_known_ray',
                  'Preserve the isolated paired examples separately from the measured source.')
        return 'bound'
    if kind==STRIP_ACTIVITY_PROFILE:
        _,cfg=read(value['declaration'])
        _,prompt=read(cfg['prompt'])
        _,mixed=read(cfg['mixed'])
        _,base=read(mixed['declaration'])
        _,stage=read(value['cesium_readout'])
        W.require(cfg['kind']==kind+'_declaration' and cfg['prompt']==next(
                  (_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')=='prompt_mixed_position'),None)
                  and base['acquisition']==config['acquisition']['report'] and base['archive']==config['acquisition']['candidate_archive']
                  and cfg['cobalt']==base['cobalt'] and stage['declaration']==value['declaration']
                  and stage['producer']==value['producer'] and value['positions_mm']==mixed['positions_mm']==prompt['positions_mm']
                  and value['cesium']['parents']==prompt['census']['parents']
                  and [_pick(r,('id','decision','marked')) for r in value['cards']]==mixed['observed']['rows']
                  and value['observed']['counts'][0]==len(value['cards']) and value['status']=='isolated_parent_outer_sets',
                  'Keep the same measured roster and isolated calibration banks with their original positions.')
        return 'bound'
    if kind==PROMPT_MIXED_POSITION:
        _,cfg=read(value['declaration'])
        _,activity=read(cfg['activity'])
        _,native=read(value['native'])
        W.require(cfg['kind']=='gegi_prompt_cesium_v1_declaration'
                  and cfg['activity']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                                              if a.get('role')=='mixed_position_activity'),None)
                  and activity['kind']==MIXED_POSITION_ACTIVITY and native['census']==value['census']
                  and activity['positions_mm']==value['positions_mm']
                  and activity['observed']['counts']==value['observed']['counts']
                  and value['status']=='finite_prompt_bank_only',
                  'Use the calibrated cesium roster with its own current response and the same observed cards.')
        return 'bound'
    if kind==MIXED_POSITION_ACTIVITY:
        _,cfg=read(value['declaration'])
        _,ref=read(cfg['reference'])
        _,base=read(ref['declaration'])
        _,control=read(cfg['control'])
        _,protocol=read(control['declaration'])
        W.require(cfg['kind']==kind+'_declaration' and ref['kind']=='gegi_mixed_position_readout_v1'
                  and control['kind']=='gegi_independent_mixed_cases_v1' and protocol['reference']==cfg['reference']
                  and base['acquisition']==config['acquisition']['report']
                  and base['archive']==config['acquisition']['candidate_archive']
                  and [r['id'] for r in ref['observed']['rows'] if r['decision']=='candidate']==config['original_trigger_ids']
                  and ref['positions_mm']==value['positions_mm']=={p['id']:p['source_mm'] for p in config['source_points']}
                  and ref['observed']['counts']==value['observed']['counts']
                  and ref['comparisons']==value['observed']['as_configured']
                  and value['status']=='conditional_two_assignments_only',
                  'Keep the full measured card census, acquisition, grid and original rank comparison.')
        for row,old in zip(value['independent'],control['rows'],strict=True):
            W.require(all(row[k]==old[k] for k in ('case_id','status','recording')),
                      'Preserve the unavailable independent observations.')
        return 'bound'
    if kind==INCIDENT_PASSIVE_TRANSFER:
        _,cfg=read(value['declaration'])
        origin,vertices=read(value['vertices'])
        _,rule=read(cfg['angular_rule'])
        rates=value['rate_identity']
        W.require(cfg['kind']==kind+'_declaration' and cfg['vertices']==value['vertices']
                  and vertices['kind']==INCIDENT_PASSIVE_WITNESS and _identity(root,config,vertices,origin,read)=='bound'
                  and cfg['geometry']==value['geometry']['geometry']==rates['geometry']==vertices['geometry']['geometry']
                  and vertices['source_points']==value['source_points'] and cfg['passive_rates']==rates['passive_receipts']
                  and rule['azimuth_points']==cfg['points_per_material']==value['points_per_material']
                  and config['original_trigger_ids']==cfg['selected_original_trigger_ids']==[e['original_trigger_id'] for e in value['summary']]
                  and value['status']=='conditional_transfer_only' and value['resumed_from']==cfg.get('resume'),
                  'Preserve both source points, rates, material arcs and original IDs for conditional transmission.')
        for item in rates['input_bindings']:
            _bound(root,item)
        if value['resumed_from']:
            _,prior=read(value['resumed_from'])
            W.require(prior['kind']==kind and prior['vertices']==value['vertices'],'Keep the original unresolved transmission.')
        return 'bound'
    if kind==INCIDENT_PASSIVE_WITNESS:
        _,cfg=read(value['declaration'])
        origin,profile=read(value['energy_profile'])
        ids=config['original_trigger_ids']
        points=config['source_points']
        W.require(cfg['kind']==kind+'_declaration' and cfg['energy_profile']==value['energy_profile']
                  and profile['kind']==INCIDENT_ENERGY_PROFILE and _identity(root,config,profile,origin,read)=='bound'
                  and cfg['geometry']==value['geometry']['geometry'] and cfg['selected_original_trigger_ids']==ids
                  and points==value['source_points'] and [p['id'] for p in points]==[r['source_id'] for r in value['summary']]
                  and [(s['id'],i) for s in points for i in ids]==[(r['source_id'],r['original_trigger_id']) for r in value['results']]
                  and all([e['original_trigger_id'] for e in p['events']]==ids for p in value['summary']),
                  'Retain the geometry, all source hypotheses and each original energy profile.')
        _bound(root,cfg['geometry'])
        return 'bound'
    if kind==INCIDENT_ENERGY_PROFILE:
        _,cfg=read(value['declaration'])
        events,spec,choices=incident_profile_inputs(root,read,cfg)
        W.require(config['source_model']==spec['source_model'] and config['source_points']==spec['source_points']==value['source_points']
                  and config['original_trigger_ids']==spec['selected_original_trigger_ids']
                  and config['acquisition']['candidate_archive']==events[0]['archive']
                  and value['incident_lines_keV']==spec['incident_lines_keV']
                  and value['summary']['ranked'] is False and value['summary']['source_position_mm'] is None,
                  'Keep the declared physical hypotheses and conditional scope of the energy profile.')
        for e,g,r,summary in zip(events,choices,value['events'],value['summary']['events'],strict=True):
            W.require(r['original_trigger_id']==e['original_trigger_id']==summary['original_trigger_id']
                      and r['completion']==g['profile']['completion'] and r['positions_mm']==g['positions_mm']
                      and r['center_only_slots']==summary['center_only_slots']==g['profile'].get('center_only_slots',[]),
                      'Keep every original profile and all held coordinates distinct.')
        return 'bound'
    if kind==EMPTY_START_POSITIONS:
        _,cfg=read(value['declaration'])
        _,run=read(value['plan'])
        _,grid=read(cfg['grid'])
        refpath,ref=read(cfg['reference'])
        fixed=dict(config,source_model='empty_start_parent_population_joint_adc',
                   source_points=[dict(id=f['family_id'],source_mm=f['source_position_global_mm']) for f in ref['source_families']])
        W.require(cfg['kind']==kind+'_declaration' and run['declaration']==value['declaration']
                  and config['source_model']=='empty_start_paired_positions' and ref['kind']==POPULATION_EMPTY_START
                  and _identity(root,fixed,ref,refpath,read)=='bound' and ref['archive']==value['archive']
                  and value['selected_original_trigger_ids']==grid['selected_original_trigger_ids']==ref['selected_original_trigger_ids']
                  and value['moving_family']==cfg['moving_family'] and value['summary']['ranked'] is False
                  and value['source_points']==grid['source_points']==config['source_points'],
                  'Keep the fixed background, original family clocks, trigger IDs and paired position hypotheses.')
        if value.get('finalization'):
            _,finish=read(value['finalization'])
            W.require(finish['plan']==value['plan'],'Bind the original calculation before summary recovery.')
            for item in finish['rows']:
                read(item,binary=True)
        batch=cfg.get('guided_native')
        marks=cfg.get('conditional_marks')
        selection=cfg.get('response_selection')
        if selection:
            _,marked=read(selection['reference'])
            _,marked_cfg=read(marked['declaration'])
            W.require(selection['kind']=='gegi_position_response_selection_v1' and marks and
                      all(cfg[k]==marked_cfg[k] for k in ('conditional_marks','positions','grid','moving_family','reference','guided_native')),
                      'Keep the actual complete response and mark proposal when changing the selection estimate.')
        if marks:
            _,base_positions=read(marks['reference'])
            _,base_config=read(base_positions['declaration'])
            _,palm=read(marks['palm'])
            W.require(batch and marks['kind']=='gegi_anchor_mark_mixture_v1' and
                      all(base_config[k]==cfg[k] for k in ('positions','grid','reference','guided_native','moving_family'))
                      and marks['physical_mass']==palm['epsilon'] and marks['observation']==palm['observation'],
                      'Keep the original population proposal and whole-decay banks.')
        if batch:
            _,native=read(batch)
            _,plan=read(native['plan'])
            _,declaration=read(plan['library'])
            _,transport=read(declaration['transport'])
            W.require(plan.get('importance_batch') and declaration['kind']=='gegi_guided_cobalt_v1_native_batch'
                      and transport['kind']=='gegi_guided_cobalt_v1_transport_result'
                      and transport['positions']==[b['guided_deposits'] for b in cfg['positions']],
                      'Match the guided parent measures to their two sealed transports and native completion.')
        for a,b,p in zip(value['alternatives'],cfg['positions'],value['source_points'],strict=True):
            _,model=read(b['model'])
            moving=next(f for f in model['sources'] if f['id']==value['moving_family'])
            _,lib=read(moving['library'])
            W.require(a['source']==p and p['id']==b['id'] and a['model']==b['model']
                      and lib['source_position_global_mm']==p['source_mm']
                      and a['summary']['zero_empirical_signal']==(not any(s['can_reach_window'] for s in a['support'].values())),
                      'Match each alternative to its physical library and original finite support.')
            if batch:
                _,deposits=read(b['guided_deposits'])
                support=a['support'][value['moving_family']]
                unknown=[r['parent_id'] for r in native['records']
                         if r['source_parent_identity'][0]==p['id'] and not r['native_qualified']]
                W.require(deposits['source_position_global_mm']==p['source_mm'] and deposits['id']==p['id']
                          and support['deposits']==b['guided_deposits'] and support['census']==deposits['census']
                          and support['unknown_parent_ids']==sorted(set(unknown))
                          and (not unknown or a['summary']['log_ratio'] is None),
                          'Keep the actual weighted position library and all unknown response mass.')
            if selection:
                marked_rows=next(s['rows'] for s in marked['alternatives'] if s['source']==p)
            for j,(row,original) in enumerate(zip(a['rows'],ref['rows'],strict=True)):
                if selection:
                    prior=marked_rows[j]
                    W.require(row['response_selection']==selection['reference'] and
                              all(row.get(k)==prior.get(k) for k in ('id','source_id','mean_sha256','log_numerator',
                                  'log_importance_weight','in_window','mark_mapping','status')) and
                              [d['draw'] for d in row.get('draws',[])]==[d['draw'] for d in prior.get('draws',[])],
                              'Use the same complete population numerator and original residuals.')
                correction=0.
                if batch:
                    _,roster=read(original['new_parent_roster'])
                    aux=row['mark_mapping']
                    W.require(row['guided_native']==batch and aux['prior_roster']==roster['importance_sampling']['prior_roster']
                              and aux['auxiliary_count']+aux['ordinal_only_count']==sum(
                                  x['source_id']==value['moving_family'] for x in roster['parents']),
                              'Bind the original ordinal and independent prior coordinates to every moving parent.')
                    correction=aux['log_mark_correction']
                    if marks:
                        guide=aux['conditional']
                        W.require(guide['kind']==marks['kind'] and guide['physical_mass']==marks['physical_mass']
                                  and guide['log_correction']==math.fsum(c['log_correction'] for c in guide['choices'])
                                  and correction==aux['ordinal_log_correction']+guide['log_correction'],
                                  'Require complete conditional mark corrections in both ADC lanes.')
                        for choice in guide['choices']:
                            arrival=roster['parents'][choice['population_index']]
                            W.require(arrival['parent_birth_absolute_ns']==choice['origin_ns']
                                      and arrival['source_id']==cfg['moving_family']
                                      and choice['original_trigger_id'] in value['selected_original_trigger_ids']
                                      and guide['keys'][choice['selected_index']]==choice['selected_parent'],
                                      'Keep the population clock, original anchors and complete mark identity.')
                W.require(row['plan']==value['plan'] and row['source_id']==p['id'] and row['id']==original['id']
                          and row['original_roster']==original['new_parent_roster']
                          and row['log_importance_weight']==original['log_importance_weight']+correction,
                          'Preserve the paired original mark and time proposal for each alternative.')
        return 'bound'
    if kind==POPULATION_EMPTY_START:
        _,decl=read(value['declaration'])
        _,execution=read(value['plan'])
        _,saved=read(decl['projected_result'])
        _,prior=read(saved['plan'])
        _,inventory=read(prior['target_population'])
        parents=[f for f in prior['source_families'] if f['family_kind']=='new_parent']
        W.require(decl['kind']==kind+'_declaration' and execution['declaration']==value['declaration']
                  and execution['projection_plan']==saved['plan'] and decl['initial_daughter_count']==0
                  and inventory['parent_population']==decl['parent_model'] and value['source_families']==parents
                  and config['source_model']=='empty_start_parent_population_joint_adc'
                  and config['source_points']==[dict(id=f['family_id'],source_mm=f['source_position_global_mm']) for f in parents]
                  and config['original_trigger_ids']==decl['original_ids']==value['selected_original_trigger_ids']==prior['selected_original_trigger_ids']
                  and config['acquisition']['candidate_archive']==value['archive']==prior['archive']
                  and value['summary']['population_count']==len(value['rows'])==prior['population_count']
                  and value['summary']['source_position_mm'] is None and value['summary']['uncertainty'] is None,
                  'Keep the original new-parent support, fixed input positions and empty daughter startup.')
        read(decl['parent_model'])
        for row,original in zip(value['rows'],saved['rows'],strict=True):
            _,selection=read(row['original_selection'])
            W.require(row['id']==original['id'] and row['plan']==value['plan'] and row['old_response']==original['response']
                      and row['original_selection']==original['new_selection'] and selection['plan']==saved['plan']
                      and len(row['draws'])==prior['noise_draws_per_population']
                      and all(d['draw']==o['draw'] and d['selected']==o['selected_at_all_original_anchors']
                              for d,o in zip(row['draws'],selection['rows'],strict=True)),
                      'Keep the original joint ADC selections and their measured-cell denominator.')
            for item in (row['mean'],row['new_parent_roster'],*(d['draw'] for d in row['draws'])):
                read(item,binary=True)
        return 'bound'
    if kind==POPULATION_RATE_SELECTION:
        import gegi_population_rate_selection as rates
        return rates.identity(root,config,value,read)
    if kind==POPULATION_POSITION:
        return _population_position_identity(root,config,value,read)
    if kind==SOURCE_HOLDOUT:
        roster_ref,roster,records=source_holdout_inputs(root,value['declaration'],read)
        report=value['summary']
        originals=[r for r in value['cases'] if r['input']['repeat_of'] is None]
        W.require(value['roster']==roster_ref and report.get('joint_rate_prior')==roster.get('joint_rate_prior')
                  and report.get('coverage_confidence')==roster.get('coverage_confidence')
                  and report['declared_cases']==len(records)==len(value['cases'])
                  and report['independent']['denominator']==len(originals)
                  and report['repeated_cases']==len(records)-len(originals)
                  and all(row['input']==item and row['estimate_status']==(estimate['status'] if estimate else 'missing')
                          for row,(item,estimate) in zip(value['cases'],records,strict=True)),
                  'Preserve the declared source cases, repeats, unavailable outcomes and original denominator.')
        W.require(report.get('fixed_parents',[])==roster.get('fixed_parents',[]),
                  'Keep every fixed background coordinate from the frozen roster.')
        for group,field,key in (('isotopes','presence','isotope_id'),('family_presence','family_presence','parent_family_id')):
            for axis in report['independent'].get(group,[]):
                rows=[r[field][axis[key]] for r in originals]
                for block in axis['by_truth']:
                    decisions=Counter(r['decision'] for r in rows if r['present']==block['present'])
                    W.require(block['decisions']==dict(decisions) and block['denominator']==sum(decisions.values()),
                              'Keep every original decision including unresolved or ambiguous cases.')
        if roster.get('known_position') is not None:
            cov=report['independent']['joint_activity_coverage']
            W.require(value['status']=='held_out_activity_diagnostics_only' and report['known_position']==roster['known_position']
                      and cov['denominator']==len(originals) and cov['hits']==sum(r['joint_activity_covered'] is True for r in originals)
                      and cov['misses']==sum(r['joint_activity_covered'] is False for r in originals)
                      and cov['unavailable']==sum(r['joint_activity_covered'] is None for r in originals),
                      'Retain the known site and every original activity outcome.')
            return 'independent_evidence'
        matrix=report['source_confusion']
        truth_ids=[p['id'] for p in roster['conditioned_prior']['points']]
        if 'by_truth_distance' in report:
            shells=report['by_truth_distance']
            W.require(sum(g['denominator'] for g in shells)+len(matrix['unassigned_truth_case_ids'])==len(originals)
                      and all(g['denominator']==sum(c['count'] for c in g['choices'])+
                              g['fixed']+g['undecided']+g['unavailable'] for g in shells),
                      'Retain all radius decisions and unassigned truth cases once per original.')
        W.require(matrix['candidate_ids']==truth_ids==[r['truth_id'] for r in matrix['rows']]
                  and matrix['original_denominator']==len(originals)
                  and matrix['unassigned_truth_case_ids']==[r['input']['case_id'] for r in originals if r['truth_source_id'] is None],
                  'Keep the source confusion axes and every unassigned original case.')
        for row in matrix['rows']:
            group=[r for r in originals if r['truth_source_id']==row['truth_id']]
            W.require(row['denominator']==len(group) and [c['chosen_id'] for c in row['choices']]==truth_ids
                      and all(cell['count']==sum(r['choice']==cell['chosen_id'] for r in group) for cell in row['choices'])
                      and row['undecided']==sum(r['choice_status']=='undecided' for r in group)
                      and row['unavailable']==sum(r['choice_status']=='unavailable' for r in group),
                      'Retain the actual incorrect source choices separately from ties and unavailable estimates.')
        W.require(value['status']=='held_out_source_diagnostics_only'
                  and report.get('designated_source')==roster.get('designated_source')
                  and report.get('co_located_sources',[])==roster.get('co_located_sources',[])
                  and report['credible_mass']==roster['conditioned_prior']['credible_mass'],
                  'Retain the designated source and requested spatial probability.')
        if 'distance_interval_coverage' in report['independent']:
            overlaps=[r['input']['case_id'] for r in originals if r['input'].get('forward_library_seed_overlap')]
            W.require(report['forward_overlap_case_ids']==overlaps
                      and all(row['choice_status']=='unavailable' and 'forward_library_independence_unresolved' in row['reasons']
                              for row in originals if row['input']['case_id'] in overlaps),
                      'Do not count a shared transport seed as independent validation of a forward library.')
            missing=[item['case_id'] for item,_ in records if item.get('unidentified_forward_streams')]
            W.require(report.get('missing_forward_seed_case_ids',[])==missing,
                      'Retain the source libraries with unidentified transport streams.')
            confidence=None if overlaps or missing else report['coverage_confidence']
            bounds=report['sampling_bounds']
            targets=['position','distance','distance_interval']
            if bounds and 'targets' in bounds:
                targets=spatial_coverage_targets(roster)
                W.require(bounds['targets']==targets,'Keep the comparison family frozen before unblinding.')
            W.require((confidence is None and bounds is None) or (confidence is not None and
                      bounds['method']=='Hoeffding_union_bound' and bounds['comparison_count']==len(targets)*(1+len(truth_ids))),
                      'Sampling uncertainty must follow the frozen independent-case protocol.')
            metrics=[(report['independent'],originals,confidence)]
            for group in report['by_truth_position']:
                items=[row for row in originals if row['input']['truth_position_mm']==group['source_mm']]
                W.require(items and group['source_id']==items[0]['truth_source_id'],'Retain each true position separately.')
                metrics.append((group,items,confidence if group['source_id'] is not None else None))
            for group,items,level in metrics:
                intervals=group.get('distance_intervals')
                if intervals:
                    cov=group['distance_interval_coverage']
                    W.require(intervals['returned']==cov['hits']+cov['misses']
                              and intervals['nearer']['count']+intervals['farther']['count']==cov['misses']
                              and intervals['matched']==cov['integration_comparison']['paired'],
                              'Keep both directions of interval misses on the original cases.')
                for name in targets:
                    cov=group[name+'_coverage']
                    hits=sum(item[name+'_covered'] is True for item in items)
                    misses=sum(item[name+'_covered'] is False for item in items)
                    band=cov['simultaneous_returned_and_covered_bounds']
                    W.require(group['denominator']==cov['denominator']==len(items)
                              and cov['hits']==hits and cov['misses']==misses and cov['unavailable']==len(items)-hits-misses
                              and cov['returned_and_covered_fraction']==hits/len(items),
                              'Retain missing cases in the coverage denominator.')
                    W.require(cov['completion_bounds']==[hits/len(items),(len(items)-misses)/len(items)]
                              and ((level is None and band is None) or (level is not None and band is not None
                                   and 0.<=band[0]<=cov['returned_and_covered_fraction']<=band[1]<=1.)),
                              'Distinguish missing-outcome bounds from simultaneous sampling bounds.')
        return 'independent_evidence'
    if kind in (INCIDENT_INPUTS, INCIDENT_INTEGRAL, INCIDENT_PHASE, INCIDENT_SITE_FIT, INCIDENT_SOURCE, INCIDENT_FINITE_SOURCE, INCIDENT_ENERGY_INTEGRAL):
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
    if kind==TWO_CELL_TERMINAL:
        _,cfg=read(value['declaration'])
        _,base=read(cfg['recoil'])
        _bound(root,cfg['physical_input_profile'])
        W.require(cfg['kind']==kind+'_declaration' and cfg['recoil']==next((_pick(a,('ref','sha256'))
                  for a in config['artifacts'] if a.get('role')=='two_cell_recoil'),None)
                  and base['kind']==TWO_CELL_RECOIL and base['archive']==value['archive']
                  and base['all_original_trigger_ids']==value['all_original_trigger_ids']
                  and value['selected_original_trigger_ids']==config['original_trigger_ids']
                  and value['status']=='conditional_continuation_only','Keep the original two-site clock and first recoil.')
        for r,p in zip(value['records'],base['records'],strict=True):
            _,row=read(r['result'])
            W.require(row['declaration']==value['declaration'] and row['first']==p['result']
                      and row['original_trigger_id']==r['original_trigger_id']==p['original_trigger_id']
                      and r['terms']==p['terms'] and r['atoms']==p['atoms'],
                      'Retain the full energy support and both original site orders.')
        return 'bound'
    if kind==TWO_CELL_RECOIL:
        _,cfg=read(value['declaration'])
        _,base=read(cfg['predictions'])
        _bound(root,cfg['kernel'])
        W.require(cfg['kind']==kind+'_declaration' and cfg['predictions']==next((_pick(a,('ref','sha256'))
                  for a in config['artifacts'] if a.get('role')=='two_cell_predictions'),None)
                  and base['kind']==TWO_CELL_PREDICTIONS and base['archive']==value['archive']
                  and base['all_original_trigger_ids']==value['all_original_trigger_ids']
                  and value['selected_original_trigger_ids']==config['original_trigger_ids']
                  and value['status']=='conditional_recoil_only','Keep the same empirical kernel and fixed rays.')
        for r,p in zip(value['records'],base['records'],strict=True):
            _,row=read(r['result'])
            W.require(row['declaration']==value['declaration'] and row['prediction']==p['result']
                      and row['original_trigger_id']==r['original_trigger_id']==p['original_trigger_id']
                      and r['terms']==2*p['branch_pairs'] and len(row['points'])==len(p['rms']),
                      'Retain the original first-recoil terms for both limits.')
        return 'bound'
    if kind==TWO_CELL_PREDICTIONS:
        _,cfg=read(value['declaration'])
        _,base=read(cfg['union'])
        _,study=read(cfg['study'])
        _,comparison=read(cfg['comparison'])
        ids=value['all_original_trigger_ids']
        original=config['original_trigger_ids']
        W.require(cfg['kind']==kind+'_declaration' and cfg['union']==next((_pick(a,('ref','sha256'))
                  for a in config['artifacts'] if a.get('role')=='two_cell_union'),None)
                  and base['kind']==TWO_CELL_UNION and base['selected_original_trigger_ids']==original
                  and value['selected_original_trigger_ids']==original and value['status']=='conditional_extra_records_only'
                  and study['acquisition']==comparison['acquisition']
                  and value['archive']==base['archive']==study['acquisition']['candidate_archive']
                  and ids==comparison['selected_original_trigger_ids']==[r['original_trigger_id'] for r in study['candidate_statuses']]
                  and cfg['prediction_ids']==[t for t in ids if t not in original]==[p['original_trigger_id'] for p in value['records']],
                  'Keep the original three generators separate from the rest of the same acquisition.')
        for p in value['records']:
            _,row=read(p['result'])
            case=study['candidate_statuses'][ids.index(p['original_trigger_id'])]
            W.require(row['declaration']==value['declaration'] and row['reconstruction']==case['result']
                      and row['fit_status']==p['fit_status']==case['fit_status'] and len(row['modes'])==p['modes']
                      and len(p['rms'])==len(row['points'])==(len(base['points']) if p['modes'] else 0)
                      and p['rms']==[[v[f]['rms'] if v[f] else None for f in ('finite','parallel')] for v in row['points']],
                      'Retain each original mode, missing case and fixed-ray comparison.')
        return 'bound'
    if kind in (QUIET_CLOCK,QUIET_TRIGGER):
        _,cfg=read(value['declaration'])
        origin,adc=read(cfg['adc'])
        _,plan=read(adc['declaration'])
        _,history=read(plan['history'])
        attached={a['role']:_pick(a,('ref','sha256')) for a in config['artifacts']}
        W.require(cfg['kind']==kind+'_declaration' and attached.get('two_cell_adc')==cfg['adc']
                  and adc['kind']==TWO_CELL_ADC and _identity(root,config,adc,origin,read)=='bound'
                  and value['observation']==history['observation'] and value['archive']==adc['archive']
                  and value['selected_original_trigger_ids']==adc['selected_original_trigger_ids'],
                  'Keep the original injected signals, ADC samples and parent history.')
        if kind==QUIET_CLOCK:
            _,background=read(history['backgrounds'])
            W.require(cfg['history']==plan['history'] and value['status']=='finite_clock_conditional_only',
                      'Use the finite clock bound to this acquisition.')
            for p,h in zip(value['positions'],background['alternatives'],strict=True):
                _,row=read(p['result'])
                _bound(root,p['moments'])
                W.require(row['declaration']==value['declaration'] and row['source']==p['source']==h['source']
                          and row['model']==h['model'] and row['summary']==p['summary'] and row['moments']==p['moments'],
                          'Match each time partition to its own parent bank and pole moments.')
        else:
            _,clock=read(cfg['clock'])
            W.require(cfg['clock']==attached.get('quiet_clock') and clock['kind']==QUIET_CLOCK
                      and read(clock['declaration'])[1]['adc']==cfg['adc'] and cfg['union']==plan['union']
                      and value['status']=='fixed_injection_selection_bounds_only',
                      'Retention is conditional on the same clock and fixed pulse.')
            for g,d in zip(value['groups'],adc['groups'],strict=True):
                W.require(all(g[k]==d[k] for k in ('order_indices','signal_sha256','point_indices')),
                          'Retain all of the location aliases for a pulse pattern.')
                for a,p in zip(g['alternatives'],clock['positions'],strict=True):
                    W.require(a['source']==p['source'] and a['signal_sha256']==g['signal_sha256']
                              and a['guaranteed_quiet_mass']==p['summary']['quiet_probability_bounds'][0]
                              and [e['original_trigger_id'] for e in a['windows']]==config['original_trigger_ids'],
                              'Keep each background and all original anchor decisions together.')
        return 'bound'
    if kind==TWO_CELL_TRANSFER:
        _,cfg=read(value['declaration'])
        _,inputs=read(cfg['inputs'])
        _,prep=read(inputs['declaration'])
        _,internal=read(value['internal'])
        origin,adc=read(value['adc'])
        _,union=read(value['union'])
        W.require(cfg['kind']==kind+'_declaration' and internal['declaration']==value['declaration']
                  and adc['kind']==TWO_CELL_ADC and _identity(root,config,adc,origin,read)=='bound'
                  and value['union']==prep['union']==read(adc['declaration'])[1]['union']
                  and value['adc']==prep['adc']==next((_pick(a,('ref','sha256')) for a in config['artifacts']
                       if a.get('role')=='two_cell_adc'),None) and value['archive']==union['archive']
                  and value['status']=='conditional_differential_transfer_only',
                  'Keep the two-site material coefficients with their signal and electronic response.')
        for i,(p,q) in enumerate(zip(value['points'],union['points'],strict=True)):
            W.require(p['point_index']==i and p['branch_indices']==q['branch_indices'] and p['position_mm']==q['position_mm']
                      and i in adc['groups'][p['template_index']]['point_indices'],
                      'Display every transfer on its original branch and source coordinates.')
        return 'bound'
    if kind==TWO_CELL_ADC:
        _,cfg=read(value['declaration'])
        origin,union=read(cfg['union'])
        _,history=read(cfg['history'])
        W.require(cfg['kind']==kind+'_declaration' and union['kind']==TWO_CELL_UNION
                  and _identity(root,config,union,origin,read)=='bound'
                  and next((_pick(a,('ref','sha256')) for a in config['artifacts']
                            if a.get('role')=='two_cell_union'),None)==cfg['union']
                  and union['history']==cfg['history'] and history['backgrounds']==cfg['backgrounds']
                  and value['selected_original_trigger_ids']==union['selected_original_trigger_ids']
                  and value['archive']==union['archive'] and value['status']=='conditional_injected_response_only'
                  and sorted(i for g in value['groups'] for i in g['point_indices'])==list(range(len(union['points']))),
                  'Retain every nominal solution and the original background study.')
        for group in value['groups']:
            orders=[e['orders'][k] for e,k in zip(union['events'],group['order_indices'],strict=True)]
            W.require(group['columns']==[j for o in orders for j in o['columns']]
                      and group['energies_keV']==[d for o in orders for d in o['deposits_keV']]
                      and all(group['order_indices']==[e['branches'][k]['order_index']
                          for e,k in zip(union['events'],union['points'][i]['branch_indices'],strict=True)]
                          for i in group['point_indices']),'Only identical signal templates may share an ADC response.')
            for alt in group['alternatives']:
                for receipt in alt['rows']:
                    _,row=read(receipt)
                    W.require(row['declaration']==value['declaration'] and row['signal_sha256']==group['signal_sha256']
                              and row['result']['source_id']==alt['background_source_id'],
                              'Keep the fixed pulse separate from its background.')
        return 'bound'
    if kind==TWO_CELL_UNION:
        _,cfg=read(value['declaration'])
        _,measured=read(cfg['measured_range'])
        origin,history=read(value['history'])
        _,roots=read(value['algebra'])
        _bound(root,value['basis'])
        W.require(cfg['kind']==kind+'_declaration' and cfg['history']==value['history']
                  and history['kind']==CLUSTER_HISTORY and _identity(root,config,history,origin,read)=='bound'
                  and value['archive']==history['archive'] and roots['basis']==value['basis']
                  and roots['declaration']==value['declaration'] and value['status']=='conditional_measured_guide_only'
                  and value['selected_original_trigger_ids']==config['original_trigger_ids']
                  and [e['reconstruction'] for e in value['events']]==measured['interaction_result_bindings']
                  and value['summary']['unresolved_original_trigger_ids']==[
                      e['original_trigger_id'] for e in value['events'] if e['fit_status']!='fitted'],
                  'The conditional readout uses every original two-site record including failed fits.')
        for e in value['events']:
            _,original=read(e['reconstruction'])
            W.require(e['fit_status']==original['status'] and e['positions_mm']==original['fit']['alternatives'][0]['positions_mm'],
                      'Retain the measured coordinates and their original reconstruction status.')
        return 'bound'
    if kind==CLUSTER_LINEAR:
        _,cfg=read(value['declaration'])
        origin,history=read(cfg['history'])
        W.require(cfg['kind']==kind+'_declaration' and history['kind']==CLUSTER_HISTORY
                  and _identity(root,config,history,origin,read)=='bound'
                  and all(next((_pick(a,('ref','sha256')) for a in config['artifacts'] if a.get('role')==role),None)==cfg[k]
                          for k,role in (('history','clustered_history'),('response','clustered_escape_response'),
                                         ('sensitivity','clustered_source_sensitivity')))
                  and value['selected_original_trigger_ids']==history['selected_original_trigger_ids']
                  and value['archive']==history['archive'] and value['status']=='conditional_tangent_only',
                  'Use the same original group, sensitivity, conditional response and shared clock.')
        for tid,ref in zip(config['original_trigger_ids'],value['cases'],strict=True):
            _,case=read(ref)
            W.require(case['declaration']==value['declaration'] and case['result']['original_trigger_id']==tid,
                      'Use each measured response on its own face.')
        return 'bound'
    if kind==CLUSTER_HISTORY:
        _,cfg=read(value['declaration'])
        _,obs=read(value['observation'])
        _,backgrounds=read(value['backgrounds'])
        origin,measured=read(value['readout'])
        W.require(cfg['kind']==kind+'_declaration' and measured['kind']==CLUSTER_READOUT
                  and _identity(root,config,measured,origin,read)=='bound'
                  and next((_pick(a,('ref','sha256')) for a in config['artifacts']
                            if a.get('role')=='clustered_readout'),None)==value['readout']
                  and all(value[k]==cfg[k] for k in ('readout','backgrounds','observation','selected_original_trigger_ids'))
                  and value['archive']==obs['archive']==measured['archive']==backgrounds['archive']
                  and config['original_trigger_ids']==value['selected_original_trigger_ids']==obs['selected_original_trigger_ids']
                  and value['status']=='conditional_shared_voltage_only'
                  and [(h['source_id'],h['id'],h['mean']) for h in value['histories']]==[
                      (r['source_id'],r['id'],r['mean']) for a in backgrounds['alternatives'] for r in a['rows']],
                  'Keep the complete shared sample union and all fixed background histories.')
        for name in ('union','qr'):
            _bound(root,value[name])
        return 'bound'
    if kind==CLUSTER_READOUT:
        _,cfg=read(value['declaration'])
        _,plan=read(value['plan'])
        origin,response=read(value['response'])
        _,geometry=read(response['geometry'])
        W.require(cfg['kind']==kind+'_declaration' and plan['declaration']==value['declaration']
                  and response['kind']==CLUSTER_RESPONSE and _identity(root,config,response,origin,read)=='bound'
                  and next((_pick(a,('ref','sha256')) for a in config['artifacts']
                            if a.get('role')=='clustered_escape_response'),None)==cfg['response']==value['response']
                  and response['archive']==value['archive'] and value['status']=='conditional_voltage_only'
                  and value['selected_original_trigger_ids']==config['original_trigger_ids']
                  and value['summary']['expected']==response['summary']['factors'],
                  'Keep the native voltage comparison on its declared measured source positions.')
        for e,g in zip(value['events'],geometry['events'],strict=True):
            W.require(e['profile']==g['profile'] and e['original_trigger_id']==g['original_trigger_id']
                      and [c['geometry_position_mm'] for c in e['cells']]==[c['position_mm'] for c in g['clusters']],
                      'Keep the measured cell centres and profile for each trigger.')
            for order in e['orders']:
                if order['status']=='available':
                    _bound(root,order['columns'])
                    W.require([(c['branch_index'],c['point_index']) for c in order['curves']]==[
                        (k,i) for k,b in enumerate(g['branches']) if b['order']==order['order']
                        for i in range(len(response['points']))],'Keep all conditional energy curves in source order.')
        return 'bound'
    if kind==CLUSTER_RESPONSE:
        _,cfg=read(value['declaration'])
        _,inputs=read(cfg['inputs'])
        _,prep=read(inputs['declaration'])
        _,internal=read(value['internal'])
        _,cones=read(value['geometry'])
        path,noise=read(value['sensitivity'])
        W.require(cfg['kind']==kind+'_declaration' and prep['kind']==kind+'_prepare'
                  and inputs['kind']==kind+'_inputs' and internal['declaration']==value['declaration']
                  and noise['kind']==CLUSTER_SENSITIVITY and _identity(root,config,noise,path,read)=='bound'
                  and next((_pick(a,('ref','sha256')) for a in config['artifacts']
                            if a.get('role')=='clustered_source_sensitivity'),None)==prep['sensitivity']==value['sensitivity']
                  and noise['geometry']==value['geometry'] and noise['archive']==value['archive']
                  and value['selected_original_trigger_ids']==config['original_trigger_ids']
                  and value['status']=='conditional_escape_response_only'
                  and all(value[k] is None for k in ('source_position_mm','source_distance_mm','confidence_interval_mm')),
                  'Retain the conditional two-cell response for the same measured geometry and noise propagation.')
        for ref in cfg['passive_rates']:
            read(ref)
        keys=[(e['original_trigger_id'],i) for e in cones['events'] for i in range(len(e['branches']))]
        for i,(point,original) in enumerate(zip(value['points'],cones['points'],strict=True)):
            W.require(point['point_index']==i and point['position_mm']==original['real_mm']
                      and keys==[(r['original_trigger_id'],r['branch_index']) for r in point['factors']],
                      'Keep every line and order at each source point.')
        return 'bound'
    if kind==CLUSTER_SENSITIVITY:
        _,cfg=read(value['declaration'])
        _,plan=read(value['plan'])
        origin,geometry=read(value['geometry'])
        ids=config['original_trigger_ids']
        W.require(cfg['kind']==kind+'_declaration' and plan['declaration']==value['declaration']
                  and cfg['geometry']==value['geometry'] and geometry['kind']==CLUSTER_CONES
                  and _identity(root,config,geometry,origin,read)=='bound'
                  and next((_pick(a,('ref','sha256')) for a in config['artifacts']
                            if a.get('role')=='clustered_source_geometry'),None)==value['geometry']
                  and cfg['profiles']==geometry['profiles'] and value['archive']==geometry['archive']
                  and ids==value['selected_original_trigger_ids'] and value['status']=='conditional_linearized_noise_only'
                  and all(value[k] is None for k in ('source_position_mm','source_distance_mm','confidence_interval_mm')),
                  'Local noise propagation must refer to the displayed geometry and its measured fits.')
        for tid,ref,metric in zip(ids,cfg['profiles'],value['metrics'],strict=True):
            _,fit=read(ref)
            W.require(metric['original_trigger_id']==tid and metric['fit_plan']==fit['plan'] and metric['plan']==value['plan'],
                      'Use the original response derivatives for each measured profile.')
        for p,g in zip(value['points'],geometry['points'],strict=True):
            W.require(p['position_mm']==g['real_mm'] and p['branch_indices']==g['branch_indices']
                      and p['distance_mm']==g['distance_mm'],'Keep the geometry order for all intersections.')
        return 'bound'
    if kind==CLUSTER_CONES:
        _,cfg=read(value['declaration'])
        _,checkpoint=read(value['checkpoint'])
        _,prior=read(value['prior_range'])
        ids=config['original_trigger_ids']
        W.require(cfg['kind']==kind+'_declaration' and cfg['archive']==value['archive']==config['acquisition']['candidate_archive']
                  and ids==cfg['selected_original_trigger_ids']==value['selected_original_trigger_ids']
                  and value['profiles']==cfg['profiles'] and checkpoint['declaration']==value['declaration']
                  and checkpoint['events']==value['events'] and value['domain']==cfg['domain']==prior['domain']
                  and value['model']==cfg['model']==prior['model'] and value['prior_range']==cfg['prior_range']
                  and value['geometry']['selected_original_trigger_ids']==ids and value['geometry']['source_position_mm'] is None
                  and value['points']==[dict(branch_indices=item['branch_indices'],**point)
                      for item in checkpoint['algebra']['triples'] for point in item['roots']
                      if point['status']=='external_intersection'],
                  'Keep the full conditional geometry, all nominal intersections and original measured group.')
        for tid,ref,event in zip(ids,value['profiles'],value['events'],strict=True):
            origin,done=read(ref)
            W.require(done['kind']==MEASURED_POSITION and _identity(root,config,done,origin,read)=='bound'
                      and tid==done['original_trigger_id']==event['original_trigger_id'] and ref==event['profile'],
                      'Each cell centroid needs its own measured position fit.')
        return 'bound'
    if kind == MEASURED_POSITION:
        _,plan=read(value['plan']);_,decl=read(plan['declaration'])
        _,doc=read(value['result']);_,checkpoint=read(doc['checkpoint'])
        state=doc['result'];tid=value['original_trigger_id']
        init_path,init=read(decl['initialization'])
        _,hypothesis=read(decl['saved_initialization']['hypothesis_result'])
        _,observation=read(hypothesis['observation'])
        full=observation['full_context_identity'];identity=plan['observation_identity']
        slot=decl['saved_initialization']['alternative_index']
        start=hypothesis['initialization']['alternatives'][slot]
        order=decl['interaction_order']
        point=[v for j in order for v in start['positions_mm'][j]]+[start['onset_relative_to_trigger_ns']]
        _,group=read(plan['initialization_source']['group'])
        W.require(init['kind']==PHOTON_CHAIN_INITIALIZATION and _identity(root,config,init,init_path,read)=='bound'
                  and plan['kind']==kind+'_plan' and decl['kind']==kind+'_declaration'
                  and decl['saved_initialization']['hypothesis_result'] in [r['result'] for r in group['hypotheses']]
                  and init['plan']==group['plan']==hypothesis['plan']
                  and tid==identity['original_trigger_id']==decl['original_trigger_id']==hypothesis['original_trigger_id']
                  and tid in init['selected_original_trigger_ids'] and sorted(order)==[0,1,2]
                  and plan['configuration']==dict(decl,cells=start['cells'],vertex_count=3,start_free_vector=point)
                  and observation['arrays']==plan['observation']
                  and identity['archive']==config['acquisition']['candidate_archive']
                  and full['archive_adc_sha256']==identity['original_archive_adc_sha256']
                  and full['archive_record_sha256']==identity['original_archive_record_sha256']
                  and full['trigger_time_ns']==identity['trigger_time_ns']==plan['clock_contract']['trigger_time_ns']
                  and plan['native_response_identity']==identity['native_response_identity']
                  and plan['native_channels']==identity['native_channels'],
                  'Preserve the complete measured roster and the exact selected start, permutation, ADC and native clock.')
        relative=state['accepted_free_vector'][-1] if state['accepted_response_status']=='available' else None
        absolute=None if relative is None else full['trigger_time_ns']+relative
        W.require(value['status']=='completed_measured_profile_unresolved'
                  and doc['kind']==kind+'_result' and checkpoint['kind']==kind+'_checkpoint'
                  and doc['plan']==checkpoint['plan']==state['plan']==value['plan']
                  and state['kind']==kind and state['phase']=='finished' and checkpoint['solver_state']==state
                  and checkpoint['arrays']==value['artifacts']['accepted-arrays']
                  and doc['checkpoint']==value['artifacts']['checkpoint.json']
                  and value['result']==value['artifacts']['result.json']
                  and value['energy_face']==state['energy_face'] and value['optimization_status']==state['optimization_status']
                  and value['clock_contract']==doc['clock_contract']==plan['clock_contract']
                  and value['accepted_first_interaction_onset_relative_ns']==doc['accepted_first_interaction_onset_relative_ns']==relative
                  and value['accepted_first_interaction_onset_absolute_ns']==doc['accepted_first_interaction_onset_absolute_ns']==absolute
                  and value['source_posterior_computed'] is False and doc['exact_adc_likelihood_computed'] is False
                  and value['new_noise']==value['new_transport']==value['new_exact_adc_scores']==0,
                  'Keep the actual measured case checkpoint and numerical stopping state, including unavailable responses.')
        for item in plan['input_bindings']+list(value['artifacts'].values()):_bound(root,item)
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
        shared_reference=False
        if 'saved_position_onset' in raw_declaration:
            shared_reference=_position_start_identity(root,config,raw_declaration,plan,read)
            mapping=initialization['mapping']
            expected.update(cells=mapping['cells'],start_free_vector=mapping['start_free_vector'])
        elif 'saved_initialization' in raw_declaration:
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
        if not shared_reference:
            W.require(prepared['original_trigger_id']==tid and
                      observation['sample_times_from_trigger_ns']==prepared['sample_time_from_trigger_ns'] and
                      observation['full_shape']==prepared['measurement_contract']['full_shape'] and
                      observation['pre_indices']==prepared['measurement_contract']['pre_signal_indices'] and
                      observation['original_observation_identity']==original_plan['observation'],
                      'A direct ADC reference must identify the same original observation and conditioning frames.')
        W.require(prepared['kind']=='gegi_full_context_latent_integral_v1' and
                  observation['original_trigger_id']==tid and
                  observation['full_context_prepared']==declaration['full_context_prepared'] and
                  observation['archive']==prepared['original_archive']==config['acquisition']['candidate_archive'] and
                  observation['native_response_identity']==prepared['native_response_identity']==plan['native_response_identity']==
                      original_plan['native_response_identity']==identity['native_response_identity'] and
                  observation==identity['observation_identity'] and
                  observation['native_channels']==plan['native_channels']==original_plan['native_channels'] and
                  [row['id'] for row in plan['native_channels']]==list(range(1,35)) and
                  observation['sample_times_from_trigger_ns']==plan['sample_times_ns'] and
                  declaration['onset_support_ns']==prepared['onset_support_ns'] and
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
                      all(point.get(key)==old.get(key) for key in ('photon_rate_scales','photon_rates','associated_inventory')) and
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
        _rate_moment_identity(value,original.get('background_marginal',{}).get('prior'))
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
        origins=[r for r in source['source_families'] if r['family_kind']=='new_parent']
        nuclei=[r for r in origins if r['source_id']!='gegi_mono_gamma_v1']
        emissions=[r for r in origins if r['source_id']=='gegi_mono_gamma_v1']
        sources={r['family_id'] for r in origins}
        photons={}
        for family in emissions:
            _,library=read(family['library'])
            spec=family['specification']
            W.require('activity_Bq' not in spec and library['root_entity']=='emitted_photon'
                      and library['emitted_photon_count']==family['initial_mark_count']
                      and library['rate_unit']=='emitted_photons_per_second'
                      and library['source_contract']['particle']=='gamma',
                      'Do not convert a background emission rate to nuclear activity.')
            photons[family['family_id']]=(spec['emitted_photons_per_second'],library['source_contract']['energy_keV'])
        baseline=[];grid_ids=set()
        changed={'log_importance_weight','log_weighted_numerator','log_unknown_numerator_upper',
                 'log_weighted_selection','log_unknown_selection_upper'}
        for index,(point,spec) in enumerate(zip(value['points'],value['activity_grid'],strict=True)):
            scales=spec['source_activity_scales']+spec.get('photon_rate_scales',[])
            W.require(spec['id'] not in grid_ids and point['id']==spec['id'] and
                      point.get('status')=='numerically_unresolved_finite_activity_grid_point' and
                      point['source_activity_scales']==spec['source_activity_scales'] and
                      point.get('photon_rate_scales',[])==spec.get('photon_rate_scales',[]) and
                      [r['source_id'] for r in point['source_activity_scales']]==[r['family_id'] for r in nuclei] and
                      [r['source_id'] for r in point.get('photon_rate_scales',[])]==list(photons) and
                      len(scales)==len(sources) and {row['source_id'] for row in scales}==sources and
                      all(type(row['scale']) in (int,float) and math.isfinite(row['scale']) and row['scale']>0
                          for row in scales) and
                      point['population_count']==value['population_count'] and
                      point['noise_draws_per_population']==value['noise_draws_per_population'] and
                      len(point['rows'])==len(point['population_rows'])==value['population_count'],
                      'Every explicit activity point must retain all source components, positive scales and complete saved populations.')
            by_id={r['source_id']:r['scale'] for r in scales}
            W.require([r['source_id'] for r in point['source_activities_Bq']]==[r['family_id'] for r in nuclei]
                      and [r['source_id'] for r in point.get('photon_rates',[])]==list(photons)
                      and all(r['scale']==by_id[r['source_id']] and
                              r['baseline_activity_Bq']==s['specification']['activity_Bq'] and
                              r['activity_Bq']==r['baseline_activity_Bq']*r['scale']
                              for r,s in zip(point['source_activities_Bq'],nuclei,strict=True))
                      and all((r['baseline_emitted_photons_per_second'],r['energy_keV'])==photons[r['source_id']]
                              and r['scale']==by_id[r['source_id']] and 'activity_Bq' not in r and
                              r['emitted_photons_per_second']==r['baseline_emitted_photons_per_second']*r['scale']
                              for r in point.get('photon_rates',[])),
                      'Retain the original units, emission energies and positive rate multipliers.')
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
        _rate_moment_identity(value,declaration.get('background_prior'))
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
    if kind in (SINGLE_OUTCOME,READOUT_REGION):
        return dict(result,**value['outcome'])
    if kind in (LINE_SUPPORT,INVENTORY_SUPPORT,CASCADE_SUPPORT):
        return dict(result,**value['support'])
    if kind in (LINE_VALIDATION,WINDOW_CONTRIBUTIONS):
        return dict(result,**value['comparison'])
    if kind in (MIXED_POSE_READOUT,INVENTORY_POSE_READOUT):
        return dict(result,**_pick(value,('positions_mm','cases','summary','recordings','poses','cesium_world_mm')))
    if kind==CONTINUOUS_RATE_PROFILE:
        fields=('status','co_Bq','ba_initial_per_s','boundary','outside','controlled_distance',
                'squared_distance','gap','paired_reference_se')
        cases=[dict(_pick(c,('case_id','status','lowest','example','distance_mm')),
                    fits={k:_pick(v,fields) for k,v in c['fits'].items()}) for c in value['cases']]
        return dict(result,cases=cases,**_pick(value,('rate_units','replicates')))
    if kind==WEIGHTED_SOURCE_CLOCK:
        banks={k:dict(**_pick(b,('position_mm','n','zero','positive_mass','quiet_mass')),
                      positive=len(b['marks'])) for k,b in value['banks'].items()}
        return dict(result,banks=banks,updates=[_pick(u,('view','point','bank','expected_deposits'))
                                                for u in value['updates']])
    if kind==CONTINUOUS_POSE_RANK:
        cases=[dict(_pick(c,('case_id','views','retained','distances_mm','example','contains_example',
                             'prior_retained','updated_points')),
                    by_point={k:_pick(f,('upper_rank','denominator','retained')) for k,f in c['by_point'].items()})
               for c in value['cases']]
        return dict(result,cases=cases,**_pick(value,('co_Bq','ba_initial_per_s','confidence','changed','reused')))
    if kind==CONTINUOUS_SOURCE_CLOCK:
        views={k:dict(**_pick(r,('case_id','pose','observation')),
                      background=_pick(r['background'],('known','unavailable','no_missing')),
                      cobalt={p:_pick(t,('known','unavailable')) for p,t in r['cobalt'].items()})
               for k,r in value['views'].items()}
        return dict(result,views=views,**_pick(value,('exposure_ns','live_ns')))
    if kind==POSE_RANGE_INFORMATION:
        return dict(result,**_pick(value,('seconds','co_Bq','mean_ba_rate','results')))
    if kind==MARKED_POSE_RANGE:
        cases=[dict(case=c['case'],source_mm=c['source_mm'],**{mode:_pick(c[mode],('best','status','observed','unknown'))
               for mode in ('totals','marked')}) for c in value['cases']]
        return dict(result,cases=cases)
    if kind==MEASURED_MARK_RANGE:
        return dict(result,errors=value['errors'],**_pick(value['profile'],('best','observed','unknown','completion')))
    if kind==STREAM_MARK_RANGE:
        return dict(result,**_pick(value,('errors','best','views','segments')))
    if kind==MATCHED_CROSS_RESPONSE:
        return dict(result,**_pick(value,('order','columns','contrasts')))
    if kind==ALIGNED_COBALT_RESPONSE:
        return dict(result,columns=value['columns'])
    if kind==MIDPOINT:
        return dict(result,cases=[_pick(c,('side','source_mm','co_Bq','mean_ba_per_s','point','region','errors',
                                           'joint_retained')) for c in value['cases']])
    if kind==BACKGROUND_CONTROLS:
        return dict(result,cases=[dict(source_mm=c['source_mm'],**_pick(c['result'],
            ('observed','unknown','p_upper','alpha','decision'))) for c in value['cases']])
    if kind==POSITION_PAIR:
        return dict(result,cases=[_pick(c,('side','distance_mm','observed','unknown','status','best','errors','completion'))
                                  for c in value['cases']])
    if kind==POSITION_MARK_RESPONSE:
        return dict(result,**_pick(value,('order','columns','comparisons')))
    if kind==PAIRED_PREFIX:
        cases={k:_pick(v,('views','best','status','truth_mm','errors')) for k,v in value['results'].items()}
        return dict(result,cases=cases,horizon=value['horizon'],references=len(value['prefix']['records']))
    if kind==PAIRED_RANGE_COMPARISON:
        return dict(result,**_pick(value,('left','right','comparisons')))
    if kind==INTERIOR_STREAM:
        views={key:dict(_pick(r,('status','count','committed','committed_candidates')),missing=len(r['missing']))
               for key,r in value['recordings'].items()}
        return dict(result,views=views,live_time_ns=value['live_time_ns'])
    if kind==INTERIOR_MEASUREMENT:
        report=_pick(value['estimate']['continuous_range'],('status','region','maxima','regions','confidence'))
        return dict(result,report=report,**_pick(value,('source_mm','counts','fields','seconds',
                    'distance_mm','errors','retains_source')))
    if kind==POSE_RANGE_PROFILE:
        cases=[_pick(c,('case_id','status','example','maxima','region','unknown')) for c in value['cases']]
        return dict(result,cases=cases,confidence=value['confidence'])
    if kind==POSE_RANGE_RESPONSE:
        profiles={k:[_pick(n,('source_mm','distance_mm','offsets')) for n in row['nodes']]
                  for k,row in value['profiles'].items()}
        return dict(result,profiles=profiles)
    if kind==POOLED_POSE_RESPONSE:
        cases=[dict(_pick(c,('case_id','example','highest','retained','errors_mm','distances_mm','unknown')),
                    fits={k:dict(known=v['known'],region=_pick(v['region'],
                      ('status','cobalt_Bq','initial_barium_mean_rate_per_s'))) for k,v in c['fits'].items()})
               for c in value['cases']]
        return dict(result,cases=cases,reserved=value['calibration']['reserved'],
                    **_pick(value,('positions_mm','confidence')))
    if kind==COBALT_DIRECT_PARENT:
        summary={k:_pick(c,('any','one','multiple','expected_photons','sampling_se')) for k,c in value['summary'].items()}
        return dict(result,summary=summary,**_pick(value,('positions_mm','parents','poses')))
    if kind==COBALT_CONTACT_RESPONSE:
        return dict(result,**_pick(value,('crossings','contributions')))
    if kind==COBALT_INCIDENCE:
        return dict(result,summary=value['summary'],lines=value['lines'])
    if kind==POSE_LEAKAGE_BOUND:
        return dict(result,cases=[_pick(c,('case_id','example','retained','ba_share','distances_mm'))
                                  for c in value['cases']],confidence=value['confidence'])
    if kind==LINE_POSE_PROJECTION:
        cases=[dict(_pick(c,('case_id','example','above','unknown','highest','retained','distances_mm','errors_mm')),
                    outcomes=len(c['completions'])) for c in value['cases']]
        return dict(result,cases=cases,confidence=value['confidence'])
    if kind==PHOTON_STRIP_CONTRAST:
        return dict(result,summary=value['summary'])
    if kind==FIRST_INTERACTION_MAP:
        return dict(result,**_pick(value,('grid','positions_mm','rows','profiles','comparison')))
    if kind==ARCHIVE_COBALT_MARKS:
        return dict(result,**_pick(value,('position','summary','confidence','limits','comparison')),
                    **_pick(value['column'],('n','quiet','unknown')))
    if kind==PARENT_MARK_LIKELIHOOD:
        cases=[dict(_pick(c,('case_id','example','known_triggers','highest','errors','all_small_changes','unresolved_by_view')),
                    fits={k:_pick(v,('status','updates','log_relative','unseen_triggers','cobalt_Bq','initial_barium_mean_rate_per_s'))
                          for k,v in c['fits'].items()}) for c in value['cases']]
        return dict(result,cases=cases)
    if kind==PARENT_RESPONSE_SETS:
        cases=[dict(_pick(c,('case_id','retained','undecided','example','distances_mm','contains_reference')),
                    fits={k:_pick(v,('status','cobalt_Bq','initial_barium_mean_rate_per_s')) for k,v in c['fits'].items()})
               for c in value['cases']]
        return dict(result,cases=cases,confidence=value['confidence'],pairs=len(value['aliases']),
                    overlap=sum(r['equal_response'] for r in value['aliases']))
    if kind==SINGLE_PARENT_MATRIX:
        cases=[_pick(r,('case_id','views','rate_ranks','pair_ranks')) for r in value['cases']]
        return dict(result,cases=cases,**_pick(value,('positions_mm','local_positions_mm','summary','confidence','limits','line')))
    if kind==INVENTORY_LOCATION:
        cases=[dict(_pick(r,('example','observation','maximizers','unavailable','retained','distances_mm','outer')),
                    completions=len(r['completions'])) for r in value['cases']]
        return dict(result,cases=cases,confidence=value['confidence'],positions_mm=value['positions_mm'],
                    exposure_seconds=value['exposure_seconds'])
    if kind==CONTINUOUS_SPECTRA:
        cases=[_pick(r,('case_id','example','views','closest','scores','distances_mm','donor_choices'))
               for r in value['cases']]
        return dict(result,cases=cases,**_pick(value,('original','views','positions_mm')))
    if kind==CLOCK_SPECTRA:
        return dict(result,**_pick(value,('positions_mm','original','assignments','divisor')))
    if kind==ORDERED_LINE_GEOMETRY:
        return dict(result,events=[{k:v for k,v in e.items() if k!='covers'} for e in value['events']],
                    **_pick(value,('common','positions_mm','summary_only')))
    if kind==STRIP_FOOTPRINT:
        return dict(result,events=[{k:v for k,v in e.items() if k!='parts'} for e in value['events']],
                    **_pick(value,('common','views','pair_absolute_keV','pair_relative')))
    if kind==STRIP_RAY_BANDS:
        return dict(result,families=value['families'],rays=[
            {k:v for k,v in ray.items() if k!='events'} for ray in value['rays']])
    if kind==STRIP_PULSES:
        return dict(result,**_pick(value,('qualified','unknown','onset_ns','sigma_V','paths','views')))
    if kind==THREE_VIEW_PATTERNS:
        return dict(result,**_pick(value,('cases','positions_mm')))
    if kind==LINE_TOPOLOGIES:
        return dict(result,windows=value['windows'],total=len(value['events']),
                    missing=sum(r['energy_keV'] is None for r in value['events']),
                    rows=[r for r in value['events'] if r['windows']])
    if kind==COUNT_STOP_HOLDOUT:
        return dict(result,positions_mm=value['positions_mm'],
                    cases=[{k:v for k,v in r.items() if k!='trials'} for r in value['cases']])
    if kind==COUNT_STOP_MIXTURE:
        return dict(result,completions=len(value['fits']),**_pick(value,('positions_mm','summary','maximizers',
                    'observed_counts','clock','finite_positions','fixed_positions')))
    if kind==MARKED_POSE_LIKELIHOOD:
        return dict(result,**_pick(value,('positions_mm','confidence','exposure_seconds')),
                    cases=[_pick(r,('case_id','example','views','order_set','maximizers','by_position',
                                    'activity_envelope_Bq')) for r in value['cases']])
    if kind==CONTINUOUS_POSE_READOUT:
        return dict(result,**_pick(value,('positions_mm','cases','recordings','live_time_ns','poses')))
    if kind==EQUAL_TIME_LOCATION:
        return dict(result,**_pick(value,('positions_mm','poses','cases','confidence','summary','exposure_seconds','census')))
    if kind==THREE_POSE_LOCATION:
        return dict(result,**_pick(value,('positions_mm','cases','confidence','rotation_about_y_degrees','poses')))
    if kind==TWO_POSE_DISTANCE:
        return dict(result,**_pick(value,('positions_mm','cases','confidence','rotation_to_second')))
    if kind==STRIP_ACTIVITY_PROFILE:
        result.update(_pick(value,('positions_mm','confidence','observed','cesium','cobalt','marks')))
        for key in ('fixed_bank','finite_calibration'):
            result[key]=_pick(value[key],('profiles','retained','distance_set_mm'))
        return result
    if kind==PROMPT_MIXED_POSITION:
        return dict(result,**_pick(value,('observed','independent','census','summary','positions_mm')))
    if kind==MIXED_POSITION_ACTIVITY:
        result.update(_pick(value,('clock','activities_Bq','positions_mm','observed','independent')))
    elif kind == PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION:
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
    elif kind==TWO_CELL_TERMINAL:
        result['summary']=value['summary']
        result['records']=[]
        for r in value['records']:
            row=W.read(_bound(W.ROOT,r['result']))
            points=[]
            for p in row['points']:
                best={}
                for key in ('finite','parallel'):
                    options=[b[key]['empirical'] for b in p['branches'] if b[key]['status']=='available']
                    best[key]=_pick(max(options,key=lambda a:a['combined_voltage_log_per_mm3']),
                        ('combined_voltage_log_per_mm3','absorption_known_log_per_mm3_keV2',
                         'escape_known_log_per_mm3_keV2')) if options else None
                points.append(best)
            result['records'].append(dict(original_trigger_id=r['original_trigger_id'],points=points))
    elif kind==TWO_CELL_RECOIL:
        result['summary']=value['summary']
        result['records']=[_pick(r,('original_trigger_id','stationary','empirical','terms')) for r in value['records']]
    elif kind==TWO_CELL_PREDICTIONS:
        result['summary']=value['summary']
        result['records']=[_pick(r,('original_trigger_id','fit_status','modes','compatible_modes','rms'))
                           for r in value['records']]
    elif kind==QUIET_CLOCK:
        result['positions']=[_pick(p,('source','summary')) for p in value['positions']]
    elif kind==QUIET_TRIGGER:
        result['groups']=[dict(order_indices=g['order_indices'],alternatives=[
            _pick(a,('source','joint_retention_bounds','max_log_selection_adjustment')) for a in g['alternatives']])
            for g in value['groups']]
    elif kind==TWO_CELL_TRANSFER:
        result['points']=[dict(log_volume=p['volume_element'].get('log_volume_mm3_per_keV3'),
            factors=[_pick(f,('status','incoming_optical_depth','log_cosine_delta_coefficient'))
                     for f in p['factors']]) for p in value['points']]
    elif kind==TWO_CELL_UNION:
        result.update(_pick(value,('summary','selected_original_trigger_ids')))
        result['events']=[_pick(e,('original_trigger_id','fit_status','orders','branches','cells','first_active_ns'))
                          for e in value['events']]
        result['points']=[_pick(p,('position_mm','distance_mm','branch_indices','fixed_position_radial_noise_mm'))
                          for p in value['points']]
    elif kind==TWO_CELL_ADC:
        result.update(_pick(value,('summary','selected_original_trigger_ids')))
        result['groups']=[dict(order_indices=g['order_indices'],point_indices=g['point_indices'],
            alternatives=[_pick(a,('background_source_id','summary')) for a in g['alternatives']])
            for g in value['groups']]
    elif kind==CLUSTER_LINEAR:
        result.update(_pick(value,('summary','selected_original_trigger_ids')))
        cases=[W.read(_bound(W.ROOT,ref))['result'] for ref in value['cases']]
        result['events']=[_pick(c,('original_trigger_id','original_rms','energy_and_onset_rms','orthogonal_rms','support'))
                          for c in cases]
    elif kind==CLUSTER_HISTORY:
        result.update(_pick(value,('summary','selected_original_trigger_ids','conditional_bounds')))
        result['histories']=[dict(id=r['id'],source_id=r['source_id'],windows=[
            _pick(w,('original_trigger_id','prefix_with_earlier_rms','earlier_projected_rms','full_projected_rms'))
            for w in r['windows']]) for r in value['histories']]
    elif kind==CLUSTER_READOUT:
        result.update(_pick(value,('summary','selected_original_trigger_ids','events','native_reuse')))
    elif kind==CLUSTER_RESPONSE:
        result.update(_pick(value,('selected_original_trigger_ids','geometry','sensitivity','coefficient_units','summary')))
        result['points']=[_pick(p,('position_mm','factors')) for p in value['points']]
    elif kind==CLUSTER_SENSITIVITY:
        result.update(_pick(value,('selected_original_trigger_ids','geometry','points')))
        result['metrics']=[_pick(m,('original_trigger_id','status','rank','nominal_residual_rms','fit_status'))
                           for m in value['metrics']]
    elif kind==CLUSTER_CONES:
        result.update(_pick(value,('selected_original_trigger_ids','events','points','model',
                                  'nominal_triples','root_counts','unresolved_triples')))
        result['geometry']=_pick(value['geometry'],('full_group_status','status','radial_summary','far_field',
                                                   'unknown_original_trigger_ids','partially_unknown_original_trigger_ids'))
    elif kind == MEASURED_POSITION:
        plan,document,checkpoint=chain_fit
        result.update(_pick(value,('plan','result','original_trigger_id','vertex_count','clock_contract',
            'native_reuse','native_started','accepted_first_interaction_onset_relative_ns',
            'accepted_first_interaction_onset_absolute_ns','energy_face','optimization_status','scope')))
        result.update(_pick(plan,('declaration','configuration','initialization_source','observation_identity',
            'rail_codes','sigma_V','coordinate_evidence')))
        result.update(_pick(document['result'],('accepted_free_vector','parameter_order','accepted_response_status',
            'accepted_energies_keV','accepted_steps','attempted_steps','native_weighted_residual_rms',
            'linearization_pending','final_gradient','native_failure')))
        result.update(accepted_arrays=checkpoint['arrays'],scientific_status=document['scientific_status'],
                      execution_status=value['status'],analysis_scope='measured_local_voltage_fit_only')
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
    elif kind == POPULATION_POSITION:
        result.update(_pick(value,('declaration','inputs','checks','positions','summary')))
        # The sealed result keeps the full population rows and paired
        # influences. The screen already has their original IDs, bounds,
        # lane means and errors at the level of each position.
        result['hypotheses']=[]
        for h in value['hypotheses']:
            point=_pick(h,('source','distance_from_crystal_center_mm'))
            for lane in ('primary','independent_check'):
                saved=h[lane]
                point[lane]=_pick(saved,(key for key in saved if key!='rate_marginal'))
                if 'rate_marginal' in saved:
                    point[lane]['rate_marginal']=_pick(saved['rate_marginal'],(
                        'component_ids','population_count','conditional_diagnostic','concentration'))
                    if 'inactive_support' in saved['rate_marginal']:
                        point[lane]['rate_marginal']['inactive_support']=[
                            dict(_pick(r,('id','inactive_sources','count_basis','positive_numerator_rows',
                                          'positive_selection_rows')),compatible_rows=len(r['supported_population_ids']))
                            for r in saved['rate_marginal']['inactive_support']]
            result['hypotheses'].append(point)
        if 'known_position' in value['inputs']:
            result.update(execution_status='completed_saved_fixed_position_analysis',
                          analysis_scope='joint_readout_at_supplied_coordinates')
        else:
            result.update(execution_status='completed_saved_joint_position_analysis',
                          analysis_scope='designated_family_on_one_quiet_start_adc_union')
    elif kind == INCIDENT_FINITE_SOURCE:
        result.update(_pick(value,('declaration','inputs','primary','independent_check','checks','positions','summary')))
        result.update(execution_status='completed_saved_finite_source_analysis',
                      analysis_scope='finite_source_conditional_on_selected_group_and_pre_frames')
    elif kind == INCIDENT_SOURCE:
        result.update(_pick(value,('inputs','summary','paired_source_contrasts','new_native','new_transport','new_adc','new_draws','new_selection')))
        result.update(execution_status='completed_saved_common_source_evidence',
                      analysis_scope='declared_source_positions_no_ranking_or_calibrated_interval',hypotheses=[])
        for h in value['hypotheses']:
            point=_pick(h,('source','distance_from_crystal_center_mm'))
            for label in ('original','period_sum'):
                stage=h[label]
                point[label]=_pick(stage,('dependence','events','joint','joint_error'))
                point[label]['paired_errors']=[_pick(e,('original_trigger_id','status','population_count',
                    'unknown_population_ids','first_order_log_ratio_mcse','ln_empirical_first_order_log_ratio_mcse',
                    'linear_mcse_underflow','reason')) for e in stage['paired_errors']]
            result['hypotheses'].append(point)
    elif kind == INCIDENT_ENERGY_PROFILE:
        result.update(_pick(value, ('declaration','source_points','incident_lines_keV','summary')))
    elif kind == INCIDENT_PASSIVE_WITNESS:
        result.update(_pick(value, ('declaration','energy_profile','source_points','summary')))
    elif kind == INCIDENT_PASSIVE_TRANSFER:
        result.update(_pick(value, ('declaration','vertices','source_points','summary','points_per_material','density_units','resumed_from')))
    elif kind == INCIDENT_SITE_FIT:
        result.update(_pick(value, ('declaration','phase_result','site_basis','summary','fits')))
        result.update(status=value['summary']['status'],execution_status='completed_incident_site_fit',
                      analysis_scope='projected_voltage_metric_only_no_source_estimate')
    elif kind in (INCIDENT_INPUTS, INCIDENT_INTEGRAL, INCIDENT_PHASE, INCIDENT_ENERGY_INTEGRAL):
        result.update(_pick(value, ('declaration', 'prepared', 'plan', 'summary', 'sources','dependence','phase')))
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
    elif kind==EMPTY_START_POSITIONS:
        result.update(_pick(value,('summary','moving_family','last_sample_ns','selected_original_trigger_ids')))
        result['alternatives']=[_pick(a,('source','support','summary')) for a in value['alternatives']]
    elif kind==POPULATION_EMPTY_START:
        result.update(_pick(value,('declaration','summary','plan','selected_original_trigger_ids')))
        result['inputs']=[dict(family_id=f['family_id'],coordinates_mm=f['source_position_global_mm'],
                               activity_Bq=f['specification']['activity_Bq']) for f in value['source_families']]
        result['populations']=[_pick(r,('id','counts','initial_deaths_marginalized','log_numerator','log_selection')) for r in value['rows']]
    elif kind in (POPULATION_ACTIVITY_PROFILE, POPULATION_ZERO_MARGINAL, POPULATION_RATE_SELECTION):
        result.update(_pick(value,('declaration','source_refinement','source_refinement_completion','source_plan',
            'old_integral_completion','old_integral_result','old_integral_declaration','proposal','target_population',
            'observation','archive','selected_original_trigger_ids','electronic_initial_state','common_measure',
            'common_measure_sha256','source_families','population_count','noise_draws_per_population',
            'activity_grid','baseline_grid_index','grid_pair_covariance','activity_measure','background_marginal',
            'new_population_draws','new_transport','new_native','new_noise','new_scores','new_normalizations',
            'activity_profile','proof','zero_marginalization','old_full_profile_recomputed',
            'rate_profile','rate_profile_kind','stable_selection','original_noise_draws_per_population',
            'noise_proposal_kind','floor_mass','observed_cell','observed_cell_admission','new_anchor_admissions',
            'old_normalizations_recomputed')))
        result['points']=[]
        for point in value['points']:
            summary=_pick(point,('id','source_activity_scales','is_baseline','source_activities_Bq','population_count',
                'photon_rate_scales','photon_rates',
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
        if kind==POPULATION_RATE_SELECTION:
            result.update(execution_status='completed_saved_projected_rate_selection',
                          selection_estimator='admitted_cell_once_plus_weighted_outside_full_noise_denominator',
                          analysis_scope='same_saved_rate_law_projected_selection_only')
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
    elif kind == SOURCE_HOLDOUT:
        result.update(_pick(value, ('declaration','roster','summary','cases')))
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
    def saved(ref):
        # Reuse the document already read for this artifact's input bindings.
        W.require(ref.get('sha256'),'A saved input needs its original digest.')
        return read(ref)[1]
    declaration = (saved(value['declaration'])
                   if value.get('kind') in (SPATIAL_MIXTURE,INDEPENDENT_EVENTS,FRACTION_PROFILE,FINITE_BACKGROUND_MIXTURE) else None)
    partition = (saved(value['observation_partition'])
                 if value.get('kind') == INDEPENDENT_EVENTS else None)
    mixture = (saved(value['per_event_mixture'])
               if value.get('kind') == INDEPENDENT_EVENTS else None)
    known_inputs = (tuple(saved(value[key]) for key in ('plan','numerator','selection'))
                    if value.get('kind') == KNOWN_HISTORY_PAIR else None)
    arrival_inputs=None
    if value.get('kind') in (PARENT_ARRIVAL_DRAWS,PARENT_ARRIVAL_RESULT,PARENT_ARRIVAL_ANCHOR):
        plan=saved(value['plan'])
        draw=value if value['kind']==PARENT_ARRIVAL_DRAWS else saved(value['draw_plan'])
        models=[saved(binding)['model'] for binding in draw['proposal_models']]
        certificate=(saved(value['anchor_ownership']) if value['kind']==PARENT_ARRIVAL_ANCHOR else None)
        arrival_inputs=(plan,draw,models,certificate)
    refinement_source=(saved(value['old_integral_result'])
                       if value.get('kind')==POPULATION_SELECTION_REFINEMENT else
                       saved(value['source_refinement'])
                       if value.get('kind')==POPULATION_ANCHOR_OWNERSHIP else None)
    projected_plan=(saved(value['plan'])
                    if value.get('kind') in (POPULATION_PROJECTED_NOISE,PAIRED_LOG_MOMENTS) else None)
    chain_prepared=(saved(value['prepared']) if value.get('kind') in (PHOTON_CHAIN_NATIVE, PASSIVE_PHOTON_NATIVE) else None)
    if value.get('kind')==PHOTON_CHAIN_SITE_BASIS:chain_prepared=saved(value['plan'])
    chain_fit=None
    if value.get('kind') in (PHOTON_CHAIN_FIT,MEASURED_POSITION):
        fit_plan=saved(value['plan']);fit_document=saved(value['result'])
        chain_fit=(fit_plan,fit_document,saved(fit_document['checkpoint']))
    chain_proposal=None
    if value.get('kind')==PHOTON_CHAIN_NATIVE_ENERGY_PREPARATION:
        chain_proposal=tuple(read(value[k])[1] for k in ('plan','model','source_preparation',
                                                        'site_basis_complete','proposal_samples'))
    if value.get('kind') in (PHOTON_CHAIN_PROPOSAL_PREPARATION,PHOTON_CHAIN_ATOM_PREPARATION):
        proposal_plan=saved(value['plan']);proposal_model=saved(value['model'])
        physical=(saved(value['artifacts']['physical-context'])
                  if 'physical-context' in value['artifacts'] else None)
        guide=(saved(value['atom_guidance']['model']) if value.get('atom_guidance') else None)
        chain_proposal=(proposal_plan,proposal_model,physical,guide)
    chain_integral=None
    if value.get('kind') in (PHOTON_CHAIN_INTEGRAL,PHOTON_CHAIN_ATOM_MARGINAL,PHOTON_CHAIN_NATIVE_ENERGY):
        execution_plan=saved(value['plan']);joint=saved(value['result'])
        native=(saved(value['site_basis_complete']) if value['kind'] in (PHOTON_CHAIN_ATOM_MARGINAL,PHOTON_CHAIN_NATIVE_ENERGY) else
                saved(value['artifacts']['native-complete.json']) if 'native-complete.json' in value['artifacts'] else None)
        prepared=saved(value['preparation_result'])
        guide=(saved(prepared['atom_guidance']['model']) if prepared.get('atom_guidance') else None)
        chain_integral=(execution_plan,joint,native,prepared,guide)
    chain_initialization=(_chain_initialization(root,value,read)
                          if value.get('kind')==PHOTON_CHAIN_INITIALIZATION else None)
    chain_fit_session=None
    if value.get('kind')==PHOTON_CHAIN_FIT_SESSION:
        session_plan=saved(value['plan']);session_result=saved(value['result'])
        cases=[dict(copy.deepcopy(row),fit=_artifact(root,row['completion'],config)['summary']) for row in session_result['cases']]
        chain_fit_session=(session_plan,session_result,cases)
    summary = _summary(value, declaration, partition, mixture, known_inputs, arrival_inputs, refinement_source, projected_plan, chain_prepared, chain_fit, chain_proposal, chain_integral, chain_initialization, chain_fit_session)
    if value.get('kind')==INVENTORY_POSE_READOUT and identity=='bound':
        from gegi_cs_inventory_clock import link
        summary['activity_clock']=link(value,saved)
    if value.get('kind')==READOUT_REGION and identity=='bound':
        from gegi_mixed_activity_sets import boundary_changes
        summary['switches']=boundary_changes(value,read)
    if value.get('kind')==PAIRED_RANGE_COMPARISON:
        summary['count_intervals'] = {
            side:_pick(saved(value[side]['count_fit'])['estimate']['continuous_range'], ('regions','confidence'))
            for side in ('left','right')}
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
    population_rate_selection=next((row['summary'] for row in artifacts
        if row['kind']==POPULATION_RATE_SELECTION and row['binding_status']=='bound'),None)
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
    incident_paths=next((row['summary'] for kind in (INCIDENT_ENERGY_INTEGRAL, INCIDENT_SITE_FIT, INCIDENT_PHASE, INCIDENT_INTEGRAL, INCIDENT_INPUTS) for row in artifacts
        if row['kind']==kind and row['binding_status']=='bound'),None)
    incident_source=next((row['summary'] for row in artifacts
        if row['kind']==INCIDENT_SOURCE and row['binding_status']=='bound'),None)
    finite_source=next((row['summary'] for row in artifacts
        if row['kind']==INCIDENT_FINITE_SOURCE and row['binding_status']=='bound'),None)
    joint_position=next((row['summary'] for row in artifacts
        if row['kind']==POPULATION_POSITION and row['binding_status']=='bound'),None)
    photon_chain_native=next((row['summary'] for row in artifacts
        if row['kind'] in (PHOTON_CHAIN_NATIVE, PASSIVE_PHOTON_NATIVE) and row['binding_status']=='bound'),None)
    photon_chain_site_basis=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_SITE_BASIS and row['binding_status']=='bound'),None)
    photon_chain_adc=next((row['summary'] for row in artifacts
        if row['kind']==PHOTON_CHAIN_ADC and row['binding_status']=='bound'),None)
    profiles=[row['summary'] for row in artifacts if row['kind']==MEASURED_POSITION and row['binding_status']=='bound']
    measured_position=profiles[0] if profiles else None
    cluster_cones=next((r['summary'] for r in artifacts if r['kind']==CLUSTER_CONES and r['binding_status']=='bound'),None)
    cluster_sensitivity=next((r['summary'] for r in artifacts if r['kind']==CLUSTER_SENSITIVITY and r['binding_status']=='bound'),None)
    cluster_response=next((r['summary'] for r in artifacts if r['kind']==CLUSTER_RESPONSE and r['binding_status']=='bound'),None)
    cluster_readout=next((r['summary'] for r in artifacts if r['kind']==CLUSTER_READOUT and r['binding_status']=='bound'),None)
    cluster_history=next((r['summary'] for r in artifacts if r['kind']==CLUSTER_HISTORY and r['binding_status']=='bound'),None)
    cluster_linear=next((r['summary'] for r in artifacts if r['kind']==CLUSTER_LINEAR and r['binding_status']=='bound'),None)
    two_cell_union=next((r['summary'] for r in artifacts if r['kind']==TWO_CELL_UNION and r['binding_status']=='bound'),None)
    two_cell_adc=next((r['summary'] for r in artifacts if r['kind']==TWO_CELL_ADC and r['binding_status']=='bound'),None)
    two_cell_transfer=next((r['summary'] for r in artifacts if r['kind']==TWO_CELL_TRANSFER and r['binding_status']=='bound'),None)
    quiet_clock=next((r['summary'] for r in artifacts if r['kind']==QUIET_CLOCK and r['binding_status']=='bound'),None)
    quiet_trigger=next((r['summary'] for r in artifacts if r['kind']==QUIET_TRIGGER and r['binding_status']=='bound'),None)
    two_cell_predictions=next((r['summary'] for r in artifacts if r['kind']==TWO_CELL_PREDICTIONS and r['binding_status']=='bound'),None)
    two_cell_recoil=next((r['summary'] for r in artifacts if r['kind']==TWO_CELL_RECOIL and r['binding_status']=='bound'),None)
    two_cell_terminal=next((r['summary'] for r in artifacts if r['kind']==TWO_CELL_TERMINAL and r['binding_status']=='bound'),None)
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
    current = passive_photon_preparation or photon_chain_native_energy or photon_chain_native_energy_preparation or photon_chain_atom_marginal or photon_chain_integral or photon_chain_site_basis or photon_chain_atom_preparation or photon_chain_proposal_preparation or photon_chain_fit_session or photon_chain_fit or photon_chain_adc or photon_chain_initialization or photon_chain_native or photon_chain_preparation or paired_log_moments or population_projected_noise or population_anchor_refinement or population_anchor_ownership or population_noise_factorization or population_observed_cell or population_rate_selection or population_zero_marginal or population_activity or population_refinement or population_integral or (active_arrivals[0] if active_arrivals else None) or parent_source_mixture or parent_history or background_mixture or known_history or fraction_profile or independent_events or spatial_mixture or comparison
    energy_row=next((r for r in artifacts if r['kind']==INCIDENT_ENERGY_PROFILE and r['binding_status']=='bound'),None)
    energy_profile=None
    if energy_row:
        vertices=next((r for r in artifacts if r['kind']==INCIDENT_PASSIVE_WITNESS and r['binding_status']=='bound'
                       and r['summary']['energy_profile']==_pick(energy_row,('ref','sha256'))),None)
        energy_profile=dict(energy_row['summary'],vertices=vertices['summary'] if vertices else None)
        if vertices:
            energy_profile['transfer']=next((r['summary'] for r in artifacts if r['kind']==INCIDENT_PASSIVE_TRANSFER
                and r['binding_status']=='bound' and r['summary']['vertices']==_pick(vertices,('ref','sha256'))),None)
    empty_start=next((r['summary'] for r in artifacts if r['kind']==POPULATION_EMPTY_START and r['binding_status']=='bound'),None)
    paired_positions=next((r['summary'] for r in artifacts if r['kind']==EMPTY_START_POSITIONS and r['binding_status']=='bound'),None)
    mixed_activity=next((r['summary'] for r in artifacts if r['kind']==MIXED_POSITION_ACTIVITY and r['binding_status']=='bound'),None)
    current = mixed_activity or joint_position or finite_source or incident_source or paired_positions or empty_start or energy_profile or measured_position or incident_paths or passive_terminal_integral or passive_terminal_response or passive_escape_energy or current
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
    activity_result=population_rate_selection or population_zero_marginal or population_activity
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
        if incident_paths['kind']==INCIDENT_ENERGY_INTEGRAL and config['acquisition'].get('report'):
            # Read the acquisition only after the numerical result is sealed.
            acq=_holdout_acquisition(root,config['acquisition']['report'],_reader(root))
            W.require(acq['archive']==config['acquisition']['candidate_archive'],
                      'Display only the original acquisition for this measured group.')
            positions=[p['source_mm'] for p in config['source_points']]
            radii={math.hypot(*p) for p in positions}
            incident_paths['configuration_reference']=dict(status=acq['truth_status'],sources=[
                dict(source_id=p['id'],activity_Bq=p['activity_Bq'],coordinates_mm=p['position_global_mm'],
                     distance_mm=math.hypot(*p['position_global_mm']),position_tested=p['position_global_mm'] in positions,
                     radius_tested=math.hypot(*p['position_global_mm']) in radii) for p in acq['sources']])
        summary.update(_pick(incident_paths, ('execution_status','analysis_scope','scope')))
        summary.update(scientific_status=incident_paths['status'], ratio_available=False,
            incident_path_summary=copy.deepcopy(incident_paths['summary']),
            covered_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
            unresolved_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
            source_inference_status='numerically_unresolved' if incident_paths['kind'] in (INCIDENT_INTEGRAL, INCIDENT_PHASE, INCIDENT_SITE_FIT, INCIDENT_ENERGY_INTEGRAL)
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
    if energy_profile is not None:
        summary.update(scientific_status=energy_profile['status'],execution_status='completed_conditional_profiles',
                       source_inference_status='numerically_unresolved',ratio_available=False,
                       unresolved_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
                       modeled_original_trigger_ids=[],covered_original_trigger_ids=[],
                       missing_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']))
    if measured_position is not None:
        profile=measured_position
        summary.update(_pick(profile,('execution_status','scientific_status','analysis_scope','scope')))
        if len(profiles)==1:
            summary.update(_pick(profile,('optimization_status','original_trigger_id','energy_face',
                'native_weighted_residual_rms','accepted_response_status','clock_contract')))
        else:
            summary.update(measured_profiles=len(profiles),
                profiled_original_trigger_ids=list(dict.fromkeys(r['original_trigger_id'] for r in profiles)),
                scope='Separate measured position and arrival profiles. Each retains its own original clock and stop.')
        summary.update(covered_original_trigger_ids=[],modeled_original_trigger_ids=[],
            missing_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
            unresolved_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),ratio_available=False,
            full_selected_population_status='one_numerical_case_only' if len(profiles)==1 else 'measured_profiles_only',
            source_inference_status='numerically_unresolved')
    if cluster_cones is not None:
        summary.update(scientific_status='conditional_geometry_only',source_inference_status='numerically_unresolved',
            execution_status='completed_clustered_source_geometry',nominal_intersections=len(cluster_cones['points']),
            unresolved_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),ratio_available=False)
        if cluster_sensitivity is not None:
            summary.update(scientific_status='conditional_linearized_noise_only',
                           execution_status='completed_clustered_source_sensitivity')
        if cluster_response is not None:
            summary.update(scientific_status='conditional_escape_response_only',
                           execution_status='completed_clustered_escape_response')
        if cluster_readout is not None:
            summary.update(scientific_status='conditional_voltage_only',execution_status='completed_clustered_readout')
        if cluster_history is not None:
            summary.update(scientific_status='conditional_shared_voltage_only',execution_status='completed_clustered_history')
        if cluster_linear is not None:
            summary.update(scientific_status='conditional_tangent_only',execution_status='completed_clustered_linear')
        if two_cell_union is not None:
            summary.update(scientific_status='conditional_measured_guide_only',execution_status='completed_two_cell_union')
        if two_cell_adc is not None:
            summary.update(scientific_status='conditional_injected_response_only',execution_status='completed_two_cell_adc')
        if two_cell_transfer is not None:
            summary.update(scientific_status='conditional_differential_transfer_only',execution_status='completed_two_cell_transfer')
        if quiet_clock is not None:
            summary.update(scientific_status='finite_clock_conditional_only',execution_status='completed_quiet_clock')
        if quiet_trigger is not None and quiet_clock is not None:
            summary.update(scientific_status='fixed_injection_selection_bounds_only',execution_status='completed_quiet_trigger')
        if two_cell_predictions is not None and two_cell_union is not None:
            summary.update(scientific_status='conditional_extra_records_only',execution_status='completed_two_cell_predictions')
            if two_cell_recoil is not None:
                summary.update(scientific_status='conditional_recoil_only',execution_status='completed_two_cell_recoil')
                if two_cell_terminal is not None:
                    summary.update(scientific_status='conditional_continuation_only',execution_status='completed_two_cell_terminal')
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
    if incident_source is not None:
        report=incident_source['summary']
        ids=report['original_ids']
        points=incident_source['hypotheses']
        summary.update(_pick(incident_source,('execution_status','analysis_scope','scope')))
        summary.update(_pick(report,('source_position_mm','source_distance_mm','uncertainty','uncertainty_status',
                                    'tested_distances_mm','original_draws_per_event','joint_status_by_estimator','ranked')))
        summary.update(scientific_status=report['status'],source_inference_status=report['status'],
            source_unavailable_reasons=copy.deepcopy(report['reasons']),ratio_available=False,
            covered_original_trigger_ids=copy.deepcopy(ids),unresolved_original_trigger_ids=copy.deepcopy(ids),
            hypotheses={h['source']['id']:h['source']['source_mm'] for h in points},
            distance_from_crystal_center_mm_by_hypothesis={h['source']['id']:h['distance_from_crystal_center_mm'] for h in points},
            numeric_error={h['source']['id']:{label:h[label]['joint_error'] for label in ('original','period_sum')} for h in points})
    held_out=[r['summary'] for r in artifacts if r['kind']==SOURCE_HOLDOUT and r['binding_status']=='independent_evidence']
    if held_out and not current:
        summary.update(binding_status='independent_evidence',scientific_status=held_out[0]['status'],
            source_inference_status='held_out_estimates_only',scope=held_out[0]['scope'],
            source_holdouts=[row['summary'] for row in held_out])
    position_result=joint_position or finite_source
    if position_result is not None:
        report=position_result['summary']
        supported=report['status'] in ('conditional_finite_source_only','conditional_joint_population_position_only')
        fixed=position_result['inputs'].get('known_position')
        if fixed:
            outcome=report.get('joint_strength') or report['deposit_coincidences']
            supported=outcome['status'] in (KNOWN_RATES,'saved_history_diagnostic_only')
        summary.update(_pick(position_result,('execution_status','analysis_scope','scope')))
        summary.update(_pick(report,('quadrature_bias','calibrated_coverage','source_position_mm','source_distance_mm','distance_distribution','uncertainty',
                                    'uncertainty_status','unresolved_pairs','ranked')))
        summary.update(scientific_status=report['status'],source_inference_status=report['status'],
            source_unavailable_reasons=copy.deepcopy(report['reasons']),ratio_available=False,
            covered_original_trigger_ids=copy.deepcopy(report['original_ids']),
            modeled_original_trigger_ids=copy.deepcopy(report['original_ids']) if supported else [],
            unresolved_original_trigger_ids=[] if supported else copy.deepcopy(report['original_ids']),
            hypotheses={p['id']:p['source_mm'] for p in position_result['inputs']['source_points']},
            numeric_error=_pick(position_result['checks'],('same_target','same_design','disjoint_streams','overlapping_streams','joint','contrasts')))
        if fixed:
            summary.update(scientific_status=outcome['status'],source_inference_status='known_coordinate_input',
                           known_position=position_result['inputs']['source_points'][0],hypotheses={})
            if not supported and not report['reasons']:
                summary['source_unavailable_reasons'].append(outcome.get('reason') or outcome['status'])
    if empty_start:
        summary.update(scientific_status=empty_start['summary']['status'],source_inference_status='fixed_input_positions_only',
                       execution_status='completed_empty_start_joint_adc',ratio_available=False,
                       unresolved_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']))
    if paired_positions:
        summary.update(scientific_status=paired_positions['status'],source_inference_status='numerically_unresolved',
                       execution_status='completed_empty_start_positions',ratio_available=False,
                       unresolved_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']))
    if mixed_activity:
        mixed_activity['prompt']=next((r['summary'] for r in artifacts
            if r['kind']==PROMPT_MIXED_POSITION and r['binding_status']=='bound'),None)
        mixed_activity['strip_profile']=next((r['summary'] for r in artifacts
            if r['kind']==STRIP_ACTIVITY_PROFILE and r['binding_status']=='bound'),None)
        mixed_activity['two_pose']=next((r['summary'] for r in artifacts
            if r['kind']==TWO_POSE_DISTANCE and r['binding_status']=='bound'),None)
        mixed_activity['three_pose']=next((r['summary'] for r in artifacts
            if r['kind']==THREE_POSE_LOCATION and r['binding_status']=='bound'),None)
        mixed_activity['equal_time']=next((r['summary'] for r in artifacts
            if r['kind']==EQUAL_TIME_LOCATION and r['binding_status']=='bound'),None)
        mixed_activity['continuous_pose']=next((r['summary'] for r in artifacts
            if r['kind']==CONTINUOUS_POSE_READOUT and r['binding_status']=='bound'),None)
        mixed_activity['mixed_pose']=next((r['summary'] for r in artifacts
            if r['kind']==MIXED_POSE_READOUT and r['binding_status']=='bound'),None)
        mixed_activity['inventory_pose']=next((r['summary'] for r in artifacts
            if r['kind']==INVENTORY_POSE_READOUT and r['binding_status']=='bound'),None)
        mixed_activity['inventory_location']=next((r['summary'] for r in artifacts
            if r['kind']==INVENTORY_LOCATION and r['binding_status']=='bound'),None)
        if mixed_activity['inventory_location'] and mixed_activity['inventory_pose']:
            from gegi_cs_inventory_clock import project_isolated
            isolated=mixed_activity['inventory_location']
            project_isolated(isolated,isolated['exposure_seconds'],mixed_activity['inventory_pose']['activity_clock']['budget'])
        mixed_activity['single_parent_matrix']=next((r['summary'] for r in artifacts
            if r['kind']==SINGLE_PARENT_MATRIX and r['binding_status']=='bound'),None)
        mixed_activity['parent_response_sets']=next((r['summary'] for r in artifacts
            if r['kind']==PARENT_RESPONSE_SETS and r['binding_status']=='bound'),None)
        mixed_activity['parent_mark_likelihood']=next((r['summary'] for r in artifacts
            if r['kind']==PARENT_MARK_LIKELIHOOD and r['binding_status']=='bound'),None)
        mixed_activity['archive_cobalt_marks']=next((r['summary'] for r in artifacts
            if r['kind']==ARCHIVE_COBALT_MARKS and r['binding_status']=='bound'),None)
        mixed_activity['first_interaction_map']=next((r['summary'] for r in artifacts
            if r['kind']==FIRST_INTERACTION_MAP and r['binding_status']=='bound'),None)
        mixed_activity['photon_strip_contrast']=next((r['summary'] for r in artifacts
            if r['kind']==PHOTON_STRIP_CONTRAST and r['binding_status']=='bound'),None)
        mixed_activity['line_pose_projection']=next((r['summary'] for r in artifacts
            if r['kind']==LINE_POSE_PROJECTION and r['binding_status']=='bound'),None)
        mixed_activity['pose_leakage_bound']=next((r['summary'] for r in artifacts
            if r['kind']==POSE_LEAKAGE_BOUND and r['binding_status']=='bound'),None)
        mixed_activity['cobalt_incidence']=next((r['summary'] for r in artifacts
            if r['kind']==COBALT_INCIDENCE and r['binding_status']=='bound'),None)
        mixed_activity['cobalt_contact_response']=next((r['summary'] for r in artifacts
            if r['kind']==COBALT_CONTACT_RESPONSE and r['binding_status']=='bound'),None)
        mixed_activity['cobalt_direct_parent']=next((r['summary'] for r in artifacts
            if r['kind']==COBALT_DIRECT_PARENT and r['binding_status']=='bound'),None)
        mixed_activity['pose_range_response']=next((r['summary'] for r in artifacts
            if r['kind']==POSE_RANGE_RESPONSE and r['binding_status']=='bound'),None)
        mixed_activity['pose_range_profile']=next((r['summary'] for r in artifacts
            if r['kind']==POSE_RANGE_PROFILE and r['binding_status']=='bound'),None)
        mixed_activity['pose_range_information']=next((r['summary'] for r in artifacts
            if r['kind']==POSE_RANGE_INFORMATION and r['binding_status']=='bound'),None)
        mixed_activity['marked_pose_range']=next((r['summary'] for r in artifacts
            if r['kind']==MARKED_POSE_RANGE and r['binding_status']=='bound'),None)
        mixed_activity['measured_mark_range']=next((r['summary'] for r in artifacts
            if r['kind']==MEASURED_MARK_RANGE and r['binding_status']=='bound'),None)
        mixed_activity['interior_measurement']=next((r['summary'] for r in artifacts
            if r['kind']==INTERIOR_MEASUREMENT and r['binding_status']=='bound'),None)
        mixed_activity['interior_stream']=next((r['summary'] for r in artifacts
            if r['kind']==INTERIOR_STREAM and r['binding_status']=='bound'),None)
        mixed_activity['stream_mark_range']=next((r['summary'] for r in artifacts
            if r['kind']==STREAM_MARK_RANGE and r['binding_status']=='bound'),None)
        mixed_activity['paired_range_comparison']=next((r['summary'] for r in artifacts
            if r['kind']==PAIRED_RANGE_COMPARISON and r['binding_status']=='bound'),None)
        mixed_activity['paired_prefix']=next((r['summary'] for r in artifacts
            if r['kind']==PAIRED_PREFIX and r['binding_status']=='bound'),None)
        mixed_activity['position_mark_response']=next((r['summary'] for r in artifacts
            if r['kind']==POSITION_MARK_RESPONSE and r['binding_status']=='bound'),None)
        mixed_activity['matched_cross_response']=next((r['summary'] for r in artifacts
            if r['kind']==MATCHED_CROSS_RESPONSE and r['binding_status']=='bound'),None)
        mixed_activity['position_pair']=next((r['summary'] for r in artifacts
            if r['kind']==POSITION_PAIR and r['binding_status']=='bound'),None)
        mixed_activity['aligned_cobalt_response']=next((r['summary'] for r in artifacts
            if r['kind']==ALIGNED_COBALT_RESPONSE and r['binding_status']=='bound'),None)
        mixed_activity['midpoint']=next((r['summary'] for r in artifacts
            if r['kind']==MIDPOINT and r['binding_status']=='bound'),None)
        mixed_activity['background_controls']=next((r['summary'] for r in artifacts
            if r['kind']==BACKGROUND_CONTROLS and r['binding_status']=='bound'),None)
        mixed_activity['pooled_pose_response']=next((r['summary'] for r in artifacts
            if r['kind']==POOLED_POSE_RESPONSE and r['binding_status']=='bound'),None)
        mixed_activity['continuous_source_clock']=next((r['summary'] for r in artifacts
            if r['kind']==CONTINUOUS_SOURCE_CLOCK and r['binding_status']=='bound'),None)
        mixed_activity['weighted_source_clock']=next((r['summary'] for r in artifacts
            if r['kind']==WEIGHTED_SOURCE_CLOCK and r['binding_status']=='bound'),None)
        mixed_activity['continuous_pose_rank']=next((r['summary'] for r in artifacts
            if r['kind']==CONTINUOUS_POSE_RANK and r['binding_status']=='bound'),None)
        mixed_activity['continuous_rate_profile']=next((r['summary'] for r in artifacts
            if r['kind']==CONTINUOUS_RATE_PROFILE and r['binding_status']=='bound'),None)
        mixed_activity['continuous_spectra']=next((r['summary'] for r in artifacts
            if r['kind']==CONTINUOUS_SPECTRA and r['binding_status']=='bound'),None)
        mixed_activity['clock_spectra']=next((r['summary'] for r in artifacts
            if r['kind']==CLOCK_SPECTRA and r['binding_status']=='bound'),None)
        mixed_activity['line_topologies']=next((r['summary'] for r in artifacts
            if r['kind']==LINE_TOPOLOGIES and r['binding_status']=='bound'),None)
        mixed_activity['ordered_line_geometry']=next((r['summary'] for r in artifacts
            if r['kind']==ORDERED_LINE_GEOMETRY and r['binding_status']=='bound'),None)
        mixed_activity['strip_footprint']=next((r['summary'] for r in artifacts
            if r['kind']==STRIP_FOOTPRINT and r['binding_status']=='bound'),None)
        mixed_activity['strip_ray_bands']=next((r['summary'] for r in artifacts
            if r['kind']==STRIP_RAY_BANDS and r['binding_status']=='bound'),None)
        mixed_activity['strip_pulses']=next((r['summary'] for r in artifacts
            if r['kind']==STRIP_PULSES and r['binding_status']=='bound'),None)
        mixed_activity['three_view_strip_patterns']=next((r['summary'] for r in artifacts
            if r['kind']==THREE_VIEW_PATTERNS and r['binding_status']=='bound'),None)
        mixed_activity['marked_profile']=next((r['summary'] for r in artifacts
            if r['kind']==MARKED_POSE_LIKELIHOOD and r['binding_status']=='bound'),None)
        mixed_activity['count_stop']=next((r['summary'] for r in artifacts
            if r['kind']==COUNT_STOP_MIXTURE and r['binding_status']=='bound'),None)
        mixed_activity['count_holdout']=next((r['summary'] for r in artifacts
            if r['kind']==COUNT_STOP_HOLDOUT and r['binding_status']=='bound'),None)
        summary.update(scientific_status=mixed_activity['status'],source_inference_status=mixed_activity['status'],
                       execution_status='completed_mixed_position_activity',ratio_available=False,
                       hypotheses=mixed_activity['positions_mm'],unresolved_original_trigger_ids=config['original_trigger_ids'])
    single=next((r['summary'] for r in artifacts if r['kind']==SINGLE_OUTCOME and r['binding_status']=='bound'),None)
    line_validation=next((r['summary'] for r in artifacts if r['kind']==LINE_VALIDATION and r['binding_status']=='bound'),None)
    windows=next((r['summary'] for r in artifacts if r['kind']==WINDOW_CONTRIBUTIONS and r['binding_status']=='bound'),None)
    if line_validation and windows:
        line_validation=dict(line_validation,windows=windows)
    if single:
        support=next((r['summary'] for r in artifacts if r['kind']==LINE_SUPPORT and r['binding_status']=='bound'),None)
        if support:
            single=dict(single,line_support=support)
        inventory=next((r['summary'] for r in artifacts if r['kind']==INVENTORY_SUPPORT and r['binding_status']=='bound'),None)
        if inventory:
            single=dict(single,inventory_support=inventory)
        cascade=next((r['summary'] for r in artifacts if r['kind']==CASCADE_SUPPORT and r['binding_status']=='bound'),None)
        if cascade:
            single=dict(single,cascade_support=cascade)
        region=next((r['summary'] for r in artifacts if r['kind']==READOUT_REGION and r['binding_status']=='bound'),None)
        if region:
            from gegi_mixed_activity_sets import project
            single=dict(single,readout_fraction=region,activity_sets=project(single,region))
        summary.update(scientific_status=single['status'],source_inference_status=single['status'],
                       execution_status='completed_common_readout_region' if region else 'completed_single_acquisition_outcome',
                       ratio_available=False,
                       unresolved_original_trigger_ids=single['candidate_ids'])
    return dict(summary=summary, artifacts=artifacts, stages=stages, source_comparison=source_comparison,
                single_acquisition_outcome=single,common_line_validation=line_validation,
                mixed_position_activity=mixed_activity,
                empty_start_positions=paired_positions,
                population_empty_start=empty_start,
                population_importance_integral=population_integral,
                population_selection_refinement=population_refinement,
                population_activity_profile=population_activity,
                population_zero_marginal=population_zero_marginal,
                population_rate_selection=population_rate_selection,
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
                measured_incident_common_source=incident_source,
                measured_incident_finite_source=finite_source,
                joint_population_source_position=joint_position,
                photon_chain_native=photon_chain_native,
                photon_chain_site_basis=photon_chain_site_basis,
                photon_chain_adc=photon_chain_adc,
                photon_chain_fit=photon_chain_fit,
                measured_position_onset=measured_position if len(profiles)==1 else None,
                clustered_source_geometry=cluster_cones,
                clustered_source_sensitivity=cluster_sensitivity,
                clustered_escape_response=cluster_response,
                clustered_readout=cluster_readout,
                clustered_history=cluster_history,
                clustered_linear=cluster_linear,
                two_cell_union=two_cell_union,
                two_cell_adc=two_cell_adc,
                two_cell_transfer=two_cell_transfer,
                quiet_clock=quiet_clock,
                quiet_trigger=quiet_trigger if quiet_clock is not None else None,
                two_cell_predictions=two_cell_predictions if two_cell_union is not None else None,
                two_cell_recoil=two_cell_recoil if two_cell_union is not None and two_cell_predictions is not None else None,
                two_cell_terminal=two_cell_terminal if two_cell_union and two_cell_predictions and two_cell_recoil else None,
                measured_incident_energy_profile=energy_profile,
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
                m4=[row['summary'] for row in artifacts if row['kind'] in (HOLDOUT,SOURCE_HOLDOUT)], m5=source_models())
