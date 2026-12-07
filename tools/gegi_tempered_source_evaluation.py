"""Exact saved-proposal source factors and a persistent native bridge for AIS.

declare writes metadata only. run uses the existing physical atom law, complete
saved multimode q and all-pre-code ConditionalContext. The native subprocess
holds one ordinary ResidentWorker and Store; it injects actual two-deposit
energies/times, not a 500-keV linear-response approximation. No old batch is
rescored. Unknowns, including unknown_quadrature, remain unavailable AIS paths.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import traceback

import numpy as np

import gegi_event_store as storage
import gegi_physical_history_native as bridge
import scenario_workflow as W

KIND = 'gegi_tempered_source_evaluation_v1'
CONFIG_KIND = KIND + '_configuration'
PLAN_KIND = KIND + '_plan'
NATIVE_ROLE = KIND + '_exact_native_history'
ATOM_MEASURE = 'conditional_atoms_local_counting_coordinate_v1'


def binding(path):
    return bridge.binding(path)


def bound(item):
    path = W.safe_path(W.ROOT, item['ref'])
    W.require(W.sha(path) == item['sha256'], 'A declared tempered input changed: '+item['ref'])
    return path


def _save(path, value):
    path = Path(path); body = W.encoded(value)+b'\n'
    if path.exists():
        W.require(path.read_bytes() == body, 'Preserve the original tempered result: '+str(path))
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream: stream.write(body)


def _source_hashes():
    names = ('gegi_tempered_source_evaluation', 'gegi_annealed_importance', 'gegi_saved_multimode_prepare',
        'gegi_multimode_latent_proposal', 'gegi_candidate_latent_prepare', 'gegi_latent_history_proposal',
        'gegi_measured_conditional_atom_proposal', 'gegi_atom_aware_continuous_proposal',
        'gegi_photon_vertex_density', 'gegi_physical_history_measure', 'gegi_physical_history_native',
        'gegi_campaign_response', 'gegi_calibration_admission', 'gegi_event_store', 'gegi_pulse_stream',
        'gegi_digital_readout', 'gegi_conditional_adc_context', 'gegi_candidate_adc_window',
        'gegi_adc_measurement_kernel', 'gegi_conditional_normalization', 'scenario_workflow')
    return {'tools/'+name+'.py': W.sha(W.ROOT/'tools'/(name+'.py')) for name in names}


def _plan(item):
    path = bound(item); plan = W.read(path)
    W.require(plan['kind'] == PLAN_KIND and plan['plan_output_ref'] == path.parent.relative_to(W.ROOT).as_posix(),
              'Use the declared tempered output and exact plan binding.')
    for value in plan['input_bindings']: bound(value)
    for ref, digest in plan['source_sha256'].items(): bound({'ref': ref, 'sha256': digest})
    return path.parent, plan


def declare(output, configuration):
    """Bind all original strata and independent paths; do not build or sample q.

    Configuration has kind CONFIG_KIND, experiment/shapes/full_context bindings,
    native_command (existing Python launcher + this module's path), and strata:
    {stratum_id:{ais:<core checked_config>,paths:[{id,seed},...]}}. Every original
    line/branch must occur exactly once. No schedule, covariance or seed default
    is inferred. native_command gets serve-native/plan arguments only on Run.
    """
    import gegi_annealed_importance as ais
    import gegi_conditional_normalization as normalization
    output = Path(output).resolve(); configuration = Path(configuration).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local', 'Declare a new project-local AIS output.')
    config_binding = binding(configuration); config = W.read(configuration)
    W.require(config['kind'] == CONFIG_KIND and isinstance(config['native_command'], list) and
              config['native_command'] and all(isinstance(x, str) and x for x in config['native_command']),
              'Declare the existing persistent native Python command explicitly.')
    experiment = W.read(bound(config['experiment'])); prepared_path = bound(config['full_context'])
    prepared = W.read(prepared_path); prefix = W.safe_path(W.ROOT, prepared['prefix_ref'])
    reference_plan = W.read(prefix/'plan.json')
    W.require(prepared['kind'] == 'gegi_full_context_latent_integral_v1' and
              prepared['measurement_contract']['kind'] == 'gegi_all_pre_codes_conditional_adc_target_v1' and
              prepared['measurement_contract']['full_shape'] == [34, 81] and
              prepared['original_trigger_id'] == experiment['original_trigger_id'] == reference_plan['original_trigger_id'] and
              prepared['native_response_identity'] == reference_plan['native_response_identity'] and
              experiment['source_mm'] == reference_plan['source_mm'] and
              experiment['physical_inputs'] == reference_plan['physical_inputs'] and
              experiment['measured_fit']['kind'] == 'gegi_multimode_native_fit_v1' and
              experiment['measured_fit']['complete'] == reference_plan['fit']['bindings']['fit_complete'] and
              experiment['proposal']['kind'] == 'gegi_multimode_latent_proposal_v1' and
              experiment['first_interaction_onset_prior']['bounds_ns'] == prepared['onset_support_ns'],
              'Retain the same full34x81 ADC, source, physical law, all-mode proposal and pre-code target.')
    original_sources = {**reference_plan['source_sha256'], **prepared['source_sha256']}
    common_refs = normalization.COMMON_PRODUCERS - {normalization.EXECUTION_PRODUCER}
    W.require(common_refs <= original_sources.keys() and
              all(W.sha(W.ROOT/ref) == original_sources[ref] for ref in common_refs),
              'The original physical/ADC/clock/pre-state producers must match; only the documented execution wrapper is outside target identity.')
    bound(config['shapes'])
    canonical = [f'line-{i}:{branch}' for i in range(len(experiment['incident_lines_keV'])) for branch in experiment['branches']]
    W.require(set(config['strata']) == set(canonical), 'Declare every original line/branch stratum without a subset.')
    strata = []; seeds = set(); path_ids = set()
    for index, name in enumerate(canonical):
        row = config['strata'][name]; settings = ais.checked_config(row['ais'])
        dimension = 8 if name.endswith(':escape') else 7
        matrices = settings.get('random_walk_covariances', [settings.get('random_walk_covariance')])
        W.require(all(np.asarray(matrix).shape == (dimension, dimension) for matrix in matrices),
                  'Declare random-walk covariance in this stratum\'s original 7/8 latent coordinates.')
        paths = []
        W.require(isinstance(row['paths'], list) and row['paths'], 'Declare a fixed positive path count per stratum.')
        for path in row['paths']:
            name_id = path['id']; seed = path['seed']
            W.require(isinstance(name_id, str) and name_id and name_id not in path_ids and
                      type(seed) is int and 0 <= seed < 2**64 and seed not in seeds,
                      'Every complete AIS path needs a unique declared ID and independent uint64 seed.')
            path_ids.add(name_id); seeds.add(seed); paths.append({'path_id': name_id, 'seed': seed})
        strata.append({'stratum_id': name, 'line_index': index//len(experiment['branches']),
            'branch': experiment['branches'][index%len(experiment['branches'])], 'ais': settings, 'paths': paths})
    observation_path = prepared_path.parent/'observed-context.npz'
    W.require(W.sha(observation_path) == prepared['artifacts']['observed-context.npz'], 'Original full ADC observation changed.')
    inputs = [config_binding, config['experiment'], config['shapes'], config['full_context'],
              binding(observation_path), binding(prefix/'plan.json'), prepared['original_archive']]
    for item in prepared['input_bindings']:
        if item not in inputs: inputs.append(item)
    for item in inputs: bound(item)
    plan = {'kind': PLAN_KIND, 'configuration': config_binding, 'input_bindings': inputs,
        'plan_output_ref': output.relative_to(W.ROOT).as_posix(), 'experiment': config['experiment'],
        'shapes': config['shapes'], 'full_context': config['full_context'], 'observed_context': binding(observation_path),
        'archive': prepared['original_archive'], 'original_trigger_id': experiment['original_trigger_id'],
        'source_mm': experiment['source_mm'], 'native_response_identity': prepared['native_response_identity'],
        'source_adc_identity': reference_plan['fit']['source_adc_identity'],
        'original_common_producers': {ref: original_sources[ref] for ref in sorted(common_refs)},
        'native_channels': reference_plan['native_channels'], 'sample_times_ns': prepared['sample_time_from_trigger_ns'],
        'onset_support_ns': prepared['onset_support_ns'], 'measurement_contract': prepared['measurement_contract'],
        'native_command': config['native_command'], 'strata': strata, 'source_sha256': _source_hashes(),
        'target_rule': 'F=physical branch/atom density * line mass * original onset prior * exact P(all post codes|all pre codes,history). No pre-evidence factor, Gaussian target or /N.',
        'atomic_measure': ATOM_MEASURE, 'native_mean_rule': 'Original actual-energy two-deposit native group; one onset shift, internal flight already in the group.',
        'dummy_atom_rule': 'atom_index=None carries only the original sampler\'s known zero-angular-density no-atom mass. It has q=F=0 at a positive atom roster. Missing empirical support is unknown, never a dummy zero.',
        'scope': 'AIS numerical numerator under the original isolated single-photon conditional target. No selector normalization, parent-population model, source choice or accuracy claim.'}
    output.mkdir(parents=True, exist_ok=True); _save(output/'plan.json', plan)
    return plan


class NativeHistoryCache:
    """One native worker per run and durable exact physical-input nodes.

    This class is used by serve-native in the existing native Python. Field
    loading is lazy and occurs at most once. Committed native failures are read
    from Store on resume even if interruption preceded progress publication.
    """
    def __init__(self, plan_binding):
        root, self.plan = _plan(plan_binding); self.plan_binding = plan_binding
        self.output = root/'native'; self.output.mkdir(parents=True, exist_ok=True)
        self.worker = None; self.store = None; self.pulses = {}; self.nodes = {}
        request_path = self.output/'native-request.json'
        if not request_path.exists():
            bridge.native.mixed.native_request(self.output, 1, response_mode='native_signals_only_v1',
                event_id_policy=bridge.native.mixed.STREAMING_EVENT_ID_POLICY, drift_cap_ns=1000., corrected_native=True)
        self.request = W.read(request_path)
        actual = bridge.admission.native_response_identity(self.request,
            field_precision_bits=self.plan['native_response_identity']['field_precision_bits'])
        W.require(actual == self.plan['native_response_identity'] and self.request['numerics']['field_policy'] == 'reuse-only',
                  'Use the original actual native arithmetic and existing fields; no new field solve.')
        path = self.output/'native.sqlite'
        self.store = storage.Store(path, {'tempered_plan': plan_binding, 'request_sha256': W.sha(request_path)}, create=not path.exists())
        for event_id, group_id in self.store.keys():
            event, _ = self.store.read(event_id, group_id); group = event['input_group']
            key = self._key(group['steps'])
            W.require(group_id == 0 and group.get('tempered_role') == NATIVE_ROLE and group['tempered_native_key'] == key and
                      event['input_event_sha256'] == storage.sha(storage.encoded(group)) and key not in self.nodes,
                      'Retain unique exact physical native inputs and their original store identities.')
            self.nodes[key] = event_id
        self.next_id = max(self.nodes.values(), default=-1)+1

    def _key(self, steps):
        return W.digest({'native_response_identity': self.plan['native_response_identity'], 'steps': steps})

    def _start(self):
        if self.worker is not None: return
        self.worker = bridge.native.response.ResidentWorker(self.output/'native-request.json', self.output/'native-spool')
        ready = self.worker.start()
        actual = bridge.admission.native_response_identity(self.request, field_precision_bits=ready['fields']['precision_bits'])
        W.require(actual == self.plan['native_response_identity'] and ready['channels'] == self.plan['native_channels'] and
                  ready['new_field_solve'] is False and ready['field_cache_sha256'] == self.request['field_cache']['sha256'] and
                  ready['fields']['drift_precision_bits'] == actual['drift_precision_bits'] and
                  ready['native_boundary_policy']['analytic_semiconductor_boundary'] == actual['analytic_semiconductor_boundary'] and
                  all(ready['source_code_sha256'].get(ref) == digest for ref, digest in actual['source_sha256'].items()),
                  'The resident native worker must retain the exact original model/channels/field arithmetic.')
        ready_path = self.output/'native-ready.json'
        if ready_path.exists():
            previous = W.read(ready_path)
            W.require(previous['channels'] == ready['channels'] and previous['request_sha256'] == ready['request_sha256'] and
                      previous['source_code_sha256'] == ready['source_code_sha256'], 'Resumed native readiness changed its frozen response identity.')
        else:
            _save(ready_path, ready)

    def sample(self, steps, onset_ns):
        W.require(isinstance(steps, list) and len(steps) == 2 and
                  all(len(row['position_mm']) == 3 and np.isfinite(row['position_mm']).all() and
                      math.isfinite(row['time_ns']) and
                      type(row['energy_keV']) in (int, float) and math.isfinite(row['energy_keV']) and row['energy_keV'] > 0.
                      for row in steps) and steps[0]['time_ns'] == 0. and steps[1]['time_ns'] >= 0. and
                  math.isfinite(onset_ns), 'Use both actual positive-energy deposits and their original internal flight clock.')
        key = self._key(steps)
        if key not in self.nodes:
            self._start(); event_id = self.next_id
            group = {'event_id': event_id, 'group_id': 0, 'primary_time_ns': 0., 'group_origin_time_ns': 0.,
                'horizon_ns': 100000., 'tempered_role': NATIVE_ROLE, 'tempered_native_key': key, 'steps': steps}
            self.worker.process_group(group, self.store)
            self.nodes[key] = event_id; self.next_id += 1
        event_id = self.nodes[key]; event, signals = self.store.read(event_id, 0, with_signals=True)
        qualified = signals is not None and bridge.digital.terminal_contacts_complete(event)
        node = {'native_key': key, 'event_id': event_id, 'group_id': 0, 'input_sha256': event['input_event_sha256'],
                'native_status': event['status'], 'native_qualified': bool(qualified),
                'terminal_contacts_complete': bool(bridge.digital.terminal_contacts_complete(event))}
        W.write(self.output/'native-progress.json', {'plan': self.plan_binding,
            'nodes': [{'native_key': k, 'event_id': i} for k, i in self.nodes.items()], 'last_node': node})
        if not qualified:
            return {'status': 'unknown_native', 'node': node, 'mean': None}
        mean_key = W.digest({'native_key': key, 'onset_ns': onset_ns, 'sample_times_ns': self.plan['sample_times_ns']})
        mean_path = self.output/'means'/(mean_key+'.npz')
        times = np.asarray(self.plan['sample_times_ns'], dtype=float)
        receipt_path = mean_path.with_suffix('.json')
        if mean_path.exists() and receipt_path.exists():
            receipt = W.read(receipt_path)
            W.require(receipt['plan'] == self.plan_binding and receipt['node'] == node and
                      receipt['onset_ns'] == onset_ns and receipt['mean'] == binding(mean_path),
                      'A saved native mean must retain its exact node, onset, target and file bytes.')
            with np.load(mean_path, allow_pickle=False) as old:
                mean = old['signal_mean_V'].copy()
                W.require(np.array_equal(old['sample_time_from_trigger_ns'], times), 'Saved exact native mean clock changed.')
            W.require(storage.sha(np.asarray(mean, dtype='<f8', order='C').tobytes()) == receipt['mean_sha256'],
                      'A saved native mean changed its exact signed voltage samples.')
        else:
            if key not in self.pulses:
                self.pulses[key] = bridge.pulse.prepare_native(signals, self.plan['native_channels'], terminal_complete=True)
            relative = times-onset_ns; active = relative >= 0.; mean = np.zeros((34, len(times)))
            mean[:, active] = bridge.pulse._sample_pulse(self.pulses[key], relative[active])
            mean_path.parent.mkdir(parents=True, exist_ok=True)
            if mean_path.exists():
                with np.load(mean_path, allow_pickle=False) as old:
                    W.require(np.array_equal(old['signal_mean_V'], mean) and
                              np.array_equal(old['sample_time_from_trigger_ns'], times),
                              'An interrupted mean publication differs from its authentic saved native pulse.')
            else:
                with mean_path.open('xb') as stream:
                    np.savez_compressed(stream, signal_mean_V=mean, sample_time_from_trigger_ns=times)
            _save(receipt_path, {'plan': self.plan_binding, 'node': node, 'onset_ns': onset_ns,
                'mean': binding(mean_path), 'mean_sha256': storage.sha(np.asarray(mean, dtype='<f8', order='C').tobytes())})
        W.require(mean.shape == (34, len(times)) and np.isfinite(mean).all(), 'Retain the complete finite all34 native mean.')
        return {'status': 'native_qualified', 'node': node, 'mean': binding(mean_path),
                'mean_sha256': storage.sha(np.asarray(mean, dtype='<f8', order='C').tobytes())}

    def close(self):
        if self.store is not None: self.store.close(); self.store = None
        if self.worker is not None: self.worker.close(); self.worker = None


def serve_native(plan_binding):
    cache = NativeHistoryCache(plan_binding)
    def reply(value):
        body = (json.dumps(value, allow_nan=False)+'\n').encode('utf-8')
        while body:
            written = os.write(1, body)
            W.require(written > 0, 'Native service fd1 write did not advance.')
            body = body[written:]
    try:
        reply({'status': 'ready', 'plan': plan_binding})
        reader = open(0, 'r', encoding='utf-8', closefd=False)
        for line in reader:
            command = json.loads(line)
            if command['command'] == 'close': break
            W.require(command['command'] == 'sample', 'Use the saved-target native sample command.')
            response = cache.sample(command['steps'], command['onset_ns'])
            reply({'request_id': command['request_id'], **response})
    except BaseException as error:
        with (cache.output/'native-failures.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'type': type(error).__name__, 'error': str(error), 'traceback': traceback.format_exc()})+'\n')
        reply({'status': 'error', 'error': str(error)})
        raise
    finally:
        cache.close()


class StdioNativeClient:
    """A single persistent native Python/Julia pair; no per-point launch."""
    def __init__(self, command, plan_binding):
        argv = list(command)+['serve-native', '--plan-ref', plan_binding['ref'], '--plan-sha256', plan_binding['sha256']]
        root, _ = _plan(plan_binding); self.request_id = 0
        self.log = (root/'native-service-stderr.log').open('ab')
        self.process = subprocess.Popen(argv, cwd=W.ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self.log, text=True, encoding='utf-8', bufsize=1,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        ready = self._receive()
        W.require(ready == {'status': 'ready', 'plan': plan_binding}, 'Native service retained a different plan.')

    def _receive(self):
        line = self.process.stdout.readline()
        W.require(bool(line), 'Native service ended; retain its stderr and committed native cache.')
        value = json.loads(line)
        W.require(value.get('status') != 'error', 'Native service failure: '+str(value.get('error')))
        return value

    def sample(self, steps, onset_ns):
        self.request_id += 1
        self.process.stdin.write(json.dumps({'command': 'sample', 'request_id': self.request_id,
            'steps': steps, 'onset_ns': onset_ns}, allow_nan=False)+'\n'); self.process.stdin.flush()
        value = self._receive()
        W.require(value['request_id'] == self.request_id, 'Persistent native response changed its request identity.')
        return value

    def close(self):
        if self.process.poll() is None:
            try:
                self.process.stdin.write('{"command":"close"}\n'); self.process.stdin.flush()
            except (BrokenPipeError, OSError):
                pass
        self.process.wait(); self.log.close()


class TemperedSourceEvaluator:
    """Actual target and full-q callbacks, with immutable exact-state results.

    native_response may be an injected NativeHistoryCache/client exposing
    sample(steps,onset_ns). Otherwise the declared persistent command is used
    lazily at the first required native point. Scientific imports below run in
    the existing SciPy environment, never in the native-only service.
    """
    def __init__(self, plan_binding, *, native_response=None):
        import gegi_candidate_latent_prepare as declared
        import gegi_saved_multimode_prepare as saved
        import gegi_multimode_latent_proposal as multimode
        from gegi_conditional_adc_context import ConditionalContext
        self.output, self.plan = _plan(plan_binding); self.plan_binding = plan_binding
        self.declared = declared; self.multimode = multimode
        self.experiment = declared.checked_experiment(bound(self.plan['experiment']))
        shapes, packet, _ = saved.load_models(self.experiment, self.plan['shapes'])
        self.models = shapes['models']; self.packet = packet
        self.physical = declared.load_physical_context(self.experiment)
        with np.load(bound(self.plan['observed_context']), allow_pickle=False) as observed:
            self.codes = observed['codes'].copy(); self.times = observed['times_ns'].copy()
        W.require(self.codes.shape == (34, 81) and self.times.tolist() == self.plan['sample_times_ns'] and
                  packet['native_response_identity'] == self.plan['native_response_identity'] and
                  packet['source_adc_identity'] == self.plan['source_adc_identity'],
                  'Keep the bound complete original ADC clock and native identity.')
        self.window = ConditionalContext(self.codes, self.times, onset_support_ns=self.plan['onset_support_ns'])
        W.require(self.window.pre.tolist() == self.plan['measurement_contract']['pre_signal_indices'],
                  'Keep the original all-pre-code conditioning, sigma, bins and flat pole-state measure.')
        self.atom_settings = declared.atom_proposal_config(self.experiment)
        W.require(self.atom_settings is not None, 'Use the complete declared physical/measured atom mixture.')
        self.native = native_response; self.owns_native = native_response is None
        self.new_evaluations = 0; self.cache_hits = 0
        self.identity = {'kind': KIND, 'plan': plan_binding, 'experiment': self.plan['experiment'],
            'shapes': self.plan['shapes'], 'full_context': self.plan['full_context'],
            'original_trigger_id': self.plan['original_trigger_id'], 'source_mm': self.plan['source_mm'],
            'conditioning_sha256': W.digest(self.window.contract), 'atomic_measure': ATOM_MEASURE,
            'dummy_atom_rule': self.plan['dummy_atom_rule'], 'target_rule': self.plan['target_rule']}

    def _model(self, name):
        W.require(name in self.models, 'Keep one of the explicitly declared line/branch strata.')
        return self.models[name]

    def _table(self, name, values):
        model = self._model(name); first = values[:3].tolist(); second = values[3:6].tolist()
        source = self.experiment['source_mm']
        if math.dist(first, second) == 0. or math.dist(source, first) == 0.:
            return None
        state = self.physical['density'].first_compton_state(source, first, second, model['incident_keV'])
        return self.physical['density'].conditional_atoms(self.physical['kernel'], model['incident_keV'],
            state['first_scatter_cosine'], model=self.physical['angular_models'][model['incident_keV']])

    def draw_q(self, stratum_id, rng):
        model = self._model(stratum_id)
        index = int(stratum_id.split(':')[0].split('-')[1]); mass = self.experiment['line_masses'][index]
        seed = int(rng.integers(0, 2**64, dtype=np.uint64))
        sample = self.multimode.sample_stratum(model, 1, seed, line_mass=mass)['samples'][0]
        values = np.asarray(sample['latent_parameters'], dtype=float); table = self._table(stratum_id, values)
        atom_index = None; draw_status = 'unknown_q_atom_support'
        if table is not None and table['angular_density_per_sr'] == 0.:
            draw_status = 'known_zero_angular_no_atom'
        elif table is not None and table['atoms']:
            distribution = self.multimode.atom_distribution(table, model, values,
                physical_mass_fraction=self.atom_settings['physical_mass_fraction'])
            atom = self.multimode.atoms.select_atom(distribution, sample['atom_uniform'])
            atom_index = atom['atom_index']; draw_status = 'complete_joint_q_draw'
        return {'continuous': values.tolist(), 'stratum_id': stratum_id,
            'atomic_identity': {'atom_index': atom_index, 'index_measure': ATOM_MEASURE},
            'draw_support_status': draw_status}

    def _evaluate(self, state):
        name = state['stratum_id']; model = self._model(name); branch = model['branch']
        values = np.asarray(state['continuous'], dtype=float)
        W.require(values.shape == (8 if branch == 'escape' else 7,) and np.isfinite(values).all() and
                  state['atomic_identity']['index_measure'] == ATOM_MEASURE,
                  'Use the declared ordered latent coordinates and local atom counting measure.')
        atom_index = state['atomic_identity']['atom_index']
        W.require(atom_index is None or type(atom_index) is int and atom_index >= 0, 'Retain the local atom index, including explicit no-atom state.')
        log_continuous = float(self.multimode.continuous_terms(model, values)[1])
        common = {'logF': None, 'logq': None, 'logF_is_negative_infinity': False,
                  'logq_is_negative_infinity': False, 'identity': {**self.identity, 'stratum_id': name}}
        table = self._table(name, values)
        if table is None:
            return {**common, 'status': 'unknown', 'reason': 'unknown_degenerate_latent_geometry'}
        if table['angular_density_per_sr'] == 0.:
            return {**common, 'status': 'physical_zero', 'logF_is_negative_infinity': True,
                'logq': log_continuous if atom_index is None else None,
                'logq_is_negative_infinity': atom_index is not None,
                'reason': 'known_zero_angular_density_no_atom_category'}
        if not table['atoms']:
            return {**common, 'status': 'unknown', 'reason': table['status'], 'unknown_scope': 'empirical_atom_support'}
        atoms = {row['atom_index']: row for row in table['atoms']}
        if atom_index not in atoms:
            return {**common, 'status': 'physical_zero', 'logF_is_negative_infinity': True,
                    'logq_is_negative_infinity': True, 'reason': 'atom_coordinate_outside_current_known_roster'}
        distribution = self.multimode.atom_distribution(table, model, values,
            physical_mass_fraction=self.atom_settings['physical_mass_fraction'])
        atom = next(row for row in distribution['atoms'] if row['atom_index'] == atom_index)
        logq = None if atom['logq_atom'] is None else log_continuous+atom['logq_atom']
        common.update(logq=logq, logq_is_negative_infinity=logq is None)
        onset = float(values[-1]); bounds = self.experiment['first_interaction_onset_prior']['bounds_ns']
        if not bounds[0] <= onset <= bounds[1]:
            return {**common, 'status': 'physical_zero', 'logF_is_negative_infinity': True,
                    'reason': 'zero_target_outside_original_onset_prior'}
        first = values[:3].tolist(); second = values[3:6].tolist()
        line = model['incident_keV']; energy2 = atom['intermediate_keV'] if branch == 'absorption' else float(values[6])
        evaluated = self.physical['density'].evaluate(crystal=self.physical['crystal'], source_mm=self.experiment['source_mm'],
            first_mm=first, second_mm=second, incident_keV=line, kernel=self.physical['kernel'], atom_index=atom_index,
            rate_at=self.physical['rate_at'], outgoing_total=self.physical['outgoing_total'],
            coefficient_support_keV=self.physical['coefficient_support_keV'],
            second_deposit_keV=energy2 if branch == 'escape' else None,
            source_model=self.physical['source_model'], azimuth_samples=self.experiment['azimuth_samples'],
            angular_model=self.physical['angular_models'][line])
        physical = evaluated[branch]
        details = {'selected_atom': atom, 'atom_roster_sha256': storage.sha(storage.encoded(table['atoms'])),
                   'physical_branch_density': physical, 'physical_evaluation': evaluated}
        unknown = (physical['log_density_per_emitted_photon'] is None and physical['density_per_emitted_photon'] is None or
                   physical['log_unknown_density_upper_bound'] is not None or physical['unknown_density_upper_bound'] is None)
        if unknown:
            return {**common, 'status': 'unknown', 'reason': 'unknown_physical_density', 'details': details}
        if physical['log_density_per_emitted_photon'] is None:
            W.require(physical['density_per_emitted_photon'] == 0., 'A known missing physical log must be an explicit physical zero.')
            return {**common, 'status': 'physical_zero', 'logF_is_negative_infinity': True, 'details': details}
        energies = [atom['first_deposit_keV'], energy2]
        if not all(math.isfinite(value) and value > 0. for value in energies):
            return {**common, 'status': 'unknown', 'reason': 'unknown_native_point_deposit_support', 'details': details}
        if logq is None:
            return {**common, 'status': 'unknown', 'reason': 'positive_target_outside_complete_q_support', 'details': details}
        steps = [{'raw_row_index': 0, 'position_mm': first, 'time_ns': 0., 'energy_keV': energies[0]},
                 {'raw_row_index': 1, 'position_mm': second, 'time_ns': math.dist(first, second)/bridge.C_MM_PER_NS,
                  'energy_keV': energies[1]}]
        if self.native is None:
            self.native = StdioNativeClient(self.plan['native_command'], self.plan_binding)
        native = self.native.sample(steps, onset); details['native'] = native
        if native['status'] != 'native_qualified':
            return {**common, 'status': 'unknown', 'reason': 'unknown_native', 'details': details}
        with np.load(bound(native['mean']), allow_pickle=False) as saved:
            mean = saved['signal_mean_V'].copy()
            W.require(np.array_equal(saved['sample_time_from_trigger_ns'], self.times) and
                      storage.sha(np.asarray(mean, dtype='<f8', order='C').tobytes()) == native['mean_sha256'],
                      'The exact native mean changed its values or original complete ADC clock.')
        response = self.window.log_likelihood(mean); details['adc_response'] = response
        W.require(response['conditioning'] == self.window.contract, 'Keep the original exact all-pre-code conditional target.')
        if response['status'] != 'completed':
            return {**common, 'status': 'unknown', 'reason': response['status'], 'details': details}
        logp = response['log_probability']
        W.require(math.isfinite(logp) and logp <= 0., 'Use the exact finite nonpositive ADC log probability.')
        line_index = int(name.split(':')[0].split('-')[1])
        log_mass = math.log(self.experiment['line_masses'][line_index]) + math.log(
            self.experiment['first_interaction_onset_prior']['density_per_ns'])
        logF = physical['log_density_per_emitted_photon']+log_mass+logp
        return {**common, 'status': 'known', 'logF': logF, 'logF_is_negative_infinity': False,
                'details': details, 'log_physical': physical['log_density_per_emitted_photon'],
                'log_line_onset_mass': log_mass, 'log_adc_probability': logp}

    def evaluate(self, state, evaluation_id):
        """Reuse exact state results across IDs, including zeros and unknowns."""
        W.require(isinstance(evaluation_id, str) and bool(evaluation_id), 'Supply the core\'s stable evaluation ID.')
        # draw_support_status is provenance, not a coordinate or a q factor.
        coordinates = {key: deepcopy(state[key]) for key in ('continuous', 'atomic_identity', 'stratum_id')}
        state_key = W.digest({'plan': self.plan_binding, 'coordinates': coordinates})
        path = self.output/'states'/(state_key+'.json')
        alias = self.output/'evaluation-ids'/(W.digest(evaluation_id)+'.json')
        if alias.exists():
            old = W.read(alias)
            W.require(old['evaluation_id'] == evaluation_id and old['state_key'] == state_key,
                      'A stable evaluation ID cannot be reused for different latent/atom coordinates.')
            bound(old['result'])
        if path.exists():
            saved = W.read(path)
            W.require(saved['plan'] == self.plan_binding and saved['coordinates'] == coordinates,
                      'A saved exact point changed its declared target or coordinates.')
            result = saved['result']; self.cache_hits += 1
        else:
            result = self._evaluate(state)
            _save(path, {'kind': KIND+'_exact_state', 'plan': self.plan_binding, 'coordinates': coordinates,
                'result': result, 'unknown_is_not_reject_or_zero': True})
            self.new_evaluations += 1
        item = binding(path)
        _save(alias, {'evaluation_id': evaluation_id, 'state_key': state_key, 'result': item})
        return {**deepcopy(result), 'record': item, 'evaluation_id': evaluation_id}

    def close(self):
        if self.owns_native and self.native is not None: self.native.close(); self.native = None


def run(output):
    """Resume the declared independent paths; no new schedule/seed is chosen."""
    import gegi_annealed_importance as ais
    output = Path(output).resolve(); plan_binding = binding(output/'plan.json')
    _, plan = _plan(plan_binding)
    if (output/'COMPLETE.json').exists():
        complete = W.read(output/'COMPLETE.json')
        W.require(complete['plan'] == plan_binding, 'Completed AIS output belongs to its original declaration.')
        bound(complete['result'])
        for item in complete['path_records']: bound(item)
        return complete
    evaluator = None; records = []; result_bindings = []
    try:
        evaluator = TemperedSourceEvaluator(plan_binding)
        for stratum_index, stratum in enumerate(plan['strata']):
            name = stratum['stratum_id']; identity = {**evaluator.identity, 'stratum_id': name}
            for path_index, declared_path in enumerate(stratum['paths']):
                folder = output/'paths'/f'stratum-{stratum_index}'/f'path-{path_index}'
                checkpoint_path = folder/'checkpoint.json'; result_path = folder/'result.json'
                W.require(not result_path.exists() or checkpoint_path.exists(),
                          'A completed AIS path must retain its original resumable checkpoint; do not repeat it.')
                resume = W.read(checkpoint_path) if checkpoint_path.exists() else None
                def checkpoint(value):
                    folder.mkdir(parents=True, exist_ok=True); W.write(checkpoint_path, value)
                record = ais.run_path(stratum['ais'], lambda rng: evaluator.draw_q(name, rng), evaluator.evaluate,
                    path_id=declared_path['path_id'], seed=declared_path['seed'], identity=identity,
                    checkpoint=checkpoint, resume=resume)
                _save(result_path, record); records.append(record); result_bindings.append(binding(result_path))
                W.write(output/'progress.json', {'kind': KIND+'_progress', 'plan': plan_binding,
                    'completed_path_records': result_bindings, 'last_path_status': record['status'],
                    'new_exact_evaluations_this_activation': evaluator.new_evaluations,
                    'saved_exact_cache_hits_this_activation': evaluator.cache_hits})
        summary = ais.summarize_strata(plan['strata'], records)
        evaluator.close(); evaluator = None
        artifacts = []
        for name in ('native-request.json', 'native-ready.json', 'native.sqlite', 'native-progress.json'):
            path = output/'native'/name
            if path.exists(): artifacts.append(binding(path))
        result = {'kind': KIND+'_result', 'status': 'numerically_unresolved_annealed_source_diagnostic',
            'plan': plan_binding, 'configuration': plan['configuration'], 'experiment': plan['experiment'],
            'shapes': plan['shapes'], 'full_context': plan['full_context'], 'archive': plan['archive'],
            'original_trigger_id': plan['original_trigger_id'], 'source_mm': plan['source_mm'],
            'measurement_contract': plan['measurement_contract'], 'path_records': result_bindings,
            'native_artifacts': artifacts, 'summary': summary, 'source_sha256': plan['source_sha256'],
            'scope': plan['scope'], 'native_field_policy': 'reuse-only', 'readout_noise_drawn': False,
            'old_batch_score_native_or_noise_recomputed': False, 'selection_normalization_evaluated': False}
        _save(output/'result.json', result)
        complete = {'kind': KIND+'_completion', 'status': 'completed_saved_ais_diagnostic',
                    'plan': plan_binding, 'result': binding(output/'result.json'), 'path_records': result_bindings}
        _save(output/'COMPLETE.json', complete); return complete
    except BaseException as error:
        with (output/'failures.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'type': type(error).__name__, 'error': str(error),
                'traceback': traceback.format_exc(), 'plan': plan_binding})+'\n')
        raise
    finally:
        if evaluator is not None: evaluator.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__); commands = parser.add_subparsers(dest='command', required=True)
    metadata = commands.add_parser('declare'); metadata.add_argument('--output', type=Path, required=True)
    metadata.add_argument('--configuration', type=Path, required=True)
    execute = commands.add_parser('run'); execute.add_argument('--output', type=Path, required=True)
    native = commands.add_parser('serve-native'); native.add_argument('--plan-ref', required=True)
    native.add_argument('--plan-sha256', required=True)
    args = parser.parse_args()
    if args.command == 'serve-native':
        serve_native({'ref': args.plan_ref, 'sha256': args.plan_sha256}); return
    value = declare(args.output, args.configuration) if args.command == 'declare' else run(args.output)
    print(json.dumps({'kind': value['kind'], 'status': value.get('status', 'declared_not_run'),
                      'plan': binding(args.output/'plan.json')}, allow_nan=False))


if __name__ == '__main__':
    main()

