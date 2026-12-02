"""Adapt one sealed saved ADC/native candidate to existing source profiles.

The source hypothesis is a fixed Co-60 single-photon line mixture with both
photon orders and absorption/escape continuations. This point-mode baseline
conditions on retained charge-position estimates; it does not propagate the
bound joint covariance. Optional conditional-marginal mode reuses its positive
joint position nodes as an uncalibrated local sensitivity, with energy/onset
fixed. Neither mode calibrates source uncertainty or fits a nuclear cascade.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path
import time
from types import SimpleNamespace

import numpy as np

import gegi_candidate_cobalt_joint as cobalt
import gegi_digital_readout as digital
import gegi_event_store as storage
import gegi_joint_position_measure as uncertainty
from gegi_resource_monitor import Monitor, available_memory
import scenario_workflow as W


single = cobalt.single
prepare = single.preparation
ROOT = Path('.local/gegi-reconstruction-v1')
PROBE = ROOT/'photon-continuation-v1'


def read_gzip(path):
    with gzip.open(path, 'rt') as stream:
        return json.load(stream)


def point_mode_measure(fit):
    """Retain raw declared mode mass; conditional node weights are diagnostic only."""
    weights = [float(mode['weight']) for mode in fit['alternatives']]
    declared = math.fsum(weights)
    W.require(all(math.isfinite(w) and w >= 0. for w in weights) and declared <= 1.+1e-12,
              'Preserve finite nonnegative original mode weights with total mass at most one')
    missing = 0. if math.isclose(declared, 1., rel_tol=0., abs_tol=1e-12) else 1.-declared
    nodes, unknown = [], ([dict(weight=missing, reason='undeclared_mode_mass')] if missing else [])
    ledger = []
    for index, (mode, weight) in enumerate(zip(fit['alternatives'], weights, strict=True)):
        xyz, energy = np.asarray(mode['positions_mm']), np.asarray(mode['energies_keV'])
        reason = (fit['status'] if fit['status'].startswith('unknown') else
                  'mode_model_incompatible' if mode.get('model_compatible') is False else
                  'unsupported_point_geometry' if xyz.shape != (2, 3) or energy.shape != (2,) or
                  not np.isfinite(xyz).all() or not np.isfinite(energy).all() or np.any(energy <= 0.) else None)
        ledger.append(dict(alternative_index=index, weight=weight, status=reason or 'retained_point_mode',
            cells=mode['cells'], optimization_status=mode.get('optimization_status')))
        if not weight:
            continue
        if reason:
            unknown.append(dict(alternative_index=index, weight=weight, reason=reason))
            continue
        nodes.append(dict(alternative_index=index, node_index=0, weight=weight,
            positions_mm=mode['positions_mm'], energies_keV=mode['energies_keV'], cells=mode['cells'],
            onset_relative_to_trigger_ns=mode['onset_relative_to_trigger_ns'],
            local_covariance_status=mode['local_covariance_status'], covariance_scope=mode['covariance_scope'],
            boundaries=mode['boundaries'], optimizer_success=mode['optimizer_success'],
            optimization_status=mode.get('optimization_status'),
            uncertainty_scope='conditional_on_sealed_point_mode; covariance remains bound and unpropagated'))
    represented, unknown_mass = math.fsum(n['weight'] for n in nodes), math.fsum(u['weight'] for u in unknown)
    W.require(math.isclose(represented+unknown_mass, 1., rel_tol=0., abs_tol=2e-12), 'Raw mode mass was lost')
    return dict(kind='gegi_saved_point_mode_measure_v1', integration_mode='conditional_sealed_point_modes',
        fit_status=fit['status'], nodes=nodes, represented_mass=represented, unknown_mass=unknown_mass,
        total_mass=represented+unknown_mass, full_mode_ledger=ledger, unknown_components=unknown,
        normalized_conditional_geometry_measure=[dict(alternative_index=n['alternative_index'],
            positions_mm=n['positions_mm'], conditional_weight=n['weight']/represented) for n in nodes] if represented else [],
        interpretation='Source scoring uses raw node weights and preserves unknown mass. Conditional weights sum to one '
            'only given represented retained point support; they are not used to discard unknown mass. Conditioning on '
            'a point is not a zero-error covariance statement. The original joint covariance remains bound, unpropagated.')


def position_measure(fit, position_mode='point'):
    if position_mode == 'point':
        return point_mode_measure(fit)
    W.require(position_mode == 'conditional-marginal', 'Choose point or conditional-marginal position response')
    # The shared helper extracts the 6x6 marginal from the original covariance;
    # do not rebuild it or vary fit energies/onset through another noise model.
    measure = uncertainty.joint_measure(fit['alternatives'], fit['status'], mode='position_marginal')
    ledger = []
    for index, mode in enumerate(fit['alternatives']):
        represented = math.fsum(n['weight'] for n in measure['nodes'] if n['alternative_index'] == index)
        unknown = math.fsum(u['weight'] for u in measure['unknown_components'] if u.get('alternative_index') == index)
        ledger.append(dict(alternative_index=index, weight=mode['weight'], represented_mass=represented,
            unknown_mass=unknown, cells=mode['cells'], optimization_status=mode.get('optimization_status')))
    measure.update(full_mode_ledger=ledger,
        normalized_conditional_geometry_measure=[dict(alternative_index=n['alternative_index'], node_index=n['node_index'],
            positions_mm=n['positions_mm'], conditional_weight=n['weight']/measure['represented_mass'])
            for n in measure['nodes']] if measure['represented_mass'] else [],
        interpretation='Positive joint position-marginal nodes from the bound conditional local covariance. Original raw '
            'mode/node weights and unknown mass remain in source scoring; normalized geometry weights are diagnostic '
            'only given represented support. Fit energy and onset remain fixed. This is uncalibrated local source-response '
            'sensitivity, not full source uncertainty or correction of charge-centroid/photon-vertex displacement.')
    return measure


def candidate_inputs(fit_path, interface_path, observation_path, geometry_path, *, position_mode='point'):
    """Use measured/saved reconstruction identities only; no source truth input."""
    interface = W.read(interface_path)
    W.require(interface['input_sha256']['native_local_fits'] == W.sha(fit_path) and
              interface['input_sha256']['geometry'] == W.sha(geometry_path),
              'The position interface names different final fits or canonical Ge geometry')
    fits = read_gzip(fit_path)['fits']
    rows = [r for r in fits if r['case_id'] == 'trigger4']
    bindings = [r for r in interface['cases'] if r['case_id'] == 'trigger4']
    W.require(len(rows) == len(bindings) == 1, 'Keep the unique original trigger-4 fit and interface')
    fit, bound = rows[0], bindings[0]
    observation = W.read(observation_path)
    W.require(fit['original_trigger_id'] == bound['original_trigger_id'] == observation['original_trigger_id'] == 4 and
              fit['observation_id'] == bound['observation_id'] == 4 and fit['status'] == bound['status'] and
              uncertainty.fit_state(fit) == bound['position_fit_state'], 'Original candidate identity or fit state changed')
    adc = fit['source_adc_identity']
    origin = adc['input_binding']['candidate_observation']
    W.require((W.ROOT/origin['ref']).resolve() == Path(observation_path).resolve() and W.sha(observation_path) == origin['sha256'] and
              observation['archive_adc_sha256'] == adc['archive_adc_sha256'] and
              observation['adc_window_volts_sha256'] == adc['voltage_window_sha256'], 'Measured ADC observation changed')
    window = W.ROOT/adc['file_binding']['ref']
    W.require(W.sha(window) == adc['file_binding']['sha256'], 'Original ADC window file changed')
    with np.load(window, allow_pickle=False) as arrays:
        volts = arrays['4']*digital._LSB_V
    W.require(storage.sha(np.asarray(volts, dtype='<f8', order='C')) == adc['voltage_window_sha256'],
              'Decoded original ADC voltage bytes changed')
    W.require([order['site_index_order'] for order in bound['orders']] == [[0, 1], [1, 0]] and
              [order['diagnostic_prior'] for order in bound['orders']] == [.5, .5], 'Original diagnostic order mass changed')
    measure = position_measure(fit, position_mode)
    W.require(math.isclose(measure['represented_mass'], bound['conditional_represented_mass'], abs_tol=2e-12) and
              math.isclose(measure['unknown_mass'], bound['conditional_unknown_mass'], abs_tol=2e-12),
              'Point/interface availability differs; do not convert unknown mass into a known point')
    return fit, observation, bound, measure


def measured_index(fit, observation, measure, crystal, sigma_second):
    modes = fit['alternatives']
    W.require(modes, 'The selected saved candidate has no retained point-mode anchor')
    anchor = modes[0]
    pair = dict(pair_index=0, original_pair_mass=1., cells=anchor['cells'], fitted_vertices_mm=anchor['positions_mm'],
        measured_site_energies_keV=anchor['energies_keV'], position_measure=measure,
        position_fit_state=uncertainty.fit_state(fit), orders=[dict(site_index_order=order,
            lines=[dict(incident_line_keV=line, status='declared_cobalt_line; not_from_deposit_sum') for line in cobalt.LINES])
            for order in ([0, 1], [1, 0])])
    trigger = dict(original_trigger_id=4, pairs=[pair], archive_adc_sha256=observation['archive_adc_sha256'],
        archive_record_sha256=observation['archive_record_sha256'],
        original_measured_trigger_energy_keV=observation['measured_energy_keV'],
        diagnostic_input_group_ordinals=observation['diagnostic_input_group_ordinals'])
    branches, models = prepare.geometry_index([trigger], crystal, sigma_second, position_quadrature=True)
    return dict(measured_triggers=[trigger], branch_rows=branches, position_quadrature=True,
        position_response=measure['interpretation']), models


def declared_grid(plan, radial_indices):
    grid = plan['trial_grid']
    W.require(grid['origin_mm'] == [0., 0., 0.] and len(set(radial_indices)) == len(radial_indices) and
              len(radial_indices) >= 2 and all(type(i) is int and 0 <= i < len(grid['radii_mm']) for i in radial_indices) and
              radial_indices == sorted(radial_indices), 'Declare distinct increasing original-plan radial indices')
    selected = dict(grid, radii_mm=[grid['radii_mm'][i] for i in radial_indices])
    points = (np.asarray(selected['radii_mm'])[:, None, None]*np.asarray(selected['unit_vectors'])).reshape(-1, 3)
    return selected, points


def escape_inputs(reuse_paths, output_bank, models, basis, extensions, calibration, normal_sha):
    """Read reuse banks through the existing exact calibration/curve contract."""
    paths = list(reuse_paths)
    resolved = [path.resolve() for path in paths]
    W.require(len(set(resolved)) == len(resolved) and output_bank.resolve() not in resolved,
              'Declare distinct read-only reuse banks separate from the new output bank')
    bindings = [dict(ref=str(path), sha256=W.sha(path)) for path in paths]
    if output_bank.exists():
        paths.append(output_bank)
    return prepare.known_curves(paths, models, basis, extensions, calibration, normal_sha), bindings


def write_new(path, data):
    with Path(path).open('xb') as stream:
        stream.write(W.encoded(data)+b'\n')


def run(args):
    started = time.perf_counter()
    W.require(args.starts > 0 and args.max_evals > 0 and args.profile_max_evals > 0 and
              math.isfinite(args.angular_step) and args.angular_step > 0., 'Use positive declared optimizer settings')
    output = args.output_root
    output.mkdir(parents=True, exist_ok=True)
    W.require(not (output/'profile.json').exists(), 'Preserve the completed saved-candidate profile')
    weights = cobalt.emission_weights(args.emission_weights)
    normal, plan, kernel = map(W.read, (args.normalization, args.grid, args.kernel))
    W.require(set(cobalt.LINES) <= set(normal['recipe']['line_energies_keV']), 'Use exact normalizers for both declared cobalt lines')
    fit, observation, bound, measure = candidate_inputs(args.fit, args.interface, args.observation, args.geometry,
                                                       position_mode=args.position_mode)
    rates, basis = prepare.coefficient_inputs(args.rate_table, args.geometry, args.kernel, normal, args.grid)
    crystal = prepare.photon.ge_halfspaces_from_gdml(args.geometry)
    indexed, models = measured_index(fit, observation, measure, crystal, plan['sigma_second_keV'])
    grid, points = declared_grid(plan, args.radial_indices)
    indexed.update(trial_grid=grid)
    source = single.passive.load(args.passive_rates, args.geometry, cobalt.LINES)
    selection = single.energy_selection.from_args(args)
    calibration = dict(kernel=W.sha(args.kernel), geometry=W.sha(args.geometry), rates=sorted(W.sha(p) for p in args.rate_table))
    bank_path = output/'escape.sqlite'
    closed, reused_banks = escape_inputs(args.reuse_escape_bank, bank_path, models, basis,
        normal['recipe']['rate_extensions'], calibration, W.sha(args.normalization))
    covariance_scope = ('Original 6x6/9x9 matrices remain in the exact bound native fit/interface; not propagated here.'
        if args.position_mode == 'point' else 'The original 6x6 position marginal is propagated with the existing positive '
        'joint nodes. Energy/onset are fixed; full 9x9 input is retained. Conditional local sensitivity is uncalibrated '
        'and excludes charge-centroid/photon-vertex displacement and missing model errors.')
    recipe = dict(kind=('gegi_saved_candidate_point_profile_recipe_v1' if args.position_mode == 'point'
                        else 'gegi_saved_candidate_conditional_marginal_profile_recipe_v1'), original_trigger_id=4,
        model_condition='conditional_on_declared_cobalt_model; not isotope identification in the joint Cs/Co acquisition',
        original_adc_identity=fit['source_adc_identity'], measured_input=observation,
        position_mode=args.position_mode, position_measure=measure, indexed=indexed,
        original_position_interface_sha256=W.sha(args.interface), position_covariance_scope=covariance_scope,
        reused_escape_banks=reused_banks,
        lines_keV=list(cobalt.LINES), emission_weights=weights.tolist(),
        original_plan_radial_indices=args.radial_indices, declared_grid=grid,
        source_response=source.describe(), energy_selection=selection.describe() if selection is not None else None,
        settings={key: getattr(args, key) for key in ('position_mode', 'starts', 'max_evals', 'profile_max_evals', 'angular_step', 'validation_seeds')},
        input_sha256={name: W.sha(getattr(args, name)) for name in
            ('fit', 'interface', 'observation', 'geometry', 'grid', 'normalization', 'kernel', 'passive_rates', 'energy_selection')},
        source_sha256={Path(p).name: W.sha(p) for p in (__file__, cobalt.__file__, single.__file__, prepare.__file__,
            single.response.__file__, single.normalization.__file__, single.passive.__file__, single.energy_selection.__file__,
            uncertainty.__file__)})
    if args.position_mode == 'point':
        recipe['point_mode_measure'] = measure
    recipe_path = output/'recipe.json'
    if recipe_path.exists():
        W.require(W.read(recipe_path) == recipe, 'Interrupted source preparation has different frozen inputs/settings')
    else:
        write_new(recipe_path, recipe)
    data = SimpleNamespace(indexed=indexed, points=points, normalization=normal, normalization_sha256=W.sha(args.normalization),
        crystal=crystal, kernel=kernel, rates=rates, closed=closed, sigma_first=plan['sigma_first_keV'],
        sigma_second=plan['sigma_second_keV'], full_angular_support=True, source_model=source, energy_selection=selection)
    previous = W.read(output/'resources.json') if (output/'resources.json').exists() else None
    monitor = Monitor(output, previous=previous)
    monitor.data['available_memory_before_bytes'] = available_memory()
    try:
        with monitor:
            prepared_at = time.perf_counter()
            extension = prepare.complete_escape_bank(data, bank_path, calibration)
            preparation_seconds = time.perf_counter()-prepared_at
            norm = cobalt.JointNormalizers(data, weights, args.validation_seeds)
            resp = cobalt.JointResponse(data, [4], weights)
            source_preparation_seconds = time.perf_counter()-started
            prefix_at = time.perf_counter()
            first_index = next(i for i, p in enumerate(points) if source.admissible(p))
            prefix_value = single.objective(resp, norm, points[first_index], norm.powers[-1], norm.original)
            prefix = dict(kind='gegi_saved_candidate_source_prefix_v1', candidate_grid_points=len(points),
                position_mode=args.position_mode,
                first_admissible_grid_index=first_index, first_evaluation=prefix_value,
                source_preparation_seconds=source_preparation_seconds,
                escape_preparation_seconds=preparation_seconds, prefix_evaluation_seconds=time.perf_counter()-prefix_at,
                computed_response_points=len(resp.cache), computed_normalizer_points=norm.computed,
                process_peak_resident_bytes=monitor.data['process_peak_resident_bytes'])
            W.write(output/'prefix.json', prefix)
            print(dict(stage='same_run_prefix', **prefix), flush=True)
            evaluated_at = time.perf_counter()
            cfg = SimpleNamespace(**vars(args), profile_shells=None)
            group = dict(selected_original_trigger_ids=[4], fixed_supported_trigger_ids=[4], unknown_trigger_ids=[])
            fitted = single.fit_profile(data, group, {}, resp, norm, cfg)
            selected = np.asarray(fitted['selected']['source_mm'])
            result = dict(kind=('gegi_saved_candidate_point_source_profile_v1' if args.position_mode == 'point'
                               else 'gegi_saved_candidate_conditional_marginal_source_profile_v1'), original_trigger_id=4,
                model_condition='conditional_on_declared_cobalt_model',
                original_adc_identity=fit['source_adc_identity'], original_context_group_ordinals=observation['diagnostic_input_group_ordinals'],
                recipe_sha256=W.sha(recipe_path), position_mode=args.position_mode, position_measure=measure,
                position_covariance_scope=covariance_scope, reused_escape_banks=reused_banks,
                mode_mass_interpretation='Raw represented/unknown mode mass is preserved. Normalized conditional geometry '
                    'weights apply only given represented local geometry support; source scoring uses original raw weights.',
                source_density_measure=dict(raw_log_score='Log density per emitted photon per mm^6 per keV^2, marginalizing declared modes/orders/lines.',
                    known_mass='Dimensionless modeled absorption+escape probability with the same line mixture, passive transmission and declared Gaussian energy selection.',
                    log_score='raw_log_score - log(known_mass) for this one candidate. This is conditional geometry/energy density given modeled selected topology; it is not normalized over source positions or calibrated ADC acceptance.'),
                incident_lines_keV=list(cobalt.LINES), emission_weights=weights.tolist(), continuous_fit=fitted,
                latent_line_diagnostic=cobalt.allocation_diagnostics(resp, norm, selected),
                source_response=source.describe(), energy_selection=selection.describe() if selection is not None else None,
                timings=dict(source_preparation_seconds=source_preparation_seconds, escape_preparation_seconds=preparation_seconds,
                             profile_evaluation_seconds=time.perf_counter()-evaluated_at,
                             elapsed_seconds=time.perf_counter()-started),
                counts=dict(declared_source_grid_points=len(points), original_directions_per_radius=len(grid['unit_vectors']),
                    radial_shells=len(grid['radii_mm']), evaluated_response_points=len(resp.cache),
                    evaluated_normalizer_points_by_line_seed_power=norm.computed),
                generated_escape_bank=extension, uncertainty_qualification='unqualified_position_uncertainty',
                scope='One saved candidate and its retained charge-position modes. Both diagnostic photon orders, '
                    'both declared cobalt lines and absorption/escape branches are marginalized. '+covariance_scope+' Charge centroids and photon vertices '
                    'remain distinct. Full ADC selection, nuclear cascade/overlap response and calibrated intervals are absent. '
                    'Cobalt is a predeclared conditional hypothesis, not an isotope classification or joint Cs/Co localization. '
                    'Open/domain-boundary profiles are not source localization success or an identified source distance. No source truth entered this fit.')
            if args.position_mode == 'point':
                result['point_mode_measure'] = measure
            write_new(output/'profile.json', result)
        W.write(output/'resources.json', monitor.data)
        artifacts = {name: W.sha(output/name) for name in
                     ('recipe.json', 'prefix.json', 'profile.json', 'resources.json')}
        if bank_path.is_file():
            artifacts['escape.sqlite'] = W.sha(bank_path)
        write_new(output/'COMPLETE.json', dict(kind=('gegi_saved_candidate_point_profile_complete_v1' if args.position_mode == 'point'
            else 'gegi_saved_candidate_conditional_marginal_profile_complete_v1'), position_mode=args.position_mode,
            status='sealed_before_truth_score',
            artifacts=artifacts, reused_escape_banks=reused_banks,
            original_trigger_id=4, elapsed_seconds=time.perf_counter()-started))
        return result
    except BaseException as error:
        with (output/'failures.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(dict(type=type(error).__name__, error=str(error)))+'\n')
        raise
    finally:
        if not (output/'COMPLETE.json').exists():
            W.write(output/'resources.json', monitor.data)


def score_after(output, truth_path, expected_truth_sha256):
    """Score and attach identities only after the blind source profile is sealed."""
    complete = W.read(output/'COMPLETE.json')
    W.require(all(W.sha(output/name) == sha for name, sha in complete['artifacts'].items()) and
              complete['status'] == 'sealed_before_truth_score', 'The blind candidate profile is incomplete or changed')
    W.require(W.sha(truth_path) == expected_truth_sha256, 'The original post-fit same-event truth changed')
    truth, result = W.read(truth_path), W.read(output/'profile.json')
    W.require(truth['original_trigger_id'] == result['original_trigger_id'] == 4 and
              truth['original_candidate']['archive_adc_sha256'] == result['original_adc_identity']['archive_adc_sha256'] and
              truth['original_candidate']['voltage_window_sha256'] == result['original_adc_identity']['voltage_window_sha256'],
              'Post-fit source scoring uses a different candidate')
    selected = result['continuous_fit']['selected']['source_mm']
    reference = truth['source_truth_for_scoring_only']['position_global_mm']
    cosine = np.dot(selected, reference)/(math.hypot(*selected)*math.hypot(*reference))
    scored = dict(kind='gegi_saved_candidate_profile_truth_score_v1', original_trigger_id=4,
        model_condition=result['model_condition'],
        acquisition_id=truth['acquisition_id'], current_transport_identity={key: truth['current_transport_identity'][key]
            for key in ('block_index', 'driver_id', 'new_parent_decay_id', 'parent_decay_id',
                        'initial_daughter_id', 'source_id', 'transport_event_id')},
        current_input_group_ordinal=truth['association']['current_group_ordinal'],
        current_native_group_id=truth['native_group']['group_id'],
        depositing_emission_id=truth['source_truth_for_scoring_only']['depositing_emission_id'],
        original_profile_sha256=W.sha(output/'profile.json'), truth_sha256=W.sha(truth_path),
        selected_source_mm=selected, source_truth_for_scoring_only_mm=reference,
        distance_error_mm=math.dist(selected, reference), direction_error_deg=math.degrees(math.acos(np.clip(cosine, -1., 1.))),
        range_difference_mm=math.hypot(*selected)-math.hypot(*reference),
        partial_absorption_status=truth['partial_absorption']['status'],
        photon_vertex_vs_charge_centroid='Photon vertices and deposit centroids remain separate in the sealed same-event correspondence; fitted charge positions were not truth-corrected.',
        scope='Truth was read only after COMPLETE sealed the fixed source result. It never supplied starts, radii, directions, weights or source selection. One candidate is not independent localization validation or a confidence interval.')
    write_new(output/'truth-score.json', scored)
    return scored


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fit', type=Path, default=ROOT/'native-local-fit-dec01/native-local-fits.json.gz')
    p.add_argument('--interface', type=Path, default=ROOT/'native-local-fit-dec01/position-interface.json')
    p.add_argument('--observation', type=Path, default=ROOT/'saved-blind-fit-dec01/native-forward-trigger4/candidate-observation.json')
    p.add_argument('--geometry', type=Path, default=PROBE/'geometry.gdml')
    p.add_argument('--grid', type=Path, default=PROBE/'source-trial-response-plan.json')
    p.add_argument('--normalization', type=Path, default=PROBE/'cached-empirical-normalization-full.json')
    p.add_argument('--kernel', type=Path, default=PROBE/'first-scatter-energy-kernel.json')
    p.add_argument('--rate-table', type=Path, action='append')
    p.add_argument('--passive-rates', type=Path, default=ROOT/'passive-source-dec01/material-rates/passive-rates.json')
    p.add_argument('--energy-selection', type=Path, default=ROOT/'passive-source-dec01/energy-selection.json')
    p.add_argument('--output-root', type=Path, required=True)
    p.add_argument('--position-mode', choices=['point', 'conditional-marginal'], default='point')
    p.add_argument('--reuse-escape-bank', type=Path, action='append', default=[],
                   help='Read an existing verified bank through its exact calibration/geometry contract; never copy or modify it.')
    p.add_argument('--radial-index', type=int, nargs='+', dest='radial_indices', default=[0, 8, 16, 24])
    p.add_argument('--emission-weights', type=float, nargs=2, default=[.5, .5])
    p.add_argument('--starts', type=int, default=2)
    p.add_argument('--max-evals', type=int, default=80)
    p.add_argument('--profile-max-evals', type=int, default=60)
    p.add_argument('--angular-step', type=float, default=.12)
    p.add_argument('--validation-seeds', type=int, nargs='+', default=[6100, 6101, 6102, 6103])
    p.add_argument('--truth-for-score', type=Path)
    p.add_argument('--truth-sha256', default='ff4fba2f18c8841bba7cae6e75761b1b7e99ac26b1ec5fe6f8ce68bb355ee53c')
    return p


def main():
    args = parser().parse_args()
    if args.rate_table is None:
        args.rate_table = [PROBE/'photon-rates.csv']+[PROBE/name/'photon-rates.csv' for name in
            ('observed-energy-rates', 'measured-second-site-rates', 'source-trial-rates',
             'empirical-first-scatter-rates', 'empirical-global-rates')]
    result = run(args)
    if args.truth_for_score is not None:
        score_after(args.output_root, args.truth_for_score, args.truth_sha256)
    print(dict(original_trigger_id=4, selected_source_mm=result['continuous_fit']['selected']['source_mm'],
        radial_boundary_status=result['continuous_fit']['radial_boundary_status'], timings=result['timings'], counts=result['counts']), flush=True)


if __name__ == '__main__':
    main()
