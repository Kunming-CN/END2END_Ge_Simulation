"""Measured-fit importance proposals for ordered physical photon histories.

Only measured fit/ADC artifacts are read. Student-t scale matrices are numerical
proposal metrics, not calibrated position/energy confidence. Samples are never
rejected or conditioned on physical/native support. The physical model supplies
the empirical first-scatter atoms after each continuous draw.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path
import platform

import numpy as np

import gegi_digital_readout as digital
import gegi_event_store as storage
import gegi_native_local_fit as local
import scenario_workflow as W

KIND = 'gegi_measured_latent_history_proposal_v1'
DEFAULT_FIT = W.ROOT/'.local/gegi-reconstruction-v1/native-local-fit-dec01'
PARAMETERS = ['x1_mm', 'y1_mm', 'z1_mm', 'energy1_keV',
              'x2_mm', 'y2_mm', 'z2_mm', 'energy2_keV', 'onset_ns']
ONSET_SUPPORT_NS = [-40., 20.]


def binding(path):
    path = Path(path).resolve()
    W.require(path.is_relative_to(W.ROOT), 'Bind existing artifacts inside this project.')
    return {'ref': path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(path)}


def _bound(item):
    path = W.safe_path(W.ROOT, item['ref'])
    W.require(W.sha(path) == item['sha256'], 'Sealed measured-fit or ADC binding changed: '+item['ref'])
    return path


def _positive_matrix(value, dimension):
    matrix = np.asarray(value, dtype=float)
    if (matrix.shape != (dimension, dimension) or not np.isfinite(matrix).all() or
            not np.allclose(matrix, matrix.T, rtol=1e-12, atol=1e-15)):
        return None
    try:
        np.linalg.cholesky(matrix)
    except np.linalg.LinAlgError:
        return None
    return matrix


def load_fit(fit_root=DEFAULT_FIT, *, case_id='trigger4'):
    """Load a sealed unique two-site fit, retaining a candidate's full mode ledger."""
    root = Path(fit_root).resolve(); complete = W.read(root/'COMPLETE.json')
    fit_path = root/'native-local-fits.json.gz'; plan_path = root/'plan.json'; run_path = root/'RUN_COMPLETE.json'
    W.require(complete['fits_sha256'] == W.sha(fit_path) and complete['plan_sha256'] == W.sha(plan_path) and
              complete['native_run_sha256'] == W.sha(run_path), 'Final native fit seal changed.')
    with gzip.open(fit_path, 'rt', encoding='utf-8') as stream:
        fits = json.load(stream)
    W.require(fits['plan_sha256'] == complete['plan_sha256'] and fits['native_run_sha256'] == complete['native_run_sha256'],
              'Fitted parameters differ from the sealed native plan/run.')
    plan = W.read(plan_path); candidate_ledger = {}
    if plan.get('candidate_source') is True:
        W.require(len(fits['fits']) == 1, 'A candidate result must retain one aggregated original observation.')
        aggregated = fits['fits'][0]; modes = fits['mode_fits']; planned = plan['cases']
        tid = plan['original_trigger_id']; count = plan['source_initial_mode_count']
        W.require(type(tid) is int and tid > 0 and complete['status'] == 'all_candidate_initial_modes_processed' and
                  complete['original_trigger_id'] == aggregated['original_trigger_id'] == tid and
                  complete['fit_status'] == aggregated['status'] == 'fitted' and
                  complete['unavailable_mode_count'] == 0 and not aggregated['unavailable_initial_mode_indices'] and
                  aggregated['mode_coverage_status'] == 'all_initial_modes_evaluated' and
                  not aggregated.get('missing_hypotheses') and not aggregated['initial_fit_state'].get('missing_hypotheses') and
                  len(aggregated['alternatives']) == 1,
                  'Candidate proposals require a fully processed fitted observation with one retained alternative; ambiguity and unknown support cannot be bypassed by case ID.')
        W.require(type(count) is int and count > 0 and
                  count == complete['initial_modes'] == aggregated['initial_mode_count'] == len(planned) == len(modes) == len(aggregated['mode_outcomes']) and
                  aggregated['initial_alternatives'] == [mode['initial_alternative'] for mode in modes] and
                  [item['initial_mode_index'] for item in planned] == list(range(count)),
                  'Every initial candidate mode must remain in the sealed plan, results and outcome ledger.')
        identity = aggregated['source_adc_identity']
        for case, mode, outcome in zip(planned, modes, aggregated['mode_outcomes'], strict=True):
            index = case['initial_mode_index']
            W.require(mode['initial_mode_index'] == outcome['initial_mode_index'] == index and
                      case['case_id'] == mode['case_id'] and
                      case['original_trigger_id'] == mode['original_trigger_id'] == tid and
                      case['observation_id'] == mode['observation_id'] == aggregated['observation_id'] == tid and
                      mode['source_adc_identity'] == identity and case['source_adc'] == identity['file_binding'] and
                      case['source_input_binding'] == identity['input_binding'] and
                      case['source_archive_adc_sha256'] == identity['archive_adc_sha256'] and
                      case['source_adc_window_volts_sha256'] == identity['voltage_window_sha256'] and
                      len(mode['alternatives']) == 1 and
                      all(outcome[key] == mode[key] for key in ('status', 'optimization_status', 'stop_reason')) and
                      outcome['objective_chi2'] == mode['alternatives'][0]['objective_chi2'] and
                      outcome['completion_sha256'] == storage.sha(storage.encoded(mode)),
                      'Candidate mode, plan, original ADC identity or sealed outcome ledger differs.')
        clusters = aggregated['mode_clusters']
        members = [index for cluster in clusters for index in cluster['initial_mode_indices']]
        retained = [cluster for cluster in clusters if cluster['retained'] is True]
        W.require(sorted(members) == list(range(count)) and
                  all(cluster['representative_initial_mode_index'] in cluster['initial_mode_indices'] for cluster in clusters) and
                  len(retained) == 1,
                  'Candidate proposals require exactly one retained representative and the complete initial-mode cluster ledger.')
        cluster = retained[0]; representative = modes[cluster['representative_initial_mode_index']]
        case = planned[representative['initial_mode_index']]; alternative = aggregated['alternatives'][0]
        W.require(case['case_id'] == representative['case_id'] == case_id and
                  alternative['merged_initial_mode_indices'] == cluster['initial_mode_indices'] and
                  representative['status'] == 'fitted' and
                  all(alternative.get(key) == value for key, value in representative['alternatives'][0].items() if key != 'weight') and
                  aggregated['parameters'] == representative['parameters'] and
                  representative['parameter_order'] == case['parameter_order'] == PARAMETERS and
                  representative['cells'] == case['cells'] == alternative['cells'],
                  'Select the unique retained candidate representative with its exact parameters, cells and declared case ID.')
        candidate_ledger = {'candidate_mode_ledger': {key: aggregated[key] for key in
            ('initial_mode_count', 'initial_alternatives', 'mode_outcomes', 'mode_clusters',
             'mode_coverage_status', 'unavailable_initial_mode_indices', 'initial_fit_state', 'mode_weight_scope', 'mode_scope')}}
        candidate_ledger['candidate_mode_ledger'].update(mode_fits=modes, plan_cases=planned)
        row = {**aggregated, 'case_id': case_id, 'cells': representative['cells'],
               'parameter_order': representative['parameter_order']}
    else:
        selected = [row for row in fits['fits'] if row['case_id'] == case_id]
        cases = [row for row in plan['cases'] if row['case_id'] == case_id]
        W.require(len(selected) == len(cases) == 1, 'Select one explicit final measured case.')
        row = selected[0]; case = cases[0]
    W.require(row['original_trigger_id'] is not None and len(row['alternatives']) == 1 and
              row['parameter_order'] == PARAMETERS and len(row['cells']) == 2,
              'This entry requires one retained measured two-site mode with the declared full parameter order.')
    alternative = row['alternatives'][0]; mean = np.asarray(row['parameters'], dtype=float)
    W.require(mean.shape == (9,) and np.isfinite(mean).all() and alternative['parameter_names'] == PARAMETERS and
              np.array_equal(mean, alternative['parameters']), 'Final measured parameter identity changed.')
    identity = row['source_adc_identity']; adc_path = _bound(identity['file_binding'])
    W.require(identity['file_binding'] == case['source_adc'], 'Measured fit and source ADC file differ.')
    with np.load(adc_path, allow_pickle=False) as windows:
        voltage = np.asarray(windows[str(case['observation_id'])]*digital._LSB_V, dtype='<f8', order='C')
    W.require(voltage.ndim == 2 and voltage.shape[0] == 34 and np.isfinite(voltage).all() and
              storage.sha(voltage.tobytes()) == identity['voltage_window_sha256'],
              'Measured all34 ADC voltage-window identity changed.')
    raw = alternative.get('joint_covariance'); extra_bindings = {}; metric_source = 'saved_final_joint_covariance'
    if raw is None:
        arrays_path = root/'final-direct-arrays.npz'; run = W.read(run_path)
        W.require(run['artifacts'].get(arrays_path.name) == W.sha(arrays_path), 'Final direct Jacobian seal changed.')
        with np.load(arrays_path, allow_pickle=False) as arrays:
            jacobian = arrays[case_id+'_jacobian']
        W.require(jacobian.ndim == 2 and jacobian.shape[1] == 9 and np.isfinite(jacobian).all(),
                  'Use the saved final nine-parameter direct Jacobian.')
        covariance = local.covariance(jacobian, np.asarray([.25, .25, .25, 10.]*2+[2.]))
        raw = covariance['matrix']; extra_bindings['final_direct_arrays'] = binding(arrays_path)
        metric_source = 'final_direct_JtJ_inverse_proposal_metric_only'
    matrix = _positive_matrix(raw, 9)
    return {'kind': KIND+'_fit', 'case_id': case_id, 'original_trigger_id': row['original_trigger_id'],
            'mean': mean.tolist(), 'full_parameter_order': PARAMETERS,
            'joint_metric': None if matrix is None else matrix.tolist(), 'cells': row['cells'],
            'covariance_eligibility': {'eligible': matrix is not None, 'metric_source': metric_source,
                'reason': 'finite_positive_definite_full_metric' if matrix is not None else 'full_metric_absent_invalid_or_rank_deficient',
                'local_covariance_status': alternative.get('local_covariance_status'),
                'original_covariance_scope': alternative.get('covariance_scope'),
                'uncertainty_calibration_status': row.get('uncertainty_calibration_status'),
                'scope': 'Numerical proposal shape only. No regularization, fabricated covariance, calibrated confidence or global uniqueness claim.'},
            'source_adc_identity': identity, 'source_fit_status': {key: row.get(key) for key in
                ('original_status', 'status', 'current_response_status', 'optimization_status', 'stop_reason')},
            'bindings': {'final_fit': binding(fit_path), 'fit_complete': binding(root/'COMPLETE.json'),
                'native_plan': binding(plan_path), 'native_run': binding(run_path), 'adc': identity['file_binding'], **extra_bindings},
            'position_frame': 'canonical_native_detector_local_mm', **candidate_ledger}


def numerical_shape_for_order(shape, site_permutation):
    """Select a full9 physical-slot shape; the loader owns the two-order contract."""
    if 'order_shapes' not in shape:
        return shape
    return next(row for row in shape['order_shapes'] if row['site_permutation']==list(site_permutation))


def proposal_model(fit, branch, *, df=5., scale_multiplier=1., permutation_masses=(.5, .5), numerical_shape=None):
    W.require(branch in ('absorption', 'escape') and type(df) in (int, float) and math.isfinite(df) and df > 0. and
              type(scale_multiplier) in (int, float) and math.isfinite(scale_multiplier) and scale_multiplier > 0.,
              'Declare absorption/escape and positive finite Student-t degrees of freedom and scale.')
    W.require(len(permutation_masses) == 2 and all(type(v) in (int, float) and math.isfinite(v) and v > 0.
              for v in permutation_masses) and math.isclose(math.fsum(permutation_masses), 1., rel_tol=0., abs_tol=1e-14),
              'Declare two strictly positive permutation masses summing to one; do not infer a factor two.')
    shape = fit if numerical_shape is None else numerical_shape
    components = []
    for order, mass in zip(((0, 1), (1, 0)), permutation_masses, strict=True):
        ordered_shape = numerical_shape_for_order(shape, order)
        covariance = _positive_matrix(ordered_shape['joint_metric'], 9)
        W.require(fit['covariance_eligibility']['eligible'] and covariance is not None,
                  'The measured fit has no eligible full proposal metric; do not manufacture one.')
        mean = np.asarray(ordered_shape['mean'], dtype=float)
        W.require(mean.shape == (9,) and np.isfinite(mean).all(), 'Use a finite full9 numerical proposal center.')
        indices = [4*site+axis for site in order for axis in range(3)]
        if branch == 'escape': indices.append(4*order[1]+3)
        indices.append(8)
        components.append({'site_permutation': list(order), 'mass': float(mass), 'marginal_indices': indices,
            'mean': mean[indices].tolist(),
            'student_t_scale_matrix': (covariance[np.ix_(indices, indices)]*scale_multiplier**2).tolist()})
    result = {'kind': KIND, 'branch': branch, 'df': float(df), 'scale_multiplier': float(scale_multiplier),
            'latent_order': ['r1_x_mm', 'r1_y_mm', 'r1_z_mm', 'r2_x_mm', 'r2_y_mm', 'r2_z_mm']+
                (['second_deposit_keV'] if branch == 'escape' else [])+['onset_ns'],
            'components': components, 'fit': fit,
            'onset_target_prior': {'kind': 'uniform', 'support_ns': ONSET_SUPPORT_NS, 'density_per_ns': 1./60.},
            'proposal_scope': 'Untruncated mixture on ordered latent coordinates. Matrix is a Student-t scale, not its covariance; for df>2 its covariance is df/(df-2) times that matrix. No physical support rejection, accepted-sample normalization or factor-two multiplier.',
            'first_scatter_rule': 'The existing empirical angle-energy conditional atom table supplies E1/intermediate energy after this continuous draw. No free-electron first-energy constraint is substituted.'}
    if numerical_shape is not None:
        result['numerical_shape'] = numerical_shape
    return result


def student_t_logpdf(values, mean, scale, df):
    point = np.asarray(values, dtype=float); center = np.asarray(mean, dtype=float); dimension = len(center)
    W.require(point.shape == center.shape and np.isfinite(point).all(), 'Evaluate finite latent coordinates in their declared units.')
    lower = np.linalg.cholesky(np.asarray(scale, dtype=float)); whitened = np.linalg.solve(lower, point-center)
    return (math.lgamma((df+dimension)/2)-math.lgamma(df/2)-dimension/2*math.log(df*math.pi)
            -float(np.log(np.diag(lower)).sum())-(df+dimension)/2*math.log1p(float(whitened@whitened)/df))


def logq(model, values):
    if 'atom_aware_continuous' in model:
        from gegi_atom_aware_continuous_proposal import log_component_density
        terms = [math.log(component['mass'])+log_component_density(component, values, model['df'])
                 for component in model['components']]
    else:
        terms = [math.log(component['mass'])+student_t_logpdf(values, component['mean'],
                 component['student_t_scale_matrix'], model['df']) for component in model['components']]
    largest = max(terms)
    return largest+math.log(math.fsum(math.exp(term-largest) for term in terms))


def checked_component_counts(component_counts, count, component_count=2):
    W.require(isinstance(component_counts, (list, tuple)) and len(component_counts) == component_count and
              all(type(value) is int and value > 0 for value in component_counts) and sum(component_counts) == count,
              'Declare one positive integer count per mixture component, summing to the original stratum N.')
    return list(component_counts)


def sample_stratum(model, count, seed, *, incident_keV, line_mass, source_mm, component_counts=None):
    """Fixed-N branch/line stratum; retain every draw, including zero-target rows."""
    W.require(type(count) is int and count > 0 and type(seed) is int and 0 <= seed < 2**64 and
              type(incident_keV) in (int, float) and math.isfinite(incident_keV) and incident_keV > 0. and
              type(line_mass) in (int, float) and math.isfinite(line_mass) and line_mass > 0. and
              len(source_mm) == 3 and all(type(v) in (int, float) and math.isfinite(v) for v in source_mm),
              'Declare the original fixed-N stratum, uint64 seed, physical line mass and finite source point.')
    counts = None if component_counts is None else checked_component_counts(component_counts, count, len(model['components']))
    atom_aware = model.get('atom_aware_continuous')
    if atom_aware is not None:
        W.require(atom_aware['incident_keV'] == incident_keV and atom_aware['source_mm'] == list(source_mm),
                  'Use the atom-aware proposal for its exact declared incident line and source.')
        from gegi_atom_aware_continuous_proposal import sample_component
    fixed_indices = None if counts is None else [index for index, draws in enumerate(counts) for _ in range(draws)]
    component_draws = [0]*len(model['components'])
    rng = np.random.Generator(np.random.PCG64(seed)); rows = []; dimension = len(model['latent_order'])
    cumulative = np.cumsum([component['mass'] for component in model['components']])
    for ordinal in range(count):
        index = (min(int(np.searchsorted(cumulative, rng.random(), side='right')), len(cumulative)-1)
                 if fixed_indices is None else fixed_indices[ordinal])
        component = model['components'][index]
        if atom_aware is not None:
            value, subindex = sample_component(component, rng, model['df'])
        else:
            lower = np.linalg.cholesky(component['student_t_scale_matrix'])
            value = np.asarray(component['mean'])+lower@rng.standard_normal(dimension)/math.sqrt(rng.chisquare(model['df'])/model['df'])
        onset = float(value[-1]); inside = ONSET_SUPPORT_NS[0] <= onset <= ONSET_SUPPORT_NS[1]
        rows.append({'sample_id': f'{model["branch"]}:{incident_keV:.12g}:{ordinal}', 'sample_index': ordinal,
            'branch': model['branch'], 'incident_keV': incident_keV, 'line_mass': line_mass,
            'r1_mm': value[:3].tolist(), 'r2_mm': value[3:6].tolist(),
            'second_deposit_keV': float(value[6]) if model['branch'] == 'escape' else None,
            'onset_ns': onset, 'onset_relative_to_trigger_ns': onset, 'latent_parameters': value.tolist(),
            'logq_continuous': logq(model, value), 'sampled_component_index': index,
            'sampling_site_permutation': component['site_permutation'], 'atom_uniform': float(rng.random()),
            'onset_target_prior_density_per_ns': 1./60. if inside else 0.,
            'target_support_status': 'onset_inside_geometry_not_evaluated' if inside else 'zero_target_outside_onset_prior',
            'physical_geometry_status': 'not_evaluated', 'native_status': 'not_requested'})
        if atom_aware is not None:
            rows[-1]['sampled_subcomponent_index'] = subindex
        if counts is not None:
            factor = count*component['mass']/counts[index]
            rows[-1].update(component_draw_index=component_draws[index], allocation_importance_factor=factor,
                            log_allocation_importance_factor=math.log(factor))
            component_draws[index] += 1
    stratum = {'branch': model['branch'], 'incident_keV': incident_keV, 'line_mass': line_mass,
        'source_mm': list(source_mm), 'declared_samples': count, 'seed': seed, 'rng': 'NumPy PCG64',
        'numpy_version': np.__version__, 'python_version': platform.python_version(),
        'denominator': 'Original count for this separate line/branch integral; there is no random branch proposal or hidden q_branch.'}
    if counts is not None:
        stratum.update(sampling_design='fixed_component_counts', component_counts=counts,
                       component_masses=[component['mass'] for component in model['components']])
    return {'kind': KIND+'_samples', 'proposal': model, 'proposal_sha256': storage.sha(storage.encoded(model)),
            'stratum': stratum,
            'samples': rows, 'native_started': False}


def select_physical_atom(table, uniform):
    """Use exactly the empirical conditional masses; preserve duplicate-energy atoms."""
    atoms = table['atoms']; weights = [atom['conditional_atom_mass'] for atom in atoms]
    W.require(type(uniform) in (int, float) and math.isfinite(uniform) and 0. <= uniform < 1. and bool(atoms) and
              all(type(w) in (int, float) and math.isfinite(w) and w >= 0. for w in weights) and
              math.isclose(math.fsum(weights), 1., rel_tol=0., abs_tol=1e-12),
              'Draw from the complete normalized physical conditional atom table, without accepted-atom renormalization.')
    cumulative = 0.
    for atom, mass in zip(atoms, weights, strict=True):
        cumulative += mass
        if uniform < cumulative:
            return {**atom, 'q_atom_mass': mass, 'logq_atom': math.log(mass),
                    'atom_proposal_rule': 'Exact physical conditional atom mass; atomic target/proposal factors cancel only for this same complete table.'}
    raise ValueError('The declared physical atom CDF leaves a numerical tail; keep this unresolved draw rather than resampling.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fit-root', type=Path, default=DEFAULT_FIT); parser.add_argument('--case-id', default='trigger4')
    parser.add_argument('--branch', required=True, choices=('absorption', 'escape'))
    parser.add_argument('--count', required=True, type=int); parser.add_argument('--seed', required=True, type=int)
    parser.add_argument('--incident-kev', required=True, type=float); parser.add_argument('--line-mass', required=True, type=float)
    parser.add_argument('--source-mm', nargs=3, type=float, required=True); parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--df', type=float, default=5.); parser.add_argument('--scale-multiplier', type=float, default=1.)
    parser.add_argument('--component-counts', nargs=2, type=int)
    args = parser.parse_args(); output = args.output.resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and not output.exists(), 'Write one new project-local proposal artifact.')
    fit = load_fit(args.fit_root, case_id=args.case_id)
    model = proposal_model(fit, args.branch, df=args.df, scale_multiplier=args.scale_multiplier)
    result = sample_stratum(model, args.count, args.seed, incident_keV=args.incident_kev,
                           line_mass=args.line_mass, source_mm=args.source_mm, component_counts=args.component_counts)
    result['producer_sha256'] = {Path(__file__).name: W.sha(__file__), Path(local.__file__).name: W.sha(local.__file__)}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as stream:
        stream.write(storage.encoded(result)+b'\n')
    print(json.dumps({'output': binding(output), 'samples': len(result['samples']),
                      'covariance_eligibility': fit['covariance_eligibility'], 'native_started': False}, allow_nan=False))


if __name__ == '__main__':
    main()
