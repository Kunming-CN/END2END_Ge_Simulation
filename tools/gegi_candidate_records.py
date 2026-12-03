"""Original measured triggers, fitted interactions and projected order support."""

from contextlib import closing
import copy
import json
import zlib

import numpy as np

import gegi_candidate_storage as storage
import gegi_continuous_plane as PLANE
import gegi_joint_imaging as J

ANALYSIS_KIND = 'gegi_candidate_measured_imaging_v1'
SELECTED_SCOPE = 'explicit_selected_candidates'


def saved_events(saved, archive, *, require_full_scope=True):
    """Join saved fits to immutable trigger IDs and the archive's measured strip data."""
    if saved['candidate_analysis']['scope'] == SELECTED_SCOPE:
        if require_full_scope:
            raise ValueError('Selected directional maps are not the full acquisition fit scope')
        return _selected_saved_events(saved, archive)
    old_rows = saved['triggers']
    receipt = saved['fit_receipt']
    analysis = saved['candidate_analysis']
    qualified = saved['selection']['qualified_triggers']
    acquired = [{} for _ in range(qualified)]
    joins = []
    ids = [row['original_trigger_id'] for row in old_rows]
    indices = [row['trigger_index'] for row in old_rows]
    scope, selected = analysis['scope'], analysis['selected_original_trigger_ids']
    if (scope not in ('all_two_strip_candidates', 'explicit_analysis_subset') or analysis['kind'] != ANALYSIS_KIND
            or require_full_scope and scope != 'all_two_strip_candidates'
            or scope == 'all_two_strip_candidates' and ids != selected
            or not set(selected) <= set(ids) or sorted(set(selected)) != selected or sorted(set(ids)) != ids
            or sorted(set(indices)) != indices or any(i < 1 or i > qualified for i in indices)
            or len(ids) != receipt['two_strip_triggers']
            or len(ids) != saved['selection']['two_strip_triggers']):
        raise ValueError('Expected the complete measured fit scope with unique original trigger IDs')
    with closing(storage._open_readonly(archive)) as db:
        for prior in old_rows:
            trigger_id = prior['original_trigger_id']
            stored = db.execute('SELECT record, adc_sha256, record_sha256 FROM triggers WHERE trigger_id=?',
                                (trigger_id,)).fetchone()
            if stored is None:
                raise ValueError(f'Original trigger {trigger_id} is missing from the candidate archive')
            body, adc_sha, record_sha = stored
            record = json.loads(zlib.decompress(body))
            if (storage._record_digest(record, adc_sha) != record_sha
                    or record['decision'] != 'candidate' or record['trigger_id'] != trigger_id
                    or record['trigger_time_ns'] != prior['trigger_time_ns']
                    or record['card']['energy_keV'] != prior['energy_keV']
                    or record['identities'] != prior['diagnostic_input_group_ordinals']):
                raise ValueError(f'Saved candidate differs from its archive record at trigger {trigger_id}')
            card = record['card']
            acquired[prior['trigger_index']-1] = card
            joins.append(dict(original_trigger_id=trigger_id, archive_record_sha256=record_sha,
                              archive_adc_sha256=adc_sha, input_group_ordinals=record['identities']))
    records, rows = PLANE.measured_events({'triggers': acquired}, receipt)
    for record, row, old, fit, join in zip(records, rows, old_rows, receipt['candidates'], joins, strict=True):
        # Rebuild only the cones, from saved measured energies and saved fitted XYZ.
        cones = iter(record['candidates'])
        for pair, previous in zip(row['pairings'], old['pairings'], strict=True):
            if any(pair.get(key) != previous.get(key) for key in ('index', 'cells', 'site_energies_keV', 'nominal_mass',
                    'waveform_fit_status', 'waveform_position_model', 'lateral_calibration_support', 'lateral_fallback_reason')):
                raise ValueError('Saved backprojection pairing does not reproduce from the archived measurements')
            for order, original in zip(pair['orders'], previous['orders'], strict=True):
                expected_status = 'available' if original['status'] in ('projected', 'no_plane_response') else original['status']
                if (order['status'] != expected_status or order['order'] != tuple(original['order'])
                        or order['nominal_mass'] != original['nominal_mass']):
                    raise ValueError(f"Saved order status or identity differs at trigger {join['original_trigger_id']}")
                if order['status'] == 'available':
                    geometry = {key: original[key] for key in PLANE.GEOMETRY_KEYS}
                    if not all(np.allclose(value, order[key], rtol=0., atol=1e-12) for key, value in geometry.items()):
                        raise ValueError(f"Saved geometry differs from its fit at trigger {join['original_trigger_id']}")
                    # Preserve the original coordinates to remove cross-platform libm roundoff.
                    order.update(geometry)
                    next(cones).update(geometry)
        record['event_id'] = join['original_trigger_id']
        row.update(join, fit_flags=fit['flags'], saved_projected_mass=old['projected_mass'])
        measured_pairs = acquired[row['trigger_index']-1]['two_strip_pairings']['pairings']
        for pair in row['pairings']:
            fitted = next(p['fit'] for p in fit['pairings'] if p['index'] == pair['index'])
            measured = next(p for p in measured_pairs if p['index'] == pair['index'])
            pair['strip_energy_residuals_keV'] = [site['x_minus_y_energy_keV'] for site in measured['sites']]
            pair['fit_contacts'] = fitted.get('contacts')
            pair['center_fit_diagnostics'] = {kind: models['center'] for kind, models in fitted.get('fits', {}).items()}
            if 'lateral_calibration_support' in pair:
                pair['lateral_fit_diagnostics'] = {kind: value for kind, value in fitted.get('fits', {}).get('waveform', {}).items()
                                                   if kind != 'center'}
    return records, rows


def _archive_record(db, trigger_id):
    stored = db.execute('SELECT record, adc_sha256, record_sha256 FROM triggers WHERE trigger_id=?',
                        (trigger_id,)).fetchone()
    if stored is None:
        raise ValueError(f'Original trigger {trigger_id} is absent from this archive')
    body, adc_sha, record_sha = stored
    record = json.loads(zlib.decompress(body))
    if (record['trigger_id'] != trigger_id or record['decision'] != 'candidate'
            or storage._record_digest(record, adc_sha) != record_sha):
        raise ValueError(f'Original trigger {trigger_id} is not an intact retained candidate')
    return record, adc_sha, record_sha


def _selected_saved_events(saved, archive):
    records, rows = copy.deepcopy((saved['selected_event_records'], saved['triggers']))
    ids = saved['candidate_analysis']['selected_original_trigger_ids']
    if (ids != sorted(set(ids)) or len(records) != len(ids) or len(rows) != len(ids)
            or saved['selection']['selected_triggers'] != len(ids)):
        raise ValueError('Selected map identities or event count differ')
    with closing(storage._open_readonly(archive)) as db:
        for tid, raw, row in zip(ids, records, rows, strict=True):
            original, adc_sha, record_sha = _archive_record(db, tid)
            if (raw['event_id'] != tid or row['original_trigger_id'] != tid
                    or raw['energy_keV'] != original['card']['energy_keV']
                    or row['energy_keV'] != raw['energy_keV']
                    or row['trigger_time_ns'] != original['trigger_time_ns']
                    or row['archive_adc_sha256'] != adc_sha or row['archive_record_sha256'] != record_sha):
                raise ValueError('Selected map differs from its original measured archive')
            orders = [o for p in row['pairings'] for o in p['orders']
                      if o['status'] in ('projected', 'no_plane_response')]
            for cone, order in zip(raw['candidates'], orders, strict=True):
                if (cone['prior_weight'] != order['nominal_mass'] or any(
                        cone[key] != order[key] for key in PLANE.GEOMETRY_KEYS)):
                    raise ValueError('Selected cone differs from its saved contribution')
                order['status'] = 'available'
    return records, rows


def _interaction_event(result, original, adc_sha, record_sha, saved):
    """Replace one event using its bound joint position measure, retaining both orders."""
    import gegi_position_measure as measure

    tid = original['trigger_id']; observed = result['observation']; bindings = result['input_sha256']
    expected = saved['input_sha256']
    if (result['original_trigger_id'] != tid or observed['original_trigger_id'] != tid
            or bindings['acquisition'] != expected['acquisition']
            or bindings['candidate_archive'] != expected['candidate_store']
            or bindings['center_calibration'] != expected['calibration']
            or observed['archive_adc_sha256'] != adc_sha or observed['archive_record_sha256'] != record_sha
            or observed['trigger_time_ns'] != original['trigger_time_ns']
            or observed['measured_energy_keV'] != original['card']['energy_keV']):
        raise ValueError('Interaction result belongs to a different acquisition, calibration or original ADC')
    distribution = measure.joint_measure(result['fit']['alternatives'], result['fit']['status'])
    record = dict(event_id=tid, energy_keV=original['card']['energy_keV'], candidates=[])
    row = dict(original_trigger_id=tid, trigger_time_ns=original['trigger_time_ns'],
               energy_keV=record['energy_keV'], archive_adc_sha256=adc_sha, archive_record_sha256=record_sha,
               input_group_ordinals=original['identities'], pairings=[],
               reconstruction_method=result['method'], fit_status=result['status'],
               position_measure=distribution, adc_window_status=observed['adc_window_status'])
    for node in distribution['nodes']:
        pair = dict(index=len(row['pairings']), alternative_index=node['alternative_index'],
                    node_index=node['node_index'], nominal_mass=node['weight'], cells=node['cells'],
                    site_energies_keV=node['energies_keV'], waveform_fit_status=result['status'], orders=[])
        row['pairings'].append(pair)
        if len(node['positions_mm']) != 2:
            pair['status'] = 'single_site_without_directional_cone'
            continue
        sites = [dict(position_mm=xyz, energy_keV=energy) for xyz, energy in
                 zip(node['positions_mm'], node['energies_keV'], strict=True)]
        for order in ((0, 1), (1, 0)):
            geometry = PLANE.cone(*(sites[i] for i in order))
            item = dict(order=order, nominal_mass=node['weight']/2., status='no_usable_cone')
            if geometry is not None:
                item.update(status='available', **{key: geometry[key] for key in PLANE.GEOMETRY_KEYS})
                # Joint covariance is already integrated by correlated positive nodes.
                # A zero conditional covariance prevents adding strip quantization again.
                record['candidates'].append(dict(geometry, prior_weight=item['nominal_mass'],
                                                  position_covariance_mm2=np.zeros((2, 3, 3)).tolist()))
            pair['orders'].append(item)
    return record, row


def selected_map(saved, archive, original_ids, interaction_results=None, *, z_mm, extent_mm=120.,
                 step_mm=4., sigma_deg=5., plane_prior=PLANE.DEFAULT_PLANE_PRIOR):
    """Project an explicit readout-selected subset, reusing saved fits exactly once per ID."""
    ids = list(original_ids); interactions = interaction_results or {}
    if (not ids or any(type(tid) is not int or tid <= 0 for tid in ids) or len(ids) != len(set(ids))
            or not set(interactions) <= set(ids)):
        raise ValueError('Select distinct positive original trigger IDs from this acquisition')
    ids.sort()
    if saved['candidate_analysis']['scope'] == SELECTED_SCOPE:
        raise ValueError('Choose the original saved acquisition map as the subset source')
    legacy_ids = [tid for tid in ids if tid not in interactions]
    positions = {row['original_trigger_id']: i for i, row in enumerate(saved['triggers'])}
    if not set(legacy_ids) <= positions.keys():
        raise ValueError('Selected ID needs a saved two-strip fit or a completed matching interaction reconstruction')
    legacy = {}
    if legacy_ids:
        subset = copy.deepcopy(saved)
        subset['triggers'] = [subset['triggers'][positions[tid]] for tid in legacy_ids]
        subset['fit_receipt']['candidates'] = [subset['fit_receipt']['candidates'][positions[tid]] for tid in legacy_ids]
        for ordinal, fit in enumerate(subset['fit_receipt']['candidates'], 1):
            fit['ordinal'] = ordinal
        subset['fit_receipt']['two_strip_triggers'] = len(legacy_ids)
        subset['selection']['two_strip_triggers'] = len(legacy_ids)
        subset['candidate_analysis'].update(scope='explicit_analysis_subset', selected_original_trigger_ids=legacy_ids)
        records, rows = saved_events(subset, archive, require_full_scope=False)
        for raw, row in zip(records, rows, strict=True):
            row['reconstruction_method'] = 'saved_waveform_fit'
            legacy[row['original_trigger_id']] = (raw, row)
    records, rows = [], []
    with closing(storage._open_readonly(archive)) as db:
        for tid in ids:
            if tid in interactions:
                original, adc_sha, record_sha = _archive_record(db, tid)
                raw, row = _interaction_event(interactions[tid], original, adc_sha, record_sha, saved)
            else:
                raw, row = legacy[tid]
            records.append(raw); rows.append(row)
    # Reuse the established projection engine with the actual selected event list.
    acquisition = dict(triggers=[dict(energy_keV=raw['energy_keV']) for raw in records],
        counts=dict(qualified_triggers=len(ids), qualified_energies=sum(raw['energy_keV'] is not None for raw in records)),
        exposure={key: saved['selection'][key] for key in ('clock_live_time_ns', 'qualified_adc_live_time_ns')})
    result = PLANE._project(acquisition, records, rows, len(ids), z_mm=z_mm, extent_mm=extent_mm,
                            step_mm=step_mm, sigma_deg=sigma_deg, plane_prior=plane_prior)
    source_selection = copy.deepcopy(saved['selection'])
    result['selection'] = dict(source_selection, selected_triggers=len(ids), source_population=source_selection)
    analysis = copy.deepcopy(saved['candidate_analysis'])
    analysis.update(scope=SELECTED_SCOPE, selected_original_trigger_ids=ids, requested_original_trigger_ids=ids,
                    selected_candidates=len(ids), source_two_strip_candidates=analysis['two_strip_candidates'],
                    interaction_original_trigger_ids=sorted(interactions), include_shared_strip=False)
    result.update(candidate_analysis=analysis, input_sha256=copy.deepcopy(saved['input_sha256']),
                  calibration_bundle=copy.deepcopy(saved['calibration_bundle']), selected_event_records=records,
                  fit_receipt=dict(kind='gegi_selected_candidate_fits_v1', selected_triggers=len(ids),
                    candidates=[dict(original_trigger_id=row['original_trigger_id'],
                                     method=row['reconstruction_method'], status=row.get('fit_status', 'saved')) for row in rows]))
    for key in ('position_model', 'lateral_calibration_bundle'):
        if key in saved['fit_receipt']:
            result['fit_receipt'][key] = copy.deepcopy(saved['fit_receipt'][key])
    result['model'].update(geometry='Selected measured candidates: saved waveform geometry or bound all-electrode interaction results.',
        normalization='Each finite-vertex angular contribution is normalized over the declared grid and plane prior, '
                      'then multiplied by its retained event weight. Values are nominal trigger units per cell. '
                      'Refined interactions integrate joint position covariance without adding strip uncertainty again; '
                      'saved waveform fits retain their original position response.',
        ambiguity='One nominal unit per original trigger. Saved waveform orders retain their original weights. '
                  'Interaction results retain their joint position alternatives and split each two-site node equally between both photon orders. '
                  'Unavailable, single-site and unusable-order mass remains unresolved.',
        position_uncertainty='Interaction position covariance uses joint positive cubature, including cross-site terms. '
                             'Its local covariance is uncalibrated; energy and onset are held fixed. '
                             'Legacy waveform fits keep their original strip uncertainty.',
        interpretation='Directional compatibility on a declared plane, not calibrated source probability or a distance estimate.')
    return result


def events_from_saved(saved, archive, settings=None, *, require_full_scope=True):
    """Return prepared events with original trigger IDs and their measured ledgers."""
    model = saved['model']
    settings = settings or J.ResponseSettings(angular_nuisance_sigma_deg=model['angular_nuisance_sigma_deg'])
    settings.validate()
    if settings.strip_pitch_mm != model['strip_pitch_mm']:
        raise ValueError('The saved plane used a different detector strip pitch')
    records, rows = saved_events(saved, archive, require_full_scope=require_full_scope)
    return J.prepare_events(records, settings), rows


def projected_order(candidate, points, settings, prior_weights):
    """Return the original normalized available-order contribution on this grid."""
    valid = np.linalg.norm(points-candidate.vertex, axis=1) > 1e-9
    kernel = J.candidate_response(candidate, points[valid], settings)
    if prior_weights is not None:
        kernel *= prior_weights[valid]
    norm = float(kernel.sum())
    if norm <= 0:
        return valid, kernel
    return valid, candidate.prior*(kernel/norm)


def peak_cell_contributors(saved, archive, label):
    """Attribute the saved maximum to measured triggers and fitted orders."""
    grid, model = saved['grid'], saved['model']
    layer = saved['layers'][label]
    peak_index = int(np.argmax(layer['mass']))
    peak_mass = float(np.asarray(layer['mass']).ravel()[peak_index])
    if peak_mass <= 0:
        return dict(peak=None, contributors=[])
    ticks, points = J.plane_grid(grid['extent_mm'], grid['step_mm'], grid['assumed_z_mm'])
    if grid['x_mm'] != ticks.tolist() or grid['y_mm'] != ticks.tolist():
        raise ValueError('Saved map grid differs from its source-plane settings')
    settings = J.ResponseSettings(angular_nuisance_sigma_deg=model['angular_nuisance_sigma_deg'])
    events, rows = events_from_saved(saved, archive, settings, require_full_scope=False)
    mask = np.ones(len(events), dtype=bool) if label == 'all' else J.spectral_membership(events, PLANE.LINE_ENERGIES_KEV)[label]
    if int(mask.sum()) != layer['triggers']:
        raise ValueError('Saved measured-energy window membership differs from its trigger census')
    prior = model['plane_prior']
    weights = None if prior == PLANE.DEFAULT_PLANE_PRIOR else PLANE.plane_prior_weights(points, grid['step_mm'], prior)
    contributions = []
    for index in np.flatnonzero(mask):
        event, row = events[index], rows[index]
        candidates = iter(event.candidates)
        pairs = []
        for pair in row['pairings']:
            orders = []
            for order in pair['orders']:
                mass = 0.
                if order['status'] == 'available':
                    valid, values = projected_order(next(candidates), points, settings, weights)
                    if valid[peak_index]:
                        mass = float(values[np.count_nonzero(valid[:peak_index])])
                orders.append(dict(order, peak_cell_mass=mass))
            pairs.append(dict(pair, orders=orders))
        mass = sum(order['peak_cell_mass'] for pair in pairs for order in pair['orders'])
        if mass > 0:
            contributions.append(dict(row, pairings=pairs, peak_cell_mass=mass, peak_cell_share=mass/peak_mass))
    if not np.isclose(sum(row['peak_cell_mass'] for row in contributions), peak_mass, rtol=0., atol=1e-12):
        raise ValueError('Order contributions do not reproduce the saved brightest cell')
    contributions.sort(key=lambda row: (-row['peak_cell_mass'], row['original_trigger_id']))
    xy = points[peak_index].tolist()
    return dict(peak=dict(position_mm=xy, mass=peak_mass,
                          on_image_edge=bool(abs(xy[0]) == ticks[-1] or abs(xy[1]) == ticks[-1])),
                contributors=contributions)
