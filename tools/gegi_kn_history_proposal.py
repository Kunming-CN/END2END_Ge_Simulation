"""Box-and-ray histories with conditional Klein-Nishina second-deposit proposals.

Only the escape E2 proposal changes. Its incident energy is the intermediate
energy of the original selected empirical atom, not the original photon line.
The physical evaluator, atom masses, spatial/onset draws and original N remain
unchanged. Preparation starts no native, transport, field or ADC calculation.

The rejection sampler uses the unpolarized free-electron KN shape, bounded by
2: k**2*(k+1/k-sin(theta)**2) <= k**3+k <= 2 for 0<k<=1.
The energy density and normalization reuse the existing photon implementation.
Primary reference: Geant4 Physics Reference Manual, Compton Scattering,
Sampling the Photon Energy, https://geant4.web.cern.ch/documentation/dev/prm_html/PhysicsReferenceManual/electromagnetic/gamma_incident/compton/compton.html
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

import numpy as np

import gegi_candidate_latent_integral as integral
import gegi_candidate_latent_prepare as preparation
import gegi_geometry_history_proposal as geometry
import gegi_latent_history_proposal as original
import gegi_photon_continuation as photon
import scenario_workflow as W

KIND = 'gegi_kn_box_history_proposal_v1'
ONSET_SUPPORT_NS = geometry.ONSET_SUPPORT_NS
bridge = preparation.bridge


def energy_logq(intermediate_keV, second_deposit_keV):
    """Normalized density in dE2, with Eout=Ej-E2 and unit Jacobian."""
    W.require(type(intermediate_keV) in (int, float) and math.isfinite(intermediate_keV) and intermediate_keV > 0. and
              type(second_deposit_keV) in (int, float) and math.isfinite(second_deposit_keV),
              'Use finite positive intermediate energy Ej and finite second deposit E2, in keV.')
    minimum, density = photon.outgoing_energy_model(intermediate_keV)
    if not 0. <= second_deposit_keV <= intermediate_keV-minimum:
        return -math.inf
    value = density(intermediate_keV-second_deposit_keV)
    return math.log(value) if value > 0. else -math.inf


def sample_energy(intermediate_keV, rng):
    """Exact KN rejection in cosine; no physical-history rejection or retry cap."""
    W.require(type(intermediate_keV) in (int, float) and math.isfinite(intermediate_keV) and intermediate_keV > 0. and
              isinstance(rng, np.random.Generator), 'Use positive Ej in keV and an explicitly seeded NumPy generator.')
    x = intermediate_keV/photon.ELECTRON_REST_KEV
    attempts = 0
    while True:
        cosine = 2.*float(rng.integers(1, 2**53))/float(2**53)-1.
        ratio = 1./(1.+x*(1.-cosine))
        shape = ratio*ratio*(ratio+1./ratio-(1.-cosine*cosine))
        attempts += 1
        if 2.*float(rng.integers(1, 2**53))/float(2**53) < shape:
            recoil = x*(1.-cosine)
            deposit = intermediate_keV*recoil/(1.+recoil)
            outgoing = intermediate_keV-deposit
            return {'second_deposit_keV': deposit, 'outgoing_keV': outgoing, 'cosine': cosine,
                    'logq_energy': energy_logq(intermediate_keV, deposit), 'rejection_trials': attempts}


def proposal_model(crystal, branch, incident_keV, *, box=None):
    model = geometry.proposal_model(crystal, branch, incident_keV, box=box)
    model.update(kind=KIND, geometry_proposal_kind=geometry.KIND,
        second_deposit_support_keV=None,
        conditional_second_deposit_support_rule=('0 <= E2 <= Ej-Ej/(1+2*Ej/me), Ej=selected original atom intermediate_keV; '
                                                'me is the electron rest energy in keV.') if branch == 'escape' else None,
        energy_density_rule=('q_E2(E2|Ej)=existing normalized q_Eout(Ej-E2|Ej), keV^-1. '
                             '|dEout/dE2|=1; q_Eout includes |dcos(theta)/dEout|=me/Eout^2.'),
        continuous_density_rule='Unchanged geometry spatial/onset density; escape additionally multiplies the normalized conditional KN density at selected Ej.',
        energy_sampler='Independent declared PCG64 stream; uniform open cosine and height rejection using raw unpolarized KN shape <= 2. No retry cap.',
        unavailable_atom_rule='Retain the original unused uniform E2 placeholder when no atom is selectable, mark conditional energy not drawn and q unavailable; retain physical zeros/unknowns and original N.',
        proposal_scope='Separate proposal family with unchanged box-ray/onset and full original physical atom probabilities. No geometry, atom, rate-support or native rejection changes N. Never pool as the original uniform-E2 proposal.')
    return model


def logq(model, values, *, intermediate_keV=None):
    """Joint continuous q in mm^-6 ns^-1, additionally keV^-1 for escape."""
    if model['branch'] == 'absorption':
        return geometry.logq(model, values)
    values = np.asarray(values, dtype=float)
    W.require(values.shape == (8,) and np.isfinite(values).all(), 'Use the complete finite escape latent order.')
    spatial_model = {**model, 'branch': 'absorption', 'latent_order': model['latent_order'][:6]+model['latent_order'][-1:]}
    spatial = geometry.logq(spatial_model, np.r_[values[:6], values[-1]])
    return spatial+energy_logq(intermediate_keV, float(values[6]))


def evaluate_sample(sample, experiment, context, *, model, energy_rng):
    """Select the original atom before E2, then evaluate the physical target once."""
    row = dict(sample); first, second = row['r1_mm'], row['r2_mm']
    branch, line = row['branch'], row['incident_keV']; density = context['density']
    row.update(atom=None, atom_table=None, q_atom_mass=None, logq_atom=None,
        first_mm=first, second_mm=second, deposited_energies_keV=None,
        interaction_offsets_ns=[0., math.dist(first, second)/bridge.C_MM_PER_NS],
        physical_geometry_status='inside_ge', energy_proposal_status='not_applicable_absorption',
        logq_energy=None, energy_sample=None)
    if branch == 'escape':
        row.update(unused_uniform_second_deposit_keV=row['second_deposit_keV'], logq_continuous=None,
            proposal_density_status='unavailable_without_selected_atom', energy_proposal_status='not_drawn_without_selected_atom')
    normals, offsets = context['crystal']
    outside = next((f'{name}_vertex_outside_ge' for name, point in (('first', first), ('second', second))
                    if float(np.min(offsets-normals@np.asarray(point))) < -1e-9), None)
    if outside is not None:
        row.update(physical_geometry_status=outside, physical_branch_density=preparation._empty_branch(outside))
        return row
    if math.dist(first, second) == 0. or math.dist(experiment['source_mm'], first) == 0.:
        row['physical_branch_density'] = preparation._empty_branch('unknown_degenerate_latent_geometry', unknown=True)
        return row
    state = density.first_compton_state(experiment['source_mm'], first, second, line)
    table = density.conditional_atoms(context['kernel'], line, state['first_scatter_cosine'], model=context['angular_models'][line])
    row['atom_table'] = {'status': table['status'], 'angular_density_per_sr': table['angular_density_per_sr'],
        'atom_count': len(table['atoms']), 'conditional_mass': table['conditional_mass'],
        'atoms_sha256': bridge.storage.sha(bridge.storage.encoded(table['atoms']))}
    if table['angular_density_per_sr'] == 0.:
        row['physical_branch_density'] = preparation._empty_branch('zero_empirical_angular_density')
        return row
    if not table['atoms']:
        row['physical_branch_density'] = preparation._empty_branch(table['status'], unknown=True)
        return row
    atom = original.select_physical_atom(table, row['atom_uniform'])
    row.update(atom=atom, q_atom_mass=atom['q_atom_mass'], logq_atom=atom['logq_atom'])
    if branch == 'escape':
        drawn = sample_energy(atom['intermediate_keV'], energy_rng)
        values = list(row['latent_parameters']); values[6] = drawn['second_deposit_keV']
        row.update(second_deposit_keV=drawn['second_deposit_keV'], latent_parameters=values,
            logq_energy=drawn['logq_energy'], energy_sample=drawn, energy_proposal_status='sampled_conditional_kn',
            logq_continuous=logq(model, values, intermediate_keV=atom['intermediate_keV']), proposal_density_status='computed')
    second_energy = atom['intermediate_keV'] if branch == 'absorption' else row['second_deposit_keV']
    row['deposited_energies_keV'] = [atom['first_deposit_keV'], second_energy]
    evaluated = density.evaluate(crystal=context['crystal'], source_mm=experiment['source_mm'], first_mm=first, second_mm=second,
        incident_keV=line, kernel=context['kernel'], atom_index=atom['atom_index'], rate_at=context['rate_at'],
        outgoing_total=context['outgoing_total'], coefficient_support_keV=context['coefficient_support_keV'],
        second_deposit_keV=second_energy if branch == 'escape' else None, source_model=context['source_model'],
        azimuth_samples=experiment['azimuth_samples'], angular_model=context['angular_models'][line])
    row.update(physical_branch_density=evaluated[branch], physical_evaluation=evaluated)
    return row


def build_histories(experiment, context):
    histories = []; strata = []; models = {}; count = experiment['samples_per_stratum']
    box = geometry.covering_box(context['crystal'])
    for line_index, (line, line_mass) in enumerate(zip(experiment['incident_lines_keV'], experiment['line_masses'], strict=True)):
        for branch in experiment['branches']:
            stratum_ordinal = len(strata); seed = experiment['seeds'][stratum_ordinal]
            energy_seed = experiment['proposal']['energy_seeds'][stratum_ordinal]
            rng = np.random.Generator(np.random.PCG64(energy_seed)); energy_index = 0
            stratum_id = f'line-{line_index}:{branch}'
            model = proposal_model(context['crystal'], branch, line, box=box); models[stratum_id] = model
            draws = geometry.sample_stratum(model, count, seed, incident_keV=line, line_mass=line_mass, source_mm=experiment['source_mm'])
            strata.append({**draws['stratum'], 'stratum_id': stratum_id, 'stratum_ordinal': stratum_ordinal,
                'proposal_count': count, 'proposal_sha256': draws['proposal_sha256'], 'energy_seed': energy_seed,
                'energy_rng_used': branch == 'escape', 'proposal_kind': KIND})
            for sample in draws['samples']:
                row = evaluate_sample(sample, experiment, context, model=model, energy_rng=rng)
                row['energy_seed'] = energy_seed; row['energy_draw_index'] = None
                if row['energy_proposal_status'] == 'sampled_conditional_kn':
                    row['energy_draw_index'] = energy_index; energy_index += 1
                physical = row['physical_branch_density']; known = physical['log_density_per_emitted_photon']
                bound = physical['log_unknown_density_upper_bound']
                model_unknown = bool(known is None and physical['density_per_emitted_photon'] is None or
                                     bound is not None or physical['unknown_density_upper_bound'] is None)
                unknown = model_unknown or row['logq_continuous'] is None and known is not None
                shift = (-row['logq_continuous']-row['logq_atom']+math.log(line_mass)+math.log(1./60.)
                         if row['logq_continuous'] is not None and row['logq_atom'] is not None else None)
                weight = known+shift if known is not None and shift is not None else None
                upper = bound+shift if bound is not None and shift is not None else None
                status = 'unknown_physical_density' if unknown else 'weighted_known_history' if weight is not None else 'physical_zero'
                energies = row['deposited_energies_keV']; positive = energies is not None and all(math.isfinite(v) and v > 0. for v in energies)
                potential = weight is not None or unknown; requestable = bool(positive and potential)
                if potential and not positive and row['atom'] is not None:
                    status = 'unknown_native_point_deposit_support'
                ordinal = len(histories)
                row.update(history_id=f'trigger-{experiment["original_trigger_id"]}:{stratum_id}:draw-{sample["sample_index"]}',
                    stratum_id=stratum_id, stratum_ordinal=stratum_ordinal, draw_index=sample['sample_index'],
                    ordinal=ordinal, proposal_row_index=ordinal, sobol_row_index=None,
                    source_id='predeclared_measured_candidate_source', seed=seed, status=status,
                    native_requestable=requestable, native_support_status='not_evaluated' if requestable else 'not_requested',
                    physical_model_unknown=model_unknown, physical_unknown=unknown,
                    log_importance_weight_before_draw_average=weight, log_importance_weight=weight,
                    log_unknown_importance_upper_bound_before_draw_average=upper,
                    weight_rule='Original physical branch density - joint continuous q - original physical atom log mass + log(line_mass) + log(1/60 ns). Escape q includes normalized KN energy at selected intermediate Ej. Original stratum /N applies only during scoring; no extra branch or order factor.')
                histories.append(row)
    integral.stratum_census({'strata': strata, 'histories': histories})
    return histories, strata, models


def checked_experiment(path, reference):
    experiment = W.read(path); count = experiment['samples_per_stratum']; config = experiment['proposal']
    reference_experiment = W.read(original._bound(reference['experiment']))
    size = len(experiment['incident_lines_keV'])*len(experiment['branches'])
    seeds = experiment['seeds']; energy_seeds = config.get('energy_seeds', [])
    W.require(experiment.get('kind') == preparation.EXPERIMENT_KIND and type(count) is int and count > 0 and
              config.get('kind') == KIND and config.get('component_counts') == [count] and
              'atom_proposal_config' not in config and len(seeds) == len(energy_seeds) == size and
              len(set(seeds+energy_seeds)) == 2*size and
              all(type(seed) is int and 0 <= seed < 2**64 for seed in seeds+energy_seeds),
              'Declare independent uint64 geometry and energy seeds, original N and the one-component conditional KN proposal.')
    for name in ('original_trigger_id', 'source_mm', 'physical_inputs'):
        W.require(experiment[name] == reference[name], 'Keep the sealed reference '+name+'.')
    for name in ('incident_lines_keV', 'line_masses', 'branches', 'azimuth_samples', 'first_interaction_onset_prior'):
        W.require(experiment[name] == reference_experiment[name], 'Keep the original physical target '+name+'.')
    W.require(experiment['first_interaction_onset_prior'] == {'bounds_ns': ONSET_SUPPORT_NS, 'density_per_ns': 1./60.},
              'Keep the original uniform [-40,20] ns onset target and proposal.')
    for item in preparation.flat_bindings(experiment):
        original._bound(item)
    for ref, digest in experiment.get('source_sha256', {}).items():
        W.require(W.sha(W.safe_path(W.ROOT, ref)) == digest, 'Declared KN proposal source changed: '+ref)
    return experiment


def prepare(output, experiment_path, reference_prefix):
    """Write one new compatible latent plan without changing frozen producers."""
    output = Path(output).resolve(); experiment_path = Path(experiment_path).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local' and
              all(not (output/name).exists() for name in ('plan.json', 'native-request.json', 'native-complete.json')),
              'Preserve existing evidence; KN preparation needs a new project-local plan.')
    reference_prefix, reference = integral.checked(reference_prefix)
    experiment_binding = original.binding(experiment_path); experiment = checked_experiment(experiment_path, reference)
    context = preparation.load_physical_context(experiment)
    histories, strata, models = build_histories(experiment, context)
    sources = preparation.source_hashes(context)
    for path in (Path(__file__), Path(geometry.__file__), Path(photon.__file__)):
        sources[path.resolve().relative_to(W.ROOT).as_posix()] = W.sha(path)
    fit = {name: reference['fit'][name] for name in ('kind', 'original_trigger_id', 'bindings', 'source_adc_identity', 'position_frame')}
    inputs = preparation.flat_bindings(original.binding(reference_prefix/'plan.json'), experiment_binding, experiment,
        fit['bindings'], fit['source_adc_identity'], reference['observation'], reference['native_ready_binding'])
    for item in inputs:
        original._bound(item)
    W.require(W.sha(experiment_path) == experiment_binding['sha256'], 'Experiment changed during KN preparation.')
    plan = {name: reference[name] for name in ('native_response_identity', 'native_channels', 'native_ready_binding',
        'sample_time_from_trigger_ns', 'observation', 'codesref', 'onset_support_ns', 'original_trigger_id', 'source_mm')}
    plan.update(kind=integral.KIND, experiment=experiment_binding, input_bindings=inputs, source_sha256=sources,
        physical_inputs=experiment['physical_inputs'], source_choice=experiment['source_choice'],
        reference_prefix_binding=original.binding(reference_prefix/'plan.json'), fit=fit, histories=histories, strata=strata, proposals=models,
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
    parser.add_argument('--output', type=Path, required=True); parser.add_argument('--experiment', type=Path, required=True)
    parser.add_argument('--reference-prefix', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.output, args.experiment, args.reference_prefix), allow_nan=False))


if __name__ == '__main__':
    main()
