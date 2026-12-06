"""Finite source measure over complete, independently declared parent histories.

One original source parent is one atom with mass 1/N, including parents that
deposit no energy. All correlated emissions, positive Ge deposits and delayed
drift partitions remain together. This module reads a full forward library; it
does not generate transport, native response, noise or ADC likelihoods.

load_measure(root, library_binding) returns the admitted measure and full parent
records. iter_atoms(measure) may coalesce identical zero-input *responses* while
retaining every original zero parent's complete physical record in the measure.
sum_log_factors() is a finite linear integral, never an accepted-subset average.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path

LIBRARY_KIND = 'gegi_declared_forward_parent_history_library_v1'
KIND = 'gegi_empirical_parent_history_measure_v1'
ROLE = 'independently_declared_forward_source_library'
SELECTION = 'all_initial_source_parents_before_detector_readout'
WEIGHT_MEASURE = 'uniform_original_source_parent_count_measure'
TEMPORAL_KIND = 'gegi_complete_source_parent_internal_time_contract_v1'
SOURCE_PARENT_TYPES = {
    'co60_point_decay_v1': {'pdg': 1000270600, 'Z': 27, 'A': 60,
        'ground_daughter_pdg': 1000280600, 'mode': 'registered_decay'},
    'cs137_point_decay_v1': {'pdg': 1000551370, 'Z': 55, 'A': 137,
        'ground_daughter_pdg': 1000561370, 'mode': 'cs137_legacy'}}
PHOTON_SOURCE = 'gegi_mono_gamma_v1'
PHOTON_FAMILY = 'external_emitted_mono_gamma_history'
SCOPE = ('Finite empirical measure at the original declared source positions, geometry, '
    'physics and seed. Every complete original parent has positive mass 1/N. This is '
    'neither a continuous exact source law nor measured source accuracy, an activity '
    'rate, an arrival process, or independence evidence for observed events. A library '
    'declared independent of the observation cannot be selected or trained using '
    'that observation. Parent internal delays and all drift groups remain together; '
    'their legacy isolated-readout annotations never reset a shared readout.')


class UnsupportedLibrary(ValueError):
    """Required whole-parent scientific identity is absent or inconsistent."""


def _need(condition, message):
    if not condition:
        raise UnsupportedLibrary(message)


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode('utf-8')


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _file_sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _path(root, binding):
    _need(type(binding) is dict and set(binding) == {'ref', 'sha256'} and
          type(binding['ref']) is str and type(binding['sha256']) is str and
          len(binding['sha256']) == 64, 'Bind the original library/records by ref and SHA256.')
    path = (root / binding['ref']).resolve()
    _need(path.is_relative_to(root) and path.is_file() and not path.is_symlink(),
          'The declared forward-library file is absent or outside this project.')
    _need(_file_sha(path) == binding['sha256'], 'A declared full-parent input changed: '+binding['ref'])
    return path


def source_parent_contract(source):
    """Admit recorded source families without retiming their descendants.

    Cs requires the original unlimited daughter policy. A separately prepared
    Ba inventory is admitted only through its explicitly separate daughter family.
    The prior's parent-placement coordinate never becomes a gamma's birth time.
    """
    if source.get('id') == 'ba137m_initial_inventory_v1':
        from gegi_daughter_history_input import source_parent_contract as daughter_contract
        return daughter_contract(source)
    if source.get('id') == PHOTON_SOURCE:
        from gegi_photon_background_input import photon_contract
        return photon_contract(source)
    expected = SOURCE_PARENT_TYPES.get(source.get('id'))
    _need(expected is not None and all(source.get(key) == value for key, value in expected.items()) and
          source.get('particle') == 'ion' and source.get('distribution') == 'point' and
          source.get('kinetic_energy_keV') == source.get('primary_excitation_keV') == 0 and
          source.get('initial_nuclei_per_primary') == 1 and source.get('time_ns') == 0 and
          source.get('clock_policy') == 'remage_initial_decay_secondaries_zero',
          'Use an explicitly supported original at-rest Cs137 or Co60 parent source; initial daughter inventories/excited primaries are distinct unsupported measures.')
    cap = source.get('daughter_lifetime_limit_ns')
    evidence = source.get('registered_preset', {}).get('dataset_lifetime_evidence', {})
    _need(_finite(cap) and (cap == -1 or source['id'] == 'co60_point_decay_v1' and cap > 0 and
          evidence.get('daughter_ground_stable') is True and
          _finite(evidence.get('short_excited_lifetime_s')) and evidence['short_excited_lifetime_s']*1e9 < cap),
          'Retain the complete supported daughter law: Cs137 requires unlimited daughter tracking; a Co60 cap requires its saved stable-ground/prompt-excited evidence.')
    return {'kind': TEMPORAL_KIND, 'source_id': source['id'], 'initial_parent_pdg': source['pdg'],
        'ground_daughter_pdg': source['ground_daughter_pdg'], 'clock_policy': source['clock_policy'],
        'daughter_lifetime_limit_ns': cap,
        'parent_origin': 'Original initial-ion primary vertex time in ns, not daughter/photon arrival time.',
        'initial_decay_clock': 'The original producer resets only the initial decay secondaries to the parent origin; all recorded descendant delays remain unchanged.',
        'internal_group_onset': 'original_group.origin_time_ns - original_parent.vertex.time',
        'absolute_group_placement': 'declared_parent_onset_absolute_ns + onset_from_parent_ns',
        'finite_parent_onset_prior': 'Any finite arrival interval applies only to the initial source parent. Never rebase delayed daughter groups into that interval or reinterpret daughter arrival as parent onset.',
        'initial_daughter_inventory': 'Unsupported here; a pre-existing daughter inventory needs a separately declared source-family measure.',
        'legacy_group_annotations': 'Original isolated-window/reset/tail labels are retained as provenance; complete-parent response consumers must superpose every group with its internal delay without those resets.'}


def _parent(record, ordinal, library, library_binding):
    required = {'parent_id', 'source_parent_identity', 'source_id',
        'source_position_global_mm', 'parent_origin_absolute_ns', 'transport_event', 'native_groups'}
    _need(type(record) is dict and required <= set(record),
          'A complete original parent record is missing; sparse/candidate records are unsupported.')
    pid, event = record['parent_id'], record['transport_event']
    _need(type(pid) is int and pid == ordinal and event.get('event_id') == pid and
          event.get('initial_primary_id') == pid,
          'Preserve the full original source-parent roster in its 0..N-1 order.')
    _need(record['source_parent_identity'] == [library['library_id'], pid],
          'Source-parent identity must bind the declared library and original parent ID.')
    source = library['source_contract']
    photon = source['id'] == PHOTON_SOURCE
    if source['id'] == 'ba137m_initial_inventory_v1':
        from gegi_daughter_history_input import validate_parent_identity
        validate_parent_identity(record, library)
    else:
        _need(event.get('origin') != 'initial_daughter_inventory' and
              event.get('parent_decay_id', pid) is not None,
              'An initial daughter inventory is not a new original source parent; use a distinct source-family measure.')
    _need(record['source_id'] == source['id'] and
          record['source_position_global_mm'] == source['position_global_mm'] and
          (event.get('source_id', source['id']) if photon else event.get('source_id')) == source['id'],
          'Do not move saved histories or select a source using observed-event truth.')
    origin = record['parent_origin_absolute_ns']
    _need(_finite(origin) and origin == source['time_ns'] and event.get('vertex', {}).get('time') == origin,
          'Retain the original parent vertex clock; no acquisition arrival may be fabricated.')
    _need(all(key in event for key in ('primary', 'vertex', 'tracks', 'steps',
          'material_energy_keV', 'truth_edep_keV')) and
          (photon or all(key in event for key in ('pulse_groups', 'decay_photons'))),
          'Whole-parent track births/emissions, deposits, partitions and raw-energy identity are required, including zero parents.')
    tracks, steps = event['tracks'], event['steps']
    groups = record.get('drift_partition') if photon else event['pulse_groups']
    _need(type(tracks) is list and tracks, 'A zero-deposit parent still requires its complete physical emission history.')
    by_id = {track['trackid']: track for track in tracks}
    _need(len(by_id) == len(tracks) and all(type(tid) is int and tid > 0 for tid in by_id),
          'Original complete track identities must be unique.')
    roots = [track for track in tracks if track['parent_trackid'] == 0]
    _need(len(roots) == 1 and roots[0]['particle'] == source['pdg'] and
          event['primary']['particle'] == source['pdg'], 'Retain the declared original root particle.')
    if photon:
        energy = source['energy_keV'] / 1000.
        _need(record.get('source_family') == PHOTON_FAMILY and record.get('root_entity') == 'emitted_photon' and
              record.get('emitted_photon_id') == pid and 'global_decay_id' not in event and
              'pulse_groups' not in event and 'decay_photons' not in event and roots[0]['time'] == origin and
              all(math.isclose(item['ekin'], energy, rel_tol=1e-12, abs_tol=1e-12) and
                  math.isclose(math.sqrt(math.fsum(item[axis]**2 for axis in ('px', 'py', 'pz'))),
                      energy, rel_tol=1e-12, abs_tol=1e-12) for item in (roots[0], event['primary'])) and
              all(math.isclose(roots[0][axis], event['primary'][axis], rel_tol=1e-12, abs_tol=1e-12)
                  for axis in ('px', 'py', 'pz')),
              'Keep the original emitted gamma energy/direction and identity, without nuclear-decay relabeling.')
    else:
        _need(all(item['ekin'] == 0 and all(item[axis] == 0 for axis in ('px', 'py', 'pz'))
                  for item in (roots[0], event['primary'])),
              'The full nuclear parent must have its declared original at-rest ion root.')
        initial_children = [track for track in tracks if track['parent_trackid'] == roots[0]['trackid']]
        _need(initial_children and all(track['time'] == origin for track in initial_children),
              'Retain the recorded reset of initial decay children only; delayed descendant times must not be collapsed.')
    for track in tracks:
        _need(_finite(track['time']) and track['time'] >= 0. and
              _finite(track['ekin']) and track['ekin'] >= 0., 'Invalid original track-birth time or kinetic energy.')
        seen, ancestor = {track['trackid']}, track['parent_trackid']
        while ancestor:
            _need(ancestor in by_id and ancestor not in seen,
                  'Missing or cyclic parent ancestry; do not replace a complete decay by selected photons.')
            seen.add(ancestor)
            ancestor = by_id[ancestor]['parent_trackid']
    _need(type(steps) is list and type(groups) is list, 'Preserve complete positive Ge rows and their drift partitions.')
    if photon:
        expected_groups = [{'group_id': 0, 'origin_time_ns': min(step['time_ns'] for step in steps),
            'row_indices': [step['raw_row_index'] for step in steps]}] if steps else []
        _need(groups == expected_groups,
              'Preserve the existing mono-gamma native adapter partition: all original positive Ge rows in one untruncated group.')
    rows = {step['raw_row_index']: step for step in steps}
    _need(len(rows) == len(steps), 'A parent contains duplicated original deposit rows.')
    for step in steps:
        _need(_finite(step['energy_keV']) and step['energy_keV'] > 0. and
              _finite(step['time_ns']) and step['time_ns'] >= 0. and
              step['track_id'] in by_id and
              step['parent_track_id'] == by_id[step['track_id']]['parent_trackid'],
              'Original parent energy/time/deposit ancestry changed.')
    _need(event['truth_edep_keV'] == math.fsum(step['energy_keV'] for step in steps),
          'Raw deposited energy must close on every original positive Ge row.')
    group_ids, partition = set(), []
    for group in groups:
        gid, indices = group['group_id'], group['row_indices']
        _need(type(gid) is int and gid >= 0 and gid not in group_ids and indices and
              all(index in rows for index in indices), 'Missing or duplicated original drift group.')
        group_ids.add(gid); partition.extend(indices)
        _need(group['origin_time_ns'] == min(rows[index]['time_ns'] for index in indices),
              'Keep the original group onset and all internal parent-relative deposit times.')
    _need(len(partition) == len(steps) and set(partition) == set(rows),
          'Every original positive deposit must appear in exactly one retained parent group.')
    native = record['native_groups']
    _need(type(native) is list and len(native) == len(groups) and
          {item['original_group_id'] for item in native} == group_ids,
          'Keep every parent group, including delayed or unavailable native groups.')
    group_map = {group['group_id']: group for group in groups}
    admitted_native = []
    for item in native:
        _need(set(item) == {'original_group_id', 'onset_from_parent_ns', 'native_binding'} and
              item['onset_from_parent_ns'] == group_map[item['original_group_id']]['origin_time_ns']-origin,
              'Native association must preserve each complete original group and onset without clipping.')
        bound = item['native_binding']
        if bound is not None:
            _need(type(bound) is dict and set(bound) == {'native_store', 'native_request', 'native_ready',
                  'event_id', 'group_id', 'input_sha256'} and all(type(bound[key]) is int and
                  bound[key] >= 0 for key in ('event_id', 'group_id')),
                  'Bind native groups by their original parent/group IDs and exact sealed inputs.')
        original_group = group_map[item['original_group_id']]
        admitted_native.append({**deepcopy(item),
            'expected_transport_steps': [deepcopy(rows[index]) for index in original_group['row_indices']],
            'transport_step_clock': 'parent_relative_ns',
            'expected_group_origin_from_parent_ns': original_group['origin_time_ns']})
    zero = not steps
    status = ('ready_zero_input_parent' if zero else 'unknown_native_response' if
              any(item['native_binding'] is None for item in native) else 'bound_native_groups_unassessed')
    n = library['initial_parent_count']
    return {**deepcopy(record), 'native_groups': admitted_native, 'source_library_binding': deepcopy(library_binding),
        'record_source': {'records': deepcopy(library['records']), 'ordinal': ordinal,
                          'original_record_sha256': _sha(_encoded(record))},
        'prior_count': 1, 'initial_parent_count': n, 'prior_mass': 1. / n,
        'log_prior_mass': -math.log(n),
        'deposition_status': 'zero_deposit' if zero else 'nonzero_deposit',
        'association_status': 'complete_transport_parent_association', 'response_status': status}


def load_measure(root, library_binding):
    """Admit all full-parent records; native bindings remain for response admission.

    The declaration is an independent forward source library, not a selected
    candidate library. Supported roots are complete at-rest GeGI ion decays,
    the separately typed independent initial-Ba decay family, and the exact
    mono-gamma emitted-photon producer. Emitted photons never become nuclear
    decays/Bq, nor do daughter inventories become new Cs parents. Censored or
    sparse root histories are unsupported.
    """
    root = Path(root).resolve()
    path = _path(root, library_binding)
    library = json.loads(path.read_bytes())
    _need(library.get('kind') == LIBRARY_KIND and library.get('role') == ROLE and
          library.get('selection') == SELECTION, 'Declare an independent full forward-parent library before readout selection.')
    n = library.get('initial_parent_count')
    _need(type(n) is int and n > 0 and type(library.get('library_id')) is str and library['library_id'],
          'Retain the original positive parent denominator and library identity.')
    _need(all(key in library for key in ('source_contract', 'model_contract', 'coordinate_transform', 'seed', 'provenance')),
          'Keep original physical source/model/frame, seed and complete transport provenance.')
    source = library['source_contract']
    photon = source.get('id') == PHOTON_SOURCE
    _need((photon or source.get('particle') == 'ion' and type(source.get('pdg')) is int and
          source['pdg'] >= 1000000000) and len(source.get('position_global_mm', [])) == 3 and
          all(_finite(value) for value in source['position_global_mm']),
          'Use a complete supported nuclear parent or explicit external emitted-photon source, not a selected line-photon table.')
    if photon:
        _need(library.get('source_family') == PHOTON_FAMILY and library.get('root_entity') == 'emitted_photon' and
              library.get('emitted_photon_count') == n and library.get('count_unit') == 'emitted gamma' and
              library.get('rate_unit') == 'emitted_photons_per_second',
              'External gamma input must retain the full emitted-photon denominator and its distinct rate unit.')
    temporal = source_parent_contract(source)
    _need('temporal_contract' not in library or library['temporal_contract'] == temporal,
          'Keep the original parent-placement coordinate and every recorded internal daughter delay.')
    cap = source.get('daughter_lifetime_limit_ns')
    evidence = source.get('registered_preset', {}).get('dataset_lifetime_evidence', {})
    records_path = _path(root, library['records'])
    parents = []
    with records_path.open(encoding='utf-8-sig') as stream:
        for ordinal, line in enumerate(stream):
            _need(ordinal < n and line.strip(), 'The declared full-parent roster has an extra or empty record.')
            parents.append(_parent(json.loads(line), ordinal, library, library_binding))
    _need(len(parents) == n, 'Missing original source parents are unsupported, never discarded or assigned zero mass.')
    _need(_file_sha(records_path) == library['records']['sha256'] and
          _file_sha(path) == library_binding['sha256'], 'A full-parent input changed while reading it.')
    zero_ids = [parent['parent_id'] for parent in parents if parent['deposition_status'] == 'zero_deposit']
    count = len(zero_ids)
    zero = {'atom_id': 'zero_input_aggregate', 'parent_ids': zero_ids, 'count': count,
        'initial_parent_count': n, 'prior_count': count, 'prior_mass': count / n,
        'log_prior_mass': math.log(count) - math.log(n) if count else None,
        'source_library_binding': deepcopy(library_binding), 'deposition_status': 'zero_deposit',
        'association_status': 'complete_transport_parent_association', 'response_status': 'ready_zero_input_parent',
        'aggregation_scope': 'Only the identically zero detector input is coalesced; all physical emissions and original parent records remain in parents.'}
    result = {'kind': KIND, 'status': 'admitted_finite_declared_parent_measure',
        'library': deepcopy(library_binding), 'library_id': library['library_id'],
        'initial_parent_count': n, 'weight_measure': WEIGHT_MEASURE,
        'source_contract': deepcopy(source), 'model_contract': deepcopy(library['model_contract']),
        'coordinate_transform': deepcopy(library['coordinate_transform']), 'seed': library['seed'],
        'temporal_contract': temporal,
        'daughter_policy': {'daughter_lifetime_limit_ns': cap,
            'dataset_lifetime_evidence': deepcopy(evidence),
            'scope': 'Original producer decay/lifetime law is retained; no delayed group is removed by this adapter.'},
        'provenance': deepcopy(library['provenance']), 'parents': parents, 'zero_aggregate': zero,
        'census': {'initial_source_parents': n, 'zero_deposit_parents': count,
            'nonzero_deposit_parents': n - count, 'original_drift_groups': sum(len(parent['native_groups']) for parent in parents),
            'parent_response_status_counts': dict(Counter(parent['response_status'] for parent in parents))},
        'input_bindings': [deepcopy(library_binding), deepcopy(library['records'])],
        'source_sha256': {'tools/' + Path(__file__).name: _file_sha(Path(__file__))},
        'new_transport': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0,
        'scope': SCOPE}
    if photon:
        result.update(source_family=PHOTON_FAMILY, root_entity='emitted_photon', emitted_photon_count=n,
            count_unit='emitted gamma', rate_unit='emitted_photons_per_second',
            daughter_policy={'status': 'not_a_nuclear_source', 'daughter_lifetime_limit_ns': None,
                'scope': 'Original gamma interactions and all descendant tracks stay in one emitted-photon history; no radioactive lifetime or activity is assigned.'},
            scope=SCOPE+' Here a parent is an explicitly typed emitted-photon history root, not a nucleus; rate units are emitted photons/s, never Bq.')
    return result


def iter_atoms(measure, *, aggregate_zero=True):
    """Yield the complete finite measure, optionally scoring its zero response once."""
    _need(measure.get('kind') == KIND, 'Use an admitted complete parent-history measure.')
    if aggregate_zero and measure['zero_aggregate']['count']:
        yield deepcopy(measure['zero_aggregate'])
    for parent in measure['parents']:
        if not aggregate_zero or parent['deposition_status'] != 'zero_deposit':
            yield {**deepcopy(parent), 'atom_id': 'parent:' + str(parent['parent_id'])}


def sum_log_factors(measure, evaluations, *, aggregate_zero=True):
    """Integrate supplied nonnegative factors with the original positive prior.

    evaluations maps every yielded atom_id to {status, log_factor,
    log_upper_bound}. status is evaluated_positive/evaluated_zero/unknown.
    Missing rows remain unknown. A zero *factor* never removes an atom's prior
    mass. These factors must already refer to one common unconditional measure;
    conditional I/S values must not be supplied as parent likelihood factors.
    """
    terms, upper_terms, statuses, unknown_mass, seen = [], [], Counter(), 0., set()
    unavailable = 0
    for atom in iter_atoms(measure, aggregate_zero=aggregate_zero):
        key = atom['atom_id']; seen.add(key)
        row = evaluations.get(key, {'status': 'unknown', 'log_factor': None, 'log_upper_bound': None})
        status, value, upper = row['status'], row.get('log_factor'), row.get('log_upper_bound')
        _need(status in ('evaluated_positive', 'evaluated_zero', 'unknown'), 'Keep evaluated zero factors separate from unknown response.')
        count = atom['prior_count']; statuses[status] += count
        if status == 'evaluated_positive':
            _need(_finite(value), 'An evaluated positive factor requires its finite logarithm.')
            terms.append(atom['log_prior_mass'] + value)
        elif status == 'evaluated_zero':
            _need(value is None, 'An evaluated zero factor has no finite logarithm, but retains its positive prior mass.')
        else:
            _need(value is None and (upper is None or _finite(upper)), 'Unknown factors need an explicit bound or unavailable bound.')
            unknown_mass += atom['prior_mass']
            if upper is None:
                unavailable += count
            else:
                upper_terms.append(atom['log_prior_mass'] + upper)
    _need(set(evaluations) <= seen, 'Do not add factors from a foreign parent or duplicate zero aggregate.')
    def logsum(values):
        if not values:
            return None
        largest = max(values)
        return largest + math.log(math.fsum(math.exp(value - largest) for value in values))
    known, finite_upper = logsum(terms), logsum(upper_terms)
    return {'kind': KIND + '_linear_integral', 'library': deepcopy(measure['library']),
        'initial_parent_count': measure['initial_parent_count'], 'parent_status_counts': dict(statuses),
        'log_known_weighted_sum': known, 'log_finite_unknown_upper_weighted_sum': finite_upper,
        'log_known_plus_unknown_upper_weighted_sum': None if unavailable else logsum(terms + upper_terms),
        'unknown_prior_mass': unknown_mass, 'unknown_bound_unavailable_parent_count': unavailable,
        'numerical_error': {'status': 'unavailable', 'reason': 'Exact finite-library arithmetic conditional on supplied factors; uncertainty of the empirical source law and supplied estimators is not inferred.'},
        'scope': 'Original all-parent 1/N measure, including positive-mass zero detector inputs. No accepted-subset normalization or event-independence claim.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--library-ref', required=True)
    parser.add_argument('--library-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve(); output = args.output.resolve()
    _need(output.is_relative_to(root / '.local'), 'Keep derived parent measures inside the project local data root.')
    measure = load_measure(root, {'ref': args.library_ref, 'sha256': args.library_sha256})
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as stream:
        stream.write(_encoded(measure) + b'\n')
    print(json.dumps({'kind': KIND, 'status': measure['status'], 'census': measure['census'], 'new_transport': 0, 'new_native': 0}))


if __name__ == '__main__':
    main()
