"""One-event numerical mixtures over a complete sealed native mode ledger.

Modes guide q only. Their masses never multiply the physical photon kernel or
create separate event denominators. No native, transport or ADC worker is run.
"""
from __future__ import annotations

from copy import deepcopy
import gzip
import json
import math
from pathlib import Path
import platform

import numpy as np

import gegi_latent_history_proposal as base
import gegi_measured_conditional_atom_proposal as atoms

W = base.W
DECLARATION_KIND = 'gegi_multimode_native_fit_v1'
FIT_KIND = 'gegi_multimode_native_fit_packet_v1'
KIND = 'gegi_multimode_latent_proposal_v1'
UNIFORM_MASSES = 'uniform_distinct_native_clusters_v1'


def _logsum(values):
    values = list(values)
    high = max(values)
    return high if high == -math.inf else high + math.log(math.fsum(math.exp(x - high) for x in values))


def _packet(root, declaration, *, verify_adc):
    root = Path(root).resolve()
    W.require(root == W.ROOT and declaration.get('kind') == DECLARATION_KIND and
        type(declaration.get('original_trigger_id')) is int and declaration['original_trigger_id'] > 0,
        'Declare one original event and its complete sealed native mode ledger.')
    complete_path = base._bound(declaration['complete'])
    W.require(complete_path.name == 'COMPLETE.json', 'Bind the native candidate COMPLETE.json.')
    folder = complete_path.parent
    paths = {'fit_complete': complete_path, 'final_fit': folder / 'native-local-fits.json.gz',
             'native_plan': folder / 'plan.json', 'native_run': folder / 'RUN_COMPLETE.json'}
    complete, plan, run = (W.read(paths[key]) for key in ('fit_complete', 'native_plan', 'native_run'))
    W.require(complete['kind'] == plan['kind'] == run['kind'] == base.local.KIND and
        complete['fits_sha256'] == W.sha(paths['final_fit']) and
        complete['plan_sha256'] == run['plan_sha256'] == W.sha(paths['native_plan']) and
        complete['native_run_sha256'] == W.sha(paths['native_run']) and
        plan.get('candidate_source') is True and complete['status'] == 'all_candidate_initial_modes_processed',
        'The complete candidate mode ledger must retain its exact plan, native run and fitted payload.')
    with gzip.open(paths['final_fit'], 'rt', encoding='utf-8') as stream:
        payload = json.load(stream)
    W.require(payload['kind'] == base.local.KIND and payload['plan_sha256'] == complete['plan_sha256'] and
        payload['native_run_sha256'] == complete['native_run_sha256'] and len(payload['fits']) == 1,
        'Retain exactly one aggregated original observation, with every local mode.')
    aggregate = payload['fits'][0]
    modes, cases, outcomes = payload['mode_fits'], plan['cases'], aggregate['mode_outcomes']
    tid, count = declaration['original_trigger_id'], plan['source_initial_mode_count']
    W.require(tid == plan['original_trigger_id'] == complete['original_trigger_id'] == aggregate['original_trigger_id'] and
        complete['fit_status'] == aggregate['status'] and type(count) is int and count > 0 and
        count == complete['initial_modes'] == aggregate['initial_mode_count'] == len(modes) == len(cases) == len(outcomes) and
        [case['initial_mode_index'] for case in cases] == list(range(count)) and
        aggregate['initial_alternatives'] == [mode['initial_alternative'] for mode in modes],
        'Original event identity and the complete initial-mode census must agree.')
    identity = aggregate['source_adc_identity']
    for case, mode, outcome in zip(cases, modes, outcomes, strict=True):
        index = case['initial_mode_index']
        W.require(mode['initial_mode_index'] == outcome['initial_mode_index'] == index and
            case['case_id'] == mode['case_id'] and case['original_trigger_id'] == mode['original_trigger_id'] == tid and
            case['observation_id'] == mode['observation_id'] == aggregate['observation_id'] == tid and
            mode['source_adc_identity'] == identity and case['source_adc'] == identity['file_binding'] and
            case['source_input_binding'] == identity['input_binding'] and
            case['source_archive_adc_sha256'] == identity['archive_adc_sha256'] and
            case['source_adc_window_volts_sha256'] == identity['voltage_window_sha256'] and case['cells'] == mode['cells'] and
            all(outcome[key] == mode[key] for key in ('status', 'optimization_status', 'stop_reason')) and
            outcome['completion_sha256'] == base.storage.sha(base.storage.encoded(mode)) and
            outcome['objective_chi2'] == (mode['alternatives'][0]['objective_chi2'] if mode['alternatives'] else None),
            'Each original mode, ADC binding and sealed outcome must agree exactly.')
    clusters = aggregate['mode_clusters']
    absent = [index for index, mode in enumerate(modes) if not mode['alternatives']]
    members = [index for cluster in clusters for index in cluster['initial_mode_indices']]
    W.require(sorted(members) == [index for index in range(count) if index not in absent] and
        len(members) == len(set(members)) and sorted(aggregate['unavailable_initial_mode_indices']) == absent and
        complete['unavailable_mode_count'] == len(absent) and
        all(cluster['representative_initial_mode_index'] in cluster['initial_mode_indices'] for cluster in clusters),
        'Distinct native clusters and unavailable modes must partition the complete initial ledger.')
    bindings = {key: base.binding(path) for key, path in paths.items()}
    bindings['adc'] = deepcopy(identity['file_binding'])
    unavailable = [{'initial_mode_index': index, 'reason': 'unknown_native_response'} for index in absent]
    numerical_modes = []
    for cluster in clusters:
        index = cluster['representative_initial_mode_index']
        mode, case = modes[index], cases[index]
        W.require(len(mode['alternatives']) == 1 and case['cells'] == mode['cells'],
                  'A numerical mode must retain one local result and its original cells.')
        alternative = mode['alternatives'][0]
        point = np.asarray(mode['parameters'], dtype=float)
        metric = base._positive_matrix(alternative.get('joint_covariance'), 9)
        eligible = (len(case['cells']) == 2 and case['parameter_order'] == mode['parameter_order'] == base.PARAMETERS and
                    point.shape == (9,) and np.isfinite(point).all() and alternative['parameters'] == mode['parameters'] and
                    alternative.get('parameter_names') == base.PARAMETERS)
        reason = ('unsupported_non_two_site_mode' if len(case['cells']) != 2 else
                  'nonfinite_or_misaligned_full9_point' if not eligible else
                  'full_metric_absent_invalid_or_rank_deficient' if metric is None else None)
        entry = {'mode_id': case['case_id'], 'representative_initial_mode_index': index,
            'initial_mode_indices': deepcopy(cluster['initial_mode_indices']),
            'retained_by_m1_cutoff': cluster['retained'], 'status': 'available' if reason is None else 'unavailable_guidance',
            'source_fit_status': {key: mode.get(key) for key in
                ('status', 'original_status', 'optimization_status', 'stop_reason', 'point_estimate_status')},
            'cells': deepcopy(case['cells']), 'mean': point.tolist() if np.isfinite(point).all() else None,
            'joint_metric': None if metric is None else metric.tolist()}
        if reason:
            entry['reason'] = reason
            unavailable.append({'mode_id': case['case_id'], 'initial_mode_indices': entry['initial_mode_indices'], 'reason': reason})
        else:
            entry['fit'] = {'kind': base.KIND + '_fit', 'case_id': case['case_id'], 'original_trigger_id': tid,
                'mean': point.tolist(), 'joint_metric': metric.tolist(), 'full_parameter_order': base.PARAMETERS,
                'cells': deepcopy(case['cells']), 'covariance_eligibility': {'eligible': True,
                    'metric_source': 'saved_final_joint_covariance_proposal_only'},
                'bindings': deepcopy(bindings), 'source_adc_identity': deepcopy(identity),
                'source_fit_status': deepcopy(entry['source_fit_status']), 'position_frame': 'canonical_native_detector_local_mm'}
        numerical_modes.append(entry)
    missing = aggregate.get('missing_hypotheses') or aggregate.get('initial_fit_state', {}).get('missing_hypotheses')
    if missing:
        unavailable.append({'reason': 'incomplete_measured_hypothesis_support', 'missing_hypotheses': deepcopy(missing)})
    if verify_adc:
        adc_path = base._bound(identity['file_binding'])
        with np.load(adc_path, allow_pickle=False) as windows:
            voltage = np.asarray(windows[str(tid)] * base.digital._LSB_V, dtype='<f8', order='C')
        W.require(voltage.shape == (34, len(base.local.F.SAMPLE_NS)) and np.isfinite(voltage).all() and
            base.storage.sha(voltage.tobytes()) == identity['voltage_window_sha256'],
            'Keep the exact original signed all34 ADC window without interpolation.')
    return {'kind': FIT_KIND, 'status': 'available' if numerical_modes and not unavailable else 'unavailable_guidance',
        'original_trigger_id': tid, 'modes': numerical_modes, 'unavailable_modes': unavailable,
        'source_fit_status': aggregate['status'], 'bindings': bindings, 'source_adc_identity': deepcopy(identity),
        'native_response_identity': deepcopy(plan['native_response_identity']), 'position_frame': 'canonical_native_detector_local_mm',
        'full_parameter_order': base.PARAMETERS,
        'candidate_mode_ledger': {'initial_mode_count': count, 'initial_alternatives': aggregate['initial_alternatives'],
            'mode_outcomes': outcomes, 'mode_clusters': clusters, 'mode_fits': modes, 'plan_cases': cases,
            'mode_coverage_status': aggregate['mode_coverage_status'], 'initial_fit_state': aggregate['initial_fit_state'],
            'unavailable_initial_mode_indices': absent},
        'scope': 'Saved means and positive metrics guide a numerical proposal only. All native clusters, including those outside the M1 residual cutoff, are retained. M1 status, convergence and unknowns are unchanged.'}


def inspect_modes(root, declaration):
    """Control admission: sealed metadata and small matrices, no ADC arrays/SciPy."""
    packet = _packet(root, declaration, verify_adc=False)
    return {key: deepcopy(packet[key]) for key in
        ('status', 'original_trigger_id', 'source_fit_status', 'native_response_identity', 'unavailable_modes')} | {
        'mode_count': len(packet['modes']), 'mode_ids': [mode['mode_id'] for mode in packet['modes']]}


def load_modes(declaration):
    return _packet(W.ROOT, declaration, verify_adc=True)


def _masses(packet, declaration):
    ids = [mode['mode_id'] for mode in packet['modes']]
    if declaration == UNIFORM_MASSES:
        return [1. / len(ids)] * len(ids)
    W.require(type(declaration) is list and len(declaration) == len(ids) and
        [row.get('mode_id') for row in declaration] == ids and all(type(row.get('mass')) in (int, float) and
        math.isfinite(row['mass']) and row['mass'] > 0. for row in declaration) and
        math.isclose(math.fsum(row['mass'] for row in declaration), 1., rel_tol=0., abs_tol=1e-14),
        'Declare a positive normalized proposal mass for every distinct mode in ledger order.')
    total = math.fsum(row['mass'] for row in declaration)
    return [row['mass'] / total for row in declaration]


def build_model(packet, branch, *, config, kernel, incident_keV, source_mm):
    W.require(packet['kind'] == FIT_KIND and packet['status'] == 'available' and not packet['unavailable_modes'],
              'Unavailable native mode guidance is retained; it cannot be replaced by zero or a fabricated covariance.')
    masses = _masses(packet, config.get('mode_masses'))
    continuous_settings = config.get('continuous_proposal_config')
    entries = []
    for mode, mass in zip(packet['modes'], masses, strict=True):
        original = base.proposal_model(mode['fit'], branch, df=config['df'], scale_multiplier=config['scale_multiplier'],
                                       permutation_masses=config['permutation_masses'])
        continuous = original
        if branch == 'escape' and continuous_settings is not None:
            import gegi_atom_aware_continuous_proposal as informed
            continuous = informed.build_model(original, kernel, incident_keV, source_mm,
                base_mass_fraction=continuous_settings['base_mass_fraction'],
                nonlinear_energy=continuous_settings.get('nonlinear_energy'))
        entries.append({'mode_id': mode['mode_id'], 'mass': mass, 'continuous_model': continuous, 'base_model': original})
    return {'kind': KIND, 'branch': branch, 'incident_keV': incident_keV, 'source_mm': list(source_mm),
        'original_trigger_id': packet['original_trigger_id'], 'modes': entries,
        'latent_order': deepcopy(entries[0]['continuous_model']['latent_order']),
        'mode_mass_declaration': deepcopy(config['mode_masses']), 'sampling_design': 'iid_mixture',
        'scope': 'Normalized numerical mode mixture on the same ordered physical latent coordinates. Mode/order labels are sampling auxiliaries, never physical branches or separate event integrals.'}


def continuous_terms(model, values):
    terms = [math.log(mode['mass']) + base.logq(mode['continuous_model'], values) for mode in model['modes']]
    return terms, _logsum(terms)


def atom_distribution(table, model, values, *, physical_mass_fraction):
    terms, log_continuous = continuous_terms(model, values)
    high = max(terms)
    centered = [term - high for term in terms]
    normalizer = _logsum(centered)
    responsibilities = [term - normalizer for term in centered]
    distributions = [atoms.build_distribution(table, mode['base_model'], values,
        physical_mass_fraction=physical_mass_fraction) for mode in model['modes']]
    rows = []
    for index, atom in enumerate(table['atoms']):
        components = [responsibility + distribution['atoms'][index]['logq_atom']
                      for responsibility, distribution in zip(responsibilities, distributions, strict=True)
                      if distribution['atoms'][index]['logq_atom'] is not None]
        log_mass = _logsum(components) if components else -math.inf
        rows.append({**atom, 'q_atom_mass': math.exp(log_mass), 'logq_atom': None if log_mass == -math.inf else log_mass})
    W.require(math.isclose(math.fsum(row['q_atom_mass'] for row in rows), 1., rel_tol=0., abs_tol=1e-12),
              'The full mode-conditioned atom mixture must normalize without dropping atoms.')
    return {'kind': atoms.KIND, 'atoms': rows,
        'diagnostics': {'kind': KIND, 'physical_mass_fraction': physical_mass_fraction,
            'continuous_logq': log_continuous, 'mode_log_responsibilities': responsibilities,
            'mode_ids': [mode['mode_id'] for mode in model['modes']], 'atom_count': len(rows),
            'scope': 'q_atom=sum_m responsibility_m(x)*q_atom_m; total joint q=sum_m pi_m*q_m(x)*q_atom_m(j|x). No Gaussian score multiplies the physical target.'},
        'bindings': {'proposal_sha256': base.storage.sha(base.storage.encoded(model)),
            'physical_atoms_sha256': base.storage.sha(base.storage.encoded(table['atoms']))}}


def log_joint_q(model, values, atom_index, table, *, physical_mass_fraction):
    distribution = atom_distribution(table, model, values, physical_mass_fraction=physical_mass_fraction)
    selected = next(row for row in distribution['atoms'] if row['atom_index'] == atom_index)
    return None if selected['logq_atom'] is None else continuous_terms(model, values)[1] + selected['logq_atom']


def sample_stratum(model, count, seed, *, line_mass):
    W.require(type(count) is int and count > 0 and type(seed) is int and 0 <= seed < 2**64 and
              type(line_mass) in (int, float) and math.isfinite(line_mass) and line_mass > 0.,
              'Declare one original total N and uint64 seed per event/line/branch stratum.')
    rng = np.random.Generator(np.random.PCG64(seed))
    modes = model['modes']; cdf = np.cumsum([mode['mass'] for mode in modes]); rows = []
    for ordinal in range(count):
        index = min(int(np.searchsorted(cdf, rng.random(), side='right')), len(modes) - 1)
        inner = modes[index]['continuous_model']
        order_index = min(int(np.searchsorted(np.cumsum([item['mass'] for item in inner['components']]),
            rng.random(), side='right')), len(inner['components']) - 1)
        component = inner['components'][order_index]
        child = None
        if 'atom_aware_continuous' in inner:
            from gegi_atom_aware_continuous_proposal import sample_component
            value, child = sample_component(component, rng, inner['df'])
        else:
            dimension = len(component['mean'])
            value = np.asarray(component['mean']) + np.linalg.cholesky(component['student_t_scale_matrix']) @ \
                rng.standard_normal(dimension) / math.sqrt(rng.chisquare(inner['df']) / inner['df'])
        onset = float(value[-1]); inside = base.ONSET_SUPPORT_NS[0] <= onset <= base.ONSET_SUPPORT_NS[1]
        row = {'sample_id': f'{model["branch"]}:{model["incident_keV"]:.12g}:{ordinal}', 'sample_index': ordinal,
            'branch': model['branch'], 'incident_keV': model['incident_keV'], 'line_mass': line_mass,
            'r1_mm': value[:3].tolist(), 'r2_mm': value[3:6].tolist(),
            'second_deposit_keV': float(value[6]) if model['branch'] == 'escape' else None,
            'onset_ns': onset, 'onset_relative_to_trigger_ns': onset, 'latent_parameters': value.tolist(),
            'logq_continuous': continuous_terms(model, value)[1], 'sampled_mode_index': index,
            'sampled_mode_id': modes[index]['mode_id'], 'sampled_component_index': order_index,
            'sampling_site_permutation': component['site_permutation'], 'atom_uniform': float(rng.random()),
            'onset_target_prior_density_per_ns': 1. / 60. if inside else 0.,
            'target_support_status': 'onset_inside_geometry_not_evaluated' if inside else 'zero_target_outside_onset_prior',
            'physical_geometry_status': 'not_evaluated', 'native_status': 'not_requested'}
        if child is not None:
            row['sampled_subcomponent_index'] = child
        rows.append(row)
    return {'kind': KIND + '_samples', 'samples': rows,
        'stratum': {'branch': model['branch'], 'incident_keV': model['incident_keV'], 'line_mass': line_mass,
            'source_mm': model['source_mm'], 'declared_samples': count, 'seed': seed, 'rng': 'NumPy PCG64',
            'numpy_version': np.__version__, 'python_version': platform.python_version(), 'sampling_design': 'iid_mixture',
            'mode_count': len(modes), 'mode_masses': [mode['mass'] for mode in modes],
            'denominator': 'One original N for this event/line/branch. Modes and both orders are normalized numerical proposal auxiliaries; no per-mode event sum or additional order factor.'},
        'proposal_sha256': base.storage.sha(base.storage.encoded(model)), 'native_started': False}


def check_config(config):
    W.require(config.get('kind') == KIND and 'mode_masses' in config and
        not any(key in config for key in ('component_counts', 'numerical_shape', 'numerical_shape_request',
            'source_native_shapes', 'source_native_shapes_request')) and
        'saved_direction_component' not in config.get('continuous_proposal_config', {}),
        'Declare the complete multimode iid proposal and explicit mode masses; single-case shapes or allocations cannot be applied to one chosen mode.')


def build_histories(experiment, packet, context, evaluate_sample):
    """Retain one fixed-N line/branch integral and the unchanged physical weight."""
    config = experiment['proposal']; check_config(config)
    histories, strata, models = [], [], {}
    count = experiment['samples_per_stratum']
    for line_index, (line, line_mass) in enumerate(zip(experiment['incident_lines_keV'], experiment['line_masses'], strict=True)):
        for branch in experiment['branches']:
            stratum_ordinal = len(strata); seed = experiment['seeds'][stratum_ordinal]
            stratum_id = f'line-{line_index}:{branch}'
            model = build_model(packet, branch, config=config, kernel=context['kernel'],
                                incident_keV=line, source_mm=experiment['source_mm'])
            models[stratum_id] = model
            draws = sample_stratum(model, count, seed, line_mass=line_mass)
            W.require(len(draws['samples']) == count and
                [row['sample_index'] for row in draws['samples']] == list(range(count)),
                'Keep all original draws under a single event/line/branch denominator.')
            strata.append({**draws['stratum'], 'stratum_id': stratum_id, 'stratum_ordinal': stratum_ordinal,
                'proposal_count': count, 'proposal_sha256': draws['proposal_sha256']})
            for sample in draws['samples']:
                evaluated = evaluate_sample(sample, experiment, context, continuous_model=model)
                physical = evaluated['physical_branch_density']
                inside = sample['onset_target_prior_density_per_ns'] > 0.
                log_known, log_unknown = physical['log_density_per_emitted_photon'], physical['log_unknown_density_upper_bound']
                model_unknown = (log_known is None and physical['density_per_emitted_photon'] is None or
                                 log_unknown is not None or physical['unknown_density_upper_bound'] is None)
                log_atom = evaluated['logq_atom']; shift = None
                if log_atom is not None and inside:
                    shift = -sample['logq_continuous'] - log_atom + math.log(line_mass) + math.log(1. / 60.)
                weight = log_known + shift if log_known is not None and shift is not None else None
                upper = log_unknown + shift if log_unknown is not None and shift is not None else None
                unknown = bool(model_unknown and inside)
                status = ('zero_target_outside_onset_prior' if not inside else 'unknown_physical_density' if unknown else
                          'weighted_known_history' if weight is not None else 'physical_zero')
                energies = evaluated['deposited_energies_keV']
                positive = energies is not None and all(math.isfinite(value) and value > 0. for value in energies)
                potential = weight is not None or unknown
                requestable = bool(inside and positive and potential)
                if inside and potential and not positive and evaluated['atom'] is not None:
                    status = 'unknown_native_point_deposit_support'
                ordinal = len(histories)
                histories.append({**sample, **evaluated,
                    'history_id': f'trigger-{packet["original_trigger_id"]}:{stratum_id}:draw-{sample["sample_index"]}',
                    'stratum_id': stratum_id, 'stratum_ordinal': stratum_ordinal, 'draw_index': sample['sample_index'],
                    'ordinal': ordinal, 'proposal_row_index': ordinal, 'sobol_row_index': None,
                    'source_id': 'predeclared_measured_candidate_source', 'seed': seed, 'status': status,
                    'native_requestable': requestable, 'native_support_status': 'not_evaluated' if requestable else 'not_requested',
                    'physical_model_unknown': bool(model_unknown), 'physical_unknown': unknown,
                    'log_importance_weight_before_draw_average': weight, 'log_importance_weight': weight,
                    'log_unknown_importance_upper_bound_before_draw_average': upper,
                    'weight_rule': 'Original physical atom/line/onset target divided by joint q=sum_m pi_m*q_m_continuous(x)*q_m_atom(j|x). Each mode contains both normalized orders. One original stratum /N is applied only during scoring; no mode prior, chosen-mode denominator, added Jacobian or repeated event integral.'})
    W.require(len(histories) == count * len(strata) and len({row['history_id'] for row in histories}) == len(histories),
              'No original multimode draw, physical zero or unknown may disappear.')
    return histories, strata, models
