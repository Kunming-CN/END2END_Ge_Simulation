"""Prototype common-source inference for an explicitly weighted two-line cobalt photon mixture."""

import argparse
from copy import copy
import math
from pathlib import Path
import time
from types import SimpleNamespace

import numpy as np
from scipy.special import logsumexp

import gegi_candidate_empirical_continuous as single
import scenario_workflow as W


LINES = (1173.228, 1332.492)


def emission_weights(values):
    weights = np.asarray(values, dtype=float)
    W.require(weights.shape == (2,) and np.isfinite(weights).all() and (weights >= 0.).all()
              and weights.sum() > 0., 'Declare two nonnegative relative pre-selection photon emission weights')
    return weights/weights.sum()


def log_line_mixture(line_log_densities, weights):
    """Marginalize the unknown line separately for each event, before conditioning."""
    values = np.asarray(line_log_densities, dtype=float)
    active = weights > 0.
    shape = (int(active.sum()),) + (1,)*(values.ndim-1)
    return logsumexp(values[active]+np.log(weights[active]).reshape(shape), axis=0)


def conditional_line_weights(weights, topology_masses):
    terms = weights*np.asarray(topology_masses)
    return terms/terms.sum()


class JointResponse:
    def __init__(self, data, ids, weights):
        self.crystal, self.ids, self.weights = data.crystal, ids, weights
        self.source_model = getattr(data,'source_model',None)
        self.energy_selection = getattr(data,'energy_selection',None)
        self.components = []
        for line, weight in zip(LINES, weights, strict=True):
            if weight == 0.:
                self.components.append(None)
                continue
            base = single.CandidateResponse(data, line, ids)
            events = {}
            for tid in ids:
                event = copy(base)
                event.ids, event.branches, event.cache = [tid], {tid:base.branches[tid]}, {}
                event.unknown_position_mass = {tid:base.unknown_position_mass[tid]}
                events[tid] = event
            self.components.append(events)
        self.cache = {}
        self.unavailable_evaluations = 0

    def event_lines(self, point):
        values = np.full((len(LINES), len(self.ids)), -np.inf)
        for j, events in enumerate(self.components):
            if events is None:
                continue
            for k, tid in enumerate(self.ids):
                value = events[tid].at(point)
                if value is None:
                    return None
                values[j,k] = value
        return values

    def at(self, point):
        key = tuple(map(float, point))
        if key not in self.cache:
            values = self.event_lines(point)
            self.cache[key] = float(np.sum(log_line_mixture(values, self.weights))) if values is not None else None
            self.unavailable_evaluations += int(values is None)
        return self.cache[key]


class JointNormalizers:
    def __init__(self, data, weights, validation_seeds):
        self.weights = weights
        self.components = [single.Normalizers(data, line, validation_seeds) if weight else None
                           for line,weight in zip(LINES, weights, strict=True)]
        represented = next(norm for norm in self.components if norm is not None)
        self.original, self.validation, self.powers = represented.original, represented.validation, represented.powers

    @property
    def computed(self):
        return sum(norm.computed for norm in self.components if norm is not None)

    def line_masses(self, point, power, seeds):
        return np.asarray([norm.at(point,power,seeds) if norm is not None else np.zeros(len(seeds))
                           for norm in self.components])

    def at(self, point, power, seeds):
        return (self.weights @ self.line_masses(point,power,seeds)).tolist()


def joint_grid(data, prepared, score, args, weights):
    path = args.numerator.parent/prepared['dataset']['name']
    W.require(W.sha(path) == prepared['dataset']['sha256'] == score['input_sha256']['arrays'],
              'Use the same exact numerator arrays as the retained separate-line diagnostic')
    _, _, normal = single.grid_score.normalization_grid(data.normalization, data.indexed)
    cases = normal['normalization_cases']
    groups = score['measured_analysis']['measured_groups']
    chosen = args.cohort or list(groups)
    W.require(len(set(chosen)) == len(chosen) and set(chosen) <= groups.keys(), 'Select distinct saved measured cohorts')
    selected_ids = sorted({tid for label in chosen for tid in groups[label]['selected_original_trigger_ids']})
    lines = [line for line,w in zip(LINES,weights,strict=True) if w > 0.]
    with np.load(path, allow_pickle=False) as arrays:
        events, values = single.grid_score.score.prepare_events(data.indexed,
            arrays[single.response.FIELDS[0]], arrays[single.response.FIELDS[1]], lines, np.arange(len(cases)))
    supported = [tid for tid in selected_ids if events[tid]['diagnostic_complete']]
    group = dict(selected_original_trigger_ids=selected_ids, fixed_supported_trigger_ids=supported,
        unknown_trigger_ids=[tid for tid in selected_ids if tid not in supported],
        selected_input_cohorts={label:groups[label]['selected_original_trigger_ids'] for label in chosen},
        repeated_cohort_memberships=sum(len(groups[label]['selected_original_trigger_ids']) for label in chosen)-len(selected_ids))
    W.require(supported, 'The selected IDs have no complete positive-weight two-line response')
    log_values = np.full((len(LINES),len(supported),len(cases)), -np.inf)
    for j,line in enumerate(LINES):
        if weights[j] > 0.:
            log_values[j] = [values[tid,line] for tid in supported]
    raw = np.sum(log_line_mixture(log_values, weights), axis=0)
    components = [single.grid_score.score.point_probabilities(cases,line) for line in LINES]
    fine, coarse, gap, by_seed = [sum(weights[j]*components[j][i] for j in range(len(LINES))) for i in range(4)]
    W.require(components[0][4] == components[1][4], 'Both lines must share matching independent Sobol streams')
    count = len(supported)
    fine_score, coarse_score = raw-count*np.log(fine), raw-count*np.log(coarse)
    seed_score = raw[:,None]-count*np.log(by_seed)
    characterize = single.grid_score.score.characterize_grid
    full = characterize(cases,raw,fine_score,coarse_score,seed_score,np.arange(len(cases)))
    external = np.asarray([i for i,p in enumerate(cases) if p['source_region']=='outside_ge'])
    grid = dict(full, external_geometric_view=characterize(cases,raw,fine_score,coarse_score,seed_score,external)
        if 0<len(external)<len(cases) else None,
        grid_scores=dict(grid_indices=[p['grid_index'] for p in cases], joint_log_score=raw.tolist(),
            normalized_known_mass_log_score=fine_score.tolist(), normalized_coarse_log_score=coarse_score.tolist(),
            normalized_seed_log_scores=seed_score.tolist(), known_topology_probability=fine.tolist(),
            normalized_with_missing_exit_upper_bound_log_score=(raw-count*np.log(fine+gap)).tolist()))
    return group, grid


def allocation_diagnostics(resp, norm, point):
    logs = resp.event_lines(point)
    mixed = log_line_mixture(logs, resp.weights)
    with np.errstate(divide='ignore'):
        posterior = np.exp(logs+np.log(resp.weights)[:,None]-mixed)
    masses = norm.line_masses(point,norm.powers[-1],norm.original).mean(axis=1)
    result = dict(pre_selection_photon_weights=resp.weights.tolist(), ideal_topology_masses=masses.tolist(),
        conditional_line_weights_given_ideal_topology=conditional_line_weights(resp.weights,masses).tolist(),
        event_line_probabilities=[dict(original_trigger_id=tid, probabilities=posterior[:,i].tolist())
                                  for i,tid in enumerate(resp.ids)],
        interpretation='Latent-line probabilities under this declared single-photon response model; '
                       'not identified isotope histories or calibrated experimental probabilities.')
    if resp.source_model is not None or resp.energy_selection is not None:
        result['modeled_topology_masses'] = result.pop('ideal_topology_masses')
        result['conditional_line_weights_given_modeled_topology'] = result.pop('conditional_line_weights_given_ideal_topology')
    return result


def run(args):
    started = time.perf_counter()
    W.require(not args.output.exists() and args.starts > 0 and args.max_evals > 0 and args.profile_max_evals > 0
              and math.isfinite(args.angular_step) and args.angular_step > 0., 'Use fresh output and positive optimizer settings')
    weights = emission_weights(args.emission_weights)
    data, old_score, calibration = single.inputs(args)
    W.require(set(LINES) <= set(data.normalization['recipe']['line_energies_keV']),
              'A common cobalt source requires exact matching normalizers for both cobalt lines')
    group, grid = joint_grid(data,W.read(args.numerator),old_score,args,weights)
    radii = data.indexed['trial_grid']['radii_mm']
    W.require(args.profile_shells is None or (len(set(args.profile_shells)) == len(args.profile_shells)
        and all(0 <= i < len(radii) for i in args.profile_shells)), 'Choose distinct declared radial shell indices')
    scope = SimpleNamespace(**vars(data))
    scope.indexed = dict(data.indexed, branch_rows=[row for row in data.indexed['branch_rows']
        if row['original_trigger_id'] in group['fixed_supported_trigger_ids'] and row['incident_keV'] in LINES])
    extension = single.preparation.complete_escape_bank(scope,args.output.with_name(args.output.stem+'-escape.sqlite'),calibration)
    norm = JointNormalizers(data,weights,args.validation_seeds)
    resp = JointResponse(data,group['fixed_supported_trigger_ids'],weights)
    fitted = single.fit_profile(data,group,grid,resp,norm,args)
    selected = np.asarray(fitted['selected']['source_mm'])
    blind = dict(incident_lines_keV=list(LINES), emission_weights=weights.tolist(), event_selection=group,
        joint_grid=grid, continuous_fit=fitted, latent_lines_at_selected_source=allocation_diagnostics(resp,norm,selected),
        candidate_inputs=data.indexed.get('candidate_inputs'), population=data.indexed.get('population'),
        observation_model='One incident photon per candidate, with an unknown independent line label and one common source '
            'position. Each event numerator sums the pre-selection emission-weighted line responses. The denominator sums '
            'the same weighted ideal topology masses. All original pairing/order alternatives remain; repeated cohort '
            'memberships are counted once. No source truth or event-wise line assignment enters fitting.',
        limitations='Configured relative photon weights are a modeling choice, not measured nuclear branching fractions '
            'or post-selection line priors. This is not a complete cobalt nuclear cascade likelihood: same-parent '
            'two-photon events, coincidences and overlapping emissions remain outside the independent single-photon '
            'candidate model. Position covariance is unknown or unpropagated; passive materials and ADC candidate selection '
            'are uncalibrated. Profiles and latent-line weights are not calibrated confidence statements. Research prototype; '
            'not a calibrated student default.')
    result = dict(kind='gegi_candidate_joint_cobalt_source_prototype_v1', blind_sha256=W.digest(blind), measured_analysis=blind,
        input_sha256={name:W.sha(getattr(args,name)) for name in
            ('imaging','archive','numerator','index','normalization','score','kernel','geometry','grid')},
        retained_separate_line_diagnostic_sha256=W.sha(args.score), calibration=calibration,
        settings={key:getattr(args,key) for key in ('emission_weights','cohort','starts','max_evals','profile_max_evals',
            'angular_step','profile_shells','validation_seeds')}, angular_support_extension=extension,
        elapsed_seconds=time.perf_counter()-started,
        source_sha256={Path(p).name:W.sha(p) for p in (__file__,single.__file__,single.preparation.__file__,
            single.response.__file__,single.normalization.__file__)})
    if data.source_model is not None:
        blind['source_response'] = data.source_model.describe()
        blind['observation_model'] = blind['observation_model'].replace('weighted ideal topology masses',
            'weighted topology masses with matching incident unscattered Al/air transmission')
        blind['limitations'] = blind['limitations'].replace('passive materials and ADC candidate selection',
            'passive-scattered response and ADC candidate selection')
        result['blind_sha256'] = W.digest(blind)
        result['source_sha256'][Path(single.passive.__file__).name] = W.sha(single.passive.__file__)
    if data.energy_selection is not None:
        blind['energy_selection'] = data.energy_selection.describe()
        blind['observation_model'] += (' The same independent-Gaussian measured-energy threshold/window is '
            'integrated in both line normalizers and imposed on each observed numerator branch.')
        result['blind_sha256'] = W.digest(blind)
        result['input_sha256']['energy_selection'] = W.sha(args.energy_selection)
        result['source_sha256'][Path(single.energy_selection.__file__).name] = W.sha(single.energy_selection.__file__)
    if data.indexed.get('position_quadrature',False):
        blind['position_response'] = data.indexed.get('position_response')
        blind['limitations'] = blind['limitations'].replace('Position covariance is unknown or unpropagated;',
            'Declared conditional local position cubature is a response sensitivity, not a full ADC likelihood;')
        result['blind_sha256'] = W.digest(blind)
        result['source_sha256'][Path(single.position_measure.__file__).name] = W.sha(single.position_measure.__file__)
    single.response.write(args.output,result)
    print(dict(original_trigger_ids=resp.ids, selected_mm=selected.tolist(),
        radial_boundary_status=fitted['radial_boundary_status'], elapsed_seconds=result['elapsed_seconds']),flush=True)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('imaging','archive','numerator','index','normalization','score','kernel','geometry','grid','output'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--rate-table',type=Path,action='append',required=True)
    p.add_argument('--escape-bank',type=Path,action='append',default=[])
    p.add_argument('--cohort',action='append')
    p.add_argument('--emission-weights',type=float,nargs=2,default=[.5,.5],metavar=('CO1173','CO1332'))
    p.add_argument('--starts',type=int,default=4)
    p.add_argument('--max-evals',type=int,default=190)
    p.add_argument('--profile-max-evals',type=int,default=100)
    p.add_argument('--angular-step',type=float,default=.12)
    p.add_argument('--profile-shell',type=int,dest='profile_shells',action='append')
    p.add_argument('--validation-seeds',type=int,nargs='+',default=[6100,6101,6102,6103])
    single.passive.add_arguments(p)
    single.energy_selection.add_arguments(p)
    run(p.parse_args())


if __name__ == '__main__':
    main()
