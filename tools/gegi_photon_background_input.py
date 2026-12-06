"""Export complete independently declared mono-gamma histories, without simulation.

The source is the existing GeGI isotropic one-photon forward producer, not a
radioactive parent or an activity model. Every emitted photon keeps mass 1/N,
including zero-Ge-deposit histories. Rate is emitted photons/s, never Bq.
No observed candidate, transport, native response, noise or score is generated.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import gegi_campaign_response as response
import gegi_cascade_physics_identity as cascade
from gegi_parent_history_input import (
    KIND, ROLE, SELECTION, _path, _binding, _bound, _new, _source_reader)
import scenario_workflow as W

DECLARATION_KIND = 'gegi_forward_photon_background_input_declaration_v1'
SOURCE = 'gegi_mono_gamma_v1'
SOURCE_FAMILY = 'external_emitted_mono_gamma_history'
RATE_UNIT = 'emitted_photons_per_second'
SCOPE = ('A finite empirical library of all emitted photons from an explicitly '
    'independent, original monoenergetic isotropic GeGI forward run. The original '
    'energy, source position, geometry, tracks, internal times, denominator and '
    'seed remain fixed. This is an external photon-input primitive, not Cs/Co '
    'decay, activity, a measured background, a continuous physical distribution '
    'or validated source inference. No rate or source position is inferred from '
    'observations. Missing native responses are unknown; zero-Ge-deposit photons '
    'retain positive prior mass. Original passive and zero step rows stay in '
    'the bound LH5 file; no complete world-energy closure is claimed.')


def photon_contract(source):
    """Admit the exact existing one-emitted-photon source law, preserving energy.

    Some sealed original contracts predate the count_unit annotation. Their
    explicit particles_per_primary=1 and original normalization already define
    emitted-photon counting; the original source dictionary is never rewritten.
    """
    expected = {'id': SOURCE, 'particle': 'gamma', 'pdg': 22,
        'distribution': 'point', 'angular_policy': 'isotropic_4pi',
        'particles_per_primary': 1, 'time_ns': 0,
        'normalization': 'per emitted monoenergetic gamma; no activity or decay claim'}
    W.require(all(source.get(key) == value for key, value in expected.items()) and
        'mode' not in source and 'initial_nuclei_per_primary' not in source and
        source.get('count_unit', 'emitted gamma') == 'emitted gamma',
        'Use the original single isotropic emitted gamma contract, not an isotope or selected secondary-photon library.')
    energy = source.get('energy_keV'); position = source.get('position_global_mm')
    W.require(type(energy) in (int, float) and math.isfinite(energy) and energy > 0 and
        type(position) is list and len(position) == 3 and
        all(type(x) in (int, float) and math.isfinite(x) for x in position),
        'Retain the exact positive photon energy and finite original global source point.')
    return {'kind': 'gegi_emitted_photon_internal_time_contract_v1',
        'source_id': SOURCE, 'root_entity': 'emitted_photon', 'root_pdg': 22,
        'energy_keV': energy, 'clock_policy': 'original_single_photon_emission_at_time_zero',
        'parent_origin': 'original primary vertex time in ns',
        'internal_group_onset': 'original_group.origin_time_ns - original_primary.vertex.time',
        'absolute_group_placement': 'declared_photon_emission_absolute_ns + onset_from_parent_ns',
        'emissions_per_history': 1, 'count_unit': 'emitted gamma', 'rate_unit': RATE_UNIT,
        'nuclear_activity_conversion': None, 'initial_daughter_inventory': 'not_a_nuclear_source'}


def declare(root, transport_directory, output, *, library_id):
    """Bind one explicit independent complete forward run, without exporting it."""
    root = Path(root).resolve(); directory = _path(root, transport_directory); output = _path(root, output)
    W.require(type(library_id) is str and library_id and output.is_relative_to(root/'.local'),
        'Name the independent emitted-photon library and save its declaration below .local.')
    prepared = W.read(directory/'prepared.json'); run = W.read(directory/'run.json')
    W.require(prepared.get('kind') == 'gegi_source_prepared_v1' and prepared.get('status') == 'complete' and
        prepared.get('source_id') == SOURCE and run.get('kind') == 'gegi_transport_run_v1' and
        run.get('status') == 'complete' and run.get('returncode') == 0 and
        run['prepared_sha256'] == W.sha(directory/'prepared.json'),
        'Use a completed independent original GeGI mono-gamma transport run.')
    temporal = photon_contract(prepared['source_contract'])
    n = prepared['primary_count']
    W.require(type(n) is int and n > 0, 'Retain the original full emitted-photon denominator.')
    names = ('prepared.json', 'run.json', 'checked-plan.json', 'truth.lh5', 'run.log',
        'run.mac', 'geometry.gdml', 'prepare-receipt.json', 'emlow-data.json')
    inputs = {name: _binding(root, directory/name) for name in names}
    W.require(inputs['truth.lh5']['sha256'] == run['source_lh5_sha256'],
        'The original emitted-photon raw transport changed.')
    document = {'kind': DECLARATION_KIND, 'library_id': library_id, 'role': ROLE,
        'selection': SELECTION, 'source_family': SOURCE_FAMILY, 'source_id': SOURCE,
        'root_entity': 'emitted_photon', 'initial_parent_count': n, 'emitted_photon_count': n,
        'count_unit': 'emitted gamma', 'rate_unit': RATE_UNIT, 'seed': prepared['seed'],
        'source_position_global_mm': deepcopy(prepared['source_position_global_mm']),
        'temporal_contract': temporal, 'transport_inputs': inputs,
        'independent_input_policy': 'Explicit independent forward input, not observed/candidate truth or a Ge-hit/fit-selected subset.',
        'native_response_policy': 'Original complete nonzero histories have native_binding=None until explicitly collected; absence never means zero.',
        'scope': SCOPE}
    if output.exists():W.require(W.read(output) == document, 'Preserve a different existing photon-input declaration.')
    else:_new(output, document)
    return document


def export_completed(root, declaration_binding, output):
    """Read every original emission exactly once and preserve its whole history.

    Reuse the existing raw reader and canonical mono-gamma native grouping.
    No nuclear-decay fields or synthetic emissions are added to raw events.
    Interrupted exports and completed outputs are never overwritten.
    """
    root = Path(root).resolve(); output = _path(root, output)
    W.require(output.is_relative_to(root/'.local') and output != root/'.local',
        'Save the independent photon library in its own .local output directory.')
    declaration = W.read(_bound(root, declaration_binding))
    W.require(declaration.get('kind') == DECLARATION_KIND and declaration.get('role') == ROLE and
        declaration.get('selection') == SELECTION and declaration.get('source_family') == SOURCE_FAMILY and
        declaration.get('source_id') == SOURCE and declaration.get('rate_unit') == RATE_UNIT and
        type(declaration['library_id']) is str and declaration['library_id'] and
        type(declaration['emitted_photon_count']) is int and declaration['emitted_photon_count'] > 0 and
        declaration['initial_parent_count'] == declaration['emitted_photon_count'],
        'Use an explicit complete independently declared emitted-photon input.')
    destination = output/'library.json'
    if destination.exists():
        previous = W.read(destination)
        W.require(previous.get('kind') == KIND and previous.get('source_family') == SOURCE_FAMILY and
            previous.get('declaration') == declaration_binding,
            'Preserve the completed photon library and its original declaration.')
        _bound(root, previous['records']); return previous
    inputs = declaration['transport_inputs']; paths = {name: _bound(root, item) for name, item in inputs.items()}
    directory = paths['prepared.json'].parent
    W.require(all(path.parent == directory for path in paths.values()) and not output.is_relative_to(directory),
        'Export outside the preserved original transport root.')
    prepared, run, checked = (W.read(paths[name]) for name in ('prepared.json', 'run.json', 'checked-plan.json'))
    n = declaration['emitted_photon_count']; selected = prepared['selection']; source_contract = prepared['source_contract']
    temporal = photon_contract(source_contract)
    W.require(declaration['temporal_contract'] == temporal and prepared['source_id'] == selected['source'] == SOURCE and
        prepared['primary_count'] == selected['primary_count'] == n and
        prepared['seed'] == selected['seed'] == run['seed'] == declaration['seed'] and
        prepared['source_position_global_mm'] == source_contract['position_global_mm'] ==
            selected['source_position_mm'] == declaration['source_position_global_mm'] and
        selected['gamma_energy_keV'] == source_contract['energy_keV'] and
        checked['selection'] == selected and checked['source_contract'] == source_contract and
        checked['model_contract'] == prepared['model_contract'] and
        prepared['kind'] == 'gegi_source_prepared_v1' and prepared['status'] == 'complete' and
        run['kind'] == 'gegi_transport_run_v1' and run['status'] == 'complete' and run['returncode'] == 0 and
        run['prepared_sha256'] == inputs['prepared.json']['sha256'] and run['source_lh5_sha256'] == inputs['truth.lh5']['sha256'] and
        run['transport_threads'] == prepared['transport_threads'] == 1 and run['random_engine'] == prepared['random_engine'],
        'Preserve the completed exact mono-gamma law, position, geometry, seed and complete emission denominator.')
    receipt = W.read(paths['prepare-receipt.json'])
    W.require(receipt['status'] == 'complete' and receipt['returncode'] == 0,
        'Retain the original geometry-preparation receipt.')
    for name in ('checked-plan.json', 'run.mac', 'geometry.gdml', 'emlow-data.json'):
        W.require(prepared['files_sha256'][name] == inputs[name]['sha256'], 'Original prepared binding changed: '+name)
    cascade_identity = cascade.derive(root, inputs['run.mac'], prepared['runtime'],
        runtime_evidence={'document': inputs['prepared.json'], 'path': ['runtime']})
    source = _source_reader(root); output.mkdir(parents=True, exist_ok=True); records_path = output/'parents.jsonl'
    counts = {'initial_parents': 0, 'emitted_photons': 0, 'zero_deposit_parents': 0, 'nonzero_parents': 0,
        'positive_ge_rows': 0, 'pulse_groups': 0, 'native_bound_groups': 0, 'native_unavailable_groups': 0}
    nonzero_ids = []; roster = []
    with records_path.open('xb') as stream:
        for event in source.events(paths['truth.lh5'], prepared):
            eid = counts['emitted_photons']; origin = event['vertex']['time']
            W.require(event['event_id'] == event['initial_primary_id'] == eid and
                math.isfinite(origin) and origin == source_contract['time_ns'] and
                'global_decay_id' not in event and 'pulse_groups' not in event and 'decay_photons' not in event,
                'Keep each original emitted photon once, including genuine zero-deposit tracks, without relabeling it as decay.')
            canonical = list(response.pulse_groups(event, SOURCE, {})) if event['steps'] else []
            partitions = [deepcopy(group['pulse_group']) for group in canonical]
            groups = [{'original_group_id': group['group_id'],
                'onset_from_parent_ns': group['group_origin_time_ns']-origin, 'native_binding': None} for group in canonical]
            row = {'parent_id': eid, 'emitted_photon_id': eid,
                'source_parent_identity': [declaration['library_id'], eid], 'source_id': SOURCE,
                'source_family': SOURCE_FAMILY, 'root_entity': 'emitted_photon',
                'source_position_global_mm': deepcopy(prepared['source_position_global_mm']),
                'parent_origin_absolute_ns': origin, 'transport_event': event,
                'drift_partition': partitions, 'native_groups': groups}
            stream.write(W.encoded(row)+b'\n')
            counts['initial_parents'] += 1; counts['emitted_photons'] += 1
            counts['nonzero_parents' if event['steps'] else 'zero_deposit_parents'] += 1
            counts['positive_ge_rows'] += len(event['steps']); counts['pulse_groups'] += len(groups)
            counts['native_unavailable_groups'] += len(groups)
            if event['steps']:nonzero_ids.append(eid)
            roster.extend({'parent_id': eid, 'emitted_photon_id': eid, 'original_group_id': group['group_id'],
                'onset_from_parent_ns': group['group_origin_time_ns']-origin,
                'positive_ge_rows': len(group['steps'])} for group in canonical)
    expected = run['counts']
    W.require(counts['emitted_photons'] == counts['initial_parents'] == n == expected['initial_primaries'] and
        counts['zero_deposit_parents'] == expected['zero_deposit_primaries'] and
        counts['nonzero_parents'] == expected['nonzero_primaries'] and
        counts['positive_ge_rows'] == expected['positive_ge_rows'] and
        counts['initial_parents'] == counts['zero_deposit_parents']+counts['nonzero_parents'] and
        nonzero_ids == expected['nonzero_event_ids'],
        'The complete emitted-photon census or original nonzero IDs differ from the sealed transport receipt.')
    result = {'kind': KIND, 'status': 'complete_transport_library_native_unknown',
        'library_id': declaration['library_id'], 'role': ROLE, 'selection': SELECTION,
        'source_family': SOURCE_FAMILY, 'root_entity': 'emitted_photon', 'source_id': SOURCE,
        'initial_parent_count': n, 'emitted_photon_count': n, 'count_unit': 'emitted gamma', 'rate_unit': RATE_UNIT,
        'source_contract': deepcopy(source_contract), 'temporal_contract': temporal,
        'seed': prepared['seed'], 'source_position_global_mm': deepcopy(prepared['source_position_global_mm']),
        'model_contract': deepcopy(prepared['model_contract']), 'coordinate_transform': deepcopy(prepared['coordinate_transform']),
        'cascade_gamma_physics_identity': cascade_identity,
        'records': _binding(root, records_path), 'declaration': deepcopy(declaration_binding),
        'census': counts, 'parent_id_range': [0, n-1], 'native_group_roster': roster,
        'native_grouping_policy': 'Existing mono-gamma native adapter: one group containing all original positive Ge rows; no daughter window or time truncation.',
        'parent_prior_mass_rule': 'Each original emitted-photon history has mass 1 / emitted_photon_count, including zero Ge deposits; generic parent_id denotes a history root, not a nucleus.',
        'units': {'deposits': {'energy': 'keV', 'length': 'mm', 'time': 'ns'},
            'raw_primary_and_tracks': {'energy': 'MeV', 'momentum': 'MeV (Geant4 c=1)', 'length': 'm', 'time': 'ns'},
            'parent_origin_absolute_ns': 'ns', 'onset_from_parent_ns': 'ns', 'source_rate': RATE_UNIT},
        'provenance': {'transport_inputs': deepcopy(inputs), 'runtime': deepcopy(prepared['runtime']),
            'original_producers': deepcopy(prepared['source_sha256']), 'physics': deepcopy(prepared['physics']),
            'material_tables': deepcopy(prepared['material_tables']), 'original_run_receipt': deepcopy(run),
            'reader_sha256': W.sha(source.__file__), 'adapter_sha256': W.sha(__file__),
            'native_group_adapter_sha256': W.sha(response.__file__),
            'input_helpers_sha256': W.sha(Path(__file__).with_name('gegi_parent_history_input.py'))},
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
        'emitted_photon_count': result['emitted_photon_count'], 'rate_unit': RATE_UNIT,
        'new_physical_histories': 0, 'new_native': 0}, allow_nan=False))


if __name__ == '__main__':main()
