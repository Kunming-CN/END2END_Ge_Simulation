"""Measured center-template starts for subsequent exact native reconstruction.

Center X/Y coordinates are fixed only while producing starts. Every legal
measured matching and every distinct center-fit basin is retained for the native
XYZ/energy/onset solve; no center residual establishes a fitted interaction.
"""
from __future__ import annotations

from copy import deepcopy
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


def checked_config(config=None):
    """The existing center-start settings, with optional explicit finite values."""
    if config is not None and (type(config) is not dict or not set(config) <= set(CONFIG)):
        raise ValueError('Use only the declared center-initialization configuration fields')
    settings = deepcopy(CONFIG)
    if config is not None:
        settings.update(deepcopy(config))
    if (type(settings['max_nfev']) is not int or settings['max_nfev'] <= 0 or
        any(type(settings[key]) not in (int, float) or not np.isfinite(settings[key]) or settings[key] <= 0.
            for key in ('ftol', 'xtol', 'gtol', 'duplicate_scaled_distance'))):
        raise ValueError('Use a positive max_nfev and finite positive center-fit tolerances')
    for key, lower, upper in (('depth_starts_mm', -5., 5.), ('onset_starts_ns', -40., 20.)):
        values = settings[key]
        if (not isinstance(values, (list, tuple)) or not values or
            any(type(value) not in (int, float) or not np.isfinite(value) or not lower < value < upper for value in values)):
            raise ValueError('Center depth/onset starts must be finite and inside the existing template/fit support')
    return settings


def fit_observation(volts, collectors, templates, *, hypotheses=None, config=None):
    """Fit Z/E/onset at center XY, retaining all matching/start outcomes.

    With no optional arguments, the original single/two-site hypotheses, settings
    and result format remain.  Explicit hypotheses are ordered ``(cells,
    positive_energy_seeds)`` entries; repeated cells are allowed.  The caller
    owns their declared finite site count and complete measured topology ledger.
    """
    from scipy.optimize import least_squares

    joint, blind = candidate.joint, candidate.blind
    joint._check_adc(volts)
    settings = checked_config(config)
    explicit_hypotheses = hypotheses is not None
    hypotheses = blind.measured_hypotheses(collectors) if hypotheses is None else list(hypotheses)
    if explicit_hypotheses:
        required = {row['contact_id'] for row in collectors}
        normalized = []
        for cells, energies in hypotheses:
            cells = tuple(tuple(cell) for cell in cells); energies = np.asarray(energies, dtype=float)
            if (not cells or energies.shape != (len(cells),) or not np.isfinite(energies).all() or np.any(energies <= 0.) or
                any(len(cell) != 2 or any(type(cid) is not int for cid in cell) or
                    not 1 <= cell[0] <= 16 or not 18 <= cell[1] <= 33 for cell in cells) or
                {cid for cell in cells for cid in cell} != required):
                raise ValueError('Explicit center hypotheses need positive energies and cells covering every measured strip')
            normalized.append((cells, energies))
        hypotheses = normalized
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
        for zs, onset in product(product(settings['depth_starts_mm'], repeat=n), settings['onset_starts_ns']):
            start = np.asarray([v for z, energy in zip(zs, energies, strict=True)
                                for v in (z, float(energy))] + [onset])
            start_index = len(outcomes)
            if np.any(start <= lower) or np.any(start >= upper):
                outcomes.append({'hypothesis_index': hypothesis_index, 'start_index': start_index,
                    'cells': [list(cell) for cell in cells], 'initial_parameters': start.tolist(),
                    'status': 'unavailable_initial_energy_outside_declared_bounds'})
                continue
            result = least_squares(residual, start, bounds=(lower, upper), x_scale=scales,
                max_nfev=settings['max_nfev'], ftol=settings['ftol'], xtol=settings['xtol'], gtol=settings['gtol'])
            row = {'hypothesis_index': hypothesis_index, 'start_index': start_index,
                'cells': [list(cell) for cell in cells], 'initial_parameters': start.tolist(),
                'parameters': result.x.tolist(), 'center_objective_chi2': float(result.fun @ result.fun),
                'optimizer_success': bool(result.success), 'optimizer_message': str(result.message),
                'nfev': int(result.nfev), 'status': 'center_guidance_only'}
            outcomes.append(row)
            duplicate = next((mode for mode in modes if np.linalg.norm(
                (result.x - mode['point']) / scales) < settings['duplicate_scaled_distance']), None)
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
    fit = {'kind': KIND, 'status': 'native_initialization_only' if alternatives else 'unknown_no_center_initialization',
        'alternatives': alternatives, 'missing_hypotheses': missing,
        'unseeded_hypothesis_indices': unseeded, 'evaluated_hypotheses': len(hypotheses),
        'center_start_outcomes': outcomes, 'config': settings,
        'hypothesis_scope': 'Every legal measured single/two-site matching; no center-chi2 cutoff across matchings or basins.',
        'scope': 'Center XY and interpolated center-depth waveforms generate starts only. Exact native response must assess free XYZ, energies and common onset.'}
    if explicit_hypotheses:
        fit['hypotheses_explicitly_supplied'] = True
        fit['hypothesis_scope'] = 'Every explicitly supplied measured cell multiset and distinct center basin; no center-chi2 cutoff across topologies or basins.'
    return fit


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
