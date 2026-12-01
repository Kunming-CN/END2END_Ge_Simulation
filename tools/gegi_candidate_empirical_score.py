"""Opt in to scoring saved candidates with a prepared empirical grid and normalizer."""

import argparse
from contextlib import closing
import gzip
import json
from pathlib import Path
import zlib

import numpy as np

import gegi_candidate_storage as storage
import gegi_continuous_plane as plane
import gegi_normalized_source_diagnostic as score
import scenario_workflow as W


FIELDS = [f'log_{name}_per_emitted_photon_mm6_keV2' for name in ('absorption', 'escape')]


def saved_inputs(imaging, archive):
    raw = imaging.read_bytes()
    saved = json.loads(gzip.decompress(raw) if imaging.suffix == '.gz' else raw)
    archive_sha = W.sha(archive)
    W.require(saved['input_sha256']['candidate_store'] == archive_sha, 'The imaging receipt names a different candidate archive')
    rows = saved['triggers'] + saved.get('shared_strip_plane', {}).get('triggers', [])
    lookup = {r['original_trigger_id']:r for r in rows}
    W.require(len(lookup) == len(rows), 'Saved ordinary and shared-strip identities must be distinct')
    return saved, lookup, archive_sha


def archived_record(db, row):
    tid = row['original_trigger_id']
    stored = db.execute('SELECT record,adc_sha256,record_sha256 FROM triggers WHERE trigger_id=?', (tid,)).fetchone()
    W.require(stored is not None, f'Original trigger {tid} is absent from the candidate archive')
    body, adc_sha, record_sha = stored
    record = json.loads(zlib.decompress(body))
    W.require(storage._record_digest(record, adc_sha) == record_sha and record['trigger_id'] == tid and
              record['decision'] == 'candidate' and record['trigger_time_ns'] == row['trigger_time_ns'] and
              record['card']['energy_keV'] == row['energy_keV'],
              f'Saved trigger {tid} differs from the archived measured record')
    return record, adc_sha, record_sha


def pairing_inputs(saved, row, record):
    """Read saved positions and measured energy alternatives without choosing a source."""
    tid = row['original_trigger_id']
    if 'two_strip_ordinal' not in row:
        import gegi_candidate_shared_topology as shared
        card = record['card']
        channels = {r['contact_id']: r for r in record['readout']['channels']}
        collectors = [dict(contact_id=i, slow_energy_keV=channels[i]['slow_energy_keV'])
                      for i in card['x_collecting_strips'] + card['y_collecting_strips']]
        allocation = shared.split_energy(card, collectors)
        W.require(row['x_collecting_strips'] == card['x_collecting_strips'] and
                  row['y_collecting_strips'] == card['y_collecting_strips'],
                  f'Saved shared trigger {tid} has different collecting strips')
        expected = 1 if allocation['status'] == 'energy_qualified' else 0
        W.require(len(row['pairings']) == expected, f'Saved shared trigger {tid} changed energy eligibility')
        result = []
        for pair in row['pairings']:
            W.require(pair['cells'] == [list(c) for c in allocation['cells']] and
                      pair['site_energies_keV'] == allocation['site_energies_keV'] and pair['nominal_mass'] == 1.,
                      f'Saved shared trigger {tid} changed measured energy allocation')
            positions = pair.get('site_positions_mm') if row['fit_status'] == 'scored' else None
            result.append(dict(pair_index=0, cells=pair['cells'], original_plane_pairing=pair,
                saved_waveform_positions_mm=positions,
                saved_waveform_position_model='shared_strip_center' if positions is not None else None,
                position_covariance_mm2=pair.get('position_covariance_mm2')))
            result[-1].update({key: pair[key] for key in ('position_alternatives', 'position_fit_status') if key in pair})
        return result
    fit = saved['fit_receipt']
    fitted = fit['candidates'][row['two_strip_ordinal']-1]
    W.require(fitted['ordinal'] == row['two_strip_ordinal'] and fitted['time_ns'] == row['trigger_time_ns'] and
              record['identities'] == row['diagnostic_input_group_ordinals'],
              f'Saved trigger {tid} no longer matches its fit identity')
    old = {p['index']:p for p in row['pairings']}
    archived = {p['index']:p for p in record['card']['two_strip_pairings']['pairings']}
    result = []
    for pair in fitted['pairings']:
        i = pair['index']
        card = archived[i]
        cells = [[p['x_contact_id'], p['y_contact_id']] for p in card['sites']]
        original = old.get(i)
        W.require(pair['cells'] == cells and pair['energy_compatible'] == card['energy_compatible'] == (original is not None)
                  and (original is None or (original['cells'] == cells and original['site_energies_keV'] ==
                       [s['energy_keV'] for s in card['sites']])), f'Saved trigger {tid}, pair {i} changed measured strips')
        waveform, model, _ = plane.waveform_position_fit(pair, fit.get('position_model', 'center'))
        valid = waveform is not None and waveform['optimizer_success']
        result.append(dict(pair_index=i, cells=cells, original_plane_pairing=original,
            saved_waveform_positions_mm=waveform['positions_mm'] if valid else None,
            saved_waveform_position_model=model if valid else None,
            position_covariance_mm2=waveform.get('position_covariance_mm2') if valid else None))
        if valid:
            result[-1].update({key: waveform[key] for key in ('position_alternatives', 'position_fit_status') if key in waveform})
    return result


def validate_candidates(imaging, archive, triggers):
    saved, lookup, archive_sha = saved_inputs(imaging, archive)
    W.require(len({r['original_trigger_id'] for r in triggers}) == len(triggers), 'Prepared candidate identities must be distinct')
    with closing(storage._open_readonly(archive)) as db:
        for prepared in triggers:
            tid = prepared['original_trigger_id']
            previous = lookup.get(tid)
            W.require(previous is not None, f'Prepared trigger {tid} is absent from the saved measured fit scope')
            record, adc_sha, record_sha = archived_record(db, previous)
            W.require(record_sha == prepared['archive_record_sha256'] and adc_sha == prepared['archive_adc_sha256'] and
                      previous['trigger_time_ns'] == prepared['trigger_time_ns'] and
                      previous['energy_keV'] == prepared['original_measured_trigger_energy_keV'] and
                      previous['projected_mass'] == prepared['original_projected_mass'] and
                      previous['unresolved_mass'] == prepared['original_unresolved_mass'],
                      f'Prepared trigger {tid} differs from the archived measured record')
            available = {p['pair_index']:p for p in pairing_inputs(saved, previous, record)}
            W.require(sorted(available) == sorted(p['pair_index'] for p in prepared['pairs']),
                      f'Prepared trigger {tid} differs from its saved fit pairing scope')
            for pair in prepared['pairs']:
                i = pair['pair_index']
                fitted_pair = available[i]
                original = fitted_pair['original_plane_pairing']
                expected = (fitted_pair['cells'], original['site_energies_keV'] if original else None,
                            original['nominal_mass'] if original else None,
                            fitted_pair['saved_waveform_positions_mm'], fitted_pair['saved_waveform_position_model'])
                actual = tuple(pair[k] for k in ('cells','measured_site_energies_keV','original_pair_mass',
                                                 'fitted_vertices_mm','waveform_model'))
                W.require(expected == actual, f'Prepared trigger {tid}, pair {i} changed fitted geometry, energy or weight')
                if 'position_measure' in pair:
                    import gegi_joint_position_measure as joint_position
                    for key in ('position_covariance_mm2', 'position_alternatives', 'position_fit_status'):
                        W.require(pair.get(key) == fitted_pair.get(key),
                                  f'Prepared trigger {tid}, pair {i} changed supplied joint uncertainty')
                    basis = {k: v for k, v in pair.items() if k != 'position_measure'}
                    W.require(pair['position_measure'] == joint_position.pair_measure(basis),
                              f'Prepared trigger {tid}, pair {i} changed its joint position measure')
    return archive_sha


def normalization_grid(normal, index):
    cases = normal['normalization_cases']
    grid = index['trial_grid']
    radii, directions = np.asarray(grid['radii_mm']), np.asarray(grid['unit_vectors'])
    positions = ((radii[:,None,None]*directions)+grid['origin_mm']).reshape(-1,3)
    W.require(np.array_equal(positions, np.asarray([p['source_mm'] for p in cases])) and
              [p['grid_index'] for p in cases] == list(range(len(positions))),
              'The numerator and matching normalizer use different source grids')
    region = np.asarray([index['source_region_codes'].index(p['source_region']) for p in cases])
    normal_cases = []
    for p in cases:
        lines = [dict(line, uninitialized_exit_mass_analytic_upper_bound=max(
            item['uninitialized_exit_mass_analytic_upper_bound'] for s in line['seed_results'] for item in s['estimates']))
            for line in p['lines']]
        normal_cases.append(dict(p, role='full_grid', lines=lines))
    return positions, region, dict(normalization_cases=normal_cases, trial_scope='full_declared_grid')


def run(args):
    W.require(not args.output.exists(), 'Choose a fresh empirical source-score output path')
    prepared, index, normal = (W.read(p) for p in (args.numerator, args.index, args.normalization))
    W.require(prepared['kind']=='gegi_measured_empirical_grid_blind_v1' and
              prepared['input_sha256'].get(args.index.name)==W.sha(args.index) and
              prepared['input_sha256'].get(args.normalization.name)==W.sha(args.normalization) and
              normal['recipe']['inputs_sha256']['kernel']==prepared['input_sha256'].get('first-scatter-energy-kernel.json') and
              normal['recipe']['base_rate_basis']==index['basis'],
              'Use a prepared empirical numerator with its exact branch index and matching empirical normalizer')
    filename = prepared['dataset']['name']
    W.require(Path(filename).name == filename, 'The prepared array must be a sibling of its receipt')
    dataset = args.numerator.parent/filename
    W.require(W.sha(dataset) == prepared['dataset']['sha256'], 'Prepared numerator array hash differs')
    positions, region, norm = normalization_grid(normal,index)
    archive_sha = validate_candidates(args.imaging, args.archive, index['measured_triggers'])
    with np.load(dataset, allow_pickle=False) as arrays:
        full = {key:arrays[key] for key in FIELDS}
        expected = len(index['branch_rows']), len(positions)
        identities = [(r['original_trigger_id'], r['pair_index'], tuple(r['site_index_order']), r['incident_keV'])
                      for r in index['branch_rows']]
        W.require(len(set(identities)) == len(identities) and all(a.shape == expected and not np.isposinf(a).any() for a in full.values()),
                  'Prepared measured branches must retain distinct identities and the complete declared grid')
        blind = score.fit_blind(index, norm, full | dict(trial_positions_mm=positions, trial_source_region=region))
    result = dict(kind='gegi_candidate_empirical_source_score_v1', measured_analysis=blind, blind_sha256=W.digest(blind),
                  input_sha256={k:W.sha(v) for k,v in [('imaging',args.imaging), ('numerator',args.numerator),
                    ('index',args.index), ('normalization',args.normalization)]} | dict(archive=archive_sha, arrays=W.sha(dataset)),
                  calibration_measure=normal['recipe']['measure'], unsupported_incident_lines=normal['recipe']['unsupported'],
                  candidate_inputs=index.get('candidate_inputs'), population=index.get('population'),
                  position_response=index.get('position_response', 'Point estimates; position covariance unknown.'),
                  limitations='Prepared empirical ideal topology response on the declared source grid. Original measured pairing '
                              'weights and unresolved geometry are retained. No ADC selection calibration or confidence intervals.')
    with args.output.open('xb') as out:
        out.write(W.encoded(result)+b'\n')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for option in ('imaging', 'archive', 'numerator', 'index', 'normalization', 'output'):
        p.add_argument('--'+option, type=Path, required=True)
    result = run(p.parse_args())
    print(dict(blind_sha256=result['blind_sha256'], triggers=len(result['measured_analysis']['measured_triggers'])))
