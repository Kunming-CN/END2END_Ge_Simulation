"""Direct all34 position templates for explicitly selected measured cells.

Collection reuses the pinned native worker and existing field cache. Center nodes
are copied exactly from the matching portable center bank, never recalculated.
"""
from __future__ import annotations

import argparse
from itertools import product
import json
from pathlib import Path

import numpy as np

import gegi_blind_native as native
import gegi_calibration_admission as admission
import scenario_workflow as W

KIND = 'gegi_direct_position_calibration_v1'
FRACTIONS = (-.4, -.2, 0., .2, .4)
DEPTHS = tuple(float(z) for z in range(-5, 6))


def recipe(cells):
    cells = sorted(set(tuple(cell) for cell in cells))
    W.require(cells and all(len(cell) == 2 and all(type(cid) is int for cid in cell) for cell in cells),
              'Select distinct integer X/Y collecting-strip cell pairs.')
    return [{'role': 'training', 'cell': list(cell), 'coordinates': [x, y, z]}
            for cell in cells for x, y, z in product(FRACTIONS, FRACTIONS, DEPTHS)
            if (x, y) != (0., 0.)]


def prepare(output, center_path, cells):
    output = Path(output).resolve(); center_path = Path(center_path).resolve()
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local',
              'Use a project-local output root.')
    W.require(not output.exists() or not any(output.iterdir()),
              'Keep existing native evidence; choose an empty output root.')
    W.require(center_path.is_relative_to(W.ROOT), 'Use the retained project center calibration.')
    with np.load(center_path, allow_pickle=False) as archive:
        manifest = json.loads(archive['manifest_utf8'].tobytes())
    points = recipe(cells); cells = sorted({tuple(point['cell']) for point in points})
    W.require(set(cells) <= {tuple(cell) for cell in manifest['calibrated_cells']},
              'Requested direct cells need matching calibrated centers.')
    W.require(manifest.get('native_response_identity') is not None,
              'Direct position templates need an exact native response identity.')
    output.mkdir(parents=True, exist_ok=True)
    request_path = native.mixed.native_request(output, len(points), response_mode='native_signals_only_v1',
                                             drift_cap_ns=1000., corrected_native=True)
    request = W.read(request_path)
    admission.admit_center_native(request, manifest, field_precision_bits=manifest['identity']['field_precision_bits'])
    plan = {'kind': native.KIND, 'purpose': KIND, 'points': points,
            'injection_energy_keV': native.ENERGY_KEV, 'cells': cells,
            'target_axes': {'xy_pitch': list(FRACTIONS), 'depth_mm': list(DEPTHS)},
            'center_calibration': {'ref': center_path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(center_path)},
            'native_request_sha256': W.sha(request_path),
            'source_sha256': {path.name: W.sha(path) for path in (Path(native.__file__), Path(__file__))},
            'scope': 'Selected measured-topology cells only; direct all34 training lattice, exact reused centers, no transport or new field solve.'}
    native.mixed.candidates.write_new(output / 'plan.json', plan)
    return {'additional_native_groups': len(points), 'reused_center_nodes': len(cells) * len(DEPTHS),
            'cells': cells, 'target_axes': plan['target_axes']}


def export(output):
    """Export qualified native nodes and bind every training injection identity."""
    import gegi_joint_calibration as calibration
    import gegi_joint_two_site as joint
    import gegi_pulse_stream as pulse

    output, plan, request = native.checked_plan(output)
    W.require(plan.get('purpose') == KIND, 'Select a prepared direct position lattice.')
    complete = W.read(output / 'native-complete.json')
    W.require(complete['plan_sha256'] == W.sha(output / 'plan.json') and
              all(W.sha(output / ref) == digest for ref, digest in complete['artifacts'].items()),
              'Completed direct native inputs changed.')
    center_path = W.ROOT / plan['center_calibration']['ref']
    manifest, templates, center_content_sha, center_archive_sha = calibration.load(center_path)
    admission.admit_center_native(request, manifest, field_precision_bits=manifest['identity']['field_precision_bits'])
    W.require(complete['native_response_identity'] == manifest['native_response_identity'],
              'Direct and center native identities differ.')
    W.require(len(complete['records']) == len(plan['points']) and
              [row['event_id'] for row in complete['records']] == list(range(len(plan['points']))),
              'Direct training identity census differs.')
    axes = (FRACTIONS, FRACTIONS, DEPTHS)
    W.require(plan['target_axes'] == {'xy_pitch': list(FRACTIONS), 'depth_mm': list(DEPTHS)} and
              plan['points'] == recipe(plan['cells']) and plan['injection_energy_keV'] == native.ENERGY_KEV,
              'Direct training recipe or units differ.')
    ready = W.read(output / 'native-ready.json')
    grids = {tuple(cell): {} for cell in plan['cells']}; unavailable = []; bindings = []
    store = native.open_store(output)
    try:
        W.require(list(store.keys()) == [(i, 0) for i in range(len(plan['points']))],
                  'Stored direct training group census differs.')
        for ordinal, (point, record) in enumerate(zip(plan['points'], complete['records'], strict=True)):
            group = native.injection_group(point, ordinal, ready['channels'])
            digest = native.storage.sha(native.storage.encoded(group))
            W.require(all(record[key] == point[key] for key in ('role', 'cell', 'coordinates')) and
                      record['input_sha256'] == digest and record['position_mm'] == group['steps'][0]['position_mm'],
                      'A direct training injection identity changed.')
            bindings.append({'event_id': ordinal, 'cell': point['cell'], 'coordinates': point['coordinates'],
                             'input_sha256': digest, 'qualified': record['qualified'], 'status': record['status']})
            cell = tuple(point['cell']); saved, signals = store.read(ordinal, 0, with_signals=True)
            qualified = native.center.qualify_cell(saved, signals, cell)
            W.require(qualified == record['qualified'] and saved['status'] == record['status'],
                      'Direct native qualification changed.')
            if not qualified:
                unavailable.append(ordinal); continue
            grids[cell][tuple(point['coordinates'])] = pulse._sample_pulse(
                pulse.prepare_native(signals, manifest['channels'], terminal_complete=True), joint.VOLTAGE_NS) / native.ENERGY_KEV
    finally:
        store.close()
    result = {'kind': KIND, 'native_groups': complete['counts'], 'unavailable_native_event_ids': unavailable,
              'plan_sha256': W.sha(output / 'plan.json'), 'native_complete_sha256': W.sha(output / 'native-complete.json')}
    if unavailable:
        result['status'] = 'unknown_incomplete_training_lattice'
        W.write(output / 'direct-export.json', result)
        return result
    values = []
    for cell in sorted(grids):
        for depth, waveform in zip(joint.DEPTH_MM, templates[cell].center_v_per_keV, strict=True):
            grids[cell][(0., 0., float(depth))] = waveform
        W.require(set(grids[cell]) == set(product(*axes)), 'Direct training lattice has missing or extra nodes.')
        values.append(np.stack([grids[cell][xyz] for xyz in product(*axes)]).reshape(
            *[len(axis) for axis in axes], 34, len(joint.VOLTAGE_NS)))
    values = np.asarray(values, dtype='<f8', order='C')
    bank = {'kind': KIND, 'axes': axes, 'cells': sorted(grids),
            'center_calibration': {'archive_sha256': center_archive_sha, 'content_sha256': center_content_sha},
            'identity': manifest['identity'], 'native_response_identity': manifest['native_response_identity'],
            'values_sha256': native.storage.sha(values), 'training_inputs': bindings,
            'training_inputs_sha256': native.storage.sha(native.storage.encoded(bindings)),
            'native_request_sha256': plan['native_request_sha256'],
            'native_plan_sha256': result['plan_sha256'], 'native_complete_sha256': result['native_complete_sha256'],
            'native_sqlite_sha256': W.sha(output / 'native.sqlite'),
            'injection_energy_keV': native.ENERGY_KEV,
            'units': 'V/keV; x/y fractions of strip pitch; z mm; all34 contacts; analog time ns',
            'source_sha256': plan['source_sha256'], 'scope': plan['scope']}
    path = output / 'gegi-direct-lattice.npz'
    with path.open('xb') as stream:
        np.savez_compressed(stream, manifest_utf8=np.frombuffer(native.storage.encoded(bank), dtype=np.uint8),
                            direct_v_per_keV=values)
    result.update(status='completed', path=path.relative_to(W.ROOT).as_posix(), sha256=W.sha(path),
                  training_nodes_including_reused_centers=int(np.prod(values.shape[:4])))
    W.write(output / 'direct-export.json', result)
    return result


def load(center_path, direct_path):
    """Load portable direct templates only with their exact center/native bank."""
    import gegi_blind_position as blind
    import gegi_joint_calibration as calibration
    import gegi_joint_two_site as joint

    manifest, templates, content_sha, archive_sha = calibration.load(Path(center_path))
    with np.load(direct_path, allow_pickle=False) as archive:
        direct = json.loads(archive['manifest_utf8'].tobytes()); values = archive['direct_v_per_keV']
    axes = (np.asarray(FRACTIONS), np.asarray(FRACTIONS), np.asarray(DEPTHS))
    cells = [tuple(cell) for cell in direct['cells']]
    W.require(direct.get('kind') == KIND and direct['axes'] == [list(axis) for axis in axes] and
              direct['center_calibration'] == {'archive_sha256': archive_sha, 'content_sha256': content_sha} and
              direct['native_response_identity'] == manifest.get('native_response_identity') and
              direct['identity'] == manifest['identity'] and direct['native_response_identity'] is not None,
              'Direct lattice center, native response, fields or axes identity differs.')
    W.require(cells and cells == sorted(set(cells)) and set(cells) <= set(templates) and
              values.shape == (len(cells), 5, 5, 11, 34, len(joint.VOLTAGE_NS)) and
              values.dtype == np.dtype('<f8') and values.flags.c_contiguous and np.isfinite(values).all() and
              native.storage.sha(values) == direct['values_sha256'], 'Direct lattice coverage, samples or hash differs.')
    inputs = direct['training_inputs']; points = recipe(cells)
    W.require(native.storage.sha(native.storage.encoded(inputs)) == direct['training_inputs_sha256'] and
              len(inputs) == len(points) and direct['injection_energy_keV'] == native.ENERGY_KEV and
              all(item['cell'] == point['cell'] and item['coordinates'] == point['coordinates'] and
                  item['event_id'] == ordinal and item['qualified'] is True and
                  item['input_sha256'] == native.storage.sha(native.storage.encoded(
                      native.injection_group(point, ordinal, manifest['channels'])))
                  for ordinal, (point, item) in enumerate(zip(points, inputs, strict=True))),
              'Direct lattice training input identities differ.')
    for cell, grid in zip(cells, values, strict=True):
        base = templates[cell]
        W.require(np.array_equal(grid[2, 2], base.center_v_per_keV), 'Direct lattice changed a retained center sample.')
        lateral = grid[np.ix_((0, 2, 4), (0, 2, 4), (0, 5, 10))] - base.center_v_per_keV[[0, 5, 10]]
        templates[cell] = blind.DirectTemplate(base.cell, base.origin_mm, base.pitch_mm, base.center_v_per_keV,
                                               lateral, axes, grid, 'cubic_tensor')
    return manifest, templates, direct


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'collect', 'export'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--center', type=Path, default=W.ROOT / '.local/gegi-corrected-center-calibration.npz')
    parser.add_argument('--cell', action='append', default=[], help='Measured X:Y collecting-strip IDs')
    args = parser.parse_args()
    cells = [tuple(map(int, cell.split(':'))) for cell in args.cell]
    result = prepare(args.output, args.center, cells) if args.stage == 'prepare' else (
        native.collect(args.output) if args.stage == 'collect' else export(args.output))
    print(json.dumps({key: value for key, value in result.items()
                      if key not in ('records', 'artifacts', 'native_response_identity')}, allow_nan=False))


if __name__ == '__main__':
    main()
