"""Opt-in Cartesian8 Student-t mixtures guided by empirical escape atoms.

This changes only the numerical continuous proposal. The original two-order
base model remains the atom-guidance model; neither a physical target density
nor an atom-selection probability or Jacobian is supplied here.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import math

import numpy as np

from gegi_affine_energy_proposal import affine_gaussian_shape, energy_embedding
import gegi_event_store as storage

KIND = 'atom_aware_cartesian8_mixture_v1'
SAVED_DIRECTION_KIND = 'gegi_saved_direction_student_t_component_v1'


def _logsum(values):
    maximum = max(values)
    return maximum+math.log(math.fsum(math.exp(value-maximum) for value in values))


def build_model(base_model, kernel, incident_keV, source_mm, *, base_mass_fraction, nonlinear_energy=None,
                numerical_shape=None):
    """Retain each original order and add a full-support floor plus atom shapes."""
    from gegi_empirical_atom_anchors import (atom_anchors, empirical_atom_first_energy_and_gradient,
                                           empirical_atom_first_energy_hessian)
    from gegi_latent_history_proposal import numerical_shape_for_order
    epsilon = float(base_mass_fraction)
    source = np.asarray(source_mm, dtype=float)
    if (base_model['branch'] != 'escape' or len(base_model['latent_order']) != 8 or
            [row['site_permutation'] for row in base_model['components']] != [[0, 1], [1, 0]]):
        raise ValueError('Use the complete original two-order Cartesian8 escape proposal.')
    if (not math.isfinite(epsilon) or not 0. < epsilon < 1. or
            not math.isfinite(float(incident_keV)) or incident_keV <= 0. or
            source.shape != (3,) or not np.isfinite(source).all()):
        raise ValueError('Declare a finite line/source and a base mass fraction strictly between zero and one.')
    if 'atom_aware_continuous' in base_model:
        raise ValueError('Build atom-aware shapes from the original base model, not another nested mixture.')
    shape = numerical_shape if numerical_shape is not None else (
        base_model['numerical_shape'] if 'numerical_shape' in base_model else base_model['fit'])
    scale = float(base_model['scale_multiplier'])
    result = deepcopy(base_model)
    anchor_details = []
    if nonlinear_energy is not None:
        from gegi_nonlinear_energy_proposal import nonlinear_energy_gaussian_shape
        if (not {'max_steps'} <= set(nonlinear_energy) <= {'max_steps', 'exact_curvature'} or
                type(nonlinear_energy['max_steps']) is not int or nonlinear_energy['max_steps'] < 1 or
                type(nonlinear_energy.get('exact_curvature', False)) is not bool):
            raise ValueError('Declare a positive nonlinear energy refinement step count.')
    for component in result['components']:
        ordered_shape = numerical_shape_for_order(shape, component['site_permutation'])
        mean = np.asarray(ordered_shape['mean'], dtype=float)
        covariance = np.asarray(ordered_shape['joint_metric'], dtype=float)
        if (mean.shape != (9,) or covariance.shape != (9, 9) or not np.isfinite(mean).all() or
                not np.isfinite(covariance).all() or not math.isfinite(scale) or scale <= 0.):
            raise ValueError('Use the existing finite full9 numerical mean/metric and positive proposal scale.')
        covariance = covariance*scale**2
        anchor = np.asarray(component['mean'], dtype=float)
        if anchor.shape != (8,) or not np.isfinite(anchor).all():
            raise ValueError('Retain the finite ordered Cartesian8 base-component anchor.')
        table = atom_anchors(kernel, incident_keV, source.tolist(), anchor[:3].tolist(), anchor[3:6].tolist())
        if not table['anchors']:
            raise ValueError('The anchor has no empirical angular atom support; retain this unsupported proposal explicitly.')
        children = [dict(kind='base_student_t_floor_v1', mean=deepcopy(component['mean']),
            student_t_scale_matrix=deepcopy(component['student_t_scale_matrix']),
            mass=epsilon, log_mass=math.log(epsilon))]
        log_weights = []
        for atom in table['anchors']:
            mass = float(atom['conditional_atom_mass'])
            if not math.isfinite(mass) or mass < 0.:
                raise ValueError('Keep finite nonnegative original empirical atom masses.')
            if nonlinear_energy is None:
                mapping, offset = energy_embedding(component['site_permutation'], anchor,
                    atom['first_energy_keV'], atom['first_energy_gradient6_per_mm'])
                fitted = affine_gaussian_shape(mean, covariance, mapping, offset)
            else:
                def energy_at(positions, residual=atom['residual_value']):
                    return empirical_atom_first_energy_and_gradient(residual, incident_keV,
                        kernel['native_metadata']['native_electron_rest_keV'], source, positions)
                def hessian_at(positions, residual=atom['residual_value']):
                    return empirical_atom_first_energy_hessian(residual, incident_keV,
                        kernel['native_metadata']['native_electron_rest_keV'], source, positions)
                fitted = nonlinear_energy_gaussian_shape(mean, covariance,
                    component['site_permutation'], anchor, energy_at, max_steps=nonlinear_energy['max_steps'],
                    energy_hessian=hessian_at if nonlinear_energy.get('exact_curvature', False) else None)
            log_normalizer = float(fitted['log_normalizer'])
            if not math.isfinite(log_normalizer):
                raise ValueError('The atom numerical proposal has no finite log normalizer.')
            raw = (math.log(mass), log_normalizer) if mass > 0. else None
            children.append(dict(kind=('empirical_atom_affine_student_t_v1' if nonlinear_energy is None else
                                       'empirical_atom_nonlinear_student_t_v1'), mean=fitted['mean'],
                student_t_scale_matrix=fitted['covariance'], mass=0., log_mass=None,
                log_normalizer=log_normalizer, atom_anchor=deepcopy(atom)))
            if nonlinear_energy is not None:
                children[-1]['energy_refinement'] = fitted['diagnostics']
            log_weights.append(raw)
        positive = [value for value in log_weights if value is not None]
        if not positive:
            raise ValueError('The anchor has no positive empirical atom mass; no base-only fallback is declared.')
        # Remove the shared large log normalizer before adding the small
        # physical log masses, then center their complete mixture weights.
        reference = max(value[1] for value in positive)
        centered = [None if value is None else value[0]+(value[1]-reference) for value in log_weights]
        high = max(value for value in centered if value is not None)
        logsum_centered = _logsum([value-high for value in centered if value is not None])
        for child, value in zip(children[1:], centered, strict=True):
            if value is not None:
                child['log_mass'] = math.log1p(-epsilon)+(value-high)-logsum_centered
                child['mass'] = math.exp(child['log_mass'])
        component['subcomponents'] = children
        anchor_details.append(dict(site_permutation=component['site_permutation'], latent_anchor=anchor.tolist(),
            cosine=table['cosine'], angular_density_per_sr=table['angular_density_per_sr'],
            atom_count=len(table['anchors']), positive_physical_atom_count=len(positive)))
    result['atom_aware_continuous'] = dict(kind=KIND, incident_keV=float(incident_keV),
        source_mm=source.tolist(), base_mass_fraction=epsilon,
        atom_guidance_model_sha256=storage.sha(storage.encoded(base_model)), order_anchors=anchor_details,
        scope='Numerical continuous proposal only: normalized Student-t atom shapes plus the original full-support floor. '
              'The unchanged original two-order base model supplies atom guidance, separately from this actual continuous q. '
              'Physical target, q_atom, Jacobians and calibrated uncertainty are not changed or supplied by this mixture.')
    if nonlinear_energy is not None:
        result['atom_aware_continuous']['nonlinear_energy'] = dict(nonlinear_energy,
            status_counts=dict(Counter(child['energy_refinement']['status']
                for component in result['components'] for child in component['subcomponents'][1:])),
            scope='Every original empirical atom is centered using its exact nonlinear energy constraint under '
                  'the unchanged local full9 waveform metric. Tangent Gaussian normalizers guide only the '
                  'normalized Student-t mixture. All atoms and the original full-support floor remain; '
                  'stopped refinements are recorded. Native waveform nonlinearity, exact ADC likelihood, '
                  'physical support, source accuracy and calibrated uncertainty are not resolved by this step.')
    if numerical_shape is not None:
        result['atom_aware_continuous']['native_numerical_shape'] = deepcopy(numerical_shape)
        result['atom_aware_continuous']['shape_scope'] = (
            'Source-constrained native local quadratics shape the numerical atom components only. '
            'Original component anchors retain every original atom and its reference mass; '
            'the original full-support floor and separately normalized atom guidance remain unchanged. '
            'This does not replace the physical density or exact-bin ADC likelihood.')
    return result


def add_saved_direction_component(model, declaration):
    """Add one declared normalized within-order tail; keep the original q mass."""
    metadata = model.get('atom_aware_continuous', {})
    if (metadata.get('kind') != KIND or model.get('branch') != 'escape' or
            len(model.get('latent_order', [])) != 8 or
            [row['site_permutation'] for row in model['components']] != [[0, 1], [1, 0]]):
        raise ValueError('Use an existing complete two-order atom-aware Cartesian8 escape model.')
    if ('saved_direction_component' in model or any(child['kind'] == 'saved_direction_student_t_v1'
            for component in model['components'] for child in component['subcomponents'])):
        raise ValueError('A saved-direction component cannot be added repeatedly or nested.')
    if (declaration.get('kind') != SAVED_DIRECTION_KIND or
            declaration.get('base_proposal_sha256') != storage.sha(storage.encoded(model)) or
            type(declaration.get('original_trigger_id')) is not int or
            declaration['original_trigger_id'] != model['fit']['original_trigger_id'] or
            declaration.get('source_mm') != metadata['source_mm'] or
            declaration.get('incident_keV') != metadata['incident_keV'] or
            declaration.get('branch') != model['branch'] or
            declaration.get('df') != model['df'] or
            declaration.get('latent_order') != model['latent_order']):
        raise ValueError('Saved-direction declaration differs from the complete base proposal or its candidate/source/line/coordinates/df.')
    order = declaration.get('site_permutation')
    matches = [index for index, component in enumerate(model['components']) if component['site_permutation'] == order]
    if len(matches) != 1:
        raise ValueError('Declare exactly one existing site permutation for the saved-direction component.')
    rho = declaration.get('rho')
    if type(rho) not in (int, float) or not math.isfinite(rho) or not 0. < rho < 1.:
        raise ValueError('Saved-direction rho must be strictly between zero and one.')
    mean = np.asarray(declaration['mean'], dtype=float)
    scale = np.asarray(declaration['student_t_scale_matrix'], dtype=float)
    if (mean.shape != (8,) or not np.isfinite(mean).all() or scale.shape != (8, 8) or
            not np.isfinite(scale).all() or not np.allclose(scale, scale.T, rtol=1e-12, atol=1e-15)):
        raise ValueError('Declare a finite mean8 and finite symmetric8x8 Student-t scale.')
    try:
        np.linalg.cholesky(scale)
    except np.linalg.LinAlgError as error:
        raise ValueError('The saved-direction Student-t scale must be positive definite.') from error
    result = deepcopy(model);children = result['components'][matches[0]]['subcomponents']
    log_original_mass = math.log1p(-rho)
    for child in children:
        child['mass'] *= 1.-rho
        if child['log_mass'] is not None:
            child['log_mass'] += log_original_mass
    children.append(dict(kind='saved_direction_student_t_v1', mean=deepcopy(declaration['mean']),
        student_t_scale_matrix=deepcopy(declaration['student_t_scale_matrix']), mass=rho, log_mass=math.log(rho),
        declaration_sha256=storage.sha(storage.encoded(declaration)),
        scope='Normalized numerical continuous-proposal component with the unchanged model df. '
              'Original child ratios and positive original-q mass remain; outer orders, atom guidance and physical target are unchanged.'))
    result['saved_direction_component'] = deepcopy(declaration)
    return result


def log_component_density(component, values, df):
    """Normalized within-order log density; exclude the outer order mass."""
    from gegi_latent_history_proposal import student_t_logpdf
    terms = [row['log_mass']+student_t_logpdf(values, row['mean'], row['student_t_scale_matrix'], df)
             for row in component['subcomponents'] if row['log_mass'] is not None]
    if not terms:
        raise ValueError('A component must retain positive subcomponent mass.')
    return _logsum(terms)


def sample_component(component, rng, df):
    """Draw a subcomponent and its unchanged-df Student-t without rejection."""
    children = component['subcomponents']
    masses = np.asarray([0. if row['log_mass'] is None else math.exp(row['log_mass']) for row in children])
    total = float(masses.sum())
    if not math.isfinite(total) or total <= 0.:
        raise ValueError('A component must retain finite positive subcomponent mass.')
    index = int(rng.choice(len(children), p=masses/total))
    child = children[index]
    mean = np.asarray(child['mean'], dtype=float)
    lower = np.linalg.cholesky(np.asarray(child['student_t_scale_matrix'], dtype=float))
    value = mean+lower@rng.standard_normal(len(mean))/math.sqrt(rng.chisquare(df)/df)
    return value, index
