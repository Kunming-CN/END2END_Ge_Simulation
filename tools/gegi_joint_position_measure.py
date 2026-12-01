"""Deterministic joint ADC-fit measures for two-interaction source responses.

The positive cubature rule matches the supplied local mean/covariance. It is
not a posterior calibration, a template-error model, or a confidence interval.
Discrete mode weights are used as declared; unavailable mass is never removed.
"""

from __future__ import annotations

import math

import numpy as np


KIND = 'gegi_joint_position_measure_v1'
COORDINATES = ['site0_x_mm', 'site0_y_mm', 'site0_z_mm', 'site0_energy_keV',
               'site1_x_mm', 'site1_y_mm', 'site1_z_mm', 'site1_energy_keV', 'onset_ns']
FIT_STATE_FIELDS = ('original_status', 'current_response_status', 'optimization_status', 'stop_reason',
                    'point_estimate_status', 'uncertainty_calibration_status', 'mode_scope', 'source_adc_identity')


def fit_state(fit):
    """Keep local-estimate availability distinct from optimizer and noise checks."""
    return {key: fit[key] for key in FIT_STATE_FIELDS if key in fit}


def covariance_nodes(mean, covariance):
    """Return positive symmetric rank-adaptive nodes, preserving all cross terms.

    Work with the dimensionless correlation matrix so mm, keV and ns do not
    determine numerical rank. Eigenvalues within roundoff of zero are clipped.
    No spatial/energy bounds are imposed or silently truncated here.
    """
    mean, cov = np.asarray(mean, dtype=float), np.asarray(covariance, dtype=float)
    if (mean.ndim != 1 or cov.shape != (len(mean), len(mean)) or
            not np.isfinite(mean).all() or not np.isfinite(cov).all() or
            not np.allclose(cov, cov.T, rtol=1e-10, atol=1e-12)):
        raise ValueError('Joint covariance must be finite, symmetric and match its physical mean')
    cov = (cov+cov.T)/2
    if np.any(np.diag(cov) < 0.):
        raise ValueError('Joint covariance has negative variance')
    scale = np.sqrt(np.diag(cov))
    active = scale > 0.
    if np.any(cov[~active] != 0.):
        raise ValueError('A zero-variance coordinate has nonzero covariance')
    if not np.any(active):
        return mean[None, :], np.ones(1), 0
    corr = cov[np.ix_(active, active)]/scale[active, None]/scale[None, active]
    values, vectors = np.linalg.eigh(corr)
    tolerance = 1e-10*max(1., float(np.max(values)))
    if values.min() < -tolerance:
        raise ValueError('Joint covariance must be positive semidefinite')
    keep = values > tolerance
    rank = int(np.count_nonzero(keep))
    roots = np.zeros((len(mean), rank))
    roots[active] = scale[active, None]*vectors[:, keep]*np.sqrt(values[keep])
    delta = math.sqrt(rank)*roots.T
    nodes = np.concatenate((mean+delta, mean-delta))
    return nodes, np.full(2*rank, 1/(2*rank)), rank


def joint_measure(alternatives, status='fitted', *, mode='position_marginal'):
    """Compile declared modes in physical xyz/E per site then common-onset order.

    Default: use the position marginal and hold measured energy/onset fixed, as
    the photon response already supplies its declared energy Gaussians. Retain
    full joint input for a future common measurement model. full_joint_sensitivity
    explicitly assumes any subsequent energy Gaussian is additional independent
    response; it is not the default source likelihood or calibrated uncertainty.
    """
    alternatives = list(alternatives)
    if mode not in ('position_marginal', 'full_joint_sensitivity'):
        raise ValueError('Choose position_marginal or explicit full_joint_sensitivity')
    weights = [float(row['weight']) for row in alternatives]
    if any(not math.isfinite(w) or w < 0. for w in weights) or math.fsum(weights) > 1.+1e-12:
        raise ValueError('Declared alternative weights must be finite, nonnegative and sum to at most one')
    nodes, unknown = [], []
    declared = math.fsum(weights)
    # A normalized discrete-weight serialization can differ from unity by
    # roundoff. This does not discard any explicitly unknown component.
    missing = 0. if math.isclose(declared, 1., rel_tol=0., abs_tol=1e-12) else 1.-declared
    if missing:
        unknown.append(dict(weight=missing, reason='undeclared_alternative_mass'))
    for index, (row, weight) in enumerate(zip(alternatives, weights, strict=True)):
        if not weight:
            continue
        reason = (status if status.startswith('unknown') else
                  'model_incompatible' if row.get('model_compatible') is False else None)
        positions = np.asarray(row.get('positions_mm'), dtype=float)
        energies = np.asarray(row.get('energies_keV'), dtype=float)
        if reason is None and (positions.ndim != 2 or positions.shape[1] != 3 or
                               energies.shape != (len(positions),) or len(positions) not in (1, 2) or
                               not np.isfinite(positions).all() or not np.isfinite(energies).all()):
            reason = 'unavailable_position_or_energy'
        full = row.get('joint_covariance')
        position_cov = row.get('position_covariance_mm2')
        if reason is None and full is None and position_cov is None:
            reason = 'unknown_covariance'
        if reason:
            unknown.append(dict(alternative_index=index, weight=weight, reason=reason))
            continue
        onset = row.get('onset_relative_to_trigger_ns')
        if full is not None:
            n = len(positions)
            # Validate every supplied covariance coordinate even when this
            # source approximation uses only its position marginal.
            covariance_nodes(np.zeros(4*n+1), full)
            indices = [4*i+j for i in range(n) for j in range(3)]
            marginal = np.asarray(full)[np.ix_(indices, indices)]
            if position_cov is not None and not np.allclose(marginal, position_cov, rtol=1e-10, atol=1e-12):
                raise ValueError('Position covariance differs from the physical joint covariance submatrix')
            if mode == 'full_joint_sensitivity' and (onset is None or not math.isfinite(onset)):
                unknown.append(dict(alternative_index=index, weight=weight, reason='unknown_joint_onset'))
                continue
            if mode == 'full_joint_sensitivity':
                mean = np.concatenate((np.column_stack((positions, energies)).ravel(), [onset]))
                samples, masses, rank = covariance_nodes(mean, full)
                scope = 'full_joint_sensitivity_additional_independent_energy_response'
            else:
                samples, masses, rank = covariance_nodes(positions.ravel(), marginal)
                scope = 'joint_position_marginal_fixed_energy_onset'
        else:
            samples, masses, rank = covariance_nodes(positions.ravel(), position_cov)
            scope = 'position_only_fixed_energy_onset'
        for number, (sample, mass) in enumerate(zip(samples, masses, strict=True)):
            if full is not None and mode == 'full_joint_sensitivity':
                sites = sample[:-1].reshape(-1, 4)
                xyz, energy, time = sites[:, :3], sites[:, 3], float(sample[-1])
            else:
                xyz, energy, time = sample.reshape(-1, 3), energies, onset
            item = dict(alternative_index=index, node_index=number, weight=weight*float(mass),
                        positions_mm=xyz.tolist(), energies_keV=energy.tolist(),
                        onset_relative_to_trigger_ns=time, covariance_rank=rank, uncertainty_scope=scope,
                        cells=row.get('cells'), local_covariance_status=row.get('local_covariance_status'))
            item.update(boundaries=row.get('boundaries'), covariance_scope=row.get('covariance_scope'),
                        optimizer_success=row.get('optimizer_success'))
            if 'optimization_status' in row:
                item['optimization_status'] = row['optimization_status']
            if np.any(energy <= 0.):
                unknown.append(dict(alternative_index=index, node_index=number, weight=item['weight'],
                                    reason='quadrature_energy_outside_positive_support'))
            else:
                nodes.append(item)
    represented = math.fsum(r['weight'] for r in nodes)
    unknown_mass = math.fsum(r['weight'] for r in unknown)
    if not math.isclose(represented+unknown_mass, 1., rel_tol=0., abs_tol=2e-12):
        raise ValueError('Joint position measure lost declared or unknown mass')
    return dict(kind=KIND, nodes=nodes, represented_mass=represented, unknown_mass=unknown_mass, integration_mode=mode,
                total_mass=represented+unknown_mass, unknown_components=unknown, fit_status=status,
                quadrature='positive symmetric correlation-eigenvector cubature; exact first two local moments',
                energy_response_semantics=('Measured fit energy/onset fixed; photon response supplies its declared Gaussian energy model'
                    if mode == 'position_marginal' else 'Energy/onset cubature sensitivity assumes subsequent Gaussian response is additional and independent'),
                interpretation='Declared conditional local mode weights; no calibrated confidence or ADC-selection claim')


def pair_measure(pair):
    """Adapt a prepared measured pairing without inventing missing covariance."""
    if 'position_measure' in pair:
        return pair['position_measure']
    alternatives = pair.get('position_alternatives')
    if alternatives is None:
        alternatives = [dict(weight=1., positions_mm=pair.get('fitted_vertices_mm'),
            energies_keV=pair.get('measured_site_energies_keV'), cells=pair.get('cells'),
            position_covariance_mm2=pair.get('position_covariance_mm2'))]
    return joint_measure(alternatives, pair.get('position_fit_status', 'fitted'))


def compile_candidate_branches(data, line, ids):
    """Return continuous (row, original_pair_order_node_weight, model, curves).

    Requires opt-in geometry_index(..., position_quadrature=True). Any positive
    unknown position/geometry mass makes its candidate unavailable, not renormalized.
    The caller must preserve unavailable candidate IDs in its population accounting.
    """
    import gegi_empirical_measured_grid as response
    weights = {(r['original_trigger_id'], p['pair_index']): p['original_pair_mass']
               for r in data.indexed['measured_triggers'] for p in r['pairs']}
    branches = {tid: [] for tid in ids}
    unknown = {tid: 0. for tid in ids}
    for row in data.indexed['branch_rows']:
        tid = row['original_trigger_id']
        if tid not in branches or row['incident_keV'] != line:
            continue
        weight = weights[tid, row['pair_index']]
        if not weight:
            continue
        measure = row.get('position_measure')
        if measure is None:
            raise ValueError('Position quadrature requires a prepared joint position measure')
        unknown[tid] += weight/2*measure['unknown_mass']
        for node in row['position_nodes']:
            mass = weight/2*node['position_node_weight']
            if node['geometry_status'] != 'available_geometry':
                unknown[tid] += mass
                continue
            key = node['curve_key']
            branches[tid].append((node, mass, data.closed[key][0]['model'], response.compiled_segments(data.closed[key])))
    for tid in ids:
        if not math.isclose(math.fsum(item[1] for item in branches[tid])+unknown[tid], 1., abs_tol=2e-12):
            raise ValueError('Original pair/order position mass is incomplete')
    return branches, unknown
