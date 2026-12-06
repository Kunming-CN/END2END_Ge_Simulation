"""Fresh two-source whole-stratum common-random-number executions.

prepare(root, declaration_path, output) writes metadata/registers only. A request
has kind REQUEST_KIND, study=<existing study-preparation request>, optional
selection_samples_per_stratum, and replicate_ids (default ['A','B']). Optional
reuse_guidance binds each existing same-source multimode experiment/plan; its
sealed M1 and proposal configuration must match and no native-refit stage is
allowed. Existing numerical q construction remains deterministic, not a refit.
The two
source_points are left/right in their declared order. study.seed_base fixes all
role streams before any document is published; sources share them, replicates
and strata do not. No completed science is imported into this new study.

run(root, output, resume=False) uses the existing StudyControl worker and joins
its thread. stop(root, output) requests its existing stage-boundary stop. Actual
sampling stages enter this module's stage command in the existing scientific
environment, authenticate full PCG64 initial states and record constructors,
then call the unchanged StudyControl.execute_stage. Variable-consumption KN and
conditional noise are coupled only as whole batches, never ordinal iid rows.

complete(root, output) binds completed raw batches and invokes the saved paired
contrast reader; it never repeats normalization. Single-case numerical/native
shapes are shared across replicates at each original event/source. Multimode
draws keep one iid mixture N, with every original mode/status retained.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading

import scenario_workflow as W

KIND = 'gegi_paired_source_execution_v1'
REQUEST_KIND = 'gegi_paired_source_study_request_v1'
EXECUTION_KIND = 'gegi_predeclared_paired_source_execution_v1'
RECEIPT_KIND = 'gegi_completed_paired_source_streams_v1'
CONFIG_KIND = 'gegi_paired_source_batch_configuration_v1'
BASE_KIND = 'gegi_shared_stratum_rng_initialization_v1'
CONTRAST_DECLARATION_KIND = 'gegi_paired_source_contrast_v1_declaration'
RNG_REFS = ('tools/gegi_latent_history_proposal.py', 'tools/gegi_multimode_latent_proposal.py',
            'tools/gegi_kn_history_proposal.py', 'tools/gegi_geometry_history_proposal.py',
            'tools/gegi_conditional_adc_context.py')
SCOPE = ('Numerical coupling of complete stratum/batch estimates at two explicitly declared source points. '
         'No physical-event independence, variance reduction guarantee, source accuracy, posterior or coverage is established.')


def _binding(root, path):
    path = Path(path).resolve()
    return {'ref': path.relative_to(root).as_posix(), 'sha256': W.sha(path)}


def _bound(root, item):
    path = W.safe_path(root, item['ref'])
    W.require(W.sha(path) == item['sha256'], 'A paired execution input changed: ' + item['ref'])
    return path


def _save(path, value):
    """Idempotent publication of identical metadata; never overwrite science."""
    path = Path(path)
    if path.exists():
        W.require(W.read(path) == value, 'Preserve the existing paired document: ' + str(path))
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(W.encoded(value)+b'\n'); stream.flush(); os.fsync(stream.fileno())


def _virtual(ref, document):
    # W.write publishes canonical JSON plus exactly one LF.
    from hashlib import sha256
    return {'ref': ref, 'sha256': sha256(W.encoded(document) + b'\n').hexdigest()}


def _sources(root):
    refs = RNG_REFS + ('tools/gegi_paired_source_execution.py', 'tools/gegi_paired_source_contrast.py',
        'tools/gegi_study_preparation.py', 'tools/gegi_study_control.py', 'tools/gegi_study_artifacts.py',
        'tools/gegi_candidate_latent_prepare.py', 'tools/gegi_full_context_selection_mass.py')
    return {ref: _binding(root, W.safe_path(root, ref)) for ref in refs}


def _rng_runtime(root, np):
    """Query the existing stage environment; no random variates are generated."""
    if os.name != 'nt' and sys.platform != 'darwin':
        return {'numpy_version': np.__version__, 'pcg64_zero_state': np.random.PCG64(0).state,
                'runtime': 'current_existing_scientific_python'}
    code = "import json,numpy as n;print(json.dumps({'numpy_version':n.__version__,'pcg64_zero_state':n.random.PCG64(0).state}))"
    result = subprocess.run(W.transport_prefix(root)+['python', '-B', '-c', code], cwd=root,
        capture_output=True, text=True, check=False, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    W.require(result.returncode == 0, 'Read the existing scientific Python RNG identity before preparing: '+result.stderr[-1500:])
    value = json.loads(result.stdout.strip().splitlines()[-1])
    W.require(value['pcg64_zero_state'] == np.random.PCG64(0).state, 'The metadata and actual sampler PCG64 SeedSequence mappings differ.')
    value['runtime'] = 'existing_locked_transport_workflow'
    return value


def prepare(root, declaration_path, output):
    """Fix every stream/configuration before writes; no draws/native/score/noise."""
    import numpy as np
    import gegi_study_preparation as preparation
    from gegi_study_control import study_name
    from local_ui_workflow_jobs import WorkflowController

    root = Path(root).resolve(); output = Path(output).resolve(); declaration_path = Path(declaration_path).resolve()
    W.require(output.is_relative_to(root / '.local') and output != root / '.local', 'Use a new project-local execution directory.')
    request = W.read(declaration_path)
    W.require(request.get('kind') == REQUEST_KIND, 'Use the explicit fresh paired-source request kind.')
    declaration = _binding(root, declaration_path)
    workflow = WorkflowController(root); controller = workflow.gegi_studies()
    workflow._idle()
    sealed = output / 'PREPARED.json'
    if sealed.exists():
        value = W.read(sealed)
        W.require(value['declaration'] == declaration, 'This execution directory belongs to another declaration.')
        for item in value['producer_bindings'].values(): _bound(root, item)
        _bound(root, value['manifest'])
        controller.register(value['study_name'], value['manifest']['ref'])
        return value
    study = deepcopy(request['study']); study_name(study['name']); points = study['source_points']
    W.require(len(points) == 2 and points[0]['source_mm'] != points[1]['source_mm'], 'Declare exactly two distinct source positions; their order is left/right.')
    replicas = request.get('replicate_ids', ['A', 'B'])
    W.require(type(replicas) is list and len(replicas) >= 2 and len(set(replicas)) == len(replicas) and
        all(type(value) is str and value and value.isalnum() for value in replicas), 'Declare at least two distinct alphanumeric whole-batch replicate IDs.')
    selection_n = request.get('selection_samples_per_stratum', study['samples_per_stratum'])
    W.require(type(selection_n) is int and selection_n > 0, 'Declare a positive complete KN stratum N.')
    W.require(study['name'] not in controller.jobs, 'A paired execution requires a fresh study name; existing studies are read-only.')
    blueprint = preparation.plan(root, workflow.gegi_candidates(), study)
    manifest = blueprint['manifest']; study_root = W.safe_path(root, blueprint['manifest_ref']).parent
    manifest['acquisition']['selected_original_trigger_ids'] = deepcopy(study['selected_original_trigger_ids'])
    reused = request.get('reuse_guidance', [])
    if reused:
        expected_pairs = {(case['original_trigger_id'], case['source_id']) for case in manifest['candidate_sources'] if case['status'] == 'prepared'}
        W.require(len(reused) == len(expected_pairs) and {(item['original_trigger_id'], item['source_id']) for item in reused} == expected_pairs,
            'Bind existing guidance for every supported event/source pair without dropping any original case.')
        for item in reused:
            previous = W.read(_bound(root, item['experiment'])); _bound(root, item['plan'])
            point = next(point for point in study['source_points'] if point['id'] == item['source_id'])
            matches = [entry['document'] for entry in blueprint['documents'] if entry['document']['original_trigger_id'] == item['original_trigger_id']
                and entry['document']['source_mm'] == point['source_mm'] and entry['document']['proposal']['kind'] == preparation.MULTIMODE_PROPOSAL_KIND]
            fields = ('original_trigger_id', 'source_mm', 'source_model', 'measured_fit', 'physical_inputs',
                'incident_lines_keV', 'line_masses', 'branches', 'first_interaction_onset_prior', 'azimuth_samples', 'proposal')
            W.require(len(matches) == 1 and all(previous[key] == matches[0][key] for key in fields),
                'Reuse the exact existing multimode M1/physical law/guide configuration; do not substitute a refit or another source.')
        W.require(not any(stage['kind'].startswith('source_native_') for stage in manifest['stages']),
            'Saved multimode guidance must not dispatch another source-native fit.')
    W.require(not study_root.exists(), 'Use a fresh study output root; do not import or replace saved studies.')
    runtime = _rng_runtime(root, np)
    sources = _sources(root); producer = sources['tools/gegi_paired_source_execution.py']
    samplers = {ref: sources[ref] for ref in RNG_REFS + ('tools/gegi_candidate_latent_prepare.py',)}
    documents = {}; stage_streams = {}; pair_records = []
    original_docs = {item['ref']: item['document'] for item in blueprint['documents']}
    old_stages = manifest['stages']; manifest['stages'] = []; manifest['seed_allocation'] = []
    manifest['preparation'].update(replicate_ids=deepcopy(replicas), selection_samples_per_stratum=selection_n,
        coupling='whole_stratum_batch_shared_PCG64_initialization', paired_execution_ref=output.relative_to(root).as_posix())
    seed = study['seed_base']; all_seed_keys = set(); all_state_hashes = set()

    def document(ref, value):
        W.require(ref not in documents or documents[ref] == value, 'A paired document path has two owners.')
        documents[ref] = value
        return _virtual(ref, value)

    def stream(stream_id, role, sequence, source_ref):
        nonlocal all_seed_keys, all_state_hashes
        W.require(all(type(value) is int and 0 <= value < 2**64 for value in sequence), 'The declared role/noise seed range exceeds uint64.')
        key = tuple(sequence); state = np.random.PCG64(sequence[0] if len(sequence) == 1 else sequence).state
        state_hash = W.digest(state)
        W.require(key not in all_seed_keys and state_hash not in all_state_hashes, 'Distinct batch/stratum/role units require distinct underlying PCG64 streams.')
        all_seed_keys.add(key); all_state_hashes.add(state_hash)
        return {'id': stream_id, 'role': role, 'rng': 'numpy.random.PCG64', 'numpy_version': runtime['numpy_version'],
            'domain': 'paired-source/' + stream_id, 'seed_sequence': sequence, 'initial_state': state, 'producer_ref': source_ref}

    for tid in manifest['acquisition']['selected_original_trigger_ids']:
        cases = [case for case in manifest['candidate_sources'] if case['original_trigger_id'] == tid]
        available = all(case['status'] == 'prepared' for case in cases)
        if not available:
            for source_index in range(2):
                prefix = f'candidate-{tid}-source-{source_index}'
                manifest['stages'].extend(deepcopy(stage) for stage in old_stages if stage['key'].startswith(prefix + '-'))
            pair_records.append({'original_trigger_id': tid, 'status': 'unsupported', 'cases': deepcopy(cases)})
            continue
        event_ref = output.relative_to(root).as_posix() + f'/candidate-{tid}'
        experiments = {}; side_paths = {}; shared_shape_stages = []; event_stages = []
        example = original_docs[next(stage['experiment_ref'] for stage in old_stages
            if stage['key'] == f'candidate-{tid}-source-0-guided-prepare')]
        stratum_ids = [f'line-{index}:{branch}' for index in range(len(example['incident_lines_keV'])) for branch in example['branches']]
        s = len(stratum_ids); allocations = {}
        for rep in replicas:
            allocations[rep] = {'guided_seeds': list(range(seed, seed+s)), 'kn_seeds': list(range(seed+s, seed+2*s)),
                'kn_energy_seeds': list(range(seed+2*s, seed+3*s)), 'noise_seed_base': seed+3*s}
            seed += 3*s + s*selection_n
            W.require(seed <= 2**64, 'The declared complete role/noise seed ranges exceed uint64.')
            manifest['seed_allocation'].append({'original_trigger_id': tid, 'replicate_id': rep,
                'shared_source_ids': [point['id'] for point in points], **deepcopy(allocations[rep]),
                'noise_seed_count': s*selection_n, 'draws_per_history': study['draws_per_history']})
        for side, source_index in (('left', 0), ('right', 1)):
            old_key = f'candidate-{tid}-source-{source_index}'
            relevant = [stage for stage in old_stages if stage['key'].startswith(old_key + '-')]
            normal = next(stage for stage in relevant if stage['kind'] == 'normalization')
            pair_ref = normal['output_ref'].rsplit('/', 1)[0]
            side_paths[side] = {'diagnostic_ref': normal['output_ref'], 'replicates': {}}
            for rep in replicas:
                rep_ref = pair_ref + '/replicate-' + rep; rep_key = old_key + '-replicate-' + rep
                allocation = allocations[rep]
                paths = {'guided': rep_ref+'/guided', 'guided_full': rep_ref+'/guided-full',
                    'kn': rep_ref+'/kn', 'kn_full': rep_ref+'/kn-full', 'selection': rep_ref+'/selection'}
                side_paths[side]['replicates'][rep] = paths
                for lane in ('guided', 'kn'):
                    original_ref = next(stage['experiment_ref'] for stage in relevant if stage['key'] == old_key+'-'+lane+'-prepare')
                    experiment = deepcopy(original_docs[original_ref]); experiment['samples_per_stratum'] = study['samples_per_stratum'] if lane == 'guided' else selection_n
                    experiment['seeds'] = allocation['guided_seeds' if lane == 'guided' else 'kn_seeds']
                    if lane == 'kn':
                        experiment['proposal']['component_counts'] = [selection_n]
                        experiment['proposal']['energy_seeds'] = allocation['kn_energy_seeds']
                        experiment['future_selection']['noise_seed_base'] = allocation['noise_seed_base']
                    ref = rep_ref+'/'+lane+'-experiment.json'
                    experiments[(side, rep, lane)] = (ref, experiment)
                for stage in relevant:
                    if stage['kind'] == 'normalization': continue
                    if stage['kind'].startswith('source_native_'):
                        if rep == replicas[0]:
                            value = deepcopy(stage)
                            if value['kind'] == 'source_native_prepare': value['experiment_ref'] = experiments[(side, rep, 'guided')][0]
                            shared_shape_stages.append(value)
                        continue
                    value = deepcopy(stage); value['key'] = value['key'].replace(old_key, rep_key, 1)
                    for field in ('output_ref', 'prefix_ref', 'reference_prefix_ref', 'full_output_ref'):
                        if field in value: value[field] = value[field].replace(pair_ref+'/', rep_ref+'/', 1)
                    if value['kind'] == 'latent_prepare': value['experiment_ref'] = experiments[(side, rep, value['proposal'])][0]
                    value['inputs'].pop('experiment', None)  # Rebound after the execution declaration breaks the hash cycle.
                    if value['kind'] == 'selection': value['noise_seed_base'] = allocation['noise_seed_base']
                    event_stages.append(value)
            normalization = deepcopy(normal)
            normalization['numerator_refs'] = [side_paths[side]['replicates'][rep]['guided_full'] for rep in replicas]
            normalization['selection_refs'] = [side_paths[side]['replicates'][rep]['selection'] for rep in replicas]
            event_stages.append(normalization)
            cases[source_index].update(guided_prefix_ref=side_paths[side]['replicates'][replicas[0]]['guided'],
                kn_prefix_ref=side_paths[side]['replicates'][replicas[0]]['kn'],
                numerator_ref=normalization['numerator_refs'][0], selection_ref=normalization['selection_refs'][0],
                paired_replicates=[{'id': rep, **side_paths[side]['replicates'][rep]} for rep in replicas])
        execution = {'kind': EXECUTION_KIND, 'status': 'declared_before_sampling', 'original_trigger_id': tid,
            'producer': producer, 'sampler_producers': samplers, 'groups': [], 'scope': SCOPE}
        for ordinal, sid in enumerate(stratum_ids):
            group = {'id': f'candidate-{tid}-stratum-{ordinal}', 'stratum_id': sid, 'unit_kind': 'whole_stratum_batch', 'replicates': []}
            for rep in replicas:
                allocation = allocations[rep]; unit_ref = event_ref+f'/stratum-{ordinal}/replicate-{rep}'
                guided_ref = 'tools/gegi_multimode_latent_proposal.py' if example['proposal']['kind'] == 'gegi_multimode_latent_proposal_v1' else 'tools/gegi_latent_history_proposal.py'
                streams = [stream('guided', 'guided_continuous_and_atom', [allocation['guided_seeds'][ordinal]], guided_ref),
                    stream('kn-geometry', 'kn_geometry', [allocation['kn_seeds'][ordinal]], 'tools/gegi_geometry_history_proposal.py'),
                    stream('kn-energy', 'kn_energy', [allocation['kn_energy_seeds'][ordinal]], 'tools/gegi_kn_history_proposal.py')]
                for draw in range(selection_n):
                    for contact in range(34):
                        streams.append(stream(f'noise-{draw}-contact-{contact+1}', 'conditional_noise',
                            [allocation['noise_seed_base']+ordinal*selection_n+draw, contact+1], 'tools/gegi_conditional_adc_context.py'))
                base = {'kind': BASE_KIND, 'scope': 'one_complete_stratum_batch', 'streams': streams}
                base_binding = document(unit_ref+'/shared-base.json', base)
                configuration = {'kind': CONFIG_KIND, 'experiments': {}}
                members = {}
                for side in ('left', 'right'):
                    paths = side_paths[side]['replicates'][rep]
                    for lane, coordinate in (('guided', side+'_numerator'), ('kn', side+'_selection')):
                        ref, experiment = experiments[(side, rep, lane)]
                        configuration['experiments'][coordinate] = deepcopy(experiment)
                        used = ['guided'] if lane == 'guided' else ['kn-geometry', 'kn-energy']+[row['id'] for row in streams[3:]]
                        sampler_refs = ['tools/gegi_candidate_latent_prepare.py', guided_ref] if lane == 'guided' else [
                            'tools/gegi_kn_history_proposal.py', 'tools/gegi_geometry_history_proposal.py', 'tools/gegi_conditional_adc_context.py']
                        members[coordinate] = {'experiment_ref': ref, 'plan_ref': paths[lane]+'/plan.json',
                            'score_ref': paths['guided_full']+'/score.json' if lane == 'guided' else paths['selection']+'/selection-mass.json',
                            'sampler_refs': sampler_refs, 'stream_ids': used}
                        old_key = f'candidate-{tid}-source-{0 if side=="left" else 1}-replicate-{rep}'
                        stage_key = old_key+'-'+lane+'-prepare'
                        ids = ['guided'] if lane == 'guided' else ['kn-geometry', 'kn-energy']
                        stage_streams.setdefault(stage_key, []).append({'shared_base': base_binding, 'stream_ids': ids})
                        if lane == 'kn':
                            stage_streams.setdefault(old_key+'-selection', []).append({'shared_base': base_binding,
                                'stream_ids': [row['id'] for row in streams[3:]]})
                group['replicates'].append({'id': rep, 'configuration': document(unit_ref+'/configuration.json', configuration),
                    'shared_base': base_binding, 'members': members})
            execution['groups'].append(group)
        execution_ref = event_ref+'/execution.json'; execution_binding = document(execution_ref, execution)
        for (side, rep, lane), (ref, experiment) in experiments.items():
            actual = deepcopy(experiment); actual['paired_source_execution'] = execution_binding
            document(ref, actual)
        manifest['stages'].extend(shared_shape_stages + event_stages)
        pair_records.append({'original_trigger_id': tid, 'status': 'prepared', 'execution': execution_binding,
            'sides': {side: {'source_id': points[index]['id'], 'source_mm': deepcopy(points[index]['source_mm']),
                **side_paths[side]} for side, index in (('left', 0), ('right', 1))}})
    for stage in manifest['stages']:
        if stage['kind'] == 'latent_prepare':
            stage['inputs']['experiment'] = _virtual(stage['experiment_ref'], documents[stage['experiment_ref']])
    comparison = deepcopy(next(stage for stage in old_stages if stage['kind'] == 'comparison'))
    manifest['stages'].append(comparison)
    manifest_binding = document(blueprint['manifest_ref'], manifest)
    value = {'kind': KIND+'_preparation', 'status': 'prepared_not_run', 'declaration': declaration,
        'manifest': manifest_binding, 'study_name': study['name'], 'selected_original_trigger_ids': manifest['acquisition']['selected_original_trigger_ids'],
        'source_points': deepcopy(points), 'producer_bindings': sources, 'stage_streams': stage_streams,
        'events': pair_records, 'replicate_ids': replicas, 'rng_runtime': runtime,
        'context': deepcopy(request.get('context')), 'reused_guidance': deepcopy(reused), 'scope': SCOPE,
        'new_histories': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'new_normalizations': 0}
    # All metadata and allocations above are complete before the first write.
    workflow._idle()
    for ref, document_value in documents.items(): _save(W.safe_path(root, ref), document_value)
    _save(output/'declaration.json', request)
    _save(sealed, value)
    workflow._idle()
    controller.register(study['name'], manifest_binding['ref'])
    return value


def _prepared(root, output):
    root = Path(root).resolve(); output = Path(output).resolve(); path = output/'PREPARED.json'
    value = W.read(path)
    W.require(value['kind'] == KIND+'_preparation', 'Use a saved paired preparation.')
    _bound(root, value['declaration']); _bound(root, value['manifest'])
    for item in value['producer_bindings'].values(): _bound(root, item)
    return root, output, path, value


def execute_stage(root, preparation_ref, manifest_path, manifest_sha256, stage_key):
    """Actual sampler-process entry; authenticate constructors, then original stage."""
    root = Path(root).resolve(); preparation_path = W.safe_path(root, preparation_ref)
    root, output, _, prepared = _prepared(root, preparation_path.parent)
    W.require(_binding(root, manifest_path) == prepared['manifest'] and manifest_sha256 == prepared['manifest']['sha256'], 'Run the exact predeclared paired manifest.')
    from gegi_study_control import execute_stage as original_stage
    specs = prepared['stage_streams'].get(stage_key)
    if specs is None: return original_stage(manifest_path, manifest_sha256, stage_key)
    import numpy as np
    bases = []; expected = {}; initialized = {}; calls = {}
    original = np.random.PCG64
    for spec in specs:
        base = W.read(_bound(root, spec['shared_base'])); bases.append(spec['shared_base'])
        for stream in base['streams']:
            if stream['id'] not in spec['stream_ids']: continue
            sequence = stream['seed_sequence']; key = tuple(sequence)
            state = original(sequence[0] if len(sequence) == 1 else sequence).state
            W.require(np.__version__ == stream['numpy_version'] and state == stream['initial_state'],
                'The actual scientific NumPy/PCG64 initialization differs from the declared complete state.')
            W.require(key not in expected, 'One stage cannot silently reuse a stream in two independent strata.')
            expected[key] = stream; initialized[str(sequence)] = W.digest(state)
    audit_path = output/'executed-streams'/(stage_key+'.json')
    if audit_path.exists():
        audit = W.read(audit_path)
        W.require(audit['manifest'] == prepared['manifest'] and audit['initialized_state_sha256'] == initialized,
            'Preserve the actual completed sampler initialization evidence.')
        return original_stage(manifest_path, manifest_sha256, stage_key)
    config = W.read(_bound(root, prepared['manifest']))
    stage = next(item for item in config['stages'] if item['key'] == stage_key)
    started_path = audit_path.with_name(stage_key+'-started.json')
    started = {'kind': KIND+'_started_stage_streams', 'manifest': prepared['manifest'], 'stage_key': stage_key,
        'shared_bases': bases, 'initialized_state_sha256': initialized, 'numpy_version': np.__version__,
        'producer': prepared['producer_bindings']['tools/gegi_paired_source_execution.py']}
    W.require(started_path.exists() or not W.safe_path(root, stage['output_ref']).exists(),
        'A completed sampler without pre-execution CRN evidence cannot be retrofitted into a paired run.')
    _save(started_path, started)
    restored = []
    if stage['kind'] == 'selection':
        for relative in ('selection-progress.json', 'selection-plan.json'):
            checkpoint = W.safe_path(root, stage['output_ref']).parent/relative
            if checkpoint.exists():
                restored.append({'source_ref': checkpoint.relative_to(root).as_posix(),
                    'source_sha256_at_stage_entry': W.sha(checkpoint), 'document_at_stage_entry': W.read(checkpoint)})
    def tracked(seed=None):
        sequence = [int(seed)] if isinstance(seed, (int, np.integer)) else [int(value) for value in seed]
        key = tuple(sequence)
        W.require(key in expected, 'A sampler requested an undeclared PCG64 initial stream: ' + str(sequence))
        bit_generator = original(seed)
        W.require(bit_generator.state == expected[key]['initial_state'], 'Actual constructor state differs from its complete declared base.')
        calls[str(sequence)] = calls.get(str(sequence), 0)+1
        W.require(calls[str(sequence)] == 1, 'A stage restarted a declared random stream inside its batch.')
        return bit_generator
    np.random.PCG64 = tracked
    try:
        result = original_stage(manifest_path, manifest_sha256, stage_key)
    finally:
        np.random.PCG64 = original
    audit = {'kind': KIND+'_executed_stage_streams', 'status': 'completed', 'manifest': prepared['manifest'],
        'stage_key': stage_key, 'shared_bases': bases, 'numpy_version': np.__version__,
        'initialized_state_sha256': initialized, 'actual_constructor_calls': calls,
        'unused_initialized_streams': sorted(set(initialized)-set(calls)),
        'pre_execution_initialization': _binding(root, started_path), 'restored_checkpoint_metadata': restored,
        'producer': prepared['producer_bindings']['tools/gegi_paired_source_execution.py'],
        'scope': 'All potential streams are initialized without drawing; physical-zero/unknown rows and restored checkpoints may leave streams unconsumed in this invocation. Actual constructor calls in this invocation are captured in the unchanged sampler process. Consumption/rejection is inside the whole-batch unit.'}
    _save(audit_path, audit)
    return result


def complete(root, output):
    """Bind executed batches and read paired contrasts; do not renormalize."""
    import gegi_paired_source_contrast as contrast
    root, output, path, prepared = _prepared(root, output)
    if (output/'COMPLETE.json').exists(): return W.read(output/'COMPLETE.json')
    events = []; manifest = W.read(_bound(root, prepared['manifest']))
    for event in prepared['events']:
        tid = event['original_trigger_id']
        if event['status'] == 'unsupported':
            events.append(deepcopy(event)); continue
        execution = W.read(_bound(root, event['execution']))
        receipt = {'kind': RECEIPT_KIND, 'status': 'completed_paired_stratum_batches', 'execution': event['execution'],
            'producer': execution['producer'], 'groups': [], 'executed_stage_evidence': []}
        audits = {}
        for stage in manifest['stages']:
            if stage['key'].startswith(f'candidate-{tid}-') and stage['key'] in prepared['stage_streams']:
                audit_path = output/'executed-streams'/(stage['key']+'.json'); audit = W.read(audit_path)
                W.require(audit['status'] == 'completed' and audit['manifest'] == prepared['manifest'], 'A paired sampler stage lacks actual execution evidence.')
                audits[stage['key']] = audit; receipt['executed_stage_evidence'].append(_binding(root, audit_path))
        for group in execution['groups']:
            group_result = {'id': group['id'], 'replicates': []}
            for unit in group['replicates']:
                base = W.read(_bound(root, unit['shared_base'])); state_hashes = {item['id']: W.digest(item['initial_state']) for item in base['streams']}
                member_results = {}
                for coordinate, member in unit['members'].items():
                    plan_path = W.safe_path(root, member['plan_ref']); plan = W.read(plan_path)
                    experiment_path = W.safe_path(root, member['experiment_ref']); experiment = W.read(experiment_path)
                    stratum = next(row for row in plan['strata'] if row['stratum_id'] == group['stratum_id'])
                    stream_by_id = {item['id']: item for item in base['streams']}
                    scalar_id = 'guided' if coordinate.endswith('numerator') else 'kn-geometry'
                    W.require(stratum['seed'] == stream_by_id[scalar_id]['seed_sequence'][0] and
                        stratum['numpy_version'] == stream_by_id[scalar_id]['numpy_version'] and
                        plan['experiment'] == _binding(root, experiment_path) and experiment['paired_source_execution'] == event['execution'],
                        'Actual batch seed/runtime/experiment must match its declared shared base.')
                    if coordinate.endswith('selection'):
                        W.require(stratum['energy_seed'] == stream_by_id['kn-energy']['seed_sequence'][0], 'Keep the actual conditional-energy RNG initialization.')
                        score = W.read(W.safe_path(root, member['score_ref']))
                        for history, row in zip(plan['histories'], score['rows'], strict=True):
                            W.require(row['noise_seed'] == experiment['future_selection']['noise_seed_base']+history['ordinal'],
                                'Keep the exact whole-batch ordinal/contact conditional-noise streams.')
                    member_results[coordinate] = {role: _binding(root, W.safe_path(root, member[role+'_ref'])) for role in ('plan', 'score', 'experiment')}
                    member_results[coordinate].update(executed_shared_base=unit['shared_base'],
                        stream_initial_state_sha256={key: state_hashes[key] for key in member['stream_ids']})
                group_result['replicates'].append({'id': unit['id'], 'executed_shared_base': unit['shared_base'], 'members': member_results})
            receipt['groups'].append(group_result)
        event_dir = output/f'candidate-{tid}'
        _save(event_dir/'receipt.json', receipt)
        declaration = {'kind': CONTRAST_DECLARATION_KIND, 'original_trigger_id': tid,
            'paired_execution': event['execution'], 'paired_receipt': _binding(root, event_dir/'receipt.json')}
        for side in ('left', 'right'):
            spec = event['sides'][side]
            declaration[side] = {key: deepcopy(spec[key]) for key in ('source_id', 'source_mm')}
            declaration[side]['diagnostic'] = _binding(root, W.safe_path(root, spec['diagnostic_ref']))
        _save(event_dir/'contrast-declaration.json', declaration)
        result = contrast.summarize(root, declaration); result['declaration'] = _binding(root, event_dir/'contrast-declaration.json')
        _save(event_dir/'contrast.json', result)
        events.append({'original_trigger_id': tid, 'status': result['status'], 'receipt': _binding(root, event_dir/'receipt.json'),
            'contrast': _binding(root, event_dir/'contrast.json'), 'numerical_error': result['numerical_error']})
    group_declaration = {'kind': contrast.GROUP_DECLARATION_KIND,
        'selected_original_trigger_ids': deepcopy(prepared['selected_original_trigger_ids']),
        'source_points': deepcopy(prepared['source_points']),
        'events': [{'original_trigger_id': event['original_trigger_id'], 'contrast': event['contrast']}
            if 'contrast' in event else {'original_trigger_id': event['original_trigger_id'],
                'status': 'unsupported', 'reason': '; '.join(case.get('unsupported_reason', 'No complete guidance for this original ID.')
                    for case in event.get('cases', [])) or 'No complete guidance for this original ID.'}
            for event in events]}
    _save(output/'group-declaration.json', group_declaration)
    group_result = contrast.summarize_group(root, group_declaration)
    group_result['declaration'] = _binding(root, output/'group-declaration.json')
    _save(output/'group-result.json', group_result)
    value = {'kind': KIND+'_completion', 'status': 'completed_saved_paired_diagnostics', 'preparation': _binding(root, path),
        'manifest': prepared['manifest'], 'selected_original_trigger_ids': prepared['selected_original_trigger_ids'],
        'events': events, 'group_declaration': _binding(root, output/'group-declaration.json'),
        'group_result': _binding(root, output/'group-result.json'), 'context': deepcopy(prepared.get('context')),
        'scope': SCOPE, 'new_normalizations': 0}
    _save(output/'COMPLETE.json', value)
    return value


def stop(root, output):
    root, output, path, prepared = _prepared(root, output)
    value = {'kind': KIND+'_stop', 'preparation': _binding(root, path), 'study_name': prepared['study_name']}
    _save(output/'STOP.json', value)
    return value


class _StageStop:
    def __init__(self, event, path, expected): self.event, self.path, self.expected = event, path, expected
    def set(self): self.event.set()
    def is_set(self):
        if self.path.exists():
            W.require(W.read(self.path) == self.expected, 'A foreign stop marker cannot control this paired study.')
            self.event.set()
        return self.event.is_set()


def run(root, output, *, resume=False):
    """Existing sequential platform stage dispatch, durable stop and thread join."""
    from local_ui_workflow_jobs import WorkflowController
    root, output, path, prepared = _prepared(root, output); name = prepared['study_name']
    stop_path = output/'STOP.json'; expected = {'kind': KIND+'_stop', 'preparation': _binding(root, path), 'study_name': name}
    if stop_path.exists():
        W.require(W.read(stop_path) == expected, 'Resume only the same declared paired execution.')
        if resume: stop_path.unlink()
        else: return {'kind': KIND+'_state', 'status': 'stopped_before_launch', 'study_name': name}
    workflow = WorkflowController(root); controller = workflow.gegi_studies()
    job = controller._job(name)
    W.require({'ref': job['manifest_ref'], 'sha256': job['manifest_sha256']} == prepared['manifest'], 'Run only the exact registered fresh manifest.')
    original_work = controller._work; original_arguments = controller._stage_arguments
    def work(job, event, reservation):
        wrapped = _StageStop(event, stop_path, expected)
        with workflow._lock: controller._stops[name] = wrapped
        original_work(job, wrapped, reservation)
    def arguments(job, stage):
        argv = original_arguments(job, stage)
        # Keep the existing Windows/WSL environment, working directory and flags.
        index = next(index for index, value in enumerate(argv) if Path(value).name == 'gegi_study_control.py')
        argv[index] = str(root/'tools'/Path(__file__).name) if Path(argv[index]).is_absolute() else '../tools/'+Path(__file__).name
        return argv + ['--preparation-ref', path.relative_to(root).as_posix()]
    controller._work = work; controller._stage_arguments = arguments
    def interrupted(*_):
        stop(root, output)
        if name in controller._stops: controller.stop(name)
    signal.signal(signal.SIGINT, interrupted)
    if hasattr(signal, 'SIGTERM'): signal.signal(signal.SIGTERM, interrupted)
    before = set(threading.enumerate())
    controller.resume(name) if resume else controller.start(name)
    threads = [item for item in threading.enumerate() if item not in before and item.name == 'gegi-study-'+name]
    W.require(len(threads) <= 1, 'One paired study has one owned execution thread.')
    for thread in threads: thread.join()
    state = controller.state(name)
    value = {'kind': KIND+'_state', 'status': state['status'], 'study_name': name, 'manifest': prepared['manifest'],
        'current_stage': state.get('current_stage'), 'error': state.get('error'),
        'state_ref': '.local/local-control-v1/gegi-study-jobs.json',
        'worker_log_ref': '.local/gegi-source-studies/'+name+'/worker.log', 'waited_for_owned_thread': bool(threads)}
    W.write(output/'state.json', value)
    terminal = all(stage['status'] in ('completed', 'unsupported') for stage in state.get('stages', []))
    if terminal and state['status'] not in ('failed', 'invalid', 'running', 'stop_requested'): value['completion'] = complete(root, output)
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('prepare', 'run', 'resume', 'stop', 'complete', 'status'):
        command = sub.add_parser(name); command.add_argument('output', type=Path)
        if name == 'prepare': command.add_argument('--declaration', type=Path, required=True)
    command = sub.add_parser('stage')
    command.add_argument('--manifest', type=Path, required=True); command.add_argument('--manifest-sha256', required=True)
    command.add_argument('--stage-key', required=True); command.add_argument('--preparation-ref', required=True)
    args = parser.parse_args(); root = Path(__file__).resolve().parents[1]
    if args.operation == 'stage':
        result = execute_stage(root, args.preparation_ref, args.manifest, args.manifest_sha256, args.stage_key)
    elif args.operation == 'prepare': result = prepare(root, args.declaration, args.output)
    elif args.operation in ('run', 'resume'): result = run(root, args.output, resume=args.operation == 'resume')
    elif args.operation == 'stop': result = stop(root, args.output)
    elif args.operation == 'complete': result = complete(root, args.output)
    else:
        from local_ui_workflow_jobs import WorkflowController
        _, _, _, prepared = _prepared(root, args.output)
        state = WorkflowController(root).gegi_studies().state(prepared['study_name'])
        result = {'kind': KIND+'_state', 'status': state['status'], 'error': state.get('error'), 'current_stage': state.get('current_stage')}
    print(json.dumps({'kind': result.get('kind'), 'status': result.get('status'),
        'manifest': result.get('manifest'), 'error': result.get('error')}, allow_nan=False), flush=True)


if __name__ == '__main__': main()
