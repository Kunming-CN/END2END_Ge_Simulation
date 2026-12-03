"""Complete empirical-atom proposals guided by a sealed measured fit.

The Gaussian conditional energy scores below are numerical proposal metrics.
They are not an ADC likelihood or calibrated uncertainty. The continuous
Student-t proposal and the original physical atom masses remain unchanged.
"""
from __future__ import annotations

import math

import numpy as np

import gegi_event_store as storage
import gegi_latent_history_proposal as proposal
import scenario_workflow as W

KIND = 'measured_conditional_atom_mixture_v1'


def _logsumexp(values, axis=None):
    values = np.asarray(values, dtype=float)
    high = np.max(values, axis=axis, keepdims=True)
    with np.errstate(invalid='ignore', divide='ignore'):
        shifted = np.where(np.isfinite(high), values-high, -np.inf)
        result = high+np.log(np.exp(shifted).sum(axis=axis, keepdims=True))
    result = np.where(np.isneginf(high), -np.inf, result)
    return float(result.reshape(-1)[0]) if axis is None else np.squeeze(result, axis=axis)


def _gaussian_logs(points, mean, covariance):
    lower = np.linalg.cholesky(covariance)
    whitened = np.linalg.solve(lower, (points-mean).T)
    return (-.5*len(mean)*math.log(2.*math.pi)-float(np.log(np.diag(lower)).sum())
            -.5*np.sum(whitened*whitened, axis=0))


def build_distribution(table, continuous_model, latent_values, *, physical_mass_fraction=.1):
    """Return q_j = epsilon p_j + (1-epsilon) p_j L_j / sum_k(p_k L_k).

    L_j mixes both fitted permutations with their continuous-proposal posterior
    responsibilities. Its energy Gaussian uses the full fit metric conditioned
    on exactly that permutation's continuous coordinates. Escape conditions on
    E2 and scores E1; absorption conditions on neither energy and scores both.
    No atom, geometry outcome or native outcome is trimmed from the proposal.
    """
    epsilon = physical_mass_fraction
    W.require(type(epsilon) in (int, float) and math.isfinite(epsilon) and 0. < epsilon <= 1.,
              'Keep a strictly positive original physical-mass fraction for complete support.')
    atoms = table['atoms']; masses = np.asarray([atom['conditional_atom_mass'] for atom in atoms], dtype=float)
    W.require(bool(atoms) and np.isfinite(masses).all() and np.all(masses >= 0.) and
              math.isclose(math.fsum(masses), 1., rel_tol=0., abs_tol=1e-12) and
              len({atom['atom_index'] for atom in atoms}) == len(atoms),
              'Use the complete normalized physical atom roster with original distinct indices.')
    branch = continuous_model['branch']; point = np.asarray(latent_values, dtype=float)
    W.require(branch in ('absorption', 'escape') and point.shape == (8 if branch == 'escape' else 7,) and
              np.isfinite(point).all(), 'Use the declared ordered continuous latent coordinates.')
    fit = continuous_model['fit']; shape = continuous_model.get('numerical_shape', fit)
    energies = np.asarray([[atom['first_deposit_keV']] if branch == 'escape' else
                           [atom['first_deposit_keV'], atom['intermediate_keV']] for atom in atoms], dtype=float)
    W.require(np.isfinite(energies).all(), 'Every original atom must retain finite physical energy coordinates.')
    log_components = []; energy_logs = []; conditions = []
    for component in continuous_model['components']:
        order = component['site_permutation']; indices = component['marginal_indices']
        ordered_shape = proposal.numerical_shape_for_order(shape, order)
        mean = np.asarray(ordered_shape['mean'], dtype=float)
        covariance = proposal._positive_matrix(ordered_shape['joint_metric'], 9)
        W.require(covariance is not None and fit['covariance_eligibility']['eligible'],
                  'Condition the eligible sealed full9 metric; do not manufacture a covariance.')
        covariance = covariance*continuous_model['scale_multiplier']**2
        expected = [4*site+axis for site in order for axis in range(3)]
        if branch == 'escape': expected.append(4*order[1]+3)
        expected.append(8)
        W.require(sorted(order) == [0, 1] and indices == expected,
                  'Align each permutation with its own positions, second energy and onset coordinates.')
        energy_indices = [4*order[0]+3]+([4*order[1]+3] if branch == 'absorption' else [])
        xx = covariance[np.ix_(indices, indices)]; yx = covariance[np.ix_(energy_indices, indices)]
        transform = np.linalg.solve(xx, yx.T).T
        conditional_mean = mean[energy_indices]+transform@(point-mean[indices])
        conditional_covariance = covariance[np.ix_(energy_indices, energy_indices)]-transform@yx.T
        conditional_covariance = (conditional_covariance+conditional_covariance.T)/2
        W.require(proposal._positive_matrix(conditional_covariance, len(energy_indices)) is not None,
                  'The full measured metric must yield a positive conditional energy metric without regularization.')
        log_components.append(math.log(component['mass'])+proposal.student_t_logpdf(point, component['mean'],
                              component['student_t_scale_matrix'], continuous_model['df']))
        energy_logs.append(_gaussian_logs(energies, conditional_mean, conditional_covariance))
        conditions.append({'site_permutation': order, 'continuous_indices': indices,
            'excluded_energy_indices': energy_indices, 'conditional_energy_mean_keV': conditional_mean.tolist(),
            'conditional_energy_metric_keV2': conditional_covariance.tolist()})
    W.require(len(conditions) == 2, 'Retain both measured permutation components.')
    log_continuous = proposal.logq(continuous_model, point)
    log_responsibilities = np.asarray(log_components)-log_continuous
    log_scores = _logsumexp(np.asarray(energy_logs)+log_responsibilities[:, None], axis=0)
    with np.errstate(divide='ignore'):
        log_physical = np.log(masses)
    weighted_scores = log_physical+log_scores
    high = float(np.max(weighted_scores))
    centered = weighted_scores-high
    centered_normalizer = _logsumexp(centered)
    log_normalizer = high+centered_normalizer
    W.require(math.isfinite(log_normalizer), 'The complete atom energy-score normalizer must remain finite in log space.')
    # Normalize centered scores rather than subtracting two large negative
    # absolute logs; absorption energy mismatches can have |log L| > 1e8.
    log_informed = centered-centered_normalizer
    log_mixture = log_physical if epsilon == 1. else np.logaddexp(
        math.log(epsilon)+log_physical, math.log1p(-epsilon)+log_informed)
    probabilities = np.exp(log_mixture); informed = np.exp(log_informed)
    for condition, log_responsibility in zip(conditions, log_responsibilities, strict=True):
        condition.update(log_responsibility=float(log_responsibility), responsibility=float(math.exp(log_responsibility)))
    weighted = [{**atom, 'q_atom_mass': float(q), 'logq_atom': float(logq) if math.isfinite(logq) else None,
                 'informed_atom_mass': float(v), 'log_energy_proposal_score': float(score)}
                for atom, q, logq, v, score in zip(atoms, probabilities, log_mixture, informed, log_scores, strict=True)]
    helper = proposal.binding(__file__)
    result = {'kind': KIND, 'atoms': weighted,
            'diagnostics': {'branch': branch, 'physical_mass_fraction': epsilon, 'atom_count': len(atoms),
                'positive_physical_atoms': int(np.count_nonzero(masses)),
                'positive_proposal_atoms_in_log_space': int(np.count_nonzero(np.isfinite(log_mixture))),
                'physical_mass_sum': math.fsum(masses), 'proposal_mass_sum': math.fsum(probabilities),
                'physical_atom_ess': float(1./(masses@masses)), 'proposal_atom_ess': float(1./(probabilities@probabilities)),
                'largest_proposal_mass': float(max(probabilities)), 'log_weighted_energy_normalizer': log_normalizer,
                'continuous_logq': log_continuous, 'permutation_conditions': conditions,
                'metric_scope': 'Conditional Gaussian energy scores from scale_multiplier squared times the sealed full9 fit metric. Continuous responsibilities use the original Student-t mixture. Scores guide sampling only; no Gaussian factor replaces or multiplies the ADC/physical target, and no calibrated uncertainty is claimed.'},
            'bindings': {'helper': helper, 'fit': fit.get('bindings', {}),
                'continuous_model_sha256': storage.sha(storage.encoded(continuous_model)),
                'latent_values_sha256': storage.sha(np.asarray(point, dtype='<f8', order='C').tobytes()),
                'physical_atoms_sha256': storage.sha(storage.encoded(atoms))}}
    if 'numerical_shape' in continuous_model:
        result['diagnostics']['metric_scope'] = ('Conditional Gaussian energy scores from the explicitly declared full-context numerical proposal shape, multiplied by scale_multiplier squared. Both ordered continuous responsibilities and conditional energies use that same shape. The sealed fit and exact ADC/physical target remain unchanged; no calibrated uncertainty is claimed.')
        result['bindings']['numerical_shape'] = shape.get('binding')
    return result


def select_atom(distribution, uniform):
    W.require(distribution['kind'] == KIND and type(uniform) in (int, float) and math.isfinite(uniform) and
              0. <= uniform < 1., 'Use one original uniform draw for the declared complete atom mixture.')
    cumulative = 0.
    for atom in distribution['atoms']:
        cumulative += atom['q_atom_mass']
        if uniform < cumulative:
            return {**atom, 'atom_proposal_rule': KIND, 'atom_proposal_diagnostics': distribution['diagnostics'],
                    'atom_proposal_bindings': distribution['bindings']}
    raise ValueError('The declared atom proposal CDF leaves a numerical tail; retain this unresolved draw rather than resampling.')
