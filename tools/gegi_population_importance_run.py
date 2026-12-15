"""Portable prepare/run/stop/resume orchestration for declared population IS.

The supplied configuration binds the proposal, actual ADC archive/IDs, native
reference, quiet clock and independent population/noise seed lists. Scientific
implementations are reused unchanged. Cooperative stop is checked only at row
and scientific-stage boundaries, using the established stop.request marker.
"""
from __future__ import annotations

import argparse
from itertools import combinations_with_replacement
import json
import math
import os
from pathlib import Path
import secrets
import sys
import time
import traceback

import numpy as np
import scipy

import gegi_inventory_population as inventory
import gegi_population_importance as importance
import gegi_population_importance_integral as integral
import gegi_population_joint_adc as joint
import scenario_workflow as W

KIND = 'gegi_population_importance_run_v1'
CONFIG_KIND = 'gegi_population_importance_run_configuration_v1'
SCOPE = ('A user-declared, fixed-count population importance execution. Proposal/physical target, '
    'original ADC variables, quiet electronic clock, native model, all population/noise seeds and '
    'noise denominators are sealed before sampling. Completed stages are reopened, not repeated. '
    'Unknown populations remain in the full denominator. No transport or native solve is started; '
    'this execution does not establish source-position accuracy, experimental agreement or coverage.')


def _output(output):
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local', 'Use a distinct project-local result directory.')
    return output


def _binding(path):
    path = Path(path).resolve()
    W.require(path.is_relative_to(W.ROOT), 'Bind user inputs inside the current project.')
    return {'ref': path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(path)}


def _read(binding):
    path = W.safe_path(W.ROOT, binding['ref'])
    W.require(W.sha(path) == binding['sha256'], 'A declared execution input changed: ' + binding['ref'])
    return W.read(path)


def _save(path, value):
    if path.exists():
        W.require(W.read(path) == value, 'Preserve a different existing declaration/completed stage: ' + str(path))
    else:
        W.write(path, value)


def _sources():
    return {**importance._sources(W.ROOT), **joint._sources(),
        'tools/gegi_population_importance.py': W.sha(importance.__file__),
        'tools/gegi_population_importance_integral.py': W.sha(integral.__file__),
        'tools/' + Path(__file__).name: W.sha(__file__)}


def _runtime():
    return {'python_version': sys.version, 'numpy_version': np.__version__,
            'scipy_version': scipy.__version__, 'platform': sys.platform}


def prepare(output, configuration, *, configuration_binding=None):
    """Seal a usable explicit configuration, without population/noise/score draws.

    native_reference is a bound saved document containing native_response_identity
    and native_channels. No interaction fit for the selected IDs is required.
    """
    output = _output(output); c = configuration
    W.require(c.get('kind') == CONFIG_KIND, 'Use the explicit population-integral run configuration.')
    W.require(type(c.get('save_family_voltage_products', False)) is bool,
              'Use a boolean for the optional source-family voltage products.')
    p, s = c['population_seeds'], c['noise_seeds']; ids = c['selected_original_trigger_ids']
    W.require(type(p) is list and p and type(s) is list and len(p) == len(s) and
        all(type(seed) is int and 0 <= seed < 2**64 for seed in p + s) and len(set(p + s)) == 2 * len(p) and
        type(c['noise_count']) is int and c['noise_count'] > 0 and
        type(c.get('noise_batch_size', 32)) is int and c.get('noise_batch_size', 32) > 0,
        'Declare equally sized independent uint64 seed lists and a positive per-population noise denominator.')
    model = importance.ImportanceModel(W.ROOT, c['proposal'])
    W.require(model.palm and ids == model.observation['selected_original_trigger_ids'] and
        c['archive'] == model.observation['archive'] and c['electronic_initial_state'] == model.observation['electronic_initial_state'],
        'The supplied ADC archive, full original-ID group and quiet state must match the frozen Palm proposal.')
    reference = _read(c['native_reference'])
    W.require('native_response_identity' in reference and 'native_channels' in reference and
        reference['native_response_identity']['model_sha256'] == model.geometry['model_contract']['model_sha256'],
        'Bind a matching saved native-response/channel reference; do not choose model or fields from an event fit.')
    observation = joint.load_observations(W.ROOT, c['archive'], ids, electronic_initial_state=c['electronic_initial_state'])
    W.require(observation['identity'] == model.observation, 'Use every actual original union code/clock and per-window selector covariate.')
    if configuration_binding is not None:
        W.require(_read(configuration_binding) == configuration, 'The supplied configuration binding changed.')
    rows = []
    for index, (population_seed, noise_seed) in enumerate(zip(p, s, strict=True)):
        ref = (output / 'populations' / ('p' + str(index))).relative_to(W.ROOT).as_posix()
        rows.append({'id': 'p' + str(index), 'population_seed': population_seed, 'noise_seed': noise_seed,
            'output_ref': ref, 'weight_ref': ref + '/sampling/importance.json',
            'numerator_ref': ref + '/numerator.json', 'selection_ref': ref + '/selection.json',
            'completion_ref': ref + '/COMPLETE.json'})
    inputs = [c['proposal'], model.declaration['target_population'], model.declaration['observation'], c['archive'], c['native_reference']]
    if configuration_binding is not None: inputs.append(configuration_binding)
    if c.get('resources_before_execution') is not None:
        _read(c['resources_before_execution']); inputs.append(c['resources_before_execution'])
    plan = {'kind': integral.EXECUTION_KIND, 'orchestrator_kind': KIND, 'configuration': c,
        'configuration_sha256': W.digest(c), 'configuration_binding': configuration_binding,
        'proposal': c['proposal'], 'target_population': model.declaration['target_population'],
        'observation': model.declaration['observation'], 'archive': c['archive'], 'native_reference': c['native_reference'],
        'selected_original_trigger_ids': ids, 'electronic_initial_state': c['electronic_initial_state'],
        'population_count': len(rows), 'noise_draws_per_population': c['noise_count'],
        'noise_batch_size': c.get('noise_batch_size', 32), 'rows': rows,
        'input_bindings': inputs, 'source_sha256': _sources(), 'runtime': _runtime(),
        'old_prior_roster_reuse': False, 'new_population_draws': 0, 'new_native': 0,
        'new_transport': 0, 'new_noise': 0, 'new_scores': 0, 'scope': SCOPE}
    output.mkdir(parents=True, exist_ok=True); _save(output / 'execution-declaration.json', plan)
    return status(output)


def status(output):
    output = _output(output); plan_path = output / 'execution-declaration.json'; plan = W.read(plan_path)
    value = {'kind': KIND, 'status': 'prepared', 'execution': _binding(plan_path),
        'selected_original_trigger_ids': plan['selected_original_trigger_ids'], 'population_count': plan['population_count'],
        'noise_draws_per_population': plan['noise_draws_per_population'],
        'completed_population_rows': sum(W.safe_path(W.ROOT, row['completion_ref']).exists() for row in plan['rows']), 'scope': SCOPE}
    if (output / 'progress.json').exists():
        progress = W.read(output / 'progress.json')
        W.require(progress['execution'] == value['execution'], 'Progress belongs to another execution.')
        value.update({key: progress[key] for key in ('status', 'row_id', 'stage') if key in progress})
    if (output / 'COMPLETE.json').exists():
        complete = W.read(output / 'COMPLETE.json')
        W.require(complete['execution'] == value['execution'], 'Completion belongs to another execution.')
        value.update(status='completed', result=complete['result'])
    elif (output / 'stop.request').exists():
        value['status'] = 'stopped' if value['status'] == 'stopped' else 'stop_requested'
    return value


def request_stop(output):
    output = _output(output); current = status(output)
    if current['status'] != 'completed':
        (output / 'stop.request').touch(exist_ok=True)
    return status(output)


class _Stopped(Exception):
    pass


def _family_voltage_products(parts, mean, observation):
    """Keep source cross terms on the original clock before electronics noise or ADC."""
    pairs=list(combinations_with_replacement(range(len(parts)),2))
    blocks=[(e['original_trigger_id'],e['union_columns']) for e in observation['events']]
    if len(blocks)>1:
        blocks.append((None,slice(None)))  # Shared samples count once in the union.
    rows=[]
    for trigger,columns in blocks:
        traces=[v[:,columns] for v in parts.values()]
        full=mean[:,columns]
        products=[float(np.mean(traces[i]*traces[j]))*(1 if i==j else 2) for i,j in pairs]
        total=float(np.mean(full*full))
        rows.append(dict(original_trigger_id=trigger,sample_count=full.shape[1],
                         terms_V2=products,total_V2=total,closure_V2=math.fsum([total,*(-v for v in products)])))
    return dict(kind='shared_source_voltage_products_v1',families=[list(k) for k in parts],
                absolute_sample_times_ns_sha256=observation['absolute_sample_times_ns_sha256'],
                channel_count=mean.shape[0],blocks=rows)


def _mean(path, mean, observation):
    if path.exists():
        with np.load(path, allow_pickle=False) as arrays:
            W.require(np.array_equal(arrays['absolute_sample_times_ns'], observation['absolute_sample_times_ns']) and
                (('mean_V' in arrays) == (mean is not None)) and (mean is None or np.array_equal(arrays['mean_V'], mean)),
                'Preserve the saved complete population mean and original ADC clock.')
        return
    pending = path.with_name(path.name + '.pending-' + secrets.token_hex(12))
    with pending.open('xb') as stream:
        arrays = {'absolute_sample_times_ns': observation['absolute_sample_times_ns'], 'sample_indices': observation['sample_indices']}
        if mean is not None: arrays['mean_V'] = mean
        np.savez_compressed(stream, **arrays); stream.flush(); os.fsync(stream.fileno())
    W.require(not path.exists(), 'Retain the completed population mean.')
    os.rename(pending, path)


def run(output, *, resume=False, stop_requested=None, on_progress=None):
    """Run sequentially; stop only at saved row/scientific-stage boundaries."""
    output = _output(output); plan_path = output / 'execution-declaration.json'; plan = W.read(plan_path)
    execution = _binding(plan_path)
    W.require(plan['kind'] == integral.EXECUTION_KIND and plan['orchestrator_kind'] == KIND and
        plan['source_sha256'] == _sources() and plan['runtime'] == _runtime(),
        'Resume with the originally declared scientific producers and numerical environment.')
    for item in plan['input_bindings']:
        path = W.safe_path(W.ROOT, item['ref'])
        W.require(W.sha(path) == item['sha256'], 'A declared input changed: ' + item['ref'])
    if (output / 'COMPLETE.json').exists(): return status(output)
    marker = output / 'stop.request'
    if resume:
        W.require(not marker.is_symlink(), 'Linked stop marker refused.')
        marker.unlink(missing_ok=True)
    current_row, current_stage = None, 'load_observation'
    started = time.perf_counter()

    def progress(state, row_id, stage):
        value = {'kind': KIND + '_progress', 'status': state, 'execution': execution, 'row_id': row_id, 'stage': stage,
            'completed_population_rows': sum(W.safe_path(W.ROOT, row['completion_ref']).exists() for row in plan['rows'])}
        W.write(output / 'progress.json', value)
        if on_progress is not None: on_progress(value)

    def boundary(row_id, stage):
        nonlocal current_row, current_stage
        current_row, current_stage = row_id, stage
        if marker.exists() or (stop_requested is not None and stop_requested()):
            progress('stopped', row_id, stage); raise _Stopped()
        progress('running', row_id, stage)

    try:
        boundary(None, 'load_observation')
        observation = joint.load_observations(W.ROOT, plan['archive'], plan['selected_original_trigger_ids'],
            electronic_initial_state=plan['electronic_initial_state'])
        W.require(observation['identity'] == _read(plan['observation']), 'The original ADC union/clock changed.')
        reference = _read(plan['native_reference']); completed = []
        for spec in plan['rows']:
            folder = W.safe_path(W.ROOT, spec['output_ref']); folder.mkdir(parents=True, exist_ok=True)
            completion_path = folder / 'COMPLETE.json'; boundary(spec['id'], 'population')
            if completion_path.exists():
                row = W.read(completion_path)
                W.require(row['execution'] == execution and all(row[key] == spec[key] for key in ('id', 'population_seed', 'noise_seed')),
                    'The saved population row belongs to another declaration.')
                for key in ('sample', 'weight', 'response', 'mean', 'numerator', 'selection'):
                    path = W.safe_path(W.ROOT, row[key]['ref'])
                    W.require(W.sha(path) == row[key]['sha256'], 'A saved completed row changed: ' + key)
                completed.append(row); continue
            sample = importance.sample(W.ROOT, plan['proposal'], folder / 'sampling', seed=spec['population_seed'])
            W.require(sample['status'] == 'completed_fresh_prior_palm_mixture_draw' and sample['target_population'] == plan['target_population'],
                'Use the declared fresh Palm population; no scored baseline reuse.')
            boundary(spec['id'], 'response'); response_path = folder / 'response.json'
            keep_products=plan['configuration'].get('save_family_voltage_products',False)
            if response_path.exists():
                response = W.read(response_path)
                W.require(response['identity']['population_roster'] == sample['population_roster'], 'Saved response belongs to another population.')
                mean = None if response['saved_mean_V'] is None else np.asarray(response['saved_mean_V'], dtype=float)
                W.require(('family_voltage_products' in response)==(keep_products and mean is not None),
                          'Resume with the original source-family output setting.')
            else:
                parts={} if keep_products else None
                with inventory.InventoryPopulationResponseReader(W.ROOT, plan['target_population'],
                    reference['native_response_identity'], reference['native_channels']) as reader:
                    response, mean = reader.sample(sample['population_roster'], observation['absolute_sample_times_ns'],
                                                   trigger_time_ns=0., family_means=parts)
                if keep_products and mean is not None:
                    response['family_voltage_products']=_family_voltage_products(parts,mean,observation['identity'])
                del parts
                response['saved_mean_V'] = None if mean is None else mean.tolist()
                _save(response_path, response)
            _mean(folder / 'mean.npz', mean, observation)
            boundary(spec['id'], 'numerator')
            factor = joint.JointPopulationADC(W.ROOT, observation, _binding(response_path), mean,
                electronic_initial_state=plan['electronic_initial_state'])
            for filename, action in (('numerator.json', factor.log_likelihood),
                ('selection.json', lambda: factor.evaluate_selection(count=plan['noise_draws_per_population'],
                    seed=spec['noise_seed'], batch_size=plan['noise_batch_size']))):
                boundary(spec['id'], filename)
                path = folder / filename
                if path.exists():
                    saved = W.read(path)
                    W.require(saved['common_target_sha256'] == factor.target_sha256, 'Saved factor belongs to another complete joint target.')
                    if filename == 'selection.json':
                        W.require(saved['noise_seed'] == spec['noise_seed'] and saved['declared_draws'] == plan['noise_draws_per_population'],
                            'Keep the originally declared selection-noise stream/denominator.')
                else:
                    _save(path, action())
            n, s = W.read(folder / 'numerator.json'), W.read(folder / 'selection.json')
            row = {'kind': KIND + '_population', 'status': 'completed_with_unknown' if n['log_probability'] is None or s['unknown_count'] else 'completed_known_part',
                'execution': execution, 'id': spec['id'], 'population_seed': spec['population_seed'], 'noise_seed': spec['noise_seed'],
                'sample': _binding(folder / 'sampling/COMPLETE.json'), 'weight': sample['weight'], 'response': _binding(response_path),
                'mean': _binding(folder / 'mean.npz'), 'numerator': _binding(folder / 'numerator.json'), 'selection': _binding(folder / 'selection.json'),
                'population_roster': sample['population_roster'], 'counts': sample['counts'], 'response_status': response['status'],
                'unavailable_response_components': len(response['identity']['unavailable_components']),
                'selection_counts': {key: s[key] for key in ('declared_draws', 'evaluated_draws', 'selected_count', 'rejected_count', 'unknown_count')},
                'new_native': 0, 'new_transport': 0, 'new_noise': s['new_noise'], 'new_scores': n['new_scores']}
            _save(completion_path, row); completed.append(row)
            if on_progress is not None: on_progress({'kind': KIND + '_population_completed', **row})
        boundary(None, 'integral')
        declaration = {'kind': integral.DECLARATION_KIND, 'proposal': plan['proposal'], 'execution': execution,
            'rows': [{key: row[key] for key in ('id', 'weight', 'numerator', 'selection', 'population_seed', 'noise_seed')} for row in completed]}
        _save(output / 'integral-declaration.json', declaration)
        result_path = output / 'integral-result.json'
        if result_path.exists():
            result = W.read(result_path)
            W.require(result['declaration'] == _binding(output / 'integral-declaration.json'), 'Preserve a different completed integral.')
        else:
            result = integral.summarize(W.ROOT, declaration); result['declaration'] = _binding(output / 'integral-declaration.json')
            _save(result_path, result)
        _save(output / 'COMPLETE.json', {'kind': KIND + '_completion', 'status': 'completed_declared_integral',
            'execution': execution, 'declaration': _binding(output / 'integral-declaration.json'), 'result': _binding(result_path),
            'rows': [_binding(W.safe_path(W.ROOT, row['completion_ref'])) for row in plan['rows']],
            'population_count': plan['population_count'], 'declared_noise_draws': plan['population_count'] * plan['noise_draws_per_population'],
            'new_noise': sum(row['new_noise'] for row in completed), 'new_scores': sum(row['new_scores'] for row in completed),
            'new_native': 0, 'new_transport': 0, 'elapsed_seconds': time.perf_counter() - started, 'scope': SCOPE})
        progress('completed', None, 'completed')
        return status(output)
    except _Stopped:
        return status(output)
    except BaseException as error:
        folder = output if current_row is None else W.safe_path(W.ROOT, next(row['output_ref'] for row in plan['rows'] if row['id'] == current_row))
        folder.mkdir(parents=True, exist_ok=True); index = 1
        while (folder / ('FAILURE-' + str(index) + '.json')).exists(): index += 1
        W.write(folder / ('FAILURE-' + str(index) + '.json'), {'kind': KIND + '_failure', 'execution': execution,
            'row_id': current_row, 'stage': current_stage, 'error_type': type(error).__name__, 'message': str(error),
            'traceback': traceback.format_exc(), 'source_sha256': _sources(), 'completed_checkpoints_preserved': True})
        progress('failed', current_row, current_stage)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'run', 'stop', 'resume', 'status'))
    parser.add_argument('output', type=Path); parser.add_argument('--config', type=Path)
    args = parser.parse_args()
    if args.stage == 'prepare':
        W.require(args.config is not None, 'Supply --config with the explicit user declaration.')
        value = prepare(args.output, W.read(args.config), configuration_binding=_binding(args.config))
    elif args.stage in ('run', 'resume'):
        value = run(args.output, resume=args.stage == 'resume', on_progress=lambda item: print(json.dumps(item, allow_nan=False), flush=True))
    elif args.stage == 'stop':
        value = request_stop(args.output)
    else:
        value = status(args.output)
    print(json.dumps(value, allow_nan=False), flush=True)


if __name__ == '__main__':
    main()
