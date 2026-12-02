"""Bridge declared weighted two-deposit photon histories to native/ADC inputs.

``prepare`` and ``export`` never start a worker. The root owner schedules
``collect`` after its separate host resource check. Native arrays stay in the
normal event store; selection documents reference that store without copies.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import json
import math
from pathlib import Path
import time
import xml.etree.ElementTree as ET

import gegi_adc_measurement_kernel as kernel
import gegi_adc_selection_response as selection
import gegi_blind_native as native
import gegi_calibration_admission as admission
import gegi_digital_readout as digital
import gegi_event_store as storage
import gegi_pulse_stream as pulse
from gegi_resource_monitor import Monitor, available_memory
import scenario_workflow as W

KIND = 'gegi_physical_history_native_bridge_v1'
MEASURE_KIND = 'gegi_empirical_physical_history_measure_v1'
EXPORT_KIND = 'gegi_physical_adc_history_index_v1'
C_MM_PER_NS = 299.792458
DEFAULT_NOISE_SEED_BASE = 2026120242000


def binding(path):
    path = Path(path).resolve()
    W.require(path.is_relative_to(W.ROOT), 'Keep bound physical-history inputs in this project.')
    return {'ref': path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(path)}


def _write_new(path, document):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(storage.encoded(document)+b'\n')


def checked_measure(document):
    """Check the stage boundary without resampling or changing physical weights."""
    W.require(document.get('kind') == MEASURE_KIND and
              type(document.get('proposal_count')) is int and document['proposal_count'] > 0 and
              type(document.get('histories')) is list, 'Use an explicit weighted physical-history measure.')
    n = document['proposal_count']; ids = []
    for row in document['histories']:
        W.require(type(row.get('history_id')) is str and bool(row['history_id']) and
                  type(row.get('sobol_row_index')) is int and 0 <= row['sobol_row_index'] < n and
                  row.get('branch') in ('absorption', 'escape') and
                  row.get('status') in ('weighted_known_history', 'unknown_exit_rate') and
                  type(row.get('native_requestable')) is bool,
                  'Preserve each original history ID, proposal row, branch and explicit support status.')
        ids.append(row['history_id'])
        for raw, per in (('proposal_weight', 'per_emitted_photon_weight'),
                         ('unresolved_proposal_weight', 'per_emitted_photon_unknown_weight')):
            values = (row.get(raw), row.get(per))
            W.require(all(type(v) in (int, float) and math.isfinite(v) and v >= 0. for v in values) and
                      math.isclose(values[0]/n, values[1], rel_tol=1e-12, abs_tol=1e-300),
                      'Retain raw weights divided by the original proposal count, without renormalization.')
        if row['native_requestable']:
            first, second = row['first_mm'], row['second_mm']
            energy, offsets = row['deposited_energies_keV'], row['interaction_offsets_ns']
            W.require(all(type(xyz) is list and len(xyz) == 3 and all(
                type(v) in (int, float) and math.isfinite(v) for v in xyz) for xyz in (first, second)) and
                type(energy) is list and len(energy) == 2 and all(
                    type(v) in (int, float) and math.isfinite(v) and v > 0. for v in energy) and
                type(offsets) is list and len(offsets) == 2 and offsets[0] == 0. and
                type(offsets[1]) in (int, float) and math.isfinite(offsets[1]) and
                math.isclose(offsets[1], math.dist(first, second)/C_MM_PER_NS, rel_tol=1e-12, abs_tol=1e-14),
                'Use exactly two finite positive deposits with first t=0 and second separation/c in ns.')
            W.require(type(row.get('incident_keV')) in (int, float) and math.isfinite(row['incident_keV']) and
                      math.fsum(energy) <= row['incident_keV']+1e-9,
                      'Deposited energy cannot exceed the declared incident photon energy.')
    W.require(len(ids) == len(set(ids)), 'Original physical history IDs must be unique.')
    return document


def coordinate_evidence(measure, request):
    """Verify the actual unrotated canonical GDML frame against native authority.

    The existing photon geometry reader admits these unrotated placements. For
    the canonical GeGI they cancel exactly, so coordinates retain their original
    Float64 values rather than taking an unnecessary unit-conversion round trip.
    """
    geometry = measure['bindings']['geometry']; path = selection._bound(geometry)
    root = ET.parse(path).getroot()
    volumes = {v.attrib['name']: v for v in root.findall('structure/volume')}
    world = root.find('setup/world').attrib['ref']; found = []

    def visit(name, placements, ancestors=()):
        W.require(name not in ancestors, 'Cyclic canonical GDML placement ancestry.')
        if name == 'germanium':
            found.append(placements); return
        for placed in volumes[name].findall('physvol'):
            child = placed.find('volumeref').attrib['ref']; position = placed.find('position'); rotation = placed.find('rotation')
            W.require(placed.find('positionref') is None and placed.find('rotationref') is None,
                      'Use the existing canonical inline GeGI placements.')
            def vector(node, unit):
                if node is None: return [0., 0., 0.]
                values = [float(node.attrib[axis]) for axis in 'xyz']
                W.require(node.attrib['unit'] == unit and all(math.isfinite(v) for v in values),
                          'Canonical GDML placement units or finite coordinates changed.')
                return values
            xyz = vector(position, 'mm'); angles = vector(rotation, 'deg')
            W.require(angles == [0., 0., 0.], 'The existing canonical photon geometry requires unrotated placements.')
            visit(child, placements+[{'volume': child, 'translation_parent_mm': xyz, 'rotation_deg': angles}], ancestors+(name,))

    visit(world, [])
    W.require(len(found) == 1 and volumes['germanium'].find('materialref').attrib['ref'] == 'G4_Ge',
              'Identify one actual canonical germanium placement.')
    translation = [math.fsum(p['translation_parent_mm'][axis] for p in found[0]) for axis in range(3)]
    authority_path = W.ROOT/'transport/gegi_geometry.py'
    literals = {node.targets[0].id: ast.literal_eval(node.value) for node in ast.parse(authority_path.read_text(encoding='utf-8')).body
                if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and
                node.targets[0].id in ('MODEL_SHA', 'TRANSFORM')}
    transform = literals['TRANSFORM']
    W.require(transform['rotation_local_to_global'] == [[1, 0, 0], [0, 1, 0], [0, 0, 1]] and
              translation == transform['translation_global_mm'] == [0., 0., 0.] and
              request['model_sha256'] == literals['MODEL_SHA'] == W.sha(W.ROOT/request['model_ref']),
              'Actual world-to-native placement or canonical native model changed; do not assume coordinate identity.')
    return {'geometry': geometry, 'input_frame': 'canonical_transport_world_mm', 'native_frame': 'canonical_detector_local_mm',
            'placement_ancestry': found[0], 'coordinate_transform': transform,
            'status': 'verified_exact_identity', 'positions_copied_without_transform': True,
            'authority': binding(authority_path), 'native_model_sha256': request['model_sha256'],
            'native_deposit_implementation': binding(W.ROOT/'simulation/gegi_response.jl'),
            'existing_transport_extractor': binding(W.ROOT/'transport/gegi_source.py')}


def injection_group(history, ordinal):
    """One physical branch, with both exact deposits in the same native group."""
    W.require(history['native_requestable'] is True, 'This history has no declared native input.')
    return {'event_id': ordinal, 'group_id': 0, 'primary_time_ns': 0., 'group_origin_time_ns': 0.,
            'horizon_ns': 100000., 'history_id': history['history_id'], 'source_id': history['source_id'],
            'sobol_row_index': history['sobol_row_index'], 'branch': history['branch'],
            'physical_history_sha256': storage.sha(storage.encoded(history)),
            'steps': [{'raw_row_index': i, 'position_mm': history[key],
                       'time_ns': history['interaction_offsets_ns'][i],
                       'energy_keV': history['deposited_energies_keV'][i]}
                      for i, key in enumerate(('first_mm', 'second_mm'))]}


def producer_hashes():
    refs = (__file__, native.__file__, native.response.__file__, native.mixed.__file__,
            admission.__file__, storage.__file__, digital.__file__, pulse.__file__,
            selection.__file__, kernel.__file__, W.ROOT/'transport/gegi_geometry.py',
            W.ROOT/'transport/gegi_source.py', W.ROOT/'simulation/gegi_response.jl')
    return {Path(ref).name: W.sha(ref) for ref in refs}


def prepare(output, measure_path, *, onset_ns=8117.3, live_time_ns=16000., adc_phase_ns=.7,
            noise_seed_base=DEFAULT_NOISE_SEED_BASE, noise_draws=4):
    output = Path(output).resolve(); measure_path = Path(measure_path).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local' and
              (not output.exists() or not any(output.iterdir())), 'Use an empty project-local native bridge directory.')
    measure_binding = binding(measure_path); measure = checked_measure(W.read(measure_path))
    W.require(all(type(v) in (int, float) and math.isfinite(v) for v in (onset_ns, live_time_ns, adc_phase_ns)) and
              0. <= onset_ns < live_time_ns and 0. <= adc_phase_ns < digital._DT and
              type(noise_draws) is int and noise_draws > 0 and type(noise_seed_base) is int and
              0 <= noise_seed_base and noise_seed_base+max(0, len(measure['histories'])-1)*100+noise_draws-1 < 2**64,
              'Declare a finite in-recording first-interaction onset, ADC phase and valid independent noise seeds.')
    # The configured stride is part of the declared trial identity, not a draw ceiling.
    seeds = [noise_seed_base+i*100+j for i in range(len(measure['histories'])) for j in range(noise_draws)]
    W.require(len(seeds) == len(set(seeds)), 'The declared history/draw noise seeds overlap.')
    W.require(all(not h['native_requestable'] or onset_ns+h['interaction_offsets_ns'][1] < live_time_ns
                  for h in measure['histories']), 'Both declared interactions must lie inside the recording.')
    output.mkdir(parents=True, exist_ok=True)
    request = native.mixed.native_request(output, max(1, len(measure['histories'])),
        response_mode='native_signals_only_v1', event_id_policy=native.mixed.STREAMING_EVENT_ID_POLICY,
        drift_cap_ns=1000., corrected_native=True)
    coordinates = coordinate_evidence(measure, W.read(request))
    plan = {'kind': KIND, 'measure': measure_binding, 'proposal_count': measure['proposal_count'],
            'histories': measure['histories'], 'native_request_sha256': W.sha(request),
            'source_sha256': producer_hashes(),
            'coordinate_evidence': coordinates,
            'adc': {'first_interaction_onset_ns': onset_ns, 'live_time_ns': live_time_ns,
                    'adc_phase_ns': adc_phase_ns, 'noise_seed_base': noise_seed_base, 'noise_draws': noise_draws,
                    'noise_seed_rule': 'base + original_history_ordinal*100 + draw_index',
                    'electronics_initial_state': selection.QUIET_START, 'trigger_profile': 'standard'},
            'clock_condition': 'Conditional on first interaction at the declared onset. Native internal offsets are already in the combined pulse; no emission-time clock or second ADC onset is added.',
            'weight_rule': 'Raw proposal weights and their original per-emitted-photon weights remain unchanged. Absorption/escape are alternative histories, not two simultaneous photons.',
            'scope': 'Ideal-photon physical histories through existing corrected native and normal ADC selection. No transport, new fields, calibration grid or source normalization.'}
    _write_new(output/'plan.json', plan)
    return {'plan': binding(output/'plan.json'), 'histories': len(plan['histories']),
            'requested_native_groups': sum(h['native_requestable'] for h in plan['histories']), 'native_started': False}


def checked_plan(output):
    output = Path(output).resolve(); plan = W.read(output/'plan.json')
    W.require(plan['kind'] == KIND and W.sha(output/'native-request.json') == plan['native_request_sha256'] and
              plan['source_sha256'] == producer_hashes(), 'Physical native bridge request or producers changed.')
    source = checked_measure(W.read(selection._bound(plan['measure'])))
    W.require(source['histories'] == plan['histories'] and source['proposal_count'] == plan['proposal_count'],
              'Physical history identities, weights or proposal denominator changed.')
    request = W.read(output/'native-request.json')
    W.require(coordinate_evidence(source, request) == plan['coordinate_evidence'],
              'Bound physical world-to-native coordinate evidence changed.')
    W.require(request['selection']['threads'] == 1 and request['response_mode'] == 'native_signals_only_v1' and
              request['numerics']['field_policy'] == 'reuse-only' and request['numerics']['drift_cap_ns'] == 1000. and
              request['numerics']['analytic_semiconductor_boundary'] is True,
              'Use the declared corrected single-worker cached-field request.')
    return output, plan, request


def weighted_census(histories, records):
    W.require(len(histories) == len(records) and all(r['history_id'] == h['history_id'] and
              r['native_event_ordinal'] == i for i, (h, r) in enumerate(zip(histories, records, strict=True))),
              'Keep every declared history in its original order, including unavailable responses.')
    total = math.fsum(h['per_emitted_photon_weight'] for h in histories)
    unresolved = math.fsum(h['per_emitted_photon_unknown_weight'] for h in histories)
    available = math.fsum(h['per_emitted_photon_weight'] for h, r in zip(histories, records, strict=True) if r['qualified'])
    unavailable = math.fsum(h['per_emitted_photon_weight'] for h, r in zip(histories, records, strict=True) if not r['qualified'])
    return {'declared_histories': len(histories), 'qualified_histories': sum(r['qualified'] for r in records),
            'status_counts': dict(Counter(r['status'] for r in records)),
            'known_per_emitted_photon_weight': total, 'native_available_per_emitted_photon_weight': available,
            'native_unavailable_per_emitted_photon_weight': unavailable,
            'physical_unresolved_per_emitted_photon_weight': unresolved,
            'unknown_response_per_emitted_photon_weight': unavailable+unresolved,
            'weight_scope': 'Unnormalized physical measure; native-unavailable known weight and unresolved physical weight remain unknown, never redistributed.'}


def checked_complete(output, plan):
    complete = W.read(output/'native-complete.json')
    W.require(complete['kind'] == KIND and complete['plan_sha256'] == W.sha(output/'plan.json') and
              all(W.sha(output/ref) == digest for ref, digest in complete['artifacts'].items()) and
              complete['weighted_census'] == weighted_census(plan['histories'], complete['records']),
              'Completed physical native evidence or complete history census changed.')
    return complete


def collect(output):
    """Root-scheduled one-worker native collection, resumable by exact group input."""
    output, plan, request = checked_plan(output)
    if (output/'native-complete.json').exists():
        return checked_complete(output, plan)
    started = time.perf_counter(); records = []; store = None
    monitor = Monitor(output); monitor.data['available_memory_before_worker_bytes'] = available_memory()
    worker = native.response.ResidentWorker(output/'native-request.json', output/'native-spool')
    try:
        with monitor:
            loading = time.perf_counter(); ready = worker.start(); load_seconds = time.perf_counter()-loading
            monitor.pids['native'] = worker.process.pid; monitor.sample()
            identity = admission.native_response_identity(request, field_precision_bits=ready['fields']['precision_bits'])
            W.require(ready['new_field_solve'] is False and ready['field_cache_sha256'] == request['field_cache']['sha256'] and
                      ready['fields']['drift_precision_bits'] == identity['drift_precision_bits'] and
                      ready['native_boundary_policy']['analytic_semiconductor_boundary'] == identity['analytic_semiconductor_boundary'] and
                      all(ready['source_code_sha256'].get(k) == v for k, v in identity['source_sha256'].items()),
                      'Physical history worker field, boundary or producer identity changed.')
            W.write(output/'native-ready.json', ready)
            path = output/'native.sqlite'
            store = storage.Store(path, {'plan_sha256': W.sha(output/'plan.json'),
                                        'request_sha256': plan['native_request_sha256']}, create=not path.exists())
            requested_keys = []
            for ordinal, history in enumerate(plan['histories']):
                record = {'history_id': history['history_id'], 'native_event_ordinal': ordinal,
                          'event_id': ordinal if history['native_requestable'] else None, 'group_id': 0,
                          'sobol_row_index': history['sobol_row_index'], 'branch': history['branch'],
                          'physical_history_sha256': storage.sha(storage.encoded(history)),
                          'qualified': False, 'status': 'physical_input_unavailable', 'input_sha256': None}
                if history['native_requestable']:
                    group = injection_group(history, ordinal); digest = storage.sha(storage.encoded(group))
                    reused = store.has(ordinal, 0, digest); group_start = time.perf_counter()
                    saved = worker.process_group(group, store); saved_again, signals = store.read(ordinal, 0, with_signals=True)
                    W.require(saved['input_event_sha256'] == digest == saved_again['input_event_sha256'],
                              'Native saved physical history input identity changed.')
                    complete = digital.terminal_contacts_complete(saved)
                    qualified = signals is not None and complete
                    if qualified:
                        pulse.prepare_native(signals, ready['channels'], terminal_complete=True)
                    record.update(status=saved['status'], qualified=qualified, input_sha256=digest,
                                  terminal_contacts_complete=complete, reused_saved_group=reused,
                                  elapsed_seconds=time.perf_counter()-group_start,
                                  qualification_reason='all34_terminal_complete' if qualified else 'native_unavailable_or_incomplete')
                    requested_keys.append((ordinal, 0))
                records.append(record); monitor.sample()
                W.write(output/'native-progress.json', {'completed_histories': len(records),
                    'declared_histories': len(plan['histories']), 'records': records})
            W.require(list(store.keys()) == requested_keys, 'Native ordinal/group census differs from the declared histories.')
            census = weighted_census(plan['histories'], records)
            if store.db.execute('SELECT 1 FROM completion').fetchone() is None:
                store.seal({'plan_sha256': W.sha(output/'plan.json'), 'weighted_census': census, 'records': records})
            store.close(); store = None
        complete = {'kind': KIND, 'status': 'completed', 'plan_sha256': W.sha(output/'plan.json'),
                    'records': records, 'weighted_census': census, 'native_response_identity': identity,
                    'worker_load_seconds': load_seconds, 'elapsed_seconds': time.perf_counter()-started,
                    'new_field_solve': False, 'artifacts': {ref: W.sha(output/ref) for ref in ('native.sqlite', 'native-ready.json')}}
        _write_new(output/'native-complete.json', complete)
        return complete
    except BaseException as error:
        with (output/'native-failures.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'error': str(error), 'type': type(error).__name__,
                                     'completed_histories': len(records)}, allow_nan=False)+'\n')
        raise
    finally:
        if store is not None:
            store.close()
        worker.close(); W.write(output/'resources.json', monitor.data)


def export(output):
    """Write normal selector inputs plus an unnormalized physical support index."""
    output, plan, _ = checked_plan(output); complete = checked_complete(output, plan)
    destination = output/'adc-response'
    W.require(not destination.exists(), 'Keep the original ADC declarations; export once to this bridge root.')
    histories = []; artifacts = {}; adc = plan['adc']
    for ordinal, (history, record) in enumerate(zip(plan['histories'], complete['records'], strict=True)):
        row = {'history_id': history['history_id'], 'native_event_ordinal': ordinal,
               'sobol_row_index': history['sobol_row_index'], 'branch': history['branch'],
               'measure_status': history['status'], 'native_status': record['status'], 'qualified': record['qualified'],
               'status': 'available' if record['qualified'] else 'unknown_native',
               'native_failure': None if record['qualified'] else record,
               **{name: history[name] for name in ('proposal_weight', 'per_emitted_photon_weight',
                    'unresolved_proposal_weight', 'per_emitted_photon_unknown_weight')},
               'history': None, 'trials': None, 'selection_output_ref': None,
               'response_status': 'declared_not_measured' if record['qualified'] else 'unknown_native_response'}
        if record['qualified']:
            root = destination/f'history-{ordinal:04d}'
            doc = {'kind': selection.INPUT_KIND, 'history_id': history['history_id'],
                   'native_store': binding(output/'native.sqlite'), 'native_ready': binding(output/'native-ready.json'),
                   'native_complete': binding(output/'native-complete.json'), 'physical_measure': plan['measure'],
                   'physical_history_sha256': record['physical_history_sha256'], 'physical_history': history,
                   'native_site_mapping': [{'history_id': history['history_id'], 'site_index': i,
                       'event_id': ordinal, 'group_id': 0, 'raw_row_index': i} for i in range(2)],
                   'electronics_initial_state': adc['electronics_initial_state'], 'live_time_ns': adc['live_time_ns'],
                   'trigger_profile': adc['trigger_profile'], 'first_interaction_onset_ns': adc['first_interaction_onset_ns'],
                   'clock_condition': plan['clock_condition'],
                   'components': [{'component_id': history['history_id'], 'event_id': ordinal, 'group_id': 0,
                                   'onset_ns': adc['first_interaction_onset_ns'], 'scale': 1.}]}
            trials = [{'trial_id': f'{history["history_id"]}:noise-{draw}',
                       'noise_seed': adc['noise_seed_base']+ordinal*100+draw, 'adc_phase_ns': adc['adc_phase_ns']}
                      for draw in range(adc['noise_draws'])]
            selection._trials(trials)
            _write_new(root/'history.json', doc); _write_new(root/'trials.json', trials)
            row.update(history=binding(root/'history.json'), trials=binding(root/'trials.json'),
                       selection_output_ref=(root/'selection.json').relative_to(W.ROOT).as_posix())
            for path in (root/'history.json', root/'trials.json'):
                artifacts[path.relative_to(output).as_posix()] = W.sha(path)
        histories.append(row)
    result = {'kind': EXPORT_KIND, 'status': 'declared_not_measured', 'bridge_plan': binding(output/'plan.json'),
              'physical_histories': plan['measure'], 'proposal_count': plan['proposal_count'], 'adc': adc,
              'native_complete': binding(output/'native-complete.json'), 'histories': histories,
              'weighted_census': complete['weighted_census'], 'producer_sha256': producer_hashes(),
              'selector_input_kind': selection.INPUT_KIND, 'measurement_kernel': Path(kernel.__file__).name,
              'weight_rule': 'Use original per-emitted weights. This is not a normalized finite-mixture plan; unknown response mass remains explicit. Selection results must bind these exact history/trial inputs before forming the physical selected-response integral.',
              'artifacts': artifacts}
    _write_new(destination/'plan.json', result)
    return {'plan': binding(destination/'plan.json'), 'histories': len(histories),
            'exported_histories': sum(row['qualified'] for row in histories),
            'declared_trials': sum(row['qualified'] for row in histories)*adc['noise_draws'],
            'unknown_response_per_emitted_photon_weight': complete['weighted_census']['unknown_response_per_emitted_photon_weight'],
            'native_started': False, 'readout_started': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'collect', 'export'))
    parser.add_argument('--output', type=Path, required=True); parser.add_argument('--measure', type=Path)
    parser.add_argument('--onset-ns', type=float, default=8117.3); parser.add_argument('--live-time-ns', type=float, default=16000.)
    parser.add_argument('--adc-phase-ns', type=float, default=.7)
    parser.add_argument('--noise-seed-base', type=int, default=DEFAULT_NOISE_SEED_BASE)
    parser.add_argument('--noise-draws', type=int, default=4)
    args = parser.parse_args()
    if args.stage == 'prepare':
        if args.measure is None:
            parser.error('--measure is required for prepare')
        result = prepare(args.output, args.measure, onset_ns=args.onset_ns, live_time_ns=args.live_time_ns,
                         adc_phase_ns=args.adc_phase_ns, noise_seed_base=args.noise_seed_base, noise_draws=args.noise_draws)
    else:
        result = collect(args.output) if args.stage == 'collect' else export(args.output)
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
