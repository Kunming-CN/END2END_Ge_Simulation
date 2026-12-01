"""Prepare an empirical source grid from explicitly selected saved candidate fits."""

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import time
from types import SimpleNamespace

import numpy as np

import gegi_candidate_empirical_score as scorer
import gegi_candidate_observed_energy as observed
import gegi_candidate_storage as storage
import gegi_batched_escape_quadrature as positive
import gegi_empirical_measured_grid as response
import gegi_first_compton_arrival as arrival
import gegi_photon_continuation as photon
import gegi_trial_curve_quadrature_repair as repair
import scenario_workflow as W


REGIONS = ['outside_ge', 'ge_boundary', 'inside_ge']
BANK = response.joint.response.bank


def selected_cohorts(selection, triggers):
    groups = {}
    for name, raw in selection.get('scoped_cohorts', selection).items():
        group = dict(raw)
        ids = group.get('selected_original_trigger_ids')
        if group.pop('all_saved_candidates', False):
            W.require(ids is None, f'Choose explicit IDs or all saved candidates for {name}')
            ids = sorted(triggers)
        if 'energy_window_keV' in group:
            low, high = group['energy_window_keV']
            W.require(0. <= low <= high, f'Invalid measured energy window for {name}')
            window = {i for i,r in triggers.items() if r['energy_keV'] is not None and low <= r['energy_keV'] <= high}
            W.require(ids is None or set(ids) <= window, f'Explicit IDs are outside the measured window for {name}')
            if ids is None:
                ids = sorted(window)
        W.require(ids is not None and len(set(ids)) == len(ids) and set(ids) <= triggers.keys(),
                  f'Use distinct saved original trigger IDs for {name}')
        group['selected_original_trigger_ids'] = ids
        group.setdefault('cohort', 'explicit_measured_selection')
        groups[name] = group
    W.require(groups and any(g['selected_original_trigger_ids'] for g in groups.values()), 'The selection has no saved fit records')
    return groups


def input_records(imaging, archive, selection, energies, crystal):
    saved, lookup, archive_sha = scorer.saved_inputs(imaging, archive)
    groups = selected_cohorts(selection, lookup)
    requested = {i for g in groups.values() for i in g['selected_original_trigger_ids']}
    result, metadata = [], []
    with closing(storage._open_readonly(archive)) as db:
        for tid in sorted(requested):
            row = lookup[tid]
            record, adc, record_sha = scorer.archived_record(db, row)
            pairs = scorer.pairing_inputs(saved, row, record)
            result.append(observed.measured_branches(dict(row, archive_record_sha256=record_sha,
                archive_adc_sha256=adc, conditional_escape_pairings=pairs), energies, crystal))
            shape = [len(record['card'][axis+'_collecting_strips']) for axis in 'xy']
            uncertainties = []
            for pair in pairs:
                covariance = pair.get('position_covariance_mm2')
                if covariance is not None:
                    matrix = np.asarray(covariance, dtype=float)
                    W.require(matrix.shape == (6, 6) and np.isfinite(matrix).all() and np.allclose(matrix, matrix.T)
                              and np.linalg.eigvalsh(matrix).min() >= -1e-10,
                              f'Trigger {tid} position covariance must be a finite positive-semidefinite 6x6 matrix in mm2')
                uncertainties.append(dict(pair_index=pair['pair_index'], covariance_mm2=covariance,
                    status='unknown' if covariance is None else 'retained_not_propagated',
                    coordinate_order=['site0_x','site0_y','site0_z','site1_x','site1_y','site1_z']))
            metadata.append(dict(original_trigger_id=tid, collecting_strip_topology=f'{shape[0]}x{shape[1]}',
                position_uncertainty=uncertainties, modeled_topologies=['compton_photoelectric', 'compton_compton_escape'],
                site_index_orders=[[0, 1], [1, 0]], order_prior='equal_diagnostic_split_of_original_pair_mass'))
    population = dict(saved_fit_records=len(lookup), selected_fit_records=len(requested),
                      omitted_saved_fit_records=len(lookup)-len(requested),
                      original_candidate_analysis=saved.get('candidate_analysis'),
                      shared_population=saved.get('shared_strip_plane', {}).get('population'))
    return result, groups, archive_sha, metadata, population


def coefficient_inputs(paths, geometry, kernel, normal, grid):
    recipe = normal['recipe']
    basis = recipe['base_rate_basis']
    original = basis['original_rate_basis']
    expected = {original['original_rates_sha256'], original['prior_extension_rates_sha256'],
                original['measured_extension']['rates_sha256'], basis['new_rate_binding']['rates_sha256'],
                *(r['rates_sha256'] for r in recipe['rate_extensions'])}
    W.require({W.sha(path) for path in paths} == expected and len(paths) == len(expected) and
              W.sha(geometry) == original['geometry_sha256'] and W.sha(kernel) == recipe['inputs_sha256']['kernel'] and
              W.sha(grid) == recipe.get('trial_grid_sha256', basis['trial_plan_sha256']),
              'Supply the exact geometry, kernel, source plan and coefficient tables named by the normalizer')
    rates = {}
    for path in paths:
        table = photon.rates_from_csv(path)
        W.require(not rates.keys() & table.keys(), 'Initialized rate anchor energies overlap')
        rates |= table
    W.require(list(recipe['coefficient_support_keV']) == [min(rates), max(rates)], 'The initialized coefficient interval differs')
    return rates, basis


def geometry_index(triggers, crystal, sigma):
    rows, models = [], {}
    for tid, pair, order, line, status in BANK.trial.scoped_branches(dict(measured_triggers=triggers), crystal):
        row = dict(original_trigger_id=tid, pair_index=pair['pair_index'], site_index_order=order['site_index_order'],
                   incident_keV=line['incident_line_keV'], prior_fixed_first_status=line['status'], geometry_status=status)
        if status == 'available_geometry':
            fst, snd = order['site_index_order']
            positions, measured = pair['fitted_vertices_mm'], pair['measured_site_energies_keV']
            model = BANK.curve_identity(positions[fst], positions[snd], measured[snd], sigma)
            key = W.digest(model)
            models[key] = model
            row.update(curve_key=key, measured_first_site_keV=measured[fst])
        rows.append(row)
    return rows, models


def known_curves(paths, models, basis, extensions, calibration, normal_sha):
    found = {}
    for path in paths:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
            manifest = json.loads(db.execute('SELECT recipe FROM manifest WHERE id=1').fetchone()[0])
        archived_basis = manifest.get('basis', {})
        recorded = archived_basis.get('inputs_sha256', {})
        matched = (archived_basis == basis or manifest.get('calibration') == calibration or
                   (manifest.get('empirical_kernel_sha256') == calibration['kernel'] and
                    manifest.get('coefficient_binding') in extensions) or
                   (recorded.get('first-scatter-energy-kernel.json') == calibration['kernel'] and
                    recorded.get('cached-empirical-normalization-full.json') == normal_sha))
        W.require(matched, f'Curve bank {path.name} does not identify the matched material or empirical calibration')
        for name, row in response.read_curves(path).items():
            key = name.split(':', 1)[0]
            if key not in models or row['status'] != response.tails.VERIFIED:
                continue
            W.require(row['model'] == models[key] and W.digest(row['model']) == key and
                      row['comparison']['matches_log_target'], f'Curve {key} changed measured geometry or validation')
            found.setdefault(key, {})[tuple(row['domain_keV'])] = row
    return {key:list(found.get(key, {}).values()) or [dict(model=model,status='missing_escape_calibration')]
            for key,model in models.items()}


def first_arrival_grid(rows, models, points, crystal, rates, energies):
    rate_at, _ = BANK.trial.rate_functions(rates)
    first_log = np.full((len(rows),len(points)), np.nan)
    cache = {}
    for i, branch in enumerate(rows):
        incident = branch['incident_keV']
        if incident not in energies or branch['geometry_status'] != 'available_geometry':
            continue
        first = models[branch['curve_key']]['first_fitted_mm']
        key = tuple(first), incident
        if key not in cache:
            rate = rate_at(incident)
            values = [arrival.first_compton_arrival(crystal, p, first, rate)['log_first_compton_per_emitted_photon_mm3']
                      for p in points]
            cache[key] = np.asarray(values, dtype=float)
        first_log[i] = cache[key]
    return first_log


def required_escape_domains(data):
    """Bound all represented atoms on the declared grid, separately for each ordered geometry."""
    limits = {}
    mass = data.kernel['native_metadata']['native_electron_rest_keV']
    lines = data.normalization['recipe']['line_energies_keV']
    for i, branch in enumerate(data.indexed['branch_rows']):
        if branch['incident_keV'] not in lines or branch['geometry_status'] != 'available_geometry':
            continue
        key = branch['curve_key']
        energy = branch['incident_keV']
        if getattr(data, 'full_angular_support', False):
            support = response.support_math.support(data.kernel, energy)
            bounds = [support['minimum']['energy_keV'], support['maximum']['energy_keV']]
            previous = limits.get(key, bounds)
            limits[key] = [min(previous[0], bounds[0]), max(previous[1], bounds[1])]
            continue
        points = data.points[np.isfinite(data.first_log[i])]
        if not len(points):
            continue
        cosine, _ = response.cosine_at(data.closed[key][0]['model'], points)
        for active, _, atoms in response.angular_hats(data.kernel, energy, cosine):
            free = [response.support_math.kernel.free_outgoing(energy, float(cosine[active].min()), mass),
                    response.support_math.kernel.free_outgoing(energy, float(cosine[active].max()), mass)]
            bounds = [float(response.support_math.transport(atoms.min(), free[0], energy)),
                      float(response.support_math.transport(atoms.max(), free[1], energy))]
            previous = limits.get(key, bounds)
            limits[key] = [min(previous[0], bounds[0]), max(previous[1], bounds[1])]
    return limits


def missing_escape_domains(data):
    missing = {}
    for key, (low, high) in required_escape_domains(data).items():
        intervals = sorted(row['domain_keV'] for row in data.closed[key] if row['status'] == response.tails.VERIFIED)
        cursor = low
        gaps = []
        for start, stop in intervals:
            if stop <= cursor or start >= high:
                continue
            if start > cursor:
                gaps.append([cursor, min(start, high)])
            cursor = max(cursor, stop)
        if cursor < high:
            gaps.append([cursor, high])
        for i, bounds in enumerate(gaps):
            missing[f'{key}:segment{i}'] = dict(model=data.closed[key][0]['model'], domain_keV=bounds)
    return missing


def complete_escape_bank(data, path, calibration):
    """Resume only missing ordered curves, using the accepted positive-energy quadrature."""
    targets = missing_escape_domains(data)
    if not targets:
        return None
    recipe = dict(kind='gegi_candidate_empirical_escape_bank_v1', calibration=calibration,
        required_segments=targets, normalization_sha256=data.normalization_sha256,
        azimuth_samples=256, energy_orders=[256, 512], heldout_log_error_target=.01,
        source_sha256={Path(p).name:W.sha(p) for p in (__file__, positive.__file__, repair.__file__)},
        software=BANK.software())
    at_rate, total = BANK.trial.rate_functions(data.rates)
    with closing(sqlite3.connect(path)) as db:
        BANK.create_bank(db, recipe)
        for key, target in targets.items():
            model, (low, high) = target['model'], target['domain_keV']
            nodes = BANK.curve.response_nodes(low, high, model['measured_second_site_keV'], model['sigma_second_keV'], 3)
            initial = dict(comparison=dict(nodes=[dict(intermediate_keV=float(e)) for e in nodes]))
            at = positive.checked_evaluator(model, data.crystal, at_rate, total, recipe['azimuth_samples'])
            result = repair.repair_curve(db, key, initial, target | dict(energies=np.asarray([low, high])), {},
                at, *recipe['energy_orders'], recipe['heldout_log_error_target'])
            base = key.split(':', 1)[0]
            data.closed[base].append(result)
            print(dict(curve=key, status=result['status'], direct_points=result['computed_direct_points'],
                       direct_seconds=result['direct_seconds']), flush=True)
    return dict(name=path.name, sha256=W.sha(path), required_curves=len(targets),
                statuses=dict(Counter(row['status'] for row in response.read_curves(path).values())))


def run(args):
    started = time.perf_counter()
    index_path = args.output.with_name(args.output.stem+'-index.json')
    dataset = args.output.with_suffix('.npz')
    W.require(not any(p.exists() for p in (args.output, index_path, dataset)), 'Choose fresh empirical preparation outputs')
    kernel, normal, plan = (W.read(p) for p in (args.kernel, args.normalization, args.grid))
    rates, basis = coefficient_inputs(args.rate_table, args.geometry, args.kernel, normal, args.grid)
    crystal = photon.ge_halfspaces_from_gdml(args.geometry)
    energies = normal['recipe']['line_energies_keV']
    W.require(energies and all(e in kernel['incident_energies_keV'] for e in energies),
              'Every normalized line must have its exact empirical kernel energy')
    W.require(kernel['native_metadata']['native_electron_rest_keV'] == normal['recipe']['native_first_scatter_electron_rest_keV']
              and response.joint.response.ELECTRON_REST_KEV == normal['recipe']['canonical_second_scatter_electron_rest_keV'],
              'Use the same first- and second-scatter electron masses as the normalizer')
    unsupported = normal['recipe']['unsupported']
    requested = sorted(set(energies) | {r['incident_keV'] for r in unsupported})
    triggers, groups, archive_sha, metadata, population = input_records(
        args.imaging, args.archive, W.read(args.selection), requested, crystal)
    rows, models = geometry_index(triggers, crystal, plan['sigma_second_keV'])
    index = dict(kind='gegi_prepared_empirical_measured_index_v1', basis=basis, branch_rows=rows,
                 measured_triggers=triggers, measured_cohorts=groups, trial_grid=plan['trial_grid'], source_region_codes=REGIONS,
                 candidate_inputs=metadata, population=population,
                 measurement_sigmas_keV=dict(first=plan['sigma_first_keV'], second=plan['sigma_second_keV']),
                 position_response='Point estimates; retained covariance is not yet propagated. Missing covariance is unknown.')
    points, region, _ = scorer.normalization_grid(normal, index)
    normals, offsets = crystal
    margin = np.min(offsets-points@normals.T, axis=1)
    W.require(np.array_equal(region,np.where(margin < -1e-9, 0, np.where(margin <= 1e-9, 1, 2))),
              'The normalizer source regions do not match Ge geometry')
    index['source_region_counts'] = dict(Counter(REGIONS[i] for i in region))
    calibration = dict(kernel=W.sha(args.kernel), geometry=W.sha(args.geometry),
                       rates=sorted(W.sha(p) for p in args.rate_table))
    closed = known_curves(args.escape_bank, models, basis, normal['recipe']['rate_extensions'],
                          calibration, W.sha(args.normalization))
    first = first_arrival_grid(rows, models, points, crystal, rates, energies)
    data = SimpleNamespace(indexed=index, first_log=first, points=points, region=region, kernel=kernel, crystal=crystal,
                           rates=rates, closed=closed, sigma_first=plan['sigma_first_keV'], normalization=normal,
                           normalization_sha256=W.sha(args.normalization))
    escape_path = getattr(args, 'build_escape_bank', None) or args.output.with_name(args.output.stem+'-escape.sqlite')
    built_bank = complete_escape_bank(data, escape_path, calibration)
    arrays = response.evaluate(data, np.arange(len(points)))
    with dataset.open('xb') as stream:
        np.savez_compressed(stream, **arrays)
    response.write(index_path, index)
    result = dict(kind='gegi_measured_empirical_grid_blind_v1', calibration_source='explicit_prepared_inputs',
                  input_sha256={index_path.name: W.sha(index_path), args.normalization.name: W.sha(args.normalization),
                    'first-scatter-energy-kernel.json': calibration['kernel'], 'candidate_store': archive_sha,
                    'imaging': W.sha(args.imaging), 'selection': W.sha(args.selection), 'grid': W.sha(args.grid)},
                  calibration=calibration, escape_banks_sha256=[W.sha(path) for path in args.escape_bank],
                  dataset=dict(name=dataset.name,sha256=W.sha(dataset)), index=dict(name=index_path.name,sha256=W.sha(index_path)),
                  original_trigger_ids=[r['original_trigger_id'] for r in triggers], unsupported_incident_lines=unsupported,
                  uncovered_escape_states=int(np.count_nonzero(arrays['escape_unknown_atom_mass'] > 0.)),
                  represented_incident_lines_keV=energies, generated_escape_bank=built_bank,
                  finite_absorption_states=int(np.count_nonzero(np.isfinite(arrays[response.FIELDS[0]]))),
                  finite_escape_states=int(np.count_nonzero(np.isfinite(arrays[response.FIELDS[1]]))),
                  elapsed_seconds=time.perf_counter()-started, source_sha256=W.sha(__file__))
    response.write(args.output, result)
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('imaging','archive','selection','geometry','kernel','normalization','grid','output'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--rate-table', type=Path, required=True, action='append')
    p.add_argument('--escape-bank', type=Path, action='append', default=[])
    p.add_argument('--build-escape-bank', type=Path, help='Optional resumable bank for missing measured geometries')
    result = run(p.parse_args())
    print(dict(triggers=len(result['original_trigger_ids']), uncovered_states=result['uncovered_escape_states']),
          flush=True)
