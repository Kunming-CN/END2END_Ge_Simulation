"""Build a numerical proposal shape using only sealed saved native nodes.

No worker, physics evaluator, noise generator or ADC scoring operation is used.
The original fit remains the physical/observation identity of the proposal.
"""
from __future__ import annotations

import argparse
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


def predict(parameters, cells, responses):
    return sum(energy*responses(xyz, cell, float(parameters[-1]))
               for (*xyz, energy), cell in zip(np.asarray(parameters[:-1]).reshape(-1, 4), cells, strict=True))


def linearize(parameters, cells, responses):
    """The original spatial stencil, energy linearity and common-onset stencil."""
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
    def catalog(source, expected):
        ready = inputs.read(source/'native-ready.json', expected['native-ready.json'])
        groups = inputs.read(source/'forward-progress.json', expected['forward-progress.json'])['groups']
        inputs.add(source/'native.sqlite', expected['native.sqlite'])
        responses.catalog_source(source, groups, ready['channels'])
    catalog(fit_root, run['artifacts'])
    needed = required_nodes(mean, case['cells'])
    if responses.missing(needed):
        source = root/case['source_prefix_ref']; old_seal = inputs.read(source/'COMPLETE.json', case['source_prefix_sha256'])
        catalog(source, old_seal['artifacts'])
    base = {'kind': KIND, 'case_id': case_id, 'original_trigger_id': fit['original_trigger_id'],
        'parameter_order': fit['parameter_order'], 'original_fit_binding': fit_binding,
        'original_fit_mean': mean.tolist(), 'source_adc_identity': fit['source_adc_identity'],
        'position_frame': 'canonical_native_detector_local_mm',
        'observation_binding': {'ref': observation.relative_to(root).as_posix(), 'sha256': W.sha(observation)},
        'scope': 'Numerical local proposal center/covariance only. The original physical fit, target and sealed scores are unchanged. No new native point, noise, exact-bin score, transport, source location or calibrated confidence is supplied.'}
    missing = responses.missing(needed)
    if missing:
        return {**base, 'status': 'unavailable_missing_saved_nodes', 'missing_nodes': missing,
                'input_bindings': inputs.unchanged(), 'native_started': False}
    responses.load(needed)
    prediction, raw_j = linearize(mean, case['cells'], responses)
    old_times = np.arange(-80., 481., 20.); crop = np.asarray([np.flatnonzero(times == value)[0] for value in old_times])
    adc = inputs.add(root/case['source_adc']['ref'], case['source_adc']['sha256'])
    with np.load(adc, allow_pickle=False) as windows:
        observed_old = windows[str(case['observation_id'])]*digital._LSB_V
    W.require(np.array_equal(observed[:, crop], observed_old), 'The full-context ADC crop differs from the sealed original29 observation.')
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
    raw_r = (prediction-observed)/sigma; whitened_j = raw_j/sigma
    one_r = project_one(prediction-observed, times).ravel()/sigma
    one_j = np.column_stack([(project_one(raw_j.reshape(34, len(times), 9)[:, :, i], times)/sigma).ravel() for i in range(9)])
    prepared_metric = metric.proposal_metric(one_j, one_r, times)
    status = prepared_metric['status']
    if status != 'available':
        return {**base, 'status': status, 'metric_diagnostics': prepared_metric, 'crop_validation': parity,
                'input_bindings': inputs.unchanged(), 'native_started': False}
    covariance = np.asarray(prepared_metric['metric']); shift = np.asarray(prepared_metric['shift']); proposal_mean = mean+shift
    direct_r = project_two(raw_r, times).ravel(); direct_j = project_two(whitened_j, times)
    W.require(math.isclose(float(direct_r@direct_r), prepared_metric['diagnostics']['two_pole_residual_chi2'], abs_tol=1e-6),
              'Direct raw and nested two-pole residual projections differ.')
    full_means_path = inputs.add(full_root/'signal-means.npz', prepared['artifacts']['signal-means.npz'])
    with np.load(full_means_path, allow_pickle=False) as full_means:
        retained = comparison(prefix_plan, score, full_means, observed, times, prediction, whitened_j, mean, proposal_mean, covariance, sigma)
    old_covariance = np.asarray(fit['alternatives'][0]['joint_covariance'])
    return {**base, 'status': status, 'proposal_mean': proposal_mean.tolist(), 'proposal_metric_matrix': covariance.tolist(),
        'linear_gauss_newton_shift': shift.tolist(), 'crop_validation': parity,
        'full_context_diagnostics': {'shape': list(observed.shape), 'sample_times_ns': times.tolist(),
            'pre_signal_samples': len(prepared['measurement_contract']['pre_signal_indices']),
            'metric': prepared_metric, 'direct_two_pole_chi2': float(direct_r@direct_r),
            'linear_shift_predicted_chi2': float(np.linalg.norm(direct_r+direct_j@shift)**2),
            'original_metric_standard_deviation': np.sqrt(np.diag(old_covariance)).tolist(),
            'proposal_metric_standard_deviation': np.sqrt(np.diag(covariance)).tolist(),
            'standard_deviation_ratio_to_old': np.sqrt(np.diag(covariance)/np.diag(old_covariance)).tolist()},
        'retained_history_comparison': retained, 'saved_nodes': responses.receipts,
        'input_bindings': inputs.unchanged(), 'native_started': False, 'noise_drawn': False, 'likelihood_recomputed': False,
        'producer_sha256': {Path(module.__file__).name: W.sha(module.__file__) for module in (pulse, digital, storage, metric)} |
                           {Path(__file__).name: W.sha(__file__)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fit-root', type=Path, required=True); parser.add_argument('--full-context', type=Path, required=True)
    parser.add_argument('--run-complete', type=Path, required=True); parser.add_argument('--case-id', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); output = args.output.resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and not output.exists(), 'Preserve original results; choose a new project-local proposal-shape file.')
    result = build(W.ROOT, args.fit_root, args.full_context, args.run_complete, args.case_id)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as stream:
        stream.write(W.encoded(result)+b'\n')
    print({'output': output.relative_to(W.ROOT).as_posix(), 'status': result['status'], 'native_started': False})


if __name__ == '__main__':
    main()
