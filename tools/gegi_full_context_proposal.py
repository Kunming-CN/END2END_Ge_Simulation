"""Build a numerical proposal shape using only sealed saved native nodes.

No worker, physics evaluator, noise generator or ADC scoring operation is used.
The original fit remains the physical/observation identity of the proposal.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import gzip
from hashlib import sha256
import math
from pathlib import Path
import sqlite3

import numpy as np

import gegi_conditional_proposal_metric as metric
import gegi_digital_readout as digital
import gegi_event_store as storage
import gegi_pulse_stream as pulse
import scenario_workflow as W

KIND = 'gegi_full_context_local_proposal_shape_v1'
ORDERED_KIND = 'gegi_full_context_flight_proposal_shape_v1'
C_MM_PER_NS = 299.792458
POSITION_STEP_MM = .02
ONSET_STEP_NS = .1


class Inputs:
    def __init__(self, root):
        self.root = Path(root); self.rows = {}

    def add(self, path, expected=None):
        path = W.safe_path(self.root, Path(path).resolve().relative_to(self.root).as_posix())
        stat = path.stat(); digest = W.sha(path)
        W.require(expected is None or digest == expected, 'Saved proposal input changed: '+path.name)
        self.rows[path] = {'ref': path.relative_to(self.root).as_posix(), 'sha256': digest,
                           'bytes': stat.st_size, 'mtime_ns': stat.st_mtime_ns}
        return path

    def read(self, path, expected=None):
        return W.read(self.add(path, expected))

    def unchanged(self):
        for path, row in self.rows.items():
            stat = path.stat()
            W.require(stat.st_size == row['bytes'] and stat.st_mtime_ns == row['mtime_ns'] and W.sha(path) == row['sha256'],
                      'A saved proposal input changed during the read-only calculation: '+row['ref'])
        return list(self.rows.values())


def required_nodes(parameters, cells):
    result = []
    for site, cell in enumerate(cells):
        xyz = np.asarray(parameters[4*site:4*site+3])
        result.append({'site': site, 'role': 'center', 'cell': list(cell), 'position_mm': xyz.tolist()})
        for axis in range(3):
            for sign in (-1, 1):
                point = xyz.copy(); point[axis] += sign*POSITION_STEP_MM
                result.append({'site': site, 'role': f'axis{axis}:{sign:+d}', 'cell': list(cell), 'position_mm': point.tolist()})
    return result


def node_key(cell, xyz):
    return tuple(cell), tuple(float(value) for value in xyz)


class SavedResponses:
    def __init__(self, times):
        self.times = np.asarray(times); self.nodes = {}; self.catalog = {}; self.receipts = []; self.injection_energy = None

    def catalog_source(self, source, groups, channels):
        for group in groups:
            key = node_key(group['cell'], group['position_mm'])
            self.catalog.setdefault(key, (source, group, channels))

    def missing(self, needed):
        return [row for row in needed if node_key(row['cell'], row['position_mm']) not in self.catalog]

    def load(self, needed):
        connections = {}
        try:
            for row in needed:
                key = node_key(row['cell'], row['position_mm']); source, group, channels = self.catalog[key]
                path = source/'native.sqlite'
                if path not in connections:
                    store = object.__new__(storage.Store); store.path = path
                    store.db = sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)
                    connections[path] = store
                event, signals = connections[path].read(group['event_id'], 0, with_signals=True)
                steps = event['input_group']['steps']
                W.require(group['qualified'] is True and digital.terminal_contacts_complete(event) and
                          event['input_event_sha256'] == group['input_sha256'] and len(steps) == 1 and
                          steps[0]['position_mm'] == row['position_mm'] and steps[0]['time_ns'] == 0.,
                          'A saved native node is unavailable or has changed input/terminal identity.')
                energy = steps[0]['energy_keV']
                W.require(energy > 0 and (self.injection_energy is None or energy == self.injection_energy),
                          'Saved native nodes must retain one common injection energy.')
                self.injection_energy = energy
                self.nodes[key] = pulse.prepare_native(signals, channels, terminal_complete=True)
                self.receipts.append({**row, 'source_ref': source.relative_to(W.ROOT).as_posix(),
                    'event_id': group['event_id'], 'group_id': 0, 'input_sha256': group['input_sha256'],
                    'native_injection_energy_keV': energy,
                    'signed_native_waveforms_sha256': storage.sha(storage.encoded(signals))})
        finally:
            for store in connections.values():
                store.close()

    def __call__(self, position, cell, onset):
        key = node_key(cell, position)
        W.require(key in self.nodes, 'Required saved native node is missing; no new point will be computed.')
        times = self.times-float(onset); active = times >= 0.; values = np.zeros((34, len(times)))
        values[:, active] = pulse._sample_pulse(self.nodes[key], times[active])/self.injection_energy
        return values


def _interaction_offsets(parameters, interaction_order):
    order = np.asarray(interaction_order)
    sites = np.asarray(parameters[:-1], dtype=float).reshape(-1, 4)
    W.require(order.shape == (2,) and order.dtype.kind in 'iu' and order.tolist() in ([0, 1], [1, 0])
              and len(sites) == 2, 'Declare one two-site interaction order [0,1] or [1,0].')
    delay = float(np.linalg.norm(sites[1, :3]-sites[0, :3]))/C_MM_PER_NS
    offsets = np.zeros(2)
    offsets[int(order[1])] = delay
    return offsets


def predict(parameters, cells, responses, interaction_order=None):
    if interaction_order is None:
        return sum(energy*responses(xyz, cell, float(parameters[-1]))
                   for (*xyz, energy), cell in zip(np.asarray(parameters[:-1]).reshape(-1, 4), cells, strict=True))
    offsets = _interaction_offsets(parameters, interaction_order)
    return sum(energy*responses(xyz, cell, float(parameters[-1])+float(offset))
               for (*xyz, energy), cell, offset in zip(np.asarray(parameters[:-1]).reshape(-1, 4), cells, offsets, strict=True))


def linearize(parameters, cells, responses, interaction_order=None):
    """Use the original stencils, including position-dependent flight when ordered."""
    if interaction_order is not None:
        point = np.asarray(parameters, dtype=float)
        prediction = predict(point, cells, responses, interaction_order)
        offsets = _interaction_offsets(point, interaction_order)
        columns = []
        for site, ((*xyz, energy), cell) in enumerate(zip(point[:-1].reshape(-1, 4), cells, strict=True)):
            for axis in range(3):
                plus, minus = point.copy(), point.copy()
                plus[4*site+axis] += POSITION_STEP_MM; minus[4*site+axis] -= POSITION_STEP_MM
                columns.append(((predict(plus, cells, responses, interaction_order)-
                                 predict(minus, cells, responses, interaction_order))/(2*POSITION_STEP_MM)).ravel())
            columns.append(responses(xyz, cell, point[-1]+offsets[site]).ravel())
        plus, minus = point.copy(), point.copy()
        plus[-1] += ONSET_STEP_NS; minus[-1] -= ONSET_STEP_NS
        columns.append(((predict(plus, cells, responses, interaction_order)-
                         predict(minus, cells, responses, interaction_order))/(2*ONSET_STEP_NS)).ravel())
        return prediction, np.column_stack(columns)
    point = np.asarray(parameters); prediction = predict(point, cells, responses); columns = []
    for (*xyz, energy), cell in zip(point[:-1].reshape(-1, 4), cells, strict=True):
        xyz = np.asarray(xyz)
        for axis in range(3):
            plus, minus = xyz.copy(), xyz.copy(); plus[axis] += POSITION_STEP_MM; minus[axis] -= POSITION_STEP_MM
            columns.append((energy*(responses(plus, cell, point[-1])-responses(minus, cell, point[-1]))/(2*POSITION_STEP_MM)).ravel())
        columns.append(responses(xyz, cell, point[-1]).ravel())
    plus, minus = point.copy(), point.copy(); plus[-1] += ONSET_STEP_NS; minus[-1] -= ONSET_STEP_NS
    columns.append(((predict(plus, cells, responses)-predict(minus, cells, responses))/(2*ONSET_STEP_NS)).ravel())
    return prediction, np.column_stack(columns)


def project_one(values, times):
    decay = np.exp(-np.asarray(times)/digital._TAU)
    return values-(values@decay/(decay@decay))[:, None]*decay


def project_two(values, times):
    values = np.asarray(values); original_shape = values.shape
    poles = np.exp(-np.asarray(times)[:, None]/np.asarray(metric.window.POLE_TAUS_NS))
    # Column normalization changes only coordinates, not the nuisance span.
    basis, _ = np.linalg.qr(poles/np.linalg.norm(poles, axis=0), mode='reduced')
    channel = values.reshape(34, len(times), -1)
    projected = channel-np.einsum('tk,ckp->ctp', basis, np.einsum('tk,ctp->ckp', basis, channel))
    return projected.reshape(original_shape)


def history_parameters(history):
    """Put a retained ordered history into the original fit's slot convention."""
    order = history['sampling_site_permutation']; result = np.zeros(9)
    for site, xyz, energy in zip(order, (history['r1_mm'], history['r2_mm']), history['deposited_energies_keV'], strict=True):
        result[4*site:4*site+3] = xyz; result[4*site+3] = energy
    result[8] = history['onset_ns']
    return result


def comparison(prefix_plan, score, full_means, observed, times, prediction, jacobian, fit_mean, proposal_mean, covariance, sigma):
    rows = {}
    for ordinal in (123, 124):
        history = prefix_plan['histories'][ordinal]; point = history_parameters(history); saved = score['rows'][ordinal]
        W.require(history['ordinal'] == saved['ordinal'] == ordinal and history['history_id'] == saved['history_id'],
                  'Retained comparison history identity changed.')
        actual = project_two((full_means[str(ordinal)]-observed)/sigma, times)
        linear = project_two(((prediction-observed)/sigma).ravel()+jacobian@(point-fit_mean), times)
        displacement = point-proposal_mean
        rows[ordinal] = {'ordinal': ordinal, 'parameters_in_fit_slot_order': point.tolist(),
            'saved_adc_log_likelihood': saved['response']['log_probability'],
            'saved_full_mean_two_pole_chi2': float(actual.ravel()@actual.ravel()),
            'linearized_full_mean_two_pole_chi2': float(linear.ravel()@linear.ravel()),
            'new_gaussian_proposal_mahalanobis_squared': float(displacement@np.linalg.solve(covariance, displacement)),
            'full_mean_sha256': storage.sha(np.asarray(full_means[str(ordinal)], dtype='<f8', order='C'))}
    first, second = rows[124], rows[123]
    return {'rows': [rows[ordinal] for ordinal in (123, 124)],
        'delta_124_minus_123': {'saved_adc_log_likelihood': first['saved_adc_log_likelihood']-second['saved_adc_log_likelihood'],
            'saved_full_mean_gaussian_log_likelihood': -.5*(first['saved_full_mean_two_pole_chi2']-second['saved_full_mean_two_pole_chi2']),
            'linearized_full_mean_gaussian_log_likelihood': -.5*(first['linearized_full_mean_two_pole_chi2']-second['linearized_full_mean_two_pole_chi2']),
            'new_gaussian_log_proposal_density': -.5*(first['new_gaussian_proposal_mahalanobis_squared']-second['new_gaussian_proposal_mahalanobis_squared'])},
        'scope': 'Read-only comparison of two retained histories. Gaussian residuals are proposal diagnostics, not recomputed exact-bin ADC scores. The local common-onset model omits the history-specific photon-flight offsets; the saved full means retain them.'}


def _catalog(inputs, responses, source, expected, *, qualified_only=False):
    ready = inputs.read(source/'native-ready.json', expected['native-ready.json'])
    groups = inputs.read(source/'forward-progress.json', expected['forward-progress.json'])['groups']
    inputs.add(source/'native.sqlite', expected['native.sqlite'])
    responses.catalog_source(source, [row for row in groups if row['qualified'] is True] if qualified_only else groups,
                             ready['channels'])
    return ready


def _crop_validation(inputs, plan, case, observed, times, old_arrays, prediction, raw_j):
    """Retain the original common-onset sealed-array identity once per build."""
    old_times = np.arange(-80., 481., 20.); crop = []
    for value in old_times:
        matches = np.flatnonzero(times == value)
        W.require(len(matches) == 1, 'Every original29 time must occur exactly once in the full context.')
        crop.append(int(matches[0]))
    crop = np.asarray(crop)
    adc = inputs.add(inputs.root/case['source_adc']['ref'], case['source_adc']['sha256'])
    with np.load(adc, allow_pickle=False) as windows:
        observed_old = windows[str(case['observation_id'])]*digital._LSB_V
    W.require(np.array_equal(observed[:, crop], observed_old), 'The full-context ADC crop differs from the sealed original29 observation.')
    old_prediction, old_r, old_j = old_arrays
    sigma = plan['noise_model']['sigma_V']; crop_prediction = prediction[:, crop]
    crop_j = raw_j.reshape(34, len(times), 9)[:, crop, :]
    reconstructed_r = (project_one(crop_prediction-observed_old, old_times)/sigma).ravel()
    reconstructed_j = np.column_stack([(project_one(crop_j[:, :, i], old_times)/sigma).ravel() for i in range(9)])
    parity = {'samples': len(crop), 'prediction_exact': bool(np.array_equal(crop_prediction, old_prediction)),
        'prediction_max_abs_error_V': float(np.max(np.abs(crop_prediction-old_prediction))),
        'residual_max_abs_error': float(np.max(np.abs(reconstructed_r-old_r))),
        'jacobian_max_abs_error': float(np.max(np.abs(reconstructed_j-old_j))),
        'position_step_mm': POSITION_STEP_MM, 'onset_step_ns': ONSET_STEP_NS, 'sigma_V': sigma}
    W.require(np.allclose(crop_prediction, old_prediction, rtol=1e-12, atol=1e-14) and
              np.allclose(reconstructed_r, old_r, rtol=1e-11, atol=1e-9) and np.allclose(reconstructed_j, old_j, rtol=1e-11, atol=1e-8),
              'Reconstructed original29 prediction/J/residual do not reproduce the sealed arrays.')
    return parity


def _shape_from_linearization(base, plan, observed, times, old_covariance, pre_samples, mean, prediction, raw_j):
    """Reuse the existing nuisance projection and full9 numerical metric."""
    sigma = plan['noise_model']['sigma_V']
    raw_r = (prediction-observed)/sigma; whitened_j = raw_j/sigma
    one_r = project_one(prediction-observed, times).ravel()/sigma
    one_j = np.column_stack([(project_one(raw_j.reshape(34, len(times), 9)[:, :, i], times)/sigma).ravel() for i in range(9)])
    prepared_metric = metric.proposal_metric(one_j, one_r, times)
    status = prepared_metric['status']
    if status != 'available':
        return {**base, 'status': status, 'metric_diagnostics': prepared_metric}, None
    covariance = np.asarray(prepared_metric['metric']); shift = np.asarray(prepared_metric['shift']); proposal_mean = mean+shift
    direct_r = project_two(raw_r, times).ravel(); direct_j = project_two(whitened_j, times)
    W.require(math.isclose(float(direct_r@direct_r), prepared_metric['diagnostics']['two_pole_residual_chi2'], abs_tol=1e-6),
              'Direct raw and nested two-pole residual projections differ.')
    old_covariance = np.asarray(old_covariance)
    shape = {**base, 'status': status, 'proposal_mean': proposal_mean.tolist(), 'proposal_metric_matrix': covariance.tolist(),
        'linear_gauss_newton_shift': shift.tolist(),
        'full_context_diagnostics': {'shape': list(observed.shape), 'sample_times_ns': times.tolist(),
            'pre_signal_samples': pre_samples,
            'metric': prepared_metric, 'direct_two_pole_chi2': float(direct_r@direct_r),
            'linear_shift_predicted_chi2': float(np.linalg.norm(direct_r+direct_j@shift)**2),
            'original_metric_standard_deviation': np.sqrt(np.diag(old_covariance)).tolist(),
            'proposal_metric_standard_deviation': np.sqrt(np.diag(covariance)).tolist(),
            'standard_deviation_ratio_to_old': np.sqrt(np.diag(covariance)/np.diag(old_covariance)).tolist()},
        'noise_drawn': False, 'likelihood_recomputed': False,
        'producer_sha256': {Path(module.__file__).name: W.sha(module.__file__) for module in (pulse, digital, storage, metric)} |
                           {Path(__file__).name: W.sha(__file__)}}
    return shape, (prediction, whitened_j, mean, proposal_mean, covariance, sigma)


def _numerical_shape(inputs, base, plan, case, responses, observed, times, old_arrays, old_covariance, pre_samples):
    """Keep the original shared-onset research route and its saved-array identity."""
    mean = np.asarray(base['original_fit_mean']); needed = required_nodes(mean, case['cells'])
    missing = responses.missing(needed)
    if missing:
        return {**base, 'status': 'unavailable_missing_saved_nodes', 'missing_nodes': missing}, None
    responses.load(needed)
    prediction, raw_j = linearize(mean, case['cells'], responses)
    parity = _crop_validation(inputs, plan, case, observed, times, old_arrays, prediction, raw_j)
    shape, numerical = _shape_from_linearization(base, plan, observed, times, old_covariance, pre_samples,
                                                mean, prediction, raw_j)
    shape['crop_validation'] = parity
    if numerical is not None:
        shape['saved_nodes'] = responses.receipts
    return shape, numerical


def _ordered_numerical_shapes(inputs, base, plan, case, responses, observed, times, old_arrays, old_covariance, pre_samples):
    """Build both finite-flight shapes from the same sealed native node set."""
    orders = ([0, 1], [1, 0])
    mean = np.asarray(base['original_fit_mean']); needed = required_nodes(mean, case['cells'])
    missing = responses.missing(needed)
    if missing:
        return {**base, 'status': 'unavailable_missing_saved_nodes', 'missing_nodes': missing,
                'order_shapes': [dict(site_permutation=order, status='unavailable_missing_saved_nodes') for order in orders]}
    responses.load(needed)
    common_prediction, common_j = linearize(mean, case['cells'], responses)
    parity = _crop_validation(inputs, plan, case, observed, times, old_arrays, common_prediction, common_j)
    shapes, producers = [], {}
    for order in orders:
        offsets = _interaction_offsets(mean, order)
        order_base = dict(site_permutation=order, onset_reference='first_interaction',
                          linearization_mean=mean.tolist(),
                          linearization_flight_delay_ns=float(max(offsets)),
                          linearization_offsets_ns_by_site=offsets.tolist())
        prediction, raw_j = linearize(mean, case['cells'], responses, interaction_order=order)
        shape, _ = _shape_from_linearization(order_base, plan, observed, times, old_covariance, pre_samples,
                                             mean, prediction, raw_j)
        producers.update(shape.pop('producer_sha256', {}))
        shape.pop('noise_drawn', None); shape.pop('likelihood_recomputed', None)
        shapes.append(shape)
    statuses = [shape['status'] for shape in shapes]
    status = 'available' if all(value == 'available' for value in statuses) else (
        statuses[0] if len(set(statuses)) == 1 else 'unavailable_order_shapes')
    return {**base, 'status': status, 'order_shapes': shapes, 'crop_validation': parity,
            'saved_nodes': responses.receipts, 'producer_sha256': producers,
            'noise_drawn': False, 'likelihood_recomputed': False}


def build(root, fit_root, full_root, run_complete, case_id):
    root, fit_root, full_root, run_complete = map(lambda path: Path(path).resolve(), (root, fit_root, full_root, run_complete))
    inputs = Inputs(root); seal = inputs.read(fit_root/'COMPLETE.json')
    plan = inputs.read(fit_root/'plan.json', seal['plan_sha256'])
    run = inputs.read(fit_root/'RUN_COMPLETE.json', seal['native_run_sha256'])
    fit_path = inputs.add(fit_root/'native-local-fits.json.gz', seal['fits_sha256'])
    with gzip.open(fit_path, 'rt', encoding='utf-8') as stream:
        import json
        payload = json.load(stream)
    case = next(row for row in plan['cases'] if row['case_id'] == case_id)
    fit = next(row for row in payload['fits'] if row['case_id'] == case_id)
    saved_case = next(row for row in run['cases'] if row['case_id'] == case_id)
    mean = np.asarray(fit['parameters'])
    W.require(payload['plan_sha256'] == seal['plan_sha256'] and payload['native_run_sha256'] == seal['native_run_sha256'] and
              np.array_equal(mean, saved_case['parameters']) and len(mean) == 9 and len(case['cells']) == 2,
              'Use one sealed final two-site full-nine fit without changing its parameters.')
    W.require(plan['native_response_identity']['diffusion'] is False and plan['native_response_identity']['self_repulsion'] is False,
              'Linear energy reuse requires the declared native model without diffusion or self-repulsion.')
    for module in (pulse, digital):
        W.require(W.sha(module.__file__) == plan['source_sha256'][Path(module.__file__).name], 'The saved pulse/electronics response implementation changed.')
    arrays_path = inputs.add(fit_root/'final-direct-arrays.npz', run['artifacts']['final-direct-arrays.npz'])
    with np.load(arrays_path, allow_pickle=False) as arrays:
        old_prediction = arrays[case_id+'_prediction_V'].copy(); old_r = arrays[case_id+'_residual'].copy(); old_j = arrays[case_id+'_jacobian'].copy()
    complete = inputs.read(run_complete)
    source_bindings = {item['ref']: item for item in complete['bindings'].values()}
    score_path = full_root/'score.json'; binding = source_bindings[score_path.relative_to(root).as_posix()]
    score = inputs.read(score_path, binding['sha256'])
    prepared = inputs.read(full_root/'prepared.json', score['bindings']['prepared_sha256'])
    observation = inputs.add(full_root/'observed-context.npz', prepared['artifacts']['observed-context.npz'])
    prefix_plan_ref = prepared['prefix_ref']+'/plan.json'
    prefix_binding = next(row for row in prepared['input_bindings'] if row['ref'] == prefix_plan_ref)
    prefix_plan = inputs.read(root/prefix_plan_ref, prefix_binding['sha256'])
    fit_binding = {'ref': fit_path.relative_to(root).as_posix(), 'sha256': W.sha(fit_path)}
    W.require(prefix_plan['fit']['bindings']['final_fit'] == fit_binding and prepared['original_trigger_id'] == fit['original_trigger_id'] and
              prefix_plan['fit']['source_adc_identity'] == fit['source_adc_identity'], 'Full context and native fit belong to different observations.')
    with np.load(observation, allow_pickle=False) as saved:
        codes = saved['codes'].copy(); times = saved['times_ns'].copy()
    W.require(times.tolist() == prepared['sample_time_from_trigger_ns'] and list(codes.shape) == prepared['measurement_contract']['full_shape'] and
              codes.shape[0] == 34, 'Keep the exact all34 full-context observation and time grid.')
    observed = codes*digital._LSB_V
    responses = SavedResponses(times)
    _catalog(inputs, responses, fit_root, run['artifacts'])
    needed = required_nodes(mean, case['cells'])
    if responses.missing(needed):
        source = root/case['source_prefix_ref']; old_seal = inputs.read(source/'COMPLETE.json', case['source_prefix_sha256'])
        _catalog(inputs, responses, source, old_seal['artifacts'])
    base = {'kind': KIND, 'case_id': case_id, 'original_trigger_id': fit['original_trigger_id'],
        'parameter_order': fit['parameter_order'], 'original_fit_binding': fit_binding,
        'original_fit_mean': mean.tolist(), 'source_adc_identity': fit['source_adc_identity'],
        'position_frame': 'canonical_native_detector_local_mm',
        'observation_binding': {'ref': observation.relative_to(root).as_posix(), 'sha256': W.sha(observation)},
        'scope': 'Numerical local proposal center/covariance only. The original physical fit, target and sealed scores are unchanged. No new native point, noise, exact-bin score, transport, source location or calibrated confidence is supplied.'}
    shape, numerical = _numerical_shape(inputs, base, plan, case, responses, observed, times,
        (old_prediction, old_r, old_j), fit['alternatives'][0]['joint_covariance'],
        len(prepared['measurement_contract']['pre_signal_indices']))
    if numerical is not None:
        full_means_path = inputs.add(full_root/'signal-means.npz', prepared['artifacts']['signal-means.npz'])
        with np.load(full_means_path, allow_pickle=False) as full_means:
            shape['retained_history_comparison'] = comparison(prefix_plan, score, full_means, observed, times, *numerical)
    return {**shape, 'input_bindings': inputs.unchanged(), 'native_started': False}


def _candidate_context(inputs, fit, archive):
    import gegi_candidate_storage as candidates

    identity = fit['source_adc_identity']; binding = identity['input_binding']['candidate_archive']
    archive = inputs.add(archive, binding['sha256'])
    W.require(archive.relative_to(inputs.root).as_posix() == binding['ref'],
              'Use the candidate archive bound to the declared native fit.')
    document_binding = identity['input_binding']['candidate_observation']
    observation = inputs.read(inputs.root/document_binding['ref'], document_binding['sha256'])
    tid = fit['original_trigger_id']
    with closing(candidates._open_readonly(archive)) as db:
        row = db.execute('SELECT adc_sha256,record_sha256 FROM triggers WHERE trigger_id=?', (tid,)).fetchone()
    W.require(row is not None and tuple(row) == (identity['archive_adc_sha256'], observation['archive_record_sha256']) and
              observation['original_trigger_id'] == tid and observation['archive_adc_sha256'] == identity['archive_adc_sha256'] and
              observation['adc_window_volts_sha256'] == identity['voltage_window_sha256'],
              'The original candidate ID, archive ADC or scalar/context record differs from the sealed fit.')
    record = candidates.load_candidate(archive, tid)
    W.require(record['trigger_id'] == tid and record['decision'] == 'candidate' and
              record['trigger_time_ns'] == observation['trigger_time_ns'],
              'Use the original retained candidate and its exact trigger clock.')
    context = record['context']; codes = np.asarray(context['adc_codes'])
    times = (np.arange(context['first_sample_index'], context['stop_sample_index'])*context['sample_period_ns']+
             context['adc_phase_ns']-record['trigger_time_ns'])
    metric.window._validate_window(codes, times)
    pre = np.flatnonzero(times < -40.)
    W.require(len(pre) >= 2 and not np.any((codes[:, pre] == digital._ADC_MIN) | (codes[:, pre] == digital._ADC_MAX)),
              'Keep at least two original nonrail pre-signal frames in the full context.')
    return codes*digital._LSB_V, times, len(pre), {'ref': binding['ref'], 'sha256': binding['sha256']}


def build_candidate(root, fit_root, archive, case_id):
    """Build two ordered finite-flight proposal shapes from one sealed M1 fit."""
    import gegi_candidate_latent_prepare as declared
    import gegi_candidate_storage as candidates

    root, fit_root, archive = map(lambda path: Path(path).resolve(), (root, fit_root, archive))
    inputs = Inputs(root); seal = inputs.read(fit_root/'COMPLETE.json')
    plan = inputs.read(fit_root/'plan.json', seal['plan_sha256'])
    W.require(plan.get('candidate_source') is True, 'The candidate route requires a sealed M1 candidate fit.')
    fit = declared.load_declared_fit({'original_trigger_id': plan['original_trigger_id'],
        'measured_fit': {'complete': {'ref': (fit_root/'COMPLETE.json').relative_to(root).as_posix(),
                                    'sha256': W.sha(fit_root/'COMPLETE.json')}, 'case_id': case_id}})
    for item in declared.flat_bindings(fit['bindings']):
        inputs.add(root/item['ref'], item['sha256'])
    run = inputs.read(fit_root/'RUN_COMPLETE.json', seal['native_run_sha256'])
    case = next(row for row in plan['cases'] if row['case_id'] == case_id)
    saved_case = next(row for row in run['cases'] if row['case_id'] == case_id)
    W.require(np.array_equal(fit['mean'], saved_case['parameters']) and
              plan['native_response_identity']['diffusion'] is False and
              plan['native_response_identity']['self_repulsion'] is False,
              'Keep the sealed final two-site parameters and declared linear native model.')
    for module in (pulse, digital):
        W.require(W.sha(module.__file__) == plan['source_sha256'][Path(module.__file__).name],
                  'The saved pulse/electronics response implementation changed.')
    observed, times, pre_samples, observation_binding = _candidate_context(inputs, fit, archive)
    base = {'kind': ORDERED_KIND, 'case_id': case_id, 'original_trigger_id': fit['original_trigger_id'],
        'parameter_order': fit['full_parameter_order'], 'original_fit_binding': fit['bindings']['final_fit'],
        'original_fit_mean': fit['mean'], 'source_adc_identity': fit['source_adc_identity'],
        'position_frame': fit['position_frame'], 'observation_binding': observation_binding,
        'candidate_mode_ledger': fit['candidate_mode_ledger'],
        'original_fit_onset_reference': 'common_site_onset', 'proposal_onset_reference': 'first_interaction',
        'interaction_timing': {'kind': 'ordered_photon_flight_v1', 'speed_mm_per_ns': C_MM_PER_NS,
            'onset_reference': 'first_interaction_relative_to_trigger_ns',
            'delay_rule': 'norm(r_second-r_first)/speed_mm_per_ns'},
        'scope': 'Order-specific full9 numerical proposal mean/metric from the original full ADC context and sealed native nodes only. Parameters retain the physical site slots; proposal onset is the first interaction, with distance/c delay at the second site and delay variation in position derivatives. The original common-onset physical fit, all initial modes and ADC are unchanged. No native point, sample, score, noise, truth, source location or calibrated confidence is supplied.'}
    if not fit['covariance_eligibility']['eligible']:
        return {**base, 'status': 'unavailable_original_fit_metric',
                'order_shapes': [dict(site_permutation=order, status='unavailable_original_fit_metric') for order in ([0, 1], [1, 0])],
                'input_bindings': inputs.unchanged(), 'native_started': False}
    arrays_path = inputs.add(fit_root/'final-direct-arrays.npz', run['artifacts']['final-direct-arrays.npz'])
    with np.load(arrays_path, allow_pickle=False) as arrays:
        old_arrays = tuple(arrays[case_id+suffix].copy() for suffix in ('_prediction_V', '_residual', '_jacobian'))
    responses = SavedResponses(times)
    ready = _catalog(inputs, responses, fit_root, run['artifacts'], qualified_only=True)
    physics = plan['native_response_identity']
    W.require(ready['new_field_solve'] is False and [row['id'] for row in ready['channels']] == list(digital.CONTACT_IDS) and
              ready['field_cache_sha256'] == physics['field_cache_sha256'] and
              ready['fields']['drift_precision_bits'] == physics['drift_precision_bits'] and
              all(ready['source_code_sha256'].get(name) == digest for name, digest in physics['source_sha256'].items()),
              'The sealed native store differs from the original fit response identity.')
    shape = _ordered_numerical_shapes(inputs, base, plan, case, responses, observed, times, old_arrays,
                                      fit['joint_metric'], pre_samples)
    shape['retained_history_comparison'] = None
    shape['producer_sha256'] = shape.get('producer_sha256', {}) | {
        Path(module.__file__).name: W.sha(module.__file__) for module in
        (declared, declared.proposal, declared.proposal.local, candidates, candidates.stream, metric.window, W)}
    return {**shape, 'input_bindings': inputs.unchanged(), 'native_started': False, 'noise_drawn': False,
            'likelihood_recomputed': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fit-root', type=Path, required=True); parser.add_argument('--full-context', type=Path)
    parser.add_argument('--run-complete', type=Path); parser.add_argument('--case-id', required=True)
    parser.add_argument('--archive', type=Path, help='Original candidate archive for a declared sealed M1 fit; no old score is required.')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); output = args.output.resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and not output.exists(), 'Preserve original results; choose a new project-local proposal-shape file.')
    W.require((args.archive is not None and args.full_context is None and args.run_complete is None) or
              (args.archive is None and args.full_context is not None and args.run_complete is not None),
              'Use --archive for a sealed candidate, or retain both --full-context and --run-complete for the original route.')
    result = (build_candidate(W.ROOT, args.fit_root, args.archive, args.case_id) if args.archive is not None else
              build(W.ROOT, args.fit_root, args.full_context, args.run_complete, args.case_id))
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as stream:
        stream.write(W.encoded(result)+b'\n')
    print({'output': output.relative_to(W.ROOT).as_posix(), 'status': result['status'], 'native_started': False})


if __name__ == '__main__':
    main()
