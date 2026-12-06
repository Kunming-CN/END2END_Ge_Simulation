"""Independent initial-Ba137m decay marks from an entire sealed forward block.

Every initial-daughter root in the explicitly declared block is retained, not
only detector hits. Original scheduled clocks/null Cs parent/prehistory remain
bound. The normalized response clock is the Ba decay time, not a new Cs birth
and not a second exponential lifetime draw. No producer is started here.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import importlib
import json
from pathlib import Path
import sys

import gegi_empirical_parent_history as empirical
import gegi_cascade_physics_identity as cascade
import scenario_workflow as W

KIND = empirical.LIBRARY_KIND
DECLARATION_KIND = 'gegi_independent_initial_daughter_history_declaration_v1'
SOURCE_ID = 'ba137m_initial_inventory_v1'
FAMILY = 'initial_Ba137m_inventory_decay'
FAMILY_SELECTION = 'all_initial_daughter_inventory_roots_in_the_explicit_complete_forward_block'
SCOPE = ('Finite independently declared initial-Ba137m decay-mark library. All initial daughters '
    'in the chosen complete forward block, including zero Ge deposits, have mass 1/N_daughter. '
    'The original mixed-block denominator/composition, scheduled absolute death clocks, null Cs '
    'parents and prehistory remain provenance. The response view sets Ba decay time to zero; '
    'inventory survival/death intensity is a separate pinned source-population law, never another '
    'internal lifetime draw or Cs feeding factor inside this mark distribution. No candidate '
    'matching, new transport/native/noise, stationary-inference result or physical source accuracy is supplied.')


def _transport():
    directory = str(Path(__file__).resolve().parents[1]/'transport')
    if directory not in sys.path:
        sys.path.insert(0, directory)
    return importlib.import_module('gegi_source'), importlib.import_module('gegi_source_inventory')


def _parameters(parameters):
    _, inventory = _transport()
    W.require(parameters.get('kind') == 'gegi_Ba137m_nuclear_parameters_v1' and
        parameters.get('Z') == 56 and parameters.get('A') == 137 and
        parameters.get('expected_pdg') == 1000561371 and parameters.get('expected_isomer_level') == 1 and
        parameters.get('excitation_keV') == 661.659 and parameters.get('mean_lifetime_ns', 0) > 0 and
        parameters.get('lambda_per_ns') == 1./parameters['mean_lifetime_ns'] and
        0 < parameters.get('feeding_probability', 0) < 1,
        'Retain the pinned actual Ba137m isomer excitation, lifetime and normalized Cs feeding law.')
    for key, (_, filename, dataset, digest) in inventory.DATA.items():
        W.require(parameters['data'].get(key) == {'dataset': dataset, 'filename': filename, 'sha256': digest},
                  'The initial-daughter nuclear-data binding changed: '+key)
    return inventory


def source_parent_contract(source):
    """Explicit daughter-family admission used by the common finite measure."""
    parameters = source.get('inventory_nuclear_parameters', {})
    inventory = _parameters(parameters)
    W.require(source.get('id') == SOURCE_ID and source.get('mode') == 'initial_daughter_inventory_decay' and
        source.get('particle') == 'ion' and source.get('pdg') == parameters['expected_pdg'] and
        source.get('Z') == 56 and source.get('A') == 137 and source.get('ground_daughter_pdg') == 1000561370 and
        source.get('primary_excitation_keV') == parameters['excitation_keV'] and
        source.get('kinetic_energy_keV') == 0 and source.get('distribution') == 'point' and
        source.get('time_ns') == 0 and source.get('initial_nuclei_per_primary') == 1 and
        source.get('daughter_lifetime_limit_ns') == -1 and
        source.get('clock_policy') == 'remage_initial_decay_secondaries_zero' and
        source.get('inventory_nuclear_parameters_sha256') == inventory.digest(parameters),
        'This family is an independent initial Ba137m ion decay, never a new Cs137 parent or a retimed Cs daughter.')
    return {'kind': empirical.TEMPORAL_KIND, 'source_id': SOURCE_ID, 'source_family': FAMILY,
        'initial_parent_pdg': parameters['expected_pdg'], 'ground_daughter_pdg': 1000561370,
        'clock_policy': source['clock_policy'], 'daughter_lifetime_limit_ns': -1,
        'response_clock': 'initial_Ba137m_decay_relative_ns',
        'parent_origin': 'Normalized Ba decay-response origin zero; original scheduled inventory death/vertex clock is retained independently.',
        'initial_decay_clock': 'The original remage initial Ba decay children are already zero-relative. Only original root/vertex clock and local trial IDs are converted for this reusable response view.',
        'internal_group_onset': 'Original group.origin_time_ns, already relative to the scheduled initial-Ba decay.',
        'absolute_group_placement': 'declared_initial_daughter_decay_time_absolute_ns + onset_from_parent_ns',
        'finite_parent_onset_prior': 'Any interval for this family is a daughter DEATH interval under the separately declared initial inventory law, not a Cs-parent birth interval.',
        'initial_daughter_inventory': 'Explicit independent family; original parent_decay_id and new_parent_decay_id remain null. Original scheduled clocks do not train the new population law.',
        'internal_lifetime_rule': 'Do not draw the isomer lifetime again: the inventory source law schedules the death and this library supplies its conditional complete decay mark.',
        'legacy_group_annotations': 'Keep original partitions and internal times; never reset electronics between groups.'}


def validate_parent_identity(record, library):
    """Require complete original inventory parentage behind normalized trial IDs."""
    original = record.get('original_inventory_identity', {})
    event = record['transport_event']; clock = record.get('clock_transform', {})
    W.require(library.get('source_family') == FAMILY and library.get('family_selection') == FAMILY_SELECTION and
        library.get('initial_daughter_count') == library['initial_parent_count'] and
        original.get('origin') == event.get('origin') == 'initial_daughter_inventory' and
        original.get('parent_decay_id') is None and original.get('new_parent_decay_id') is None and
        event.get('parent_decay_id') is None and event.get('new_parent_decay_id') is None and
        original.get('isotope') == 'Ba137m' and original.get('source_pdg') == 1000561371 and
        original.get('source_excitation_keV') == library['source_contract']['primary_excitation_keV'] and
        type(original.get('initial_daughter_id')) is int and
        original.get('prehistory_identity') == [original.get('acquisition_id'), 'initial_Ba137m', original['initial_daughter_id']] and
        original.get('absolute_parent_time_ns') == original.get('absolute_decay_time_ns') == clock.get('original_vertex_time_ns') and
        record['parent_origin_absolute_ns'] == event['vertex']['time'] == clock.get('normalized_response_origin_ns') == 0 and
        clock.get('descendant_track_and_deposit_times') == 'unchanged_original_decay_relative_ns' and
        clock.get('original_transport_driver_id') == original.get('event_id') and
        original.get('source_position_global_mm') == record['source_position_global_mm'],
        'Keep the initial Ba root, null Cs parent, original inventory/prehistory/driver/death clock and explicit response-clock conversion.')


def _path(root, value):
    path = Path(value)
    ref = path.resolve().relative_to(root).as_posix() if path.is_absolute() else value
    return W.safe_path(root, ref)


def _binding(root, path):
    path = _path(root, path)
    return {'ref': path.relative_to(root).as_posix(), 'sha256': W.sha(path)}


def _read(root, binding):
    path = _path(root, binding['ref'])
    W.require(W.sha(path) == binding['sha256'], 'An independent daughter input changed: '+binding['ref'])
    return W.read(path)


def _new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as target:
        target.write(W.encoded(value)+b'\n')


def declare(root, block_directory, acceptance_binding, output, *, library_id):
    """Declare a complete preselected raw block; no detector/observation selection."""
    root = Path(root).resolve(); directory = _path(root, block_directory); output = _path(root, output)
    W.require(output.is_relative_to(root/'.local') and not output.exists() and type(library_id) is str and library_id,
              'Save a new explicitly independent daughter declaration in .local.')
    names = ('prepared.json', 'run.json', 'seal.json', 'checkpoint-before.json', 'parents.jsonl',
             'truth.lh5', 'geometry.gdml', 'run.mac', 'stream/manifest.json')
    inputs = {name: _binding(root, directory/name) for name in names}
    prepared, run, seal, before, manifest = (_read(root, inputs[name]) for name in
        ('prepared.json', 'run.json', 'seal.json', 'checkpoint-before.json', 'stream/manifest.json'))
    acceptance = _read(root, acceptance_binding)
    W.require(prepared['kind'] == seal['kind'] == 'gegi_streaming_source_block_v1' and seal['status'] == 'sealed' and
        run['status'] == 'complete' and run['returncode'] == 0 and
        run['source_lh5_sha256'] == inputs['truth.lh5']['sha256'] and
        all(seal['artifacts'].get(name) == binding['sha256'] for name, binding in inputs.items() if name != 'seal.json') and
        any(row['block_index'] == prepared['block_index'] and row['seal_sha256'] == inputs['seal.json']['sha256']
            for row in acceptance['blocks']) and
        acceptance.get('kind') == 'steady_source_prefix_acceptance_v1' and
        acceptance.get('status') == 'passed_retained_native_prefix',
        'Use the actual complete sealed independent source prefix and its saved initial-ion acceptance.')
    inventory = _parameters(before['initial_inventory']['contract']['parameters'])
    contract = before['initial_inventory']['contract']
    W.require(before['initial_inventory']['contract_sha256'] == inventory.digest(contract) ==
        manifest['initial_inventory_contract_sha256'] and contract == manifest['initial_inventory_contract'] and
        contract['parameters_sha256'] == inventory.digest(contract['parameters']) and
        contract['policy'] == prepared['config']['initial_state']['policy'] == inventory.POLICY,
        'Preserve the original pinned initial-inventory source law and full-block composition.')
    document = {'kind': DECLARATION_KIND, 'library_id': library_id, 'role': empirical.ROLE,
        'selection': empirical.SELECTION, 'source_family': FAMILY, 'family_selection': FAMILY_SELECTION,
        'source_id': SOURCE_ID, 'initial_parent_count': manifest['counts']['initial_daughter_primaries'],
        'original_block_counts': deepcopy(manifest['counts']), 'transport_inputs': inputs,
        'source_context': deepcopy(prepared['context']), 'acceptance': deepcopy(acceptance_binding),
        'inventory_contract': deepcopy(contract), 'inventory_contract_sha256': inventory.digest(contract),
        'independent_input_policy': 'Explicit complete independent forward block, not the fitted observation or detector/fit-selected roots.',
        'scope': SCOPE}
    _new(output, document)
    return document


def export_completed(root, declaration_binding, output):
    """Read the complete raw block once; export every initial daughter root."""
    root = Path(root).resolve(); output = _path(root, output)
    declaration = _read(root, declaration_binding)
    W.require(declaration['kind'] == DECLARATION_KIND and declaration['source_family'] == FAMILY and
        declaration['family_selection'] == FAMILY_SELECTION and output.is_relative_to(root/'.local') and
        not (output/'library.json').exists(), 'Use the new independent all-initial-daughter declaration/output.')
    inputs = declaration['transport_inputs']
    paths = {name: _path(root, item['ref']) for name, item in inputs.items()}
    W.require(all(W.sha(paths[name]) == binding['sha256'] for name, binding in inputs.items()),
              'Preserve all original sealed daughter raw bindings.')
    block = W.read(paths['prepared.json']); before = W.read(paths['checkpoint-before.json'])
    context = _read(root, declaration['source_context']); manifest = W.read(paths['stream/manifest.json'])
    source, inventory = _transport(); parameters = declaration['inventory_contract']['parameters']
    _parameters(parameters)
    W.require(before['initial_inventory']['contract'] == declaration['inventory_contract'] and
        all(line in paths['run.mac'].read_text() for line in inventory.gps_registration(parameters)),
        'Retain the original actually registered excited-ion GPS and inventory contract.')
    parents = [json.loads(line) for line in paths['parents.jsonl'].read_text().splitlines()]
    n = declaration['initial_parent_count']; total = declaration['original_block_counts']['transport_primaries']
    daughters = [row for row in parents if row.get('origin') == 'initial_daughter_inventory']
    W.require(len(parents) == total == manifest['primary_count'] and len(daughters) == n and n > 0 and
        [row['event_id'] for row in parents] == list(range(manifest['first_driver_id'], manifest['last_driver_id']+1)) and
        len({row['initial_daughter_id'] for row in daughters}) == n,
        'Keep every original block driver and all initial daughter roots, including zeros.')
    position = declaration['inventory_contract']['position_global_mm']
    family_source = {**inventory.daughter_contract(parameters, position), 'mode': 'initial_daughter_inventory_decay',
        'ground_daughter_pdg': 1000561370, 'kinetic_energy_keV': 0, 'distribution': 'point',
        'time_ns': 0, 'initial_nuclei_per_primary': 1, 'clock_policy': 'remage_initial_decay_secondaries_zero',
        'inventory_nuclear_parameters': deepcopy(parameters), 'inventory_nuclear_parameters_sha256': inventory.digest(parameters),
        'normalization': 'Per initial Ba137m decay mark; all N_daughter including zero Ge deposits. Cs feeding and inventory survival/death clocks are separate.'}
    temporal = source_parent_contract(family_source)
    cascade_identity = cascade.derive(root, inputs['run.mac'], context['checked']['runtime'],
        runtime_evidence={'document': declaration['source_context'], 'path': ['checked','runtime']})
    cascade.require_known(cascade_identity)
    contracts = {row['contract']['id']: row['contract'] for row in context['checked']['sources']}
    def for_event(index):
        row = parents[index]
        contract = family_source if row.get('origin') == 'initial_daughter_inventory' else contracts[row['source_id']]
        return {**context, 'source_id': row['source_id'], 'source_contract': contract,
            'source_position_global_mm': row['source_position_global_mm'],
            'primary_vertex_time_ns': row['absolute_parent_time_ns']}
    def read_tracks(rows, names, meta):
        return (inventory.validate_initial_tracks(rows, names, meta, parameters) if
            meta['source_contract']['id'] == SOURCE_ID else source.primary_tracks(rows, names, meta))
    output.mkdir(parents=True, exist_ok=True); records_path = output/'parents.jsonl'
    count = zero = ge_rows = groups_count = 0; roster = []; original_ids = []
    with records_path.open('xb') as target:
        for event in source.events(paths['truth.lh5'], {**context, 'primary_count': total},
                event_metadata=for_event, native_empty_uid_aliases=True, primary_track_reader=read_tracks):
            original = parents[event['event_id']]
            if original.get('origin') != 'initial_daughter_inventory':
                continue
            root_track = next(track for track in event['tracks'] if track['parent_trackid'] == 0)
            clock = {'original_transport_driver_id': original['event_id'],
                'original_transport_event_id': event['event_id'], 'original_vertex_time_ns': event['vertex']['time'],
                'original_root_track_time_ns': root_track['time'], 'normalized_response_origin_ns': 0,
                'descendant_track_and_deposit_times': 'unchanged_original_decay_relative_ns'}
            event.update(event_id=count, initial_primary_id=count, global_decay_id=count, source_id=SOURCE_ID,
                origin='initial_daughter_inventory', parent_decay_id=None, new_parent_decay_id=None)
            event['vertex']['time'] = 0; root_track['time'] = 0
            groups = [{'original_group_id': group['group_id'], 'onset_from_parent_ns': group['origin_time_ns'],
                'native_binding': None} for group in event['pulse_groups']]
            row = {'parent_id': count, 'source_parent_identity': [declaration['library_id'], count],
                'source_id': SOURCE_ID, 'source_position_global_mm': deepcopy(position),
                'parent_origin_absolute_ns': 0, 'transport_event': event, 'native_groups': groups,
                'original_inventory_identity': deepcopy(original), 'clock_transform': clock}
            target.write(W.encoded(row)+b'\n')
            original_ids.append(original['event_id']); zero += not event['steps']; ge_rows += len(event['steps'])
            groups_count += len(groups)
            roster.extend({'parent_id': count, 'original_transport_driver_id': original['event_id'],
                'initial_daughter_id': original['initial_daughter_id'], 'original_group_id': group['group_id'],
                'onset_from_parent_ns': group['origin_time_ns'], 'positive_ge_rows': len(group['row_indices'])}
                for group in event['pulse_groups'])
            count += 1
    W.require(count == n and zero == declaration['original_block_counts']['zero_deposit_initial_daughters'] and
        n-zero == declaration['original_block_counts']['nonzero_initial_daughters'],
        'The complete initial-daughter/zero denominator differs from the saved block.')
    library = {'kind': KIND, 'status': 'complete_transport_library_native_unknown', 'library_id': declaration['library_id'],
        'role': empirical.ROLE, 'selection': empirical.SELECTION, 'source_family': FAMILY, 'family_selection': FAMILY_SELECTION,
        'initial_parent_count': n, 'initial_daughter_count': n, 'parent_id_range': [0, n-1], 'source_id': SOURCE_ID,
        'source_contract': family_source, 'temporal_contract': temporal,
        'cascade_gamma_physics_identity': cascade_identity,
        'inventory_contract': deepcopy(declaration['inventory_contract']),
        'inventory_contract_sha256': declaration['inventory_contract_sha256'],
        'original_block_counts': deepcopy(declaration['original_block_counts']), 'original_transport_driver_ids': original_ids,
        'model_contract': deepcopy(context['model_contract']), 'coordinate_transform': deepcopy(context['coordinate_transform']),
        'source_position_global_mm': deepcopy(position), 'seed': block['config']['seed'],
        'declaration': deepcopy(declaration_binding), 'records': _binding(root, records_path),
        'native_group_roster': roster,
        'census': {'initial_parents': n, 'initial_daughters': n, 'zero_deposit_parents': zero,
            'nonzero_parents': n-zero, 'positive_ge_rows': ge_rows, 'pulse_groups': groups_count,
            'native_bound_groups': 0, 'native_unavailable_groups': groups_count},
        'units': {'deposits': {'energy': 'keV', 'length': 'mm', 'time': 'ns'},
            'raw_primary_and_tracks': {'energy': 'MeV', 'momentum': 'MeV (Geant4 c=1)', 'length': 'm', 'time': 'ns'}},
        'parent_prior_mass_rule': '1 / initial_daughter_count for every original initial-daughter decay mark; no Cs branching factor or detector normalization.',
        'provenance': {'transport_inputs': deepcopy(inputs), 'source_context': deepcopy(declaration['source_context']),
            'acceptance': deepcopy(declaration['acceptance']), 'original_producers': deepcopy(block['source_sha256']),
            'runtime': deepcopy(context['checked']['runtime']),
            'physics': {'kind': 'bound_original_transport_macro_physics_v1', 'macro': deepcopy(inputs['run.mac']),
                'commands': [line for line in paths['run.mac'].read_text().splitlines()
                    if line.startswith(('/RMG/Processes/', '/process/had/rdm/'))]},
            'material_tables': deepcopy(context['material_tables']),
            'reader_sha256': W.sha(source.__file__), 'inventory_adapter_sha256': W.sha(inventory.__file__),
            'adapter_sha256': W.sha(__file__), 'measure_sha256': W.sha(empirical.__file__)},
        'new_physical_histories': 0, 'new_native': 0, 'scope': SCOPE}
    _new(output/'library.json', library)
    return library


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    sub = parser.add_subparsers(dest='stage', required=True)
    declare_parser = sub.add_parser('declare'); declare_parser.add_argument('--block', required=True)
    declare_parser.add_argument('--acceptance', type=Path, required=True)
    declare_parser.add_argument('--library-id', required=True); declare_parser.add_argument('--output', required=True)
    export_parser = sub.add_parser('export'); export_parser.add_argument('--declaration', type=Path, required=True)
    export_parser.add_argument('--output', required=True)
    args = parser.parse_args(); root = args.root.resolve()
    result = (declare(root, args.block, _binding(root, args.acceptance), args.output, library_id=args.library_id)
        if args.stage == 'declare' else export_completed(root, _binding(root, args.declaration), args.output))
    print(json.dumps({'kind': result['kind'], 'library_id': result['library_id'],
        'initial_parent_count': result['initial_parent_count'], 'new_physical_histories': 0, 'new_native': 0}, allow_nan=False))


if __name__ == '__main__':
    main()
