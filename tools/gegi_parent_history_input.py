"""Export every supported initial source parent from independent forward raw data.

The accepted GeGI producer owns transport, geometry and nuclear physics. This
adapter never starts it, reads candidate truth or filters parents by response.
Zero-Ge-deposit parents retain their actual original tracks and emissions.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
import importlib
import json
import math
from pathlib import Path
import sys

import gegi_empirical_parent_history as empirical
import gegi_cascade_physics_identity as cascade
import scenario_workflow as W

KIND = 'gegi_declared_forward_parent_history_library_v1'
DECLARATION_KIND = 'gegi_forward_parent_history_input_declaration_v1'
ROLE = 'independently_declared_forward_source_library'
SELECTION = 'all_initial_source_parents_before_detector_readout'
SCOPE = ('Complete original initial-parent roster from an explicitly selected independent '
    'at-rest Cs-137 or Co-60 forward library. Descendants stay grouped by initial parent, including '
    'actual emission tracks for zero-Ge-deposit parents. This retains the recorded '
    'Geant4/remage decay law, nuclear time policies and production cuts; it is not new '
    'angular-correlation validation, an activity clock or a detector-selected population. '
    'Unprovided native responses remain unknown. Original raw passive/zero step rows '
    'remain in the bound LH5 file; no complete world-energy closure is claimed.')


def _path(root, value):
    path = Path(value)
    ref = path.resolve().relative_to(root).as_posix() if path.is_absolute() else value
    return W.safe_path(root, ref)


def _binding(root, path):
    path = _path(root, path)
    return {'ref': path.relative_to(root).as_posix(), 'sha256': W.sha(path)}


def _bound(root, binding):
    path = _path(root, binding['ref'])
    W.require(W.sha(path) == binding['sha256'], 'Declared parent-history input changed: '+binding['ref'])
    return path


def _new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:stream.write(W.encoded(value)+b'\n')


def declare(root, transport_directory, output, *, library_id):
    """Write an explicit independent-library declaration without running a producer.

    The caller selects the separate forward raw run. Independence is explicitly
    declared by this role, not inferred from an arbitrary seed or folder name.
    """
    root = Path(root).resolve(); directory = _path(root, transport_directory); output = _path(root, output)
    W.require(type(library_id) is str and library_id and output.is_relative_to(root/'.local'),
              'Name the independently selected forward library and save its declaration under .local.')
    prepared = W.read(directory/'prepared.json'); run = W.read(directory/'run.json')
    W.require(prepared.get('kind') == 'gegi_source_prepared_v1' and prepared.get('status') == 'complete' and
              prepared.get('source_id') in empirical.SOURCE_PARENT_TYPES and run.get('kind') == 'gegi_transport_run_v1' and
              run.get('status') == 'complete' and run.get('returncode') == 0 and
              run['prepared_sha256'] == W.sha(directory/'prepared.json'),
              'Use a completed independently selected supported single-isotope GeGI raw transport run.')
    temporal = empirical.source_parent_contract(prepared['source_contract'])
    W.require(prepared['source_id'] == prepared['source_contract']['id'], 'Retain the original isotope source identity.')
    names = ('prepared.json', 'run.json', 'checked-plan.json', 'truth.lh5', 'run.log',
             'run.mac', 'geometry.gdml', 'prepare-receipt.json', 'decay-data.json', 'emlow-data.json')
    inputs = {name: _binding(root, directory/name) for name in names}
    W.require(inputs['truth.lh5']['sha256'] == run['source_lh5_sha256'], 'The original raw parent transport changed.')
    document = {'kind': DECLARATION_KIND, 'library_id': library_id, 'role': ROLE, 'selection': SELECTION,
        'source_id': prepared['source_id'], 'initial_parent_count': prepared['primary_count'], 'seed': prepared['seed'],
        'source_position_global_mm': deepcopy(prepared['source_position_global_mm']), 'transport_inputs': inputs,
        'temporal_contract': temporal,
        'independent_input_policy': 'Explicit forward source library, not an observed/candidate truth export or a detector/fit-selected parent subset.',
        'native_response_policy': 'Keep every original pulse group with native_binding=None; no native calculation or zero-waveform substitution.',
        'scope': SCOPE}
    if output.exists():W.require(W.read(output) == document, 'Preserve a different existing independent-library declaration.')
    else:_new(output, document)
    return document


def _source_reader(root):
    transport = str(root/'transport')
    if transport not in sys.path:sys.path.insert(0, transport)
    source = importlib.import_module('gegi_source')
    W.require(Path(source.__file__).resolve() == root/'transport/gegi_source.py',
              'Use this project\'s existing GeGI raw-event reader.')
    return source


def export_completed(root, declaration_binding, output):
    """Export exact records once, with original receipts and one raw-event pass.

    Do not invoke current producer/runtime requalification for sealed old raw
    science. The original event reader retains its units, ancestry and census
    constraints. Interrupted export files are preserved, never overwritten.
    """
    root = Path(root).resolve(); output = _path(root, output)
    W.require(output.is_relative_to(root/'.local') and output != root/'.local',
              'Save the independent parent library in its own .local output directory.')
    declaration = W.read(_bound(root, declaration_binding))
    W.require(declaration.get('kind') == DECLARATION_KIND and declaration.get('role') == ROLE and
              declaration.get('selection') == SELECTION and declaration.get('source_id') in empirical.SOURCE_PARENT_TYPES and
              type(declaration['library_id']) is str and declaration['library_id'] and
              type(declaration['initial_parent_count']) is int and declaration['initial_parent_count'] > 0,
              'Use the explicit all-parent independent forward supported-isotope declaration.')
    destination = output/'library.json'
    if destination.exists():
        previous = W.read(destination)
        W.require(previous.get('kind') == KIND and previous.get('declaration') == declaration_binding,
                  'Preserve the completed parent library with its original declaration.')
        _bound(root, previous['records']); return previous
    inputs = declaration['transport_inputs']; paths = {name: _bound(root, item) for name, item in inputs.items()}
    directory = paths['prepared.json'].parent
    W.require(all(path.parent == directory for path in paths.values()) and not output.is_relative_to(directory),
              'Bind one original transport root and export outside its preserved scientific files.')
    prepared, run, checked = (W.read(paths[name]) for name in ('prepared.json', 'run.json', 'checked-plan.json'))
    n = declaration['initial_parent_count']; selected = prepared['selection']; source_contract = prepared['source_contract']
    source_id = declaration['source_id']; temporal = empirical.source_parent_contract(source_contract)
    W.require('temporal_contract' not in declaration or declaration['temporal_contract'] == temporal,
              'Retain the original parent clock and all internal descendant delays.')
    W.require(prepared.get('kind') == 'gegi_source_prepared_v1' and prepared['status'] == 'complete' and
              prepared['source_id'] == source_contract['id'] == selected['source'] == source_id and
              prepared['primary_count'] == selected['primary_count'] == n and
              prepared['seed'] == selected['seed'] == run['seed'] == declaration['seed'] and
              prepared['source_position_global_mm'] == source_contract['position_global_mm'] ==
                  selected['source_position_mm'] == declaration['source_position_global_mm'] and
              checked['selection'] == selected and checked['source_contract'] == source_contract and
              checked['model_contract'] == prepared['model_contract'] and
              run['kind'] == 'gegi_transport_run_v1' and run['status'] == 'complete' and run['returncode'] == 0 and
              run['prepared_sha256'] == inputs['prepared.json']['sha256'] and
              run['source_lh5_sha256'] == inputs['truth.lh5']['sha256'] and
              run['transport_threads'] == prepared['transport_threads'] == 1 and run['random_engine'] == prepared['random_engine'],
              'Preserve original completed source, geometry, seed, parent denominator and raw identities.')
    W.require(source_contract['clock_policy'] == prepared['clock_policy'] == 'remage_initial_decay_secondaries_zero' and
              source_contract['initial_nuclei_per_primary'] == 1 and source_contract['particle'] == 'ion' and
              source_contract['pdg'] == empirical.SOURCE_PARENT_TYPES[source_id]['pdg'] and
              source_contract['daughter_lifetime_limit_ns'] == prepared['daughter_lifetime_limit_ns'],
              'Retain one supported initial at-rest parent per event, excluding initial daughter inventories and changed daughter time policies.')
    receipt = W.read(paths['prepare-receipt.json'])
    W.require(receipt['status'] == 'complete' and receipt['returncode'] == 0, 'Preserve the original geometry-preparation receipt.')
    for name in ('run.mac', 'geometry.gdml', 'decay-data.json', 'emlow-data.json'):
        W.require(prepared['files_sha256'][name] == inputs[name]['sha256'], 'Original prepared transport binding changed: '+name)
    cascade_identity = cascade.derive(root, inputs['run.mac'], prepared['runtime'],
        runtime_evidence={'document': inputs['prepared.json'], 'path': ['runtime']})
    cascade.require_known(cascade_identity)
    source = _source_reader(root); output.mkdir(parents=True, exist_ok=True); records_path = output/'parents.jsonl'
    counts = {'initial_parents': 0, 'zero_deposit_parents': 0, 'nonzero_parents': 0, 'positive_ge_rows': 0,
        'pulse_groups': 0, 'decay_photons': 0, 'line_photons': 0,
        'line_photon_counts': {row['name']: 0 for row in source_contract['diagnostic_lines']},
        'native_bound_groups': 0, 'native_unavailable_groups': 0}
    time_census = {'photon_time_ns_min': None, 'photon_time_ns_max': None,
        'group_onset_from_parent_ns_min': None, 'group_onset_from_parent_ns_max': None,
        'decay_photons_at_or_after_legacy_group_horizon': 0}
    group_roster = []
    with records_path.open('xb') as stream:
        for event in source.events(paths['truth.lh5'], prepared):
            parent_id = counts['initial_parents']; origin = event['vertex']['time']
            W.require(event['event_id'] == event['initial_primary_id'] == event['global_decay_id'] == parent_id and
                      event['source_id'] == source_id and math.isfinite(origin) and origin == source_contract['time_ns'],
                      'Preserve every initial parent exactly once, including actual zero-deposit emission tracks.')
            groups = [{'original_group_id': group['group_id'], 'onset_from_parent_ns': group['origin_time_ns']-origin,
                       'native_binding': None} for group in event['pulse_groups']]
            row = {'parent_id': parent_id, 'source_parent_identity': [declaration['library_id'], parent_id],
                'source_id': source_id, 'source_position_global_mm': deepcopy(prepared['source_position_global_mm']),
                'parent_origin_absolute_ns': origin, 'transport_event': event, 'native_groups': groups}
            stream.write(W.encoded(row)+b'\n'); counts['initial_parents'] += 1
            counts['nonzero_parents' if event['steps'] else 'zero_deposit_parents'] += 1
            counts['positive_ge_rows'] += len(event['steps']); counts['pulse_groups'] += len(groups)
            counts['native_unavailable_groups'] += len(groups)
            counts['decay_photons'] += event['decay_photon_count']; counts['line_photons'] += event['line_photon_count']
            for name, value in event['line_photon_counts'].items():counts['line_photon_counts'][name] += value
            for prefix, values in (
                ('photon_time_ns', [item['time_ns'] for item in event['decay_photons']]),
                ('group_onset_from_parent_ns', [item['onset_from_parent_ns'] for item in groups])):
                if values:
                    for suffix, function in (('_min', min), ('_max', max)):
                        previous = time_census[prefix+suffix]
                        time_census[prefix+suffix] = function(values) if previous is None else function(previous, function(values))
            time_census['decay_photons_at_or_after_legacy_group_horizon'] += sum(
                item['time_ns']-origin >= source_contract['grouping_policy']['horizon_ns'] for item in event['decay_photons'])
            group_roster.extend({'parent_id': parent_id, 'original_group_id': group['group_id'],
                'onset_from_parent_ns': group['origin_time_ns']-origin, 'positive_ge_rows': len(group['row_indices'])}
                for group in event['pulse_groups'])
    expected = run['counts']
    W.require(counts['initial_parents'] == n == expected['initial_primaries'] == expected['initial_decays'] and
              counts['zero_deposit_parents'] == expected['zero_deposit_primaries'] and
              counts['nonzero_parents'] == expected['nonzero_primaries'] and
              counts['initial_parents'] == counts['zero_deposit_parents']+counts['nonzero_parents'] and
              all(counts[key] == expected[key] for key in
                  ('positive_ge_rows', 'pulse_groups', 'decay_photons', 'line_photons', 'line_photon_counts')),
              'The complete exported parent census differs from the original transport receipt.')
    result = {'kind': KIND, 'status': 'complete_transport_library_native_unknown',
        'library_id': declaration['library_id'], 'role': ROLE, 'selection': SELECTION, 'initial_parent_count': n,
        'seed': prepared['seed'], 'source_id': source_id, 'source_contract': deepcopy(source_contract),
        'temporal_contract': temporal, 'time_census': time_census, 'native_group_roster': group_roster,
        'cascade_gamma_physics_identity': cascade_identity,
        'model_contract': deepcopy(prepared['model_contract']), 'coordinate_transform': deepcopy(prepared['coordinate_transform']),
        'source_position_global_mm': deepcopy(prepared['source_position_global_mm']), 'records': _binding(root, records_path),
        'declaration': deepcopy(declaration_binding), 'census': counts, 'parent_id_range': [0, n-1],
        'parent_prior_mass_rule': 'Each original initial-parent history has mass 1 / initial_parent_count; no detector selection or accepted-subset renormalization.',
        'units': {'deposits': {'energy': 'keV', 'length': 'mm', 'time': 'ns'},
            'raw_primary_and_tracks': {'energy': 'MeV', 'momentum': 'MeV (Geant4 c=1)', 'length': 'm', 'time': 'ns'},
            'parent_origin_absolute_ns': 'ns', 'onset_from_parent_ns': 'ns'},
        'provenance': {'transport_inputs': deepcopy(inputs), 'runtime': deepcopy(prepared['runtime']),
            'original_producers': deepcopy(prepared['source_sha256']), 'physics': deepcopy(prepared['physics']),
            'source_clock_policy': prepared['clock_policy'], 'daughter_lifetime_limit_ns': prepared['daughter_lifetime_limit_ns'],
            'material_tables': deepcopy(prepared['material_tables']), 'original_run_receipt': deepcopy(run),
            'reader_sha256': W.sha(source.__file__), 'adapter_sha256': W.sha(__file__),
            'source_admission_sha256': W.sha(empirical.__file__)},
        'new_physical_histories': 0, 'new_native': 0, 'scope': SCOPE}
    _new(destination, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    sub = parser.add_subparsers(dest='stage', required=True)
    declaration = sub.add_parser('declare'); declaration.add_argument('--transport', required=True)
    declaration.add_argument('--library-id', required=True); declaration.add_argument('--output', type=Path, required=True)
    export = sub.add_parser('export'); export.add_argument('--declaration', type=Path, required=True)
    export.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); root = args.root.resolve()
    result = (declare(root, args.transport, args.output, library_id=args.library_id) if args.stage == 'declare' else
              export_completed(root, _binding(root, args.declaration), args.output))
    print(json.dumps({'kind': result['kind'], 'library_id': result['library_id'],
                      'initial_parent_count': result['initial_parent_count'], 'new_physical_histories': 0,
                      'new_native': 0}, allow_nan=False))


if __name__ == '__main__':
    main()
