"""Prepare an independent box-and-ray proposal for the original Ge history target.

The first vertex is uniform in the box covering the exact convex GDML Ge
halfspaces. The second uses an isotropic ray and a uniform distance to the box
exit. Its volume density includes 1/r**2, matching the target's radial factor.
No geometry or kinematic rejection changes the denominator.
The existing physical evaluator supplies the complete conditional atom masses;
the measured fit supplies provenance only, never proposal coordinates or scales.
Preparation launches no native worker, field solve, transport or ADC calculation.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import platform

import numpy as np
import scipy
from scipy.optimize import linprog

import gegi_candidate_latent_integral as integral
import gegi_candidate_latent_prepare as preparation
import gegi_latent_history_proposal as original
import gegi_photon_continuation as photon
import scenario_workflow as W

KIND = 'gegi_geometry_box_history_proposal_v1'
ONSET_SUPPORT_NS = original.ONSET_SUPPORT_NS
bridge = preparation.bridge


def covering_box(crystal):
    """Six linear extrema of A r <= b, rounded outward by one Float64 step."""
    normals, offsets = (np.asarray(value, dtype=float) for value in crystal)
    W.require(normals.ndim == 2 and normals.shape[1] == 3 and offsets.shape == (len(normals),) and
              len(normals) > 0 and np.isfinite(normals).all() and np.isfinite(offsets).all(),
              'Use the finite exact convex Ge halfspaces in millimeters.')
    lower = []; upper = []; extrema = []
    for axis in range(3):
        direction = np.eye(3)[axis]
        lo = linprog(direction, A_ub=normals, b_ub=offsets, bounds=[(None, None)]*3, method='highs')
        hi = linprog(-direction, A_ub=normals, b_ub=offsets, bounds=[(None, None)]*3, method='highs')
        W.require(lo.success and hi.success and math.isfinite(lo.fun) and math.isfinite(hi.fun),
                  'The exact Ge halfspaces must define finite extrema on all three axes.')
        lower.append(float(np.nextafter(lo.fun, -np.inf)))
        upper.append(float(np.nextafter(-hi.fun, np.inf)))
        extrema.append({'axis': axis, 'minimum_mm': float(lo.fun), 'maximum_mm': float(-hi.fun),
                        'minimum_vertex_mm': lo.x.tolist(), 'maximum_vertex_mm': hi.x.tolist()})
    volume = math.prod(b-a for a, b in zip(lower, upper, strict=True))
    W.require(all(a < b for a, b in zip(lower, upper, strict=True)) and math.isfinite(volume) and volume > 0.,
              'The covering box must have positive finite three-dimensional volume.')
    return {'lower_mm': lower, 'upper_mm': upper, 'volume_mm3': volume,
            'halfspace_sha256': bridge.storage.sha(bridge.storage.encoded(
                {'normals': normals.tolist(), 'offsets_mm': offsets.tolist()})),
            'linear_extrema': extrema, 'scipy_version': scipy.__version__,
            'construction': 'Six HiGHS linear extrema of the original GDML convex Ge halfspaces; each bound rounded outward with numpy.nextafter. This box is a sampling domain, not a cylindrical or replacement crystal.'}


def proposal_model(crystal, branch, incident_keV, *, box=None):
    W.require(branch in ('absorption', 'escape') and type(incident_keV) in (int, float) and
              math.isfinite(incident_keV) and incident_keV > 0., 'Declare a physical line and branch.')
    box = covering_box(crystal) if box is None else box
    return {'kind': KIND, 'branch': branch, 'incident_keV': incident_keV, 'box': box,
            'latent_order': ['r1_x_mm', 'r1_y_mm', 'r1_z_mm', 'r2_x_mm', 'r2_y_mm', 'r2_z_mm']+
                (['second_deposit_keV'] if branch == 'escape' else [])+['onset_ns'],
            'onset_support_ns': list(ONSET_SUPPORT_NS), 'second_deposit_support_keV':
                [0., incident_keV] if branch == 'escape' else None,
            'components': [{'mass': 1., 'kind': 'uniform_first_isotropic_ray_uniform_distance'}],
            'spatial_density_rule': 'q(r1,r2)=1/[Vbox*4*pi*box_exit(r1,u)*r^2], r=|r2-r1|, u=(r2-r1)/r. Spherical d3r2=r^2 dr dOmega supplies the inverse-square Jacobian.',
            'continuous_density_rule': 'Spatial q / 60 ns; escape additionally / incident_keV on [0,incident_keV). No branch prior or order multiplier.',
            'open_unit_rule': 'Independent PCG64 integer draws from 1 through 2^53-1, divided by 2^53; never resample a geometric or physical failure.',
            'proposal_scope': 'One iid box-and-ray component, independent of fitted positions. First vertex uniform in the covering box; isotropic direction and uniform distance to its box exit generate the second. This covers the full ordered box-pair domain once. Outside-Ge and unsupported-kinematic draws are retained, without rejection or resampling, factor two or branch prior.'}


def _box_halfspaces(box):
    return np.vstack((np.eye(3), -np.eye(3))), np.r_[box['upper_mm'], -np.asarray(box['lower_mm'])]


def _ray_parameters(box, first, second):
    delta = np.asarray(second)-np.asarray(first); radius = math.hypot(*delta)
    if radius == 0.:
        return None
    direction = delta/radius
    exit_distance = float(photon.exit_distance_mm(_box_halfspaces(box), first, direction))
    return radius, direction, exit_distance


def logq(model, values):
    """Density against d3r1 d3r2 dt (and dE2 for escape), including support."""
    values = np.asarray(values, dtype=float)
    W.require(values.shape == (len(model['latent_order']),) and np.isfinite(values).all(),
              'Evaluate q on finite coordinates in the declared latent order.')
    box = model['box']; vertices = values[:6].reshape(2, 3)
    if (np.any(vertices < box['lower_mm']) or np.any(vertices > box['upper_mm']) or
            not ONSET_SUPPORT_NS[0] <= values[-1] <= ONSET_SUPPORT_NS[1] or
            model['branch'] == 'escape' and not 0. <= values[6] < model['incident_keV']):
        return -math.inf
    ray = _ray_parameters(box, vertices[0], vertices[1])
    if ray is None:
        return -math.inf
    radius, _, exit_distance = ray
    if not 0. < radius <= exit_distance:
        return -math.inf
    result = -math.log(box['volume_mm3'])-math.log(4.*math.pi)-math.log(exit_distance)-2.*math.log(radius)-math.log(60.)
    return result-math.log(model['incident_keV']) if model['branch'] == 'escape' else result


def sample_stratum(model, count, seed, *, incident_keV, line_mass, source_mm):
    """Draw the original fixed N, including all later physical zeros/unknowns."""
    W.require(type(count) is int and count > 0 and type(seed) is int and 0 <= seed < 2**64 and
              incident_keV == model['incident_keV'] and type(line_mass) in (int, float) and
              math.isfinite(line_mass) and line_mass > 0. and len(source_mm) == 3 and
              all(type(v) in (int, float) and math.isfinite(v) for v in source_mm),
              'Declare a positive fixed N, uint64 seed, matching line mass and finite fixed source.')
    rng = np.random.Generator(np.random.PCG64(seed)); rows = []
    box = model['box']; branch = model['branch']
    def unit(size=None):
        return rng.integers(1, 2**53, size=size)/float(2**53)
    for index in range(count):
        first = np.asarray(box['lower_mm'])+unit(3)*(np.asarray(box['upper_mm'])-box['lower_mm'])
        cosine = 2.*float(unit())-1.; phi = 2.*math.pi*float(unit())
        sine = math.sqrt(max(0., 1.-cosine*cosine))
        direction = np.asarray([sine*math.cos(phi), sine*math.sin(phi), cosine])
        exit_distance = float(photon.exit_distance_mm(_box_halfspaces(box), first, direction))
        sampled_radius = float(unit())*exit_distance
        second = (first+sampled_radius*direction).tolist(); first = first.tolist()
        energy = float(unit())*incident_keV if branch == 'escape' else None
        onset = ONSET_SUPPORT_NS[0]+float(unit())*60.
        value = first+second+([energy] if branch == 'escape' else [])+[onset]
        continuous_logq = logq(model, value)
        rows.append({'sample_id': f'{branch}:{incident_keV:.12g}:{index}', 'sample_index': index,
            'branch': branch, 'incident_keV': incident_keV, 'line_mass': line_mass,
            'r1_mm': first, 'r2_mm': second, 'second_deposit_keV': energy, 'onset_ns': onset,
            'onset_relative_to_trigger_ns': onset, 'latent_parameters': value,
            'logq_continuous': continuous_logq if math.isfinite(continuous_logq) else None,
            'proposal_density_status': 'computed' if math.isfinite(continuous_logq) else 'unknown_numerical_proposal_density',
            'ray_direction': direction.tolist(), 'ray_sampled_distance_mm': sampled_radius,
            'ray_box_exit_mm': exit_distance, 'ray_distance_mm': math.dist(first, second),
            'radial_volume_jacobian_rule': 'd3r2 = r^2 dr dOmega; q includes 1/r^2.',
            'sampled_component_index': 0,
            'component_draw_index': index, 'allocation_importance_factor': 1.,
            'log_allocation_importance_factor': 0., 'sampling_site_permutation': None,
            'atom_uniform': float(unit()), 'onset_target_prior_density_per_ns': 1./60.,
            'target_support_status': 'onset_inside_geometry_not_evaluated',
            'physical_geometry_status': 'not_evaluated', 'native_status': 'not_requested'})
    stratum = {'branch': branch, 'incident_keV': incident_keV, 'line_mass': line_mass,
        'source_mm': list(source_mm), 'declared_samples': count, 'seed': seed, 'rng': 'NumPy PCG64',
        'numpy_version': np.__version__, 'python_version': platform.python_version(),
        'sampling_design': 'fixed_component_counts', 'component_counts': [count], 'component_masses': [1.],
        'component_rule': 'A single iid box-and-ray component; component 0 is not a historical site-permutation component.',
        'denominator': 'Original N for this separate line/branch integral, including all zero and unknown rows. No branch proposal or physical-order multiplier.'}
    return {'kind': KIND+'_samples', 'proposal': model,
            'proposal_sha256': bridge.storage.sha(bridge.storage.encoded(model)),
            'stratum': stratum, 'samples': rows, 'native_started': False}


def evaluate_geometry_sample(sample, experiment, context):
    """Establish exact geometric zeros before the original atom-table lookup."""
    normals, offsets = context['crystal']
    status = next((f'{name}_vertex_outside_ge' for name, point in
                   (('first', sample['r1_mm']), ('second', sample['r2_mm']))
                   if float(np.min(offsets-normals@np.asarray(point))) < -1e-9), None)
    if status is None:
        return {**preparation.evaluate_sample(sample, experiment, context), 'physical_geometry_status': 'inside_ge'}
    return {'atom': None, 'atom_table': None, 'q_atom_mass': None, 'logq_atom': None,
            'first_mm': sample['r1_mm'], 'second_mm': sample['r2_mm'], 'deposited_energies_keV': None,
            'interaction_offsets_ns': [0., math.dist(sample['r1_mm'], sample['r2_mm'])/bridge.C_MM_PER_NS],
            'physical_geometry_status': status, 'physical_branch_density': preparation._empty_branch(status)}


def build_histories(experiment, context):
    histories = []; strata = []; models = {}; count = experiment['samples_per_stratum']
    box = covering_box(context['crystal'])
    for line_index, (line, line_mass) in enumerate(zip(experiment['incident_lines_keV'], experiment['line_masses'], strict=True)):
        for branch in experiment['branches']:
            stratum_ordinal = len(strata); seed = experiment['seeds'][stratum_ordinal]
            stratum_id = f'line-{line_index}:{branch}'
            model = proposal_model(context['crystal'], branch, line, box=box); models[stratum_id] = model
            draws = sample_stratum(model, count, seed, incident_keV=line, line_mass=line_mass,
                                   source_mm=experiment['source_mm'])
            strata.append({**draws['stratum'], 'stratum_id': stratum_id, 'stratum_ordinal': stratum_ordinal,
                           'proposal_count': count, 'proposal_sha256': draws['proposal_sha256']})
            for sample in draws['samples']:
                evaluated = evaluate_geometry_sample(sample, experiment, context)
                physical = evaluated['physical_branch_density']; log_known = physical['log_density_per_emitted_photon']
                log_unknown = physical['log_unknown_density_upper_bound']
                model_unknown = bool(log_known is None and physical['density_per_emitted_photon'] is None or
                                     log_unknown is not None or physical['unknown_density_upper_bound'] is None)
                unknown = model_unknown or sample['logq_continuous'] is None and log_known is not None
                logq_atom = evaluated['logq_atom']
                shift = (-sample['logq_continuous']-logq_atom+math.log(line_mass)+math.log(1./60.)
                         if logq_atom is not None and sample['logq_continuous'] is not None else None)
                weight = log_known+shift if log_known is not None and shift is not None else None
                upper = log_unknown+shift if log_unknown is not None and shift is not None else None
                status = 'unknown_physical_density' if unknown else 'weighted_known_history' if weight is not None else 'physical_zero'
                energies = evaluated['deposited_energies_keV']
                positive = energies is not None and all(math.isfinite(v) and v > 0. for v in energies)
                potential = weight is not None or unknown; requestable = bool(positive and potential)
                if potential and not positive and evaluated['atom'] is not None:
                    status = 'unknown_native_point_deposit_support'
                ordinal = len(histories)
                histories.append({**sample, **evaluated,
                    'history_id': f'trigger-{experiment["original_trigger_id"]}:{stratum_id}:draw-{sample["sample_index"]}',
                    'stratum_id': stratum_id, 'stratum_ordinal': stratum_ordinal, 'draw_index': sample['sample_index'],
                    'ordinal': ordinal, 'proposal_row_index': ordinal, 'sobol_row_index': None,
                    'source_id': 'predeclared_measured_candidate_source', 'seed': seed, 'status': status,
                    'native_requestable': requestable, 'native_support_status': 'not_evaluated' if requestable else 'not_requested',
                    'physical_model_unknown': model_unknown, 'physical_unknown': unknown,
                    'log_importance_weight_before_draw_average': weight, 'log_importance_weight': weight,
                    'log_unknown_importance_upper_bound_before_draw_average': upper,
                    'weight_rule': 'Original physical branch log density - logq_continuous - logq_atom + log(line_mass) + log(1/60 ns). Complete original physical atom masses supply q_atom. One box-and-ray component has allocation factor 1; ordered vertices need no factor two or branch prior. Original stratum /N is applied only during scoring.'})
    integral.stratum_census({'strata': strata, 'histories': histories})
    return histories, strata, models


def checked_experiment(path, reference):
    experiment = W.read(path); count = experiment['samples_per_stratum']; config = experiment['proposal']
    reference_experiment = W.read(original._bound(reference['experiment']))
    W.require(experiment.get('kind') == preparation.EXPERIMENT_KIND and type(count) is int and count > 0 and
              config.get('kind') == KIND and config.get('component_counts') == [count] and
              'atom_proposal_config' not in config and
              len(experiment['seeds']) == len(experiment['incident_lines_keV'])*len(experiment['branches']) and
              len(set(experiment['seeds'])) == len(experiment['seeds']) and
              all(type(seed) is int and 0 <= seed < 2**64 for seed in experiment['seeds']),
              'Declare the one-component geometry box-and-ray proposal, original N and independent uint64 stratum seeds, without a measured atom proposal.')
    for name in ('original_trigger_id', 'source_mm', 'physical_inputs'):
        W.require(experiment[name] == reference[name], 'Keep the sealed reference '+name+'.')
    for name in ('incident_lines_keV', 'line_masses', 'branches', 'azimuth_samples', 'first_interaction_onset_prior'):
        W.require(experiment[name] == reference_experiment[name], 'Keep the original physical target '+name+'.')
    W.require(experiment['first_interaction_onset_prior'] == {'bounds_ns': ONSET_SUPPORT_NS, 'density_per_ns': 1./60.},
              'Keep the original uniform [-40,20] ns onset target and proposal.')
    for item in preparation.flat_bindings(experiment):
        original._bound(item)
    for ref, digest in experiment.get('source_sha256', {}).items():
        W.require(W.sha(W.safe_path(W.ROOT, ref)) == digest, 'Declared geometry proposal source changed: '+ref)
    return experiment


def prepare(output, experiment_path, reference_prefix):
    """Write a new compatible latent plan; reuse only sealed reference inputs."""
    output = Path(output).resolve(); experiment_path = Path(experiment_path).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local' and
              all(not (output/name).exists() for name in ('plan.json', 'native-request.json', 'native-complete.json')),
              'Preserve existing evidence; geometry preparation needs a new project-local plan.')
    reference_prefix, reference = integral.checked(reference_prefix)
    experiment_binding = original.binding(experiment_path); experiment = checked_experiment(experiment_path, reference)
    context = preparation.load_physical_context(experiment)
    histories, strata, models = build_histories(experiment, context)
    sources = preparation.source_hashes(context)
    sources[Path(__file__).resolve().relative_to(W.ROOT).as_posix()] = W.sha(__file__)
    fit = {name: reference['fit'][name] for name in ('kind', 'original_trigger_id', 'bindings',
                                                   'source_adc_identity', 'position_frame')}
    inputs = preparation.flat_bindings(original.binding(reference_prefix/'plan.json'), experiment_binding, experiment,
        fit['bindings'], fit['source_adc_identity'], reference['observation'], reference['native_ready_binding'])
    for item in inputs:
        original._bound(item)
    W.require(W.sha(experiment_path) == experiment_binding['sha256'], 'Experiment changed during geometry preparation.')
    plan = {name: reference[name] for name in ('native_response_identity', 'native_channels', 'native_ready_binding',
        'sample_time_from_trigger_ns', 'observation', 'codesref', 'onset_support_ns', 'original_trigger_id', 'source_mm')}
    plan.update(kind=integral.KIND, experiment=experiment_binding, input_bindings=inputs, source_sha256=sources,
        physical_inputs=experiment['physical_inputs'], source_choice=experiment['source_choice'],
        reference_prefix_binding=original.binding(reference_prefix/'plan.json'), fit=fit,
        histories=histories, strata=strata, proposals=models,
        physical_context={'base_rate_basis': context['basis'], 'source_response': context['source_description'],
                          'coefficient_support_keV': list(context['coefficient_support_keV'])},
        census={'declared_histories': len(histories), 'status_counts': dict(Counter(h['status'] for h in histories)),
                'physical_unknown_rows': sum(h['physical_unknown'] for h in histories),
                'native_requestable_rows': sum(h['native_requestable'] for h in histories)},
        scope=experiment['scope'], native_started=False, adc_started=False)
    output.mkdir(parents=True, exist_ok=True)
    integral.write_new(output/'plan.json', plan)
    return {'plan': original.binding(output/'plan.json'), 'histories': len(histories), 'strata': len(strata),
            'census': plan['census'], 'native_started': False, 'adc_started': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--experiment', type=Path, required=True)
    parser.add_argument('--reference-prefix', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.output, args.experiment, args.reference_prefix), allow_nan=False))


if __name__ == '__main__':
    main()
