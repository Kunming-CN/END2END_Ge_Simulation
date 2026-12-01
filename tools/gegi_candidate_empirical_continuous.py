"""Fit saved candidate sources with continuous empirical photon responses and matching masses."""

import argparse
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import time
from types import SimpleNamespace

import numpy as np

import gegi_cached_empirical_normalization as normalization
import gegi_candidate_empirical_prepare as preparation
import gegi_candidate_empirical_score as grid_score
import gegi_empirical_measured_grid as response
import gegi_ideal_forward_continuous as continuous
import gegi_passive_source as passive
import gegi_joint_position_measure as position_measure
import gegi_measured_energy_selection as energy_selection
import scenario_workflow as W


class Normalizers:
    """Use the same archived empirical atom measure at fresh source coordinates."""
    def __init__(self, data, line, validation_seeds):
        recipe = data.normalization['recipe']
        self.crystal, self.line = data.crystal, line
        self.source_model = getattr(data,'source_model',None)
        self.original, self.validation = tuple(recipe['seeds']), tuple(validation_seeds)
        self.powers = tuple(recipe['sample_powers'])
        W.require(not set(self.original) & set(self.validation) and len(set(self.validation)) == len(self.validation),
                  'Numerical validation needs independent, distinct Sobol seeds')
        selection = getattr(data,'energy_selection',None)
        streams = energy_selection.prepare_streams(data.kernel,[line],self.powers,
            self.original+self.validation,data.rates,selection,data.sigma_first,
            getattr(data,'sigma_second',data.sigma_first)) if selection is not None else normalization.prepare_streams(
                data.kernel,[line],self.powers,self.original+self.validation,data.rates)
        self.streams = {}
        for seed, draws, factors in streams:
            if seed in self.original:
                W.require(hashlib.sha256(draws.astype('<f8').tobytes()).hexdigest() == recipe['stream_sha256'][str(seed)],
                          'The continuous normalizer must use the archived Sobol streams')
            for power in self.powers:
                n = 2**power
                self.streams[seed, power] = (draws[:n], {k:v[:n] if isinstance(v, np.ndarray) else v
                                                       for k,v in factors[line].items()})
        self.cache = {}
        self.computed = 0

    def at(self, point, power, seeds):
        p = tuple(map(float, point))
        values = []
        for seed in seeds:
            key = p, power, seed
            if key not in self.cache:
                draws, factors = self.streams[seed, power]
                rays = normalization.empirical.ideal_shared.first_rays(self.crystal, np.asarray(p), draws)
                weights, _ = normalization.transmitted_weights(self.crystal,rays,factors,self.line,self.source_model)
                weights = energy_selection.selected_weights(weights,factors)
                averages = weights.mean(axis=0)
                self.cache[key] = float(averages[1]+averages[2])
                self.computed += 1
            values.append(self.cache[key])
        return values


class CandidateResponse:
    def __init__(self, data, line, ids):
        self.crystal, self.kernel, self.sigma = data.crystal, data.kernel, data.sigma_first
        self.line, self.ids = line, ids
        self.source_model = getattr(data,'source_model',None)
        self.position_quadrature = data.indexed.get('position_quadrature',False)
        self.energy_selection = getattr(data,'energy_selection',None)
        self.rate_at, _ = preparation.BANK.trial.rate_functions(data.rates)
        energies = sorted(data.rates)
        self.rate_vectors = (np.log(energies), np.log([data.rates[e].photoelectric_per_mm for e in energies]),
                             np.log([data.rates[e].total_per_mm for e in energies]))
        weights = {(r['original_trigger_id'], p['pair_index']):p['original_pair_mass']
                   for r in data.indexed['measured_triggers'] for p in r['pairs']}
        if self.energy_selection is not None:
            for trigger in data.indexed['measured_triggers']:
                if trigger['original_trigger_id'] not in ids:
                    continue
                observations = [p['measured_site_energies_keV'] for p in trigger['pairs'] if p['original_pair_mass']]
                if observations and all(energies is not None for energies in observations):
                    W.require(any(self.energy_selection.contains(*energies) for energies in observations),
                        f"Original trigger {trigger['original_trigger_id']}: outside_declared_energy_selection; "
                        'retain the ID and correct the declared selection/input cohort')
        self.branches = {tid: [] for tid in ids}
        self.unknown_position_mass = {tid:0. for tid in ids}
        if self.position_quadrature:
            self.branches,self.unknown_position_mass = position_measure.compile_candidate_branches(data,line,ids)
        for row in data.indexed['branch_rows']:
            if self.position_quadrature:
                break
            tid = row['original_trigger_id']
            weight = weights[tid, row['pair_index']]
            if tid not in self.branches or row['incident_keV'] != line or not weight:
                continue
            W.require(row['geometry_status'] == 'available_geometry', 'The fixed supported cohort has unknown geometry')
            key = row['curve_key']
            self.branches[tid].append((row, weight/2., data.closed[key][0]['model'],
                                       response.compiled_segments(data.closed[key])))
        W.require(all(math.isclose(math.fsum(v[1] for v in rows)+self.unknown_position_mass[tid],
                      1., rel_tol=0., abs_tol=2e-12) for tid,rows in self.branches.items()),
                      'Retain complete original pair/order/unknown-position mass for every scored trigger')
        self.cache = {}
        self.unavailable_evaluations = 0

    def at(self, point):
        key = tuple(map(float, point))
        if key in self.cache:
            return self.cache[key]
        if any(self.unknown_position_mass.values()):
            self.cache[key] = None
            self.unavailable_evaluations += 1
            return None
        event_scores = []
        for tid in self.ids:
            weights, absorption, escape = [], [], []
            for branch, weight, model, curves in self.branches[tid]:
                if self.energy_selection is not None and not self.energy_selection.contains(
                    branch['measured_first_site_keV'],model['measured_second_site_keV']):
                    weights.append(weight)
                    absorption.append(np.array([-np.inf]))
                    escape.append(np.array([-np.inf]))
                    continue
                arrival = preparation.arrival.first_compton_arrival(self.crystal, point,
                    model['first_fitted_mm'], self.rate_at(self.line),
                    source_model=self.source_model,incident_keV=self.line)
                if arrival['density_status'] != 'computed':
                    self.cache[key] = None
                    self.unavailable_evaluations += 1
                    return None
                cosine, length = response.cosine_at(model, np.asarray([point]))
                factors, missing = response.branch_factors(self.kernel, self.line, cosine, length,
                    branch['measured_first_site_keV'], self.sigma, model, curves, self.rate_vectors)
                if missing[0] > 0.:
                    self.cache[key] = None
                    self.unavailable_evaluations += 1
                    return None
                first = arrival['log_first_compton_per_emitted_photon_mm3']
                weights.append(weight)
                absorption.append(factors[0]+first)
                escape.append(factors[1]+first)
            score, _ = grid_score.score.event_mixture(weights, absorption, escape)
            if not np.isfinite(score[0]):
                self.cache[key] = None
                self.unavailable_evaluations += 1
                return None
            event_scores.append(float(score[0]))
        self.cache[key] = float(np.sum(event_scores))
        return self.cache[key]


def objective(resp, norm, point, power, seeds):
    if not continuous.exterior(resp.crystal, point) or (
        getattr(resp,'source_model',None) is not None and not resp.source_model.admissible(point)):
        return None
    raw = resp.at(point)
    if raw is None:
        return None
    masses = norm.at(point, power, seeds)
    if not all(v > 0. for v in masses):
        return None
    n = len(resp.ids)
    mean = float(np.mean(masses))
    return dict(raw_log_score=raw, known_mass=mean, masses=masses, log_score=raw-n*math.log(mean),
                per_scramble_log_scores=[raw-n*math.log(v) for v in masses])


def matched_grid(data, resp, norm):
    """Recompute blind grid ranks under the opted-in response and its own mass.

    Keep every declared point, with an explicit domain/availability status;
    legacy ideal scores cannot rank starts for a different physical model.
    """
    scores, statuses = [], []
    for point in data.points:
        if not continuous.exterior(resp.crystal,point) or (resp.source_model is not None and
            not resp.source_model.admissible(point)):
            value,status = None,'outside_canonical_source_domain' if resp.source_model is not None else 'inside_ge'
        else:
            value = objective(resp,norm,point,norm.powers[-1],norm.original)
            status = 'computed' if value is not None else 'candidate_response_unavailable'
        scores.append(value['log_score'] if value is not None else None)
        statuses.append(status)
    ranks = np.asarray([-np.inf if v is None else v for v in scores])
    W.require(np.isfinite(ranks).any(),'The declared grid has no complete candidate response in the canonical source domain')
    best = int(np.argmax(ranks))
    return dict(external_geometric_view=None,highest_tested_grid_index=best,
        grid_scores=dict(grid_indices=list(range(len(scores))),normalized_known_mass_log_score=scores),
        point_statuses=statuses,source_response=resp.source_model.describe() if resp.source_model is not None else 'ideal',
        energy_selection=resp.energy_selection.describe() if resp.energy_selection is not None else None)


def refine_profile_best(resp, norm, radii, initial_fine_fit, profile, cfg):
    """Keep the best already evaluated fine solution, then refine a better radial witness."""
    selected = initial_fine_fit['best']
    available = [row['selected'] for row in profile if row['selected'] is not None]
    strongest = max([selected, *available], key=lambda row:row['log_score'])
    restart = None
    if strongest['log_score'] > selected['log_score']:
        # Profile records also contain independent numerical checks. They are
        # diagnostics, not optimization inputs or selection criteria.
        selected = {key:strongest[key] for key in selected}
        restart = continuous.local_fit(
            lambda p:objective(resp, norm, p, norm.powers[-1], norm.original),
            selected['source_mm'], radii, cfg.max_evals, cfg.angular_step/4)
        if restart['best'] is not None and restart['best']['log_score'] > selected['log_score']:
            selected = restart['best']
    updated = [dict(row, score_drop_from_selected=selected['log_score']-row['selected']['log_score']
                    if row['selected'] is not None else None) for row in profile]
    return dict(selected=selected, initial_fine_fit=initial_fine_fit,
                fine_fit=restart or initial_fine_fit, profile_refinement=restart, radial_profile=updated)


def fit_profile(data, group, grid, resp, norm, cfg):
    points = data.points
    radii = data.indexed['trial_grid']['radii_mm']
    W.require(data.indexed['trial_grid']['origin_mm'] == [0., 0., 0.],
              'The reused radial coordinates require the declared detector-centered origin')
    nd = len(data.indexed['trial_grid']['unit_vectors'])
    coarse, fine = norm.powers
    def training(p, power=coarse):
        return objective(resp, norm, p, power, norm.original)
    def assess(value):
        if value is None:
            return None
        point = np.asarray(value['source_mm'])
        return dict(value, independent_coarse=objective(resp, norm, point, coarse, norm.validation),
                    independent_fine=objective(resp, norm, point, fine, norm.validation))
    matched = matched_grid(data,resp,norm) if (getattr(resp,'source_model',None) is not None or
        getattr(resp,'energy_selection',None) is not None) else None
    if matched is not None:
        grid = matched
    external = [continuous.exterior(data.crystal,p) and
        (getattr(resp,'source_model',None) is None or resp.source_model.admissible(p)) for p in points]
    ranks = None if matched is None else np.asarray([-np.inf if v is None else v
        for v in grid['grid_scores']['normalized_known_mass_log_score']])
    starts = continuous.chosen_indices(grid,points,external,nd,cfg.starts,ranks=ranks)
    parity = []
    for j in starts:
        actual = training(points[j], fine)
        expected = grid['grid_scores']['normalized_known_mass_log_score'][j]
        difference = abs(actual['log_score']-expected) if actual is not None else math.inf
        W.require(difference < 1e-8, 'Fresh continuous photon response and normalizer differ at the saved grid start')
        parity.append(dict(grid_index=j, absolute_score_difference=difference))
    tries = [continuous.local_fit(training, points[j], radii, cfg.max_evals, cfg.angular_step) for j in starts]
    best = continuous.best_attempt(tries)
    W.require(best is not None, 'No complete continuous response at the fixed supported blind starts')
    fine_fit = continuous.local_fit(lambda p: training(p, fine), best['source_mm'], radii,
                                     cfg.max_evals, cfg.angular_step/4)
    selected = fine_fit['best']
    W.require(selected is not None, 'The fine continuous source response is unavailable')
    profile = []
    shells = cfg.profile_shells if cfg.profile_shells is not None else list(range(len(radii)))
    for shell in shells:
        picks = continuous.chosen_indices(grid,points,external,nd,1,shell=shell,ranks=ranks)
        directions = [points[i] for i in picks]+[selected['source_mm']]
        fits = [continuous.local_fit(training, p, radii, cfg.profile_max_evals, cfg.angular_step, radius=radii[shell])
                for p in directions]
        found = continuous.best_attempt(fits)
        if found is not None:
            fine_profile = continuous.local_fit(lambda p:training(p, fine), found['source_mm'], radii,
                cfg.profile_max_evals, cfg.angular_step/4, radius=radii[shell])
            found = fine_profile['best']
        else:
            fine_profile = None
        profile.append(dict(radial_index=shell, radius_mm=radii[shell], direction_fits=fits,
                            fine_fit=fine_profile, selected=assess(found),
                            score_drop_from_selected=selected['log_score']-found['log_score'] if found else None))
    refined = refine_profile_best(resp, norm, radii, fine_fit, profile, cfg)
    selected = refined['selected']
    radius = selected['center_distance_mm']
    boundary = 'minimum_tested_radius' if math.isclose(radius, radii[0], rel_tol=1e-6) else (
        'maximum_tested_radius' if math.isclose(radius, radii[-1], rel_tol=1e-6) else 'radial_interior')
    result = dict(fixed_supported_trigger_ids=resp.ids, unknown_trigger_ids=group['unknown_trigger_ids'],
        frozen_grid_parity=parity, coarse_multistart=tries, fine_fit=refined['fine_fit'], selected=assess(selected),
        initial_fine_fit=refined['initial_fine_fit'], profile_refinement=refined['profile_refinement'],
        radial_boundary_status=boundary, radial_profile=refined['radial_profile'],
        profile_scope='all_declared_radii' if len(shells)==len(radii) else 'explicit_selected_radii',
        computed_response_points=len(resp.cache), unknown_response_points=resp.unavailable_evaluations,
        computed_normalizer_points_by_seed_power=norm.computed)
    if matched is not None:
        result['matched_source_grid'] = matched
        result['grid_parity_reference'] = 'fresh_opted_in_model_grid; legacy ideal scores are retained separately'
        result['source_domain_by_radial_shell'] = [dict(radial_index=i,radius_mm=r,
            admissible_declared_points=sum(external[i*nd:(i+1)*nd]),declared_points=nd)
            for i,r in enumerate(radii)]
    if getattr(resp,'source_model',None) is not None:
        result['selected_source_domain'] = resp.source_model.clearances_mm(selected['source_mm'])
    return result


def inputs(args):
    prepared, indexed, normal, score, kernel = (W.read(p) for p in
        (args.numerator, args.index, args.normalization, args.score, args.kernel))
    W.require(prepared['input_sha256'].get(args.index.name) == W.sha(args.index) and
              prepared['input_sha256'].get(args.normalization.name) == W.sha(args.normalization) and
              score['input_sha256']['numerator'] == W.sha(args.numerator) and
              score['input_sha256']['index'] == W.sha(args.index) and score['input_sha256']['normalization'] == W.sha(args.normalization)
              and score['blind_sha256'] == W.digest(score['measured_analysis']),
              'Use a sealed candidate grid score with its exact prepared inputs and empirical normalizer')
    grid_score.validate_candidates(args.imaging, args.archive, indexed['measured_triggers'])
    rates, basis = preparation.coefficient_inputs(args.rate_table, args.geometry, args.kernel, normal, args.grid)
    W.require(basis == indexed['basis'], 'Continuous and prepared rate bases differ')
    points, region, _ = grid_score.normalization_grid(normal, indexed)
    crystal = preparation.photon.ge_halfspaces_from_gdml(args.geometry)
    plan = W.read(args.grid)
    rows, models = preparation.geometry_index(indexed['measured_triggers'],crystal,plan['sigma_second_keV'],
        position_quadrature=indexed.get('position_quadrature',False))
    W.require(rows == indexed['branch_rows'], 'Continuous ordered geometry differs from the prepared saved fits')
    calibration = dict(kernel=W.sha(args.kernel), geometry=W.sha(args.geometry), rates=sorted(W.sha(p) for p in args.rate_table))
    banks = list(args.escape_bank)
    generated = prepared.get('generated_escape_bank')
    if generated:
        path = args.numerator.parent/generated['name']
        W.require(W.sha(path) == generated['sha256'], 'The generated prepared escape bank changed')
        if path not in banks:
            banks.append(path)
    closed = preparation.known_curves(banks, models, basis, normal['recipe']['rate_extensions'], calibration, W.sha(args.normalization))
    data = SimpleNamespace(indexed=indexed, normalization=normal, normalization_sha256=W.sha(args.normalization),
        points=points, region=region, crystal=crystal, rates=rates, kernel=kernel, closed=closed,
        sigma_first=plan['sigma_first_keV'],sigma_second=plan['sigma_second_keV'],full_angular_support=True)
    data.source_model = passive.from_args(args,normal['recipe']['line_energies_keV'])
    data.energy_selection = energy_selection.from_args(args)
    return data, score, calibration


def run(args):
    start = time.perf_counter()
    W.require(not args.output.exists() and args.starts > 0 and args.max_evals > 0 and args.profile_max_evals > 0
              and math.isfinite(args.angular_step) and args.angular_step > 0., 'Use fresh output and positive optimizer settings')
    data, score, calibration = inputs(args)
    groups = score['measured_analysis']['measured_groups']
    selected = args.cohort or list(groups)
    W.require(len(set(selected)) == len(selected) and set(selected) <= groups.keys(), 'Choose distinct saved measured cohorts')
    lines = args.line or data.normalization['recipe']['line_energies_keV']
    W.require(len(set(lines)) == len(lines) and set(lines) <= set(data.normalization['recipe']['line_energies_keV']),
              'Choose exact incident lines represented by the matching empirical normalizer')
    radii = data.indexed['trial_grid']['radii_mm']
    W.require(args.profile_shells is None or (len(set(args.profile_shells)) == len(args.profile_shells) and
              all(0 <= i < len(radii) for i in args.profile_shells)), 'Choose distinct declared radial shell indices')
    # Only the selected fixed supported IDs require all-angle continuation.
    ids = {i for label in selected for i in groups[label]['fixed_supported_trigger_ids']}
    scoped = SimpleNamespace(**vars(data))
    scoped.indexed = dict(data.indexed, branch_rows=[r for r in data.indexed['branch_rows']
        if r['original_trigger_id'] in ids and r['incident_keV'] in lines])
    extension = preparation.complete_escape_bank(scoped, args.output.with_name(args.output.stem+'-escape.sqlite'), calibration)
    checkpoint = args.output.with_suffix('.sqlite')
    recipe = dict(kind='gegi_candidate_continuous_empirical_source_v1',
        input_sha256={name:W.sha(getattr(args, name)) for name in
            ('imaging','archive','numerator','index','normalization','score','kernel','geometry','grid')},
        calibration=calibration, cohorts=selected, incident_lines_keV=lines,
        settings={k:getattr(args,k) for k in ('starts','max_evals','profile_max_evals','angular_step','profile_shells','validation_seeds')},
        source_sha256={Path(p).name:W.sha(p) for p in (__file__, preparation.__file__, response.__file__,
            normalization.__file__, continuous.__file__)})
    if data.source_model is not None:
        recipe['source_response'] = data.source_model.describe()
        recipe['source_sha256'][Path(passive.__file__).name] = W.sha(passive.__file__)
    if data.energy_selection is not None:
        recipe['energy_selection'] = data.energy_selection.describe()
        recipe['input_sha256']['energy_selection'] = W.sha(args.energy_selection)
        recipe['source_sha256'][Path(energy_selection.__file__).name] = W.sha(energy_selection.__file__)
    if data.indexed.get('position_quadrature',False):
        recipe['position_response'] = data.indexed.get('position_response')
        recipe['source_sha256'][Path(position_measure.__file__).name] = W.sha(position_measure.__file__)
    results = {}
    with closing(sqlite3.connect(checkpoint)) as db:
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS manifest (id INTEGER PRIMARY KEY, recipe BLOB NOT NULL)')
            db.execute('INSERT OR IGNORE INTO manifest VALUES (1,?)', (W.encoded(recipe),))
            W.require(db.execute('SELECT recipe FROM manifest WHERE id=1').fetchone()[0] == W.encoded(recipe),
                      'Resume the same continuous fit inputs and settings')
            db.execute('CREATE TABLE IF NOT EXISTS fits (cohort TEXT, line REAL, result BLOB NOT NULL, PRIMARY KEY(cohort,line))')
        for line in lines:
            norm = None
            for label in selected:
                group = groups[label]
                old = db.execute('SELECT result FROM fits WHERE cohort=? AND line=?', (label,line)).fetchone()
                if old is not None:
                    result = json.loads(old[0])
                elif not group['fixed_supported_trigger_ids']:
                    result = dict(status='no_complete_candidate_response', unknown_trigger_ids=group['unknown_trigger_ids'])
                else:
                    norm = norm or Normalizers(data, line, args.validation_seeds)
                    resp = CandidateResponse(data, line, group['fixed_supported_trigger_ids'])
                    grid = next(g for g in group['hypotheses'] if g['incident_keV'] == line)
                    result = fit_profile(data, group, grid, resp, norm, args)
                with db:
                    db.execute('INSERT OR IGNORE INTO fits VALUES (?,?,?)', (label,line,W.encoded(result)))
                results.setdefault(label, []).append(dict(incident_keV=line, **result))
                print(dict(cohort=label, incident_keV=line, selected=result.get('selected',{}).get('source_mm'),
                           elapsed_seconds=time.perf_counter()-start), flush=True)
    blind = dict(cohorts=results, candidate_inputs=data.indexed.get('candidate_inputs'), population=data.indexed.get('population'),
        scope='Continuous external Ge source coordinates, point-vertex empirical absorption/escape response with exact '
              'incident lines and matching ideal topology normalization. Fixed supported IDs retain all original pairing '
              'mass and both diagnostic orders. Position covariance remains unknown or unpropagated. Independent Sobol '
              'scrambles measure numerical sensitivity; profiles are not confidence intervals. No ADC selection efficiency, '
              'passive attenuation, source activity, or truth-selected source position.')
    if data.source_model is not None:
        blind['source_response'] = data.source_model.describe()
        blind['scope'] = ('Continuous canonical-cryostat external-source coordinates with matched incident unscattered '
            'Al/air transmission in candidate numerator and topology normalizer. All original pairing/order mass '
            'is retained. Position uncertainty and ADC candidate selection remain unpropagated; passive scattering '
            'is omitted. Independent Sobol scrambles assess numerical sensitivity; profiles are not confidence intervals.')
    if data.energy_selection is not None:
        blind['energy_selection'] = data.energy_selection.describe()
        blind['scope'] += (' The declared measured-energy cuts are applied to the same Gaussian observation model '
            'in numerator and normalizer; trigger/ADC quality and strip-topology selection remain unmodeled.')
    if data.indexed.get('position_quadrature',False):
        blind['position_response'] = data.indexed.get('position_response')
        blind['scope'] = blind['scope'].replace('Position covariance remains unknown or unpropagated.',
            'Declared conditional local position moments are propagated as a response sensitivity.')
        blind['scope'] = blind['scope'].replace('Position uncertainty and ADC candidate selection remain unpropagated;',
            'Declared conditional local position moments are propagated; ADC candidate selection remains unmodeled;')
        blind['scope'] += ' Local position cubature is not a full ADC likelihood or a calibrated confidence statement.'
    result = dict(recipe=recipe, blind_sha256=W.digest(blind), measured_analysis=blind,
                  angular_support_extension=extension, checkpoint_sha256=W.sha(checkpoint), elapsed_seconds=time.perf_counter()-start)
    response.write(args.output, result)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('imaging','archive','numerator','index','normalization','score','kernel','geometry','grid','output'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--rate-table', type=Path, required=True, action='append')
    p.add_argument('--escape-bank', type=Path, action='append', default=[])
    p.add_argument('--cohort', action='append')
    p.add_argument('--line', type=float, action='append')
    p.add_argument('--starts', type=int, default=4)
    p.add_argument('--max-evals', type=int, default=190)
    p.add_argument('--profile-max-evals', type=int, default=100)
    p.add_argument('--angular-step', type=float, default=.12)
    p.add_argument('--profile-shell', type=int, dest='profile_shells', action='append')
    p.add_argument('--validation-seeds', type=int, nargs='+', default=[6100,6101,6102,6103])
    passive.add_arguments(p)
    energy_selection.add_arguments(p)
    run(p.parse_args())


if __name__ == '__main__':
    main()
