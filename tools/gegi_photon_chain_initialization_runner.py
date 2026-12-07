"""Explicit saved-ADC, finite-site center initialization with hypothesis checkpoints.

Only run fits mathematical center templates. The original full ADC context is
bound separately from the existing 34 x 29 center-template projection. No native
worker, physical photon chain, source choice, compatibility or likelihood is run.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import platform
import signal
import threading
import time

import numpy as np

import scenario_workflow as W

KIND = 'gegi_declared_measured_photon_chain_initialization_v1'
DECLARATION_KIND = KIND+'_declaration'
SCOPE = ('Measured center-template initialization only. Explicit site counts and every legal '
         'measured topology are retained without source, photon-order or truth selection. '
         'Center XY, independent fitted energies and common relative onset are starting '
         'parameters, not a physical photon chain, exact native fit, reconstructed position, '
         'event recovery, compatibility assessment or uncertainty estimate.')


def binding(root, path):
    return {'ref':path.relative_to(root).as_posix(), 'sha256':W.sha(path)}


def bound(root, item):
    path = W.safe_path(root, item['ref'])
    W.require(path.is_file() and W.sha(path)==item['sha256'],
              'A declared initialization input changed: '+item['ref'])
    return path


def save(path, document):
    body = W.encoded(document)+b'\n'
    if path.exists():
        W.require(path.read_bytes()==body, 'Preserve the different saved initialization: '+str(path))
    else:
        W.write(path, document, fresh=True)


def _modules():
    import gegi_photon_chain_initialization as engine
    import gegi_candidate_blind_fit as candidate
    import gegi_joint_calibration as calibration
    return engine, candidate, calibration


def _runtime():
    import scipy
    return {'python':platform.python_version(), 'numpy':np.__version__, 'scipy':scipy.__version__}


def _sources(root):
    names = ('gegi_photon_chain_initialization_runner.py', 'gegi_photon_chain_initialization.py',
             'gegi_center_native_seed.py', 'gegi_candidate_blind_fit.py',
             'gegi_joint_calibration.py', 'gegi_candidate_imaging.py',
             'gegi_candidate_shared_topology.py', 'gegi_adc_topology.py', 'gegi_dual_source.py', 'gegi_blind_position.py',
             'gegi_joint_two_site.py', 'gegi_candidate_storage.py', 'gegi_event_store.py', 'gegi_exposure_stream.py',
             'gegi_calibration_admission.py', 'gegi_source_library.py',
             'gegi_digital_readout.py', 'gegi_pulse_stream.py', 'scenario_workflow.py')
    return {'tools/'+name:W.sha(root/'tools'/name) for name in names}


def _paths(root, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    W.require(root==W.ROOT and output.is_relative_to(root/'.local') and output!=root/'.local',
              'Use a separate initialization output in this existing project local directory.')
    return root, output


def _plan(root, output):
    root, output = _paths(root, output)
    path = output/'plan.json'; plan = W.read(path)
    W.require(plan.get('kind')==KIND+'_plan', 'Use a declared finite-site initialization plan.')
    return root, output, plan, binding(root, path)


def _checked(root, output):
    root, output, plan, item = _plan(root, output)
    for entry in plan['input_bindings']:
        bound(root, entry)
    for ref, digest in plan['source_sha256'].items():
        bound(root, {'ref':ref, 'sha256':digest})
    for event in plan['events']:
        document = W.read(bound(root, event['observation']))
        W.require(document['original_trigger_id']==event['original_trigger_id'],
                  'The saved observation belongs to another original trigger.')
        bound(root, document['arrays'])
    W.require(_runtime()==plan['runtime'], 'Keep the declared mathematical initialization runtime.')
    return root, output, plan, item


def _observation(root, output, candidate, run_directory, archive, tid, manifest):
    observed, fitting_volts, provenance = candidate.observation(run_directory, tid, manifest)
    record = candidate.storage.load_candidate(archive, tid)
    context = record['context']; codes = np.asarray(context['adc_codes'])
    absolute = (np.arange(context['first_sample_index'], context['stop_sample_index'])*
                context['sample_period_ns']+context['adc_phase_ns'])
    relative = absolute-record['trigger_time_ns']
    fit_times = candidate.joint.SAMPLE_NS.copy()
    W.require(codes.dtype==np.dtype('<i2') and codes.shape==(34, len(absolute)) and
              context['contact_ids']==list(candidate.joint.digital.CONTACT_IDS),
              'Preserve every original all34 ADC code and the acquisition sampling clock.')
    fit_columns = [int(np.searchsorted(relative, value)) for value in fit_times]
    if fitting_volts is not None:
        W.require(all(0<=column<len(relative) for column in fit_columns) and
                  np.array_equal(relative[fit_columns], fit_times) and
                  np.array_equal(fitting_volts, codes[:, fit_columns]*context['volts_per_code']),
                  'The center-template projection must be exact original ADC columns, without gain or padding.')
    else:
        fit_columns = None
    directory = output/'observations'/('trigger-'+str(tid)); directory.mkdir(parents=True, exist_ok=True)
    arrays = {'full_adc_codes':codes, 'absolute_sample_times_ns':absolute,
              'sample_times_from_trigger_ns':relative, 'fitting_sample_times_from_trigger_ns':fit_times}
    if fitting_volts is not None:
        arrays['fitting_volts'] = fitting_volts
    arrays_path = directory/'arrays.npz'
    with arrays_path.open('xb') as stream:
        np.savez_compressed(stream, **arrays)
    document = {'kind':KIND+'_observation', 'original_trigger_id':tid,
        'observation':observed, 'provenance':provenance, 'arrays':binding(root, arrays_path),
        'full_context_identity':{'archive_adc_sha256':observed['archive_adc_sha256'],
            'archive_record_sha256':observed['archive_record_sha256'],
            'trigger_time_ns':record['trigger_time_ns'], 'full_shape':list(codes.shape),
            'context_covariates':deepcopy({key:value for key,value in context.items() if key!='adc_codes'}),
            'absolute_sample_times_ns_sha256':candidate.storage._digest(np.asarray(absolute, dtype='<f8').tobytes()),
            'sample_times_from_trigger_ns_sha256':candidate.storage._digest(np.asarray(relative, dtype='<f8').tobytes())},
        'center_projection':{'status':'available_original_projection' if fitting_volts is not None else observed['status'],
            'full_shape':[34, len(fit_times)], 'original_context_columns':fit_columns,
            'sample_times_from_trigger_ns':fit_times.tolist(),
            'role':'Existing center-template initialization projection only; the separately bound full ADC is not cropped.'}}
    save(directory/'observation.json', document)
    return {'original_trigger_id':tid, 'status':observed['status'],
            'observation':binding(root, directory/'observation.json')}


def prepare(root, declaration_path, output):
    """Bind the completed acquisition, center calibration and original ADC only."""
    root, output = _paths(root, output); declaration_path = Path(declaration_path).resolve()
    W.require(declaration_path.is_relative_to(root), 'Keep the explicit declaration in this project.')
    declared = binding(root, declaration_path); decl = W.read(declaration_path)
    if (output/'plan.json').exists():
        _, _, plan, item = _checked(root, output)
        W.require(plan['declaration']==declared, 'Preserve a different saved initialization plan.')
        return {'kind':KIND, 'status':'prepared_metadata_only', 'plan':item, 'reused_saved_plan':True}
    W.require(not output.exists() or not any(output.iterdir()),
              'Preserve partial initialization metadata; use a new explicitly declared output root.')
    ids, counts = decl['selected_original_trigger_ids'], decl['site_counts']
    W.require(decl.get('kind')==DECLARATION_KIND and type(ids) is list and ids and
              len(set(ids))==len(ids) and all(type(value) is int and value>0 for value in ids) and
              type(counts) is list and counts and len(set(counts))==len(counts) and
              all(type(value) is int and value>=2 for value in counts),
              'Declare the complete ordered original-ID list and distinct explicit site counts N>=2.')
    engine, candidate, calibration = _modules(); config = engine.checked_config(decl['config'])
    W.require(set(decl['config'])==set(config),
              'Declare every center-fit setting explicitly; keep the complete resolved configuration in the plan.')
    acquisition = bound(root, decl['candidate_acquisition']); archive = bound(root, decl['candidate_archive'])
    center = bound(root, decl['center_calibration'])
    W.require(acquisition.name=='candidate-acquisition.json' and
              archive==acquisition.parent/candidate.storage.ARCHIVE_NAME,
              'Bind the acquisition report and its original candidate archive, without a replacement ADC source.')
    manifest, _, content_sha, archive_sha = calibration.load(center)
    sources = _sources(root); output.mkdir(parents=True, exist_ok=True)
    events = [_observation(root, output, candidate, acquisition.parent, archive, tid, manifest) for tid in ids]
    inputs = [declared]+[deepcopy(decl[key]) for key in
                        ('candidate_acquisition', 'candidate_archive', 'center_calibration')]
    for item in inputs:
        bound(root, item)
    W.require(sources==_sources(root), 'Initialization producers changed while preparing original ADC metadata.')
    plan = {'kind':KIND+'_plan', 'declaration':declared, 'configuration':deepcopy(decl),
        'selected_original_trigger_ids':deepcopy(ids), 'site_counts':deepcopy(counts), 'config':config,
        'candidate_acquisition':deepcopy(decl['candidate_acquisition']),
        'candidate_archive':deepcopy(decl['candidate_archive']),
        'center_calibration':deepcopy(decl['center_calibration']),
        'center_calibration_identity':{'content_sha256':content_sha, 'archive_sha256':archive_sha,
            'identity':deepcopy(manifest['identity']), 'native_response_identity':deepcopy(manifest.get('native_response_identity')),
            'channels':deepcopy(manifest['channels']), 'axes':deepcopy(manifest['axes'])},
        'events':events, 'input_bindings':inputs, 'source_sha256':sources, 'runtime':_runtime(),
        'clock_contract':{'external_origin':'original_trigger', 'fit_time_unit':'ns',
            'common_onset':'A shared template shift relative to the original trigger, used only as an initial value.',
            'internal_flight_times_applied':False, 'source_to_first_flight_applied':False,
            'photon_chain_energy_constraint_applied':False,
            'absolute_onset_rule':'Only a later declared physical model may add trigger_time_ns once.'},
        'units':{'positions':'mm', 'energies':'keV', 'adc':'V', 'template':'V/keV', 'time':'ns'},
        'direct_grid_used':False, 'native_started':False, 'scope':SCOPE}
    save(output/'plan.json', plan)
    return {'kind':KIND, 'status':'prepared_metadata_only', 'plan':binding(root, output/'plan.json'),
            'selected_original_trigger_ids':deepcopy(ids), 'site_counts':deepcopy(counts),
            'new_center_fits':0, 'new_native':0, 'new_noise':0, 'new_scores':0}


def request_stop(root, output):
    root, output, _, item = _plan(root, output)
    save(output/'STOP.json', {'kind':KIND+'_stop', 'plan':item})
    return {'kind':KIND, 'status':'stop_requested', 'plan':item}


def read_hypothesis(root, item):
    """Read one completed saved start and its true ADC bindings, without fitting.

    Original producer/runtime identities remain provenance. They are not compared
    with current code: this reads an immutable mathematical outcome, rather than
    resuming its old producer or choosing any alternative/order/source.
    """
    root = Path(root).resolve()
    W.require(root==W.ROOT, 'Read the saved initialization in this existing project.')
    saved = W.read(bound(root, item))
    W.require(saved.get('kind')==KIND+'_hypothesis' and saved.get('status')=='completed_center_hypothesis',
              'Select an immutable completed center-hypothesis result, including its unknown optimizer outcomes.')
    plan = W.read(bound(root, saved['plan']))
    tid, count = saved['original_trigger_id'], saved['site_count']
    W.require(plan.get('kind')==KIND+'_plan' and tid in plan['selected_original_trigger_ids'] and
              count in plan['site_counts'] and saved['hypothesis']['site_count']==count and
              saved['initialization']['hypothesis']==saved['hypothesis'],
              'The saved hypothesis must retain its original ID, declared site count and exact measured topology.')
    matches = [event for event in plan['events'] if event['original_trigger_id']==tid]
    W.require(len(matches)==1 and matches[0]['observation']==saved['observation'],
              'Use this plan\'s exact original observation for the selected hypothesis.')
    observation = W.read(bound(root, saved['observation']))
    W.require(observation.get('kind')==KIND+'_observation' and observation['original_trigger_id']==tid and
              observation['observation']['original_trigger_id']==tid and saved['clock_contract']==plan['clock_contract'],
              'The saved center start and complete ADC clock must refer to the same original trigger.')
    files = {}
    for entry in [item, saved['plan'], saved['observation'], observation['arrays']]+plan['input_bindings']:
        bound(root, entry)
        W.require(entry['ref'] not in files or files[entry['ref']]==entry,
                  'Conflicting exact initialization bindings refer to one path.')
        files[entry['ref']] = deepcopy(entry)
    return saved, observation, plan, list(files.values())


def _completion(root, path, plan):
    document = W.read(path)
    W.require(document['plan']==plan, 'The saved initialization completion belongs to another plan.')
    result = W.read(bound(root, document['result']))
    for event in result['events']:
        for group in event['groups']:
            saved = W.read(bound(root, group['result']))
            for hypothesis in saved['hypotheses']:
                bound(root, hypothesis['result'])
    return document


def run(root, output, *, resume=False, stop=None):
    """Run only missing mathematical hypotheses, stopping at saved boundaries."""
    root, output, plan, plan_binding = _checked(root, output)
    if (output/'COMPLETE.json').exists():
        return _completion(root, output/'COMPLETE.json', plan_binding)
    marker = output/'STOP.json'
    if marker.exists():
        W.require(W.read(marker)['plan']==plan_binding, 'The stop marker belongs to another initialization plan.')
        if resume:
            marker.unlink()
        else:
            return {'kind':KIND, 'status':'stopped_before_run', 'plan':plan_binding}
    engine, _, calibration = _modules()
    manifest, templates, content_sha, archive_sha = calibration.load(bound(root, plan['center_calibration']))
    W.require(content_sha==plan['center_calibration_identity']['content_sha256'] and
              archive_sha==plan['center_calibration_identity']['archive_sha256'],
              'Keep the exact declared center-template samples and model identity.')
    completed = reused = new_fits = 0; began = time.perf_counter(); events = []
    def stopped():
        if marker.exists():
            W.require(W.read(marker)['plan']==plan_binding, 'The stop marker belongs to another plan.')
            return True
        return stop is not None and stop()
    def progress(status, active=None):
        document = {'kind':KIND+'_progress', 'status':status, 'plan':plan_binding,
            'completed_hypotheses':completed, 'reused_hypotheses_this_call':reused,
            'new_hypothesis_fits_this_call':new_fits, 'active':active,
            'selected_original_trigger_ids':plan['selected_original_trigger_ids'],
            'elapsed_seconds_this_call':time.perf_counter()-began}
        W.write(output/'progress.json', document)
        return document
    for event in plan['events']:
        tid = event['original_trigger_id']; observation = W.read(bound(root, event['observation']))
        observed = observation['observation']; groups = []
        with np.load(bound(root, observation['arrays']), allow_pickle=False) as arrays:
            volts = arrays['fitting_volts'].copy() if 'fitting_volts' in arrays else None
        for count in plan['site_counts']:
            directory = output/('trigger-'+str(tid))/('sites-'+str(count)); group_path = directory/'result.json'
            if group_path.exists():
                group = W.read(group_path)
                W.require(group['plan']==plan_binding and group['observation']==event['observation'] and
                          group['site_count']==count, 'The saved topology group belongs to another input.')
                for hypothesis in group['hypotheses']:
                    bound(root, hypothesis['result'])
                completed += len(group['hypotheses']); reused += len(group['hypotheses'])
            else:
                if stopped():
                    return progress('stopped_at_hypothesis_boundary', {'original_trigger_id':tid, 'site_count':count})
                hypotheses = []; alternative_count = outcome_count = unknown_count = 0
                if observed['status']=='measured':
                    W.require(volts is not None, 'A measured original ADC projection is missing.')
                    for hypothesis in engine.measured_chain_hypotheses(observed['measured_collectors'], count):
                        index = hypothesis['hypothesis_index']; active = {'original_trigger_id':tid,
                            'site_count':count, 'hypothesis_index':index}
                        if stopped():
                            return progress('stopped_at_hypothesis_boundary', active)
                        path = directory/'hypotheses'/('hypothesis-'+str(index)+'.json')
                        if path.exists():
                            saved = W.read(path)
                            W.require(saved['plan']==plan_binding and saved['observation']==event['observation'] and
                                      saved['hypothesis']==hypothesis,
                                      'The saved center hypothesis differs from its deterministic declared topology.')
                            reused += 1
                        else:
                            failure = path.with_name(path.stem+'-failure.json')
                            W.require(not failure.exists(),
                                      'Preserve the failed hypothesis; resolve its recorded cause before an explicit continuation.')
                            progress('running_center_hypothesis', active)
                            started = time.perf_counter()
                            try:
                                fit = engine.fit_one_hypothesis(volts, observed['measured_collectors'], templates,
                                                               hypothesis, config=plan['config'])
                            except Exception as error:
                                save(failure, {'kind':KIND+'_failure', 'plan':plan_binding,
                                    'observation':event['observation'], 'hypothesis':deepcopy(hypothesis),
                                    'error_type':type(error).__name__, 'error':str(error)})
                                progress('failed_center_hypothesis', active)
                                raise
                            saved = {'kind':KIND+'_hypothesis', 'status':'completed_center_hypothesis', 'plan':plan_binding,
                                'observation':event['observation'], 'original_trigger_id':tid,
                                'site_count':count, 'hypothesis':deepcopy(hypothesis), 'initialization':fit,
                                'clock_contract':plan['clock_contract'], 'scientific_status':'initialization_only',
                                'elapsed_seconds':time.perf_counter()-started, 'native_started':False, 'scope':SCOPE}
                            save(path, saved); new_fits += 1
                        fit = saved['initialization']; completed += 1
                        alternatives = len(fit['alternatives']); outcomes = len(fit['center_start_outcomes'])
                        alternative_count += alternatives; outcome_count += outcomes
                        unknown_count += int(not alternatives or bool(fit.get('unknown_reasons')))
                        hypotheses.append({'hypothesis_index':index, 'result':binding(root, path),
                            'status':fit['status'], 'alternative_count':alternatives, 'outcome_count':outcomes})
                        progress('completed_center_hypothesis', active)
                status = ('unknown_original_measurement' if observed['status']!='measured' else
                          'unknown_no_measured_topology' if not hypotheses else
                          'center_initialization_only_with_unknown_hypotheses' if unknown_count else 'center_initialization_only')
                group = {'kind':KIND+'_topology_group', 'plan':plan_binding,
                    'observation':event['observation'], 'original_trigger_id':tid, 'site_count':count,
                    'status':status, 'original_observation_status':observed['status'],
                    'hypotheses':hypotheses, 'retained_hypothesis_count':len(hypotheses),
                    'alternative_count':alternative_count, 'outcome_count':outcome_count,
                    'unknown_hypothesis_count':unknown_count, 'topology_selection_performed':False, 'scope':SCOPE}
                save(group_path, group)
            groups.append({'site_count':count, 'status':group['status'], 'result':binding(root, group_path),
                           'retained_hypothesis_count':group['retained_hypothesis_count'],
                           'alternative_count':group['alternative_count'],
                           'unknown_hypothesis_count':group['unknown_hypothesis_count']})
        events.append({'original_trigger_id':tid, 'observation':event['observation'], 'groups':groups})
    result = {'kind':KIND+'_result', 'status':'completed_center_initialization_only',
        'scientific_status':'initialization_only_accuracy_unresolved', 'plan':plan_binding,
        'declaration':plan['declaration'], 'candidate_acquisition':plan['candidate_acquisition'],
        'candidate_archive':plan['candidate_archive'], 'center_calibration':plan['center_calibration'],
        'selected_original_trigger_ids':plan['selected_original_trigger_ids'], 'site_counts':plan['site_counts'],
        'config':plan['config'], 'events':events, 'clock_contract':plan['clock_contract'],
        'center_projection_scope':'Existing original 34 x 29 projection only; full archived ADC/clock remain separately bound.',
        'completed_hypotheses':completed, 'topology_selection_performed':False, 'site_count_inferred':False,
        'native_started':False, 'new_native':0, 'new_noise':0, 'new_scores':0, 'scope':SCOPE}
    save(output/'result.json', result)
    complete = {'kind':KIND, 'status':'completed_center_initialization_only', 'plan':plan_binding,
        'result':binding(root, output/'result.json'), 'selected_original_trigger_ids':plan['selected_original_trigger_ids'],
        'site_counts':plan['site_counts'], 'completed_hypotheses':completed,
        'native_started':False, 'new_native':0, 'new_noise':0, 'new_scores':0,
        'scientific_status':'initialization_only_accuracy_unresolved'}
    save(output/'COMPLETE.json', complete); progress('completed_center_initialization_only')
    return complete


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'run', 'resume', 'stop'))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--declaration', type=Path)
    args = parser.parse_args()
    if args.stage=='prepare':
        W.require(args.declaration is not None, 'Bind an explicit saved-ADC initialization declaration.')
        result = prepare(args.root, args.declaration, args.output)
    elif args.stage=='stop':
        result = request_stop(args.root, args.output)
    else:
        event = threading.Event(); previous = signal.signal(signal.SIGINT, lambda *_:event.set())
        try:
            result = run(args.root, args.output, resume=args.stage=='resume', stop=event.is_set)
        finally:
            signal.signal(signal.SIGINT, previous)
    print(json.dumps(result, allow_nan=False))


if __name__=='__main__':
    main()
