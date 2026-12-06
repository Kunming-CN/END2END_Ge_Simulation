"""Measured center-template starts for subsequent exact native reconstruction.

Center X/Y coordinates are fixed only while producing starts. Every legal
measured matching and every distinct center-fit basin is retained for the native
XYZ/energy/onset solve; no center residual establishes a fitted interaction.
"""
from __future__ import annotations

import json
from itertools import product
from pathlib import Path
import time

import numpy as np

import gegi_candidate_blind_fit as candidate
import gegi_joint_calibration as calibration
import scenario_workflow as W

KIND = 'gegi_measured_center_native_seed_v1'
CONFIG = {'depth_starts_mm': [-4., 0., 4.], 'onset_starts_ns': [-15., 5.],
          'max_nfev': 120, 'ftol': 1e-8, 'xtol': 1e-8, 'gtol': 1e-8,
          'duplicate_scaled_distance': 1e-3}


def fit_observation(volts, collectors, templates):
    """Fit Z/E/onset at center XY, retaining all matching/start outcomes."""
    from scipy.optimize import least_squares

    joint, blind = candidate.joint, candidate.blind
    joint._check_adc(volts)
    hypotheses = blind.measured_hypotheses(collectors)
    emax = max(50., sum(row['slow_energy_keV'] for row in collectors) * 1.5)
    alternatives, outcomes, missing = [], [], []
    for hypothesis_index, (cells, energies) in enumerate(hypotheses):
        if any(cell not in templates for cell in cells):
            missing.append([list(cell) for cell in cells])
            continue
        n = len(cells)
        models = [joint._interpolators([templates[cell]], slice(None), (False,))[0][0]
                  for cell in cells]
        lower = np.asarray([v for _ in cells for v in (-5., .01)] + [-40.])
        upper = np.asarray([v for _ in cells for v in (5., emax)] + [20.])
        scales = np.asarray([v for _ in cells for v in (5., max(20., emax / 3.))] + [20.])

        def residual(point):
            analog = sum(energy * model([z])[0] for (z, energy), model in
                         zip(point[:-1].reshape(n, 2), models, strict=True))
            predicted = joint.shifted_samples(analog, point[-1])
            return (blind._project_tail(predicted - volts) / blind.SIGMA_V).ravel()

        modes = []
        for zs, onset in product(product(CONFIG['depth_starts_mm'], repeat=n), CONFIG['onset_starts_ns']):
            start = np.asarray([v for z, energy in zip(zs, energies, strict=True)
                                for v in (z, float(energy))] + [onset])
            start_index = len(outcomes)
            if np.any(start <= lower) or np.any(start >= upper):
                outcomes.append({'hypothesis_index': hypothesis_index, 'start_index': start_index,
                    'cells': [list(cell) for cell in cells], 'initial_parameters': start.tolist(),
                    'status': 'unavailable_initial_energy_outside_declared_bounds'})
                continue
            result = least_squares(residual, start, bounds=(lower, upper), x_scale=scales,
                max_nfev=CONFIG['max_nfev'], ftol=CONFIG['ftol'], xtol=CONFIG['xtol'], gtol=CONFIG['gtol'])
            row = {'hypothesis_index': hypothesis_index, 'start_index': start_index,
                'cells': [list(cell) for cell in cells], 'initial_parameters': start.tolist(),
                'parameters': result.x.tolist(), 'center_objective_chi2': float(result.fun @ result.fun),
                'optimizer_success': bool(result.success), 'optimizer_message': str(result.message),
                'nfev': int(result.nfev), 'status': 'center_guidance_only'}
            outcomes.append(row)
            duplicate = next((mode for mode in modes if np.linalg.norm(
                (result.x - mode['point']) / scales) < CONFIG['duplicate_scaled_distance']), None)
            if duplicate is not None:
                duplicate['start_indices'].append(start_index)
                if row['center_objective_chi2'] < duplicate['row']['center_objective_chi2']:
                    duplicate.update(point=result.x.copy(), row=row)
            else:
                modes.append({'point': result.x.copy(), 'row': row, 'start_indices': [start_index]})
        for mode in modes:
            sites = mode['point'][:-1].reshape(n, 2)
            positions = [[*templates[cell].origin_mm, float(site[0])]
                         for cell, site in zip(cells, sites, strict=True)]
            physical = [v for xyz, site in zip(positions, sites, strict=True)
                        for v in (*xyz, float(site[1]))] + [float(mode['point'][-1])]
            names = [f'{axis}{i + 1}_{unit}' for i in range(n) for axis, unit in
                     (('x', 'mm'), ('y', 'mm'), ('z', 'mm'), ('energy', 'keV'))] + ['onset_ns']
            alternatives.append({'cells': [list(cell) for cell in cells], 'positions_mm': positions,
                'energies_keV': sites[:, 1].tolist(), 'onset_relative_to_trigger_ns': physical[-1],
                'parameters': physical, 'parameter_names': names, 'physical_parameter_names': names,
                'hypothesis_index': hypothesis_index, 'center_start_indices': mode['start_indices'],
                'objective_chi2': mode['row']['center_objective_chi2'],
                'optimizer_success': mode['row']['optimizer_success'], 'model_compatible': None,
                'joint_covariance': None, 'position_covariance_mm2': None,
                'local_covariance_status': 'unavailable_initialization_only',
                'covariance_scope': 'Center XY is fixed guidance, not a reconstructed position or uncertainty.',
                'initialization_status': 'requires_exact_native_refinement'})
    covered = {row['hypothesis_index'] for row in alternatives}
    unseeded = [index for index in range(len(hypotheses)) if index not in covered]
    missing = [[list(cell) for cell in hypotheses[index][0]] for index in unseeded]
    return {'kind': KIND, 'status': 'native_initialization_only' if alternatives else 'unknown_no_center_initialization',
        'alternatives': alternatives, 'missing_hypotheses': missing,
        'unseeded_hypothesis_indices': unseeded, 'evaluated_hypotheses': len(hypotheses),
        'center_start_outcomes': outcomes, 'config': CONFIG,
        'hypothesis_scope': 'Every legal measured single/two-site matching; no center-chi2 cutoff across matchings or basins.',
        'scope': 'Center XY and interpolated center-depth waveforms generate starts only. Exact native response must assess free XYZ, energies and common onset.'}


def run(run_path, trigger_id, center_path, direct_path, output):
    """Save an explicitly identified initializer in the normal candidate layout."""
    started = time.perf_counter()
    run_path, center_path, direct_path, output = (Path(path).resolve() for path in
                                                (run_path, center_path, direct_path, output))
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local',
              'Use a project-local center-initialization directory.')
    output.mkdir(parents=True, exist_ok=True)
    path = output / f'trigger-{trigger_id}-blind-fit.json.gz'
    W.require(not path.exists(), 'Preserve the existing candidate initialization.')
    inputs = {'acquisition': run_path / 'candidate-acquisition.json',
              'candidate_archive': run_path / candidate.storage.ARCHIVE_NAME,
              'center_calibration': center_path, 'direct_grid': direct_path}
    input_sha = {key: W.sha(value) for key, value in inputs.items()}
    manifest, templates, content_sha, archive_sha = calibration.load(center_path)
    with np.load(direct_path, allow_pickle=False) as archive:
        declared_direct = json.loads(archive['manifest_utf8'].tobytes())
    W.require(declared_direct.get('kind') == 'gegi_direct_position_calibration_v1' and
        declared_direct['native_response_identity'] == manifest['native_response_identity'] and
        declared_direct['identity'] == manifest['identity'] and
        declared_direct['center_calibration'] == {'content_sha256': content_sha, 'archive_sha256': archive_sha},
        'The declared direct bank and center initialization must share the exact native identity.')
    observed, volts, provenance = candidate.observation(run_path, trigger_id, manifest)
    fit = fit_observation(volts, observed['measured_collectors'], templates) if observed['status'] == 'measured' else {
        'status': observed['status'], 'alternatives': []}
    W.require(input_sha == {key: W.sha(value) for key, value in inputs.items()},
              'Original ADC or declared calibration changed during center initialization.')
    result = {'kind': candidate.KIND, 'status': fit['status'], 'observation': observed, 'fit': fit,
        'input_sha256': input_sha, 'provenance': provenance,
        'initialization': {'kind': KIND, 'direct_grid_used': False, 'center_xy_fixed': True,
            'scope': 'The direct bank remains a declared binding; its off-center waveforms do not generate these starts.'},
        'direct_grid': {'cells': declared_direct['cells'], 'axes': declared_direct['axes'],
            'native_response_identity': declared_direct['native_response_identity'],
            'training_inputs_sha256': declared_direct['training_inputs_sha256'], 'used_for_initialization': False},
        'source_sha256': {Path(module.__file__).name: W.sha(module.__file__)
                          for module in (candidate, calibration, candidate.blind)},
        'initialization_source_sha256': W.sha(__file__), 'elapsed_seconds': time.perf_counter() - started,
        'scope': 'Measured all34 ADC center initialization only; no native query, truth input or source estimate.',
        'uncertainty_scope': 'No position covariance or compatibility conclusion is assigned to these starts.'}
    candidate.blind.write_gzip(path, result)
    receipt = {'kind': candidate.KIND, 'status': fit['status'], 'original_trigger_id': trigger_id,
        'fit_path': path.relative_to(W.ROOT).as_posix(), 'fit_sha256': W.sha(path), 'input_sha256': input_sha,
        'alternative_count': len(fit['alternatives']), 'native_started': False,
        'elapsed_seconds': result['elapsed_seconds']}
    W.write(output / 'COMPLETE.json', receipt)
    return receipt
