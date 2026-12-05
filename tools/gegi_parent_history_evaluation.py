"""Resumable numerator/selection integration over a fixed full-parent library.

Each whole parent is a fixed known offset, including on conditioning frames.
The finite target is sum(pi D I)/sum(pi D S), never sum(pi I/S). Original
full-context artifacts supply only the observation, ADC/native identity and
anchor; their single-photon source law and old scores/noise are not reused.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import secrets

import numpy as np

import gegi_empirical_parent_history as empirical
import gegi_candidate_storage as candidates
import gegi_candidate_adc_window as adc_window
import gegi_full_context_integral as full
import gegi_full_context_selection_mass as selection
from gegi_conditional_adc_selector import ConditionalSelector
import scenario_workflow as W

KIND = 'gegi_finite_parent_history_evaluation_v1'
MEASUREMENT_KIND = 'gegi_all_pre_codes_empirical_parent_history_adc_target_v1'
SCOPE = ('Conditional finite-context ADC target under one independently declared finite complete-parent '
    'source library and one explicit fixed parent onset. Original parents, correlated emissions, delayed '
    'groups and positive-mass zero inputs retain their original 1/N measure. The entire parent enters '
    'both pre evidence and full prediction. This is not a continuous exact source distribution, an '
    'activity/arrival or whole-acquisition retention model, source accuracy, independence evidence for '
    'observed events, or calibrated coverage. Native failures and unavailable factors remain unknown. '
    'Noise Monte Carlo error is separate from deterministic quadrature and finite-library model uncertainty.')
SOURCE_NAMES = ('gegi_parent_history_evaluation.py', 'gegi_empirical_parent_history.py',
    'gegi_parent_history_response.py', 'gegi_known_history_context.py',
    'gegi_candidate_adc_window.py', 'gegi_adc_measurement_kernel.py', 'gegi_conditional_adc_selector.py',
    'gegi_full_context_selection_mass.py', 'gegi_pulse_stream.py', 'gegi_digital_readout.py', 'gegi_event_store.py')


def _binding(path):
    path = Path(path).resolve()
    W.require(path.is_relative_to(W.ROOT), 'Keep parent target inputs project-local.')
    return {'ref': path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(path)}


def _bound(item):
    W.require(type(item) is dict and set(item) == {'ref', 'sha256'}, 'Bind each parent target input by exact ref and SHA256.')
    path = W.safe_path(W.ROOT, item['ref'])
    W.require(W.sha(path) == item['sha256'], 'A declared parent target input changed: ' + item['ref'])
    return path


def _new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    W.require(not path.exists(), 'Retain completed parent checkpoints; never replace them.')
    # Established atomic pending-file publication, without fresh=True's hard
    # links (unsupported on the owner's synchronized Windows filesystem).
    W.write(path, value)


def _sources():
    return {'tools/' + name: W.sha(Path(__file__).with_name(name)) for name in SOURCE_NAMES}


def _roster(measure):
    rows = []
    for ordinal, atom in enumerate(empirical.iter_atoms(measure)):
        row = {name: deepcopy(atom[name]) for name in ('atom_id', 'prior_count', 'initial_parent_count',
            'prior_mass', 'log_prior_mass', 'source_library_binding', 'deposition_status', 'response_status')}
        row['parent_ids'] = deepcopy(atom.get('parent_ids', [atom.get('parent_id')]))
        row['atom_ordinal'] = ordinal
        if 'record_source' in atom:
            row['record_source'] = deepcopy(atom['record_source'])
        rows.append(row)
    return rows


def _observation(prepared_binding, archive_binding, original_trigger_id=None):
    path = _bound(prepared_binding); prepared = W.read(path)
    W.require(prepared['kind'] == full.KIND and prepared['measurement_contract']['kind'] == full.MEASUREMENT_KIND and
        prepared['original_archive'] == archive_binding, 'Use a native/channel/conditioning reference from the same original archive.')
    archive = _bound(archive_binding)
    reference_observed_binding = {'ref': (path.parent / 'observed-context.npz').relative_to(W.ROOT).as_posix(),
                        'sha256': prepared['artifacts']['observed-context.npz']}
    with np.load(_bound(reference_observed_binding), allow_pickle=False) as arrays:
        reference_codes, reference_times = arrays['codes'].copy(), arrays['times_ns'].copy()
    prefix = W.safe_path(W.ROOT, prepared['prefix_ref'])
    original_plan_ref = (prefix / 'plan.json').relative_to(W.ROOT).as_posix()
    matches = [item for item in prepared['input_bindings'] if item['ref'] == original_plan_ref]
    W.require(len(matches) == 1, 'The original observation must retain its bound native/channel plan.')
    original_plan = W.read(_bound(matches[0]))
    reference_id = prepared['original_trigger_id']
    reference_record = candidates.load_candidate(archive, reference_id)
    reference_context = reference_record['context']
    reference_clock = (np.arange(reference_context['first_sample_index'], reference_context['stop_sample_index']) *
        reference_context['sample_period_ns'] + reference_context['adc_phase_ns'] - reference_record['trigger_time_ns'])
    W.require(reference_record['decision'] == 'candidate' and np.array_equal(reference_context['adc_codes'], reference_codes) and
        np.array_equal(reference_times, reference_clock) and reference_times.tolist() == prepared['sample_time_from_trigger_ns'] and
        list(reference_codes.shape) == prepared['measurement_contract']['full_shape'] and
        prepared['native_response_identity'] == original_plan['native_response_identity'],
        'The reference must retain its exact original native/channel/ADC clock identity.')
    tid = reference_id if original_trigger_id is None else original_trigger_id
    W.require(type(tid) is int and tid > 0, 'Select the actual original trigger ID explicitly; no fitted interaction is required.')
    observed = reference_record if tid == reference_id else candidates.load_candidate(archive, tid)
    W.require(observed['decision'] == 'candidate' and 'context' in observed,
        'This original ID has no retained full ADC context; absent data remain unavailable.')
    metadata = observed['context']
    codes = np.asarray(metadata['adc_codes']).copy()
    times = (np.arange(metadata['first_sample_index'], metadata['stop_sample_index']) *
        metadata['sample_period_ns'] + metadata['adc_phase_ns'] - observed['trigger_time_ns'])
    pre = np.flatnonzero(times < prepared['onset_support_ns'][0])
    W.require(len(pre) >= 2 and not np.any((codes[:, pre] == adc_window.digital._ADC_MIN) |
        (codes[:, pre] == adc_window.digital._ADC_MAX)),
        'The actual original ID needs at least two nonrail pre frames under the declared conditioning-frame definition.')
    poles = np.exp(-times[:, None] / np.asarray(adc_window.POLE_TAUS_NS))
    determinant = float(np.linalg.det(poles[pre[:2]]))
    W.require(math.isfinite(determinant) and determinant != 0.,
        'Use the actual original sample times for a full-rank first-two-pre-mean residual coordinate system.')
    channels = original_plan['native_channels']
    selector = ConditionalSelector(metadata, channels)
    anchor = int(round((observed['trigger_time_ns'] - metadata['adc_phase_ns']) / metadata['sample_period_ns']))
    W.require(selector.clock.sample_time_ns(anchor) == observed['trigger_time_ns'] and
        selection.anchor_event(selector.evaluate(codes), anchor) is True,
        'The exact original fixed ADC anchor must satisfy the unchanged selector.')
    with closing(candidates._open_readonly(archive)) as db:
        hashes = db.execute('SELECT adc_sha256,record_sha256 FROM triggers WHERE trigger_id=?', (tid,)).fetchone()
    W.require(hashes is not None and all(type(value) is str for value in hashes),
        'Keep the actual original candidate ADC and scalar-record hashes.')
    actual_identity = {'original_trigger_id': tid, 'original_archive_adc_sha256': hashes[0], 'original_archive_record_sha256': hashes[1]}
    reference = {'kind': 'native_channels_and_conditioning_frame_reference', 'full_context_prepared': prepared_binding,
        'original_trigger_id': reference_id, 'observed': reference_observed_binding,
        'role': 'Reference native response/channel identity and conditioning cutoff only; no reference source law, interaction fit or ADC codes substitute for the actual selected ID.'}
    reuse = reference_observed_binding if tid == reference_id else None
    return prepared, reuse, matches[0], original_plan, observed, codes, times, anchor, pre, actual_identity, reference


def prepare(output, full_context_prepared_binding, archive_binding, library_binding, *,
            selected_original_trigger_ids, parent_onset_from_trigger_ns, draws_per_atom,
            noise_seed_base, batch_size=32, original_trigger_id=None):
    """Bind a fresh parent target. No response, quadrature, noise or score is run."""
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local' and
        not (output / 'plan.json').exists() and not (output / 'result.json').exists(),
        'Declare the parent source model in a new output root; retain all existing evidence.')
    ids = list(selected_original_trigger_ids)
    W.require(ids and len(ids) == len(set(ids)) and all(type(tid) is int and tid > 0 for tid in ids) and
        type(parent_onset_from_trigger_ns) in (int, float) and math.isfinite(parent_onset_from_trigger_ns) and
        type(draws_per_atom) is int and draws_per_atom > 0 and type(batch_size) is int and batch_size > 0 and
        type(noise_seed_base) is int and 0 <= noise_seed_base < 2**64,
        'Retain the complete original-ID group and declare a fixed onset plus positive fresh-noise counts/seed.')
    measure = empirical.load_measure(W.ROOT, library_binding)
    prepared, observed_binding, original_plan_binding, old_plan, observed, codes, times, anchor, pre, identity, reference = _observation(
        full_context_prepared_binding, archive_binding, original_trigger_id)
    tid = identity['original_trigger_id']; atoms = _roster(measure)
    W.require(tid in ids and noise_seed_base + len(atoms) - 1 < 2**64 and
        measure['model_contract']['model_sha256'] == prepared['native_response_identity']['model_sha256'],
        'Whole-parent source inputs must match the original detector/native model and preserve all selected IDs.')
    absolute = observed['trigger_time_ns'] + parent_onset_from_trigger_ns
    W.require(math.isfinite(absolute), 'The explicit parent onset on the original absolute clock must be finite.')
    onset = {'kind': 'fixed_parent_onset_from_original_trigger',
        'onset_from_trigger_ns': parent_onset_from_trigger_ns, 'onset_absolute_ns': absolute,
        'rule': 'Declared fixed placement of the entire original parent; all internal delays unchanged, no fitting or event-dependent selection.'}
    selection_event = {'kind': 'fixed_original_trigger_anchor', 'anchor_index': anchor,
        'original_observed_passes': True, 'rule': 'Newly detected original-index trigger retained by the unchanged finite-context candidate policy.'}
    physical = {'kind': 'finite_declared_complete_source_parent_library', 'library': library_binding,
        'library_id': measure['library_id'], 'source_mm': measure['source_contract']['position_global_mm'],
        'source_contract': measure['source_contract'], 'model_contract': measure['model_contract'],
        'coordinate_transform': measure['coordinate_transform'], 'seed': measure['seed'],
        'initial_parent_count': measure['initial_parent_count'], 'weight_measure': empirical.WEIGHT_MEASURE}
    output.mkdir(parents=True, exist_ok=True)
    if observed_binding is None:
        observed_path = output / 'observed-context.npz'
        W.require(not observed_path.exists(), 'Preserve an existing independently selected ADC context.')
        pending = observed_path.with_name(observed_path.name + '.pending-' + secrets.token_hex(12))
        with pending.open('xb') as stream:
            np.savez_compressed(stream, codes=codes, times_ns=times)
            stream.flush(); os.fsync(stream.fileno())
        os.rename(pending, observed_path)
        observed_binding = _binding(observed_path)
    observation = {'archive': archive_binding, 'full_context_prepared': full_context_prepared_binding,
        'reference': reference,
        'observed': observed_binding, 'original_trigger_id': tid, 'selected_original_trigger_ids': ids,
        'trigger_time_ns': observed['trigger_time_ns'], 'full_shape': list(codes.shape),
        'sample_time_from_trigger_ns': times.tolist(),
        'original_archive_adc_sha256': identity['original_archive_adc_sha256'],
        'original_archive_record_sha256': identity['original_archive_record_sha256']}
    target = {'kind': MEASUREMENT_KIND, 'physical_source': physical, 'observation': observation,
        'onset_measure': onset, 'native_response_identity': prepared['native_response_identity'],
        'native_channels': old_plan['native_channels'], 'selection_event': selection_event,
        'conditioning_frame_definition': {'onset_support_ns': prepared['onset_support_ns'],
            'pre_indices': pre.tolist(), 'pre_times_from_actual_trigger_ns': times[pre].tolist(),
            'pre_mean_coordinate_indices': pre[:2].tolist(),
            'pre_mean_coordinate_times_from_actual_trigger_ns': times[pre[:2]].tolist(),
            'rule': 'Original pre-frame partition, with the complete parent offset included on every pre frame; these frames need not be signal-free.',
            'residual_measure': 'Same flat Lebesgue measure on both homogeneous two-pole coefficients for every parent; first-two-pre-mean coordinates and common LSB^68 evidence scaling.'}}
    plan = {'kind': KIND, 'measurement_kind': MEASUREMENT_KIND, 'original_trigger_id': tid,
        'selected_original_trigger_ids': ids, 'source_mm': physical['source_mm'], 'library': library_binding,
        'archive': archive_binding, 'full_context_prepared': full_context_prepared_binding,
        'observation_reference': reference,
        'original_native_channel_plan': original_plan_binding, 'observed': observed_binding,
        'onset_measure': onset, 'native_response_identity': prepared['native_response_identity'],
        'native_channels': old_plan['native_channels'], 'selection_event': selection_event,
        'common_target': target, 'common_target_sha256': W.digest(target), 'atoms': atoms,
        'initial_parent_count': measure['initial_parent_count'], 'library_census': measure['census'],
        'noise': {'draws_per_atom': draws_per_atom, 'noise_seed_base': noise_seed_base, 'batch_size': batch_size,
            'atom_noise_seeds': [noise_seed_base + i for i in range(len(atoms))]},
        'input_bindings': [full_context_prepared_binding, archive_binding, original_plan_binding,
            observed_binding, *measure['input_bindings']], 'source_sha256': _sources(),
        'old_source_law_reused': False, 'old_scores_reused': False, 'old_noise_reused': False,
        'new_transport': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'scope': SCOPE}
    _new(output / 'plan.json', plan)
    return {'kind': KIND, 'status': 'prepared_new_parent_history_target', 'plan': _binding(output / 'plan.json'),
        'measurement_kind': MEASUREMENT_KIND, 'original_trigger_id': tid, 'selected_original_trigger_ids': ids,
        'source_mm': plan['source_mm'], 'initial_parent_count': measure['initial_parent_count'],
        'evaluation_atoms': len(atoms), 'library_census': measure['census'], 'new_native': 0, 'new_noise': 0, 'new_scores': 0}


def _open(output):
    import gegi_parent_history_response as response
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT / '.local'), 'Use the declared project-local parent target.')
    plan = W.read(output / 'plan.json')
    W.require(plan['kind'] == KIND and plan['measurement_kind'] == MEASUREMENT_KIND,
              'Use the distinct full-parent target, never an old photon/known-history score root.')
    for item in plan['input_bindings']:
        _bound(item)
    W.require(_sources() == plan['source_sha256'], 'A parent evaluation producer changed after target declaration.')
    measure = empirical.load_measure(W.ROOT, plan['library'])
    W.require(_roster(measure) == plan['atoms'], 'The complete positive-mass parent roster changed.')
    observed = candidates.load_candidate(_bound(plan['archive']), plan['original_trigger_id'])
    with np.load(_bound(plan['observed']), allow_pickle=False) as arrays:
        codes, times = arrays['codes'].copy(), arrays['times_ns'].copy()
    W.require(np.array_equal(observed['context']['adc_codes'], codes), 'Original full ADC codes changed.')
    return output, plan, measure, observed, codes, times, response


def _basis(output, atom):
    return {'plan': _binding(output / 'plan.json'), 'atom_id': atom['atom_id'],
            'prior_count': atom['prior_count'], 'initial_parent_count': atom['initial_parent_count']}


def _response(output, plan, atom, ordinal, reader, times, trigger_time_ns):
    directory = output / 'atoms' / str(ordinal)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / 'response.json'; basis = _basis(output, atom)
    if path.exists():
        saved = W.read(path)
        W.require(saved['bindings'] == basis, 'Saved whole-parent response belongs to another atom/target.')
        mean = None if saved['mean_V'] is None else np.asarray(saved['mean_V'], dtype=float)
        return directory, saved['response'], mean, _binding(path)
    receipt, mean = reader.sample(atom, times, trigger_time_ns=trigger_time_ns,
        parent_onset_absolute_ns=plan['onset_measure']['onset_absolute_ns'])
    # One self-contained receipt atomically retains both response and mean, so
    # numerator/selection resume never resamples a completed parent response.
    saved = {'kind': KIND + '_response_checkpoint', 'bindings': basis, 'response': receipt,
             'mean_V': None if mean is None else np.asarray(mean).tolist()}
    _new(path, saved)
    return directory, receipt, mean, _binding(path)


def _context(module, receipt, mean, metadata, plan):
    return module.ParentHistoryContext(receipt, mean, metadata,
        onset_support_ns=plan['common_target']['conditioning_frame_definition']['onset_support_ns'])


def _numerator(directory, basis, context, module):
    path = directory / 'numerator.json'
    if path.exists():
        value = W.read(path)
        W.require(value['bindings'] == basis and value['response']['conditioning'] == context.contract,
                  'Saved parent numerator belongs to another complete-parent conditioning target.')
        return value, _binding(path)
    score = context.log_likelihood()
    W.require(score['conditioning'] == context.contract, 'The full numerator must use the same complete-parent pre target.')
    value = {'kind': KIND + '_parent_numerator', 'bindings': basis, 'response': score,
             'pre_evidence': module.pre_evidence(score)}
    _new(path, value)
    return value, _binding(path)


def _selector(directory, basis, context, selector, anchor, noise, ordinal):
    path = directory / 'selection.json'
    if path.exists():
        value = W.read(path)
        W.require(value['bindings'] == basis and value['draw_receipt']['conditioning'] == context.contract,
                  'Saved parent selection belongs to another complete-parent conditioning target.')
        if value['draws'] is not None:
            _bound(value['draws'])
        return value, _binding(path)
    draw_path = directory / 'noise.npz'
    if draw_path.exists():
        with np.load(draw_path, allow_pickle=False) as arrays:
            receipt = json.loads(str(arrays['receipt_json']))
            codes = arrays['codes'].copy() if 'codes' in arrays else None
        W.require(receipt['bindings'] == basis, 'Retained noise belongs to another complete parent/target.')
        draw = receipt['draw']
    else:
        draw = context.draw(count=noise['draws_per_atom'], seed=noise['atom_noise_seeds'][ordinal],
                            batch_size=noise['batch_size'])
        array_names = ('codes', 'analog_V', 'pre_means_V')
        codes = draw.get('codes')
        receipt = {'bindings': basis, 'draw': {key: value for key, value in draw.items() if key not in array_names}}
        arrays = {key: draw[key] for key in array_names if draw.get(key) is not None}
        pending = draw_path.with_name(draw_path.name + '.pending-' + secrets.token_hex(12))
        with pending.open('xb') as stream:
            np.savez_compressed(stream, receipt_json=np.asarray(json.dumps(receipt, allow_nan=False)), **arrays)
            stream.flush(); os.fsync(stream.fileno())
        W.require(not draw_path.exists(), 'Retain completed noise draws; do not replace them.')
        os.rename(pending, draw_path)
        draw = receipt['draw']
    W.require(draw['conditioning'] == context.contract and draw['seed'] == noise['atom_noise_seeds'][ordinal] and
        draw['count'] == noise['draws_per_atom'], 'New selection draws must use the exact numerator pre target and declared noise denominator/seed.')
    results = []
    if codes is not None:
        W.require(codes.shape[0] == noise['draws_per_atom'], 'Preserve every declared new noise draw.')
        for draw_ordinal, code in enumerate(codes):
            result = selector.evaluate(code)
            results.append({'draw_ordinal': draw_ordinal, 'selected_at_original_anchor': selection.anchor_event(result, anchor),
                            'selection': result})
    m = noise['draws_per_atom']; k = sum(row['selected_at_original_anchor'] is True for row in results)
    unknown = sum(row['selected_at_original_anchor'] is None for row in results) if codes is not None else m
    value = {'kind': KIND + '_parent_selection', 'bindings': basis,
        'status': 'computed_new_noise_selection' if codes is not None else 'unknown_parent_selection',
        'declared_draws': m, 'evaluated_draws': len(results), 'selected_count': k, 'unknown_count': unknown,
        'noise_seed': noise['atom_noise_seeds'][ordinal], 'conditional_selection_known_estimate': k / m,
        'conditional_selection_unknown_upper_estimate': unknown / m,
        'draws': _binding(draw_path), 'draw_receipt': draw, 'rows': results}
    _new(path, value)
    return value, _binding(path)


def _evaluate_lane(output, name):
    output, plan, measure, observed, codes, times, module = _open(output)
    path = output / (name + '.json'); plan_binding = _binding(output / 'plan.json')
    if path.exists():
        value = W.read(path)
        W.require(value['plan'] == plan_binding, 'Saved parent lane belongs to another declared plan.')
        return value
    rows = []; selector = ConditionalSelector(observed['context'], plan['native_channels'])
    with module.ParentResponseReader(W.ROOT, plan['library'], plan['native_response_identity'], plan['native_channels']) as reader:
        for ordinal, atom in enumerate(empirical.iter_atoms(measure)):
            directory, receipt, mean, response_binding = _response(output, plan, atom, ordinal, reader, times, observed['trigger_time_ns'])
            context = _context(module, receipt, mean, observed['context'], plan)
            basis = _basis(output, atom)
            n, numerator_binding = _numerator(directory, basis, context, module)
            s, selection_binding = (None, None) if name == 'numerator' else _selector(directory, basis, context,
                selector, plan['selection_event']['anchor_index'], plan['noise'], ordinal)
            rows.append({'atom_id': atom['atom_id'], 'atom_ordinal': ordinal, 'prior_count': atom['prior_count'],
                'initial_parent_count': atom['initial_parent_count'], 'prior_mass': atom['prior_mass'],
                'log_prior_mass': atom['log_prior_mass'], 'parent_ids': atom.get('parent_ids', [atom.get('parent_id')]),
                'response': response_binding, 'numerator': numerator_binding, 'selection': selection_binding})
    value = {'kind': KIND + '_' + name, 'plan': plan_binding, 'measurement_kind': MEASUREMENT_KIND,
        'original_trigger_id': plan['original_trigger_id'], 'selected_original_trigger_ids': plan['selected_original_trigger_ids'],
        'source_mm': plan['source_mm'], 'rows': rows, 'new_native': 0}
    _new(path, value)
    return value


def evaluate_numerator(output):
    return _evaluate_lane(output, 'numerator')


def evaluate_selection(output):
    return _evaluate_lane(output, 'selection')


def _logsum(values):
    if not values:
        return None
    largest = max(values)
    return largest + math.log(math.fsum(math.exp(value - largest) for value in values))


def combine(output):
    """Combine completed parent factors without response/noise/score repetition."""
    output = Path(output).resolve(); plan = W.read(output / 'plan.json')
    plan_binding = _binding(output / 'plan.json'); path = output / 'result.json'
    if path.exists():
        result = W.read(path)
        W.require(result['plan'] == plan_binding, 'Saved parent result belongs to another plan.')
        return result
    W.require(plan['kind'] == KIND and plan['measurement_kind'] == MEASUREMENT_KIND and
        W.digest(plan['common_target']) == plan['common_target_sha256'] and _sources() == plan['source_sha256'],
        'Preserve the frozen complete-parent target and arithmetic producer.')
    lane = W.read(output / 'selection.json')
    W.require(lane['plan'] == plan_binding and len(lane['rows']) == len(plan['atoms']), 'Complete every original finite parent atom before combining.')
    totals = {key: {'known': [], 'upper': [], 'unknown_count': 0, 'unavailable': 0, 'unknown_mass': []} for key in ('numerator', 'selection')}
    weighted, noise_rows, evidence_records = [], [], []
    for atom, row in zip(plan['atoms'], lane['rows'], strict=True):
        W.require(atom['atom_id'] == row['atom_id'] and atom['prior_count'] == row['prior_count'], 'Keep the original parent roster and zero aggregate count.')
        numerator = W.read(_bound(row['numerator'])); selected = W.read(_bound(row['selection']))
        evidence = numerator['pre_evidence']; evidence_records.append({'atom_id': atom['atom_id'], 'pre_evidence': evidence})
        logd = evidence.get('log_scaled_evidence') if evidence.get('status') == 'available_saved_pre_evidence' else None
        logi = numerator['response'].get('log_probability') if numerator['response'].get('status') == 'completed' else None
        count, mass = atom['prior_count'], atom['prior_mass']; m, k, u = (selected[key] for key in ('declared_draws', 'selected_count', 'unknown_count'))
        logweight = atom['log_prior_mass'] + logd if logd is not None else None
        for key in ('numerator', 'selection'):
            side = totals[key]
            if logweight is None:
                side['unknown_count'] += count; side['unavailable'] += count; side['unknown_mass'].append(mass)
            elif key == 'numerator':
                if logi is not None:
                    side['known'].append(logweight + logi)
                else:
                    side['upper'].append(logweight); side['unknown_count'] += count; side['unknown_mass'].append(mass)
            else:
                if k:
                    side['known'].append(logweight + math.log(k / m))
                if u:
                    side['upper'].append(logweight + math.log(u / m)); side['unknown_count'] += count; side['unknown_mass'].append(mass)
        weighted.append({'atom_id': atom['atom_id'], 'prior_count': count, 'prior_mass': mass,
            'log_scaled_pre_evidence': logd, 'log_conditional_numerator': logi,
            'conditional_selection_known_estimate': k / m, 'conditional_selection_unknown_upper_estimate': u / m})
        noise_rows.append({'atom_id': atom['atom_id'], 'log_weight': logweight, 'm': m, 'k': k, 'u': u,
            'evaluated': selected['evaluated_draws'], 'seed': selected['noise_seed']})
    summaries = {}
    for name, side in totals.items():
        summaries[name] = {'log_known_weighted_sum': _logsum(side['known']),
            'log_finite_unknown_upper_weighted_sum': _logsum(side['upper']),
            'log_known_plus_unknown_upper_weighted_sum': None if side['unavailable'] else _logsum(side['known'] + side['upper']),
            'unknown_parent_count': side['unknown_count'], 'unknown_prior_mass': math.fsum(side['unknown_mass']),
            'unknown_bound_unavailable_parent_count': side['unavailable']}
    n, s = (summaries[key] for key in ('numerator', 'selection'))
    ln, ls = n['log_known_weighted_sum'], s['log_known_weighted_sum']
    diagnostic = {'log_conditional_estimate': ln - ls if ln is not None and ls is not None else None,
        'log_known_unknown_envelope_lower': ln - s['log_known_plus_unknown_upper_weighted_sum'] if ln is not None and s['log_known_plus_unknown_upper_weighted_sum'] is not None else None,
        'log_known_unknown_envelope_upper': n['log_known_plus_unknown_upper_weighted_sum'] - ls if n['log_known_plus_unknown_upper_weighted_sum'] is not None and ls is not None else None,
        'unknown_contributions_present': bool(n['unknown_parent_count'] or s['unknown_parent_count']),
        'formula': 'sum_j(count_j/N D_j I_j) / sum_j(count_j/N D_j S_j)',
        'scope': 'Known-part finite-library arithmetic and saved unknown contributions; no confidence interval or global unknown upper bound when D is unavailable.'}
    error = {'status': 'unavailable', 'first_order_log_ratio_mcse': None,
        'reason': 'A positive combined known numerator/selection and at least two independent new noise draws per evaluated atom are required.'}
    if ln is not None and ls is not None and all(row['m'] >= 2 for row in noise_rows if row['log_weight'] is not None) and len({row['seed'] for row in noise_rows}) == len(noise_rows):
        variance = math.fsum(math.exp(2 * (row['log_weight'] - ls)) * (row['k'] / row['m']) *
            (1 - row['k'] / row['m']) / (row['m'] - 1) for row in noise_rows
            if row['log_weight'] is not None and 0 < row['k'] < row['m'])
        error = {'status': 'available_first_order_known_part_noise_only', 'first_order_log_ratio_mcse': math.sqrt(variance),
            'selection_relative_variance_estimate': variance,
            'boundary_frequency_atoms': [row['atom_id'] for row in noise_rows if row['evaluated'] and row['k'] in (0, row['m'])],
            'method': 'Finite parent library and D/I fixed: sum (pi D / Z)^2 p_hat(1-p_hat)/(M-1), independent explicitly declared atom noise streams. Zero/one plug-in frequencies are not certainty or calibrated precision.'}
    error['scope'] = 'Fresh selection-noise Monte Carlo only. No invented Monte Carlo across the fixed original parents; quadrature/model/library uncertainty is separate.'
    unknown_ids = sorted({pid for atom, row in zip(plan['atoms'], weighted, strict=True) if
        row['log_scaled_pre_evidence'] is None or row['log_conditional_numerator'] is None or row['conditional_selection_unknown_upper_estimate'] > 0 for pid in atom['parent_ids']})
    summaries['conditional_diagnostic'] = diagnostic
    summaries['unknown_prior_mass'] = len(unknown_ids) / plan['initial_parent_count']
    summaries['unknown_parent_ids'] = unknown_ids
    status = 'computed_known_part_with_unknown' if diagnostic['unknown_contributions_present'] else 'computed_finite_parent_library_target'
    if ln is None or ls is None:
        status = 'unavailable_positive_known_selection_or_numerator_mass'
    result = {'kind': KIND + '_result', 'status': status, 'measurement_kind': MEASUREMENT_KIND,
        'plan': plan_binding, 'library': plan['library'], 'archive': plan['archive'],
        'original_trigger_id': plan['original_trigger_id'], 'selected_original_trigger_ids': plan['selected_original_trigger_ids'],
        'uncovered_original_trigger_ids': [tid for tid in plan['selected_original_trigger_ids'] if tid != plan['original_trigger_id']],
        'source_mm': plan['source_mm'], 'common_target': plan['common_target'], 'common_target_sha256': plan['common_target_sha256'],
        'initial_parent_count': plan['initial_parent_count'], 'onset_measure': plan['onset_measure'],
        'rows': lane['rows'], 'weighted_parent_factors': weighted, 'pre_evidence_records': evidence_records,
        'summary': summaries, 'noise': {**plan['noise'], 'evaluated_draws': sum(row['evaluated'] for row in noise_rows),
            'selected_draws': sum(row['k'] for row in noise_rows), 'unknown_draws': sum(row['u'] for row in noise_rows)},
        'numerical_error': error, 'input_bindings': [plan_binding, _binding(output / 'selection.json'), *plan['input_bindings']],
        'source_sha256': plan['source_sha256'], 'new_transport': 0, 'new_native': 0,
        'new_noise': sum(row['evaluated'] for row in noise_rows),
        'new_scores': sum(row['log_conditional_numerator'] is not None for row in weighted),
        'numerator_attempted_atoms': len(weighted), 'scope': SCOPE}
    _new(path, result)
    return result


def evaluate(output):
    evaluate_numerator(output)
    evaluate_selection(output)
    return combine(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'numerator', 'selection', 'combine', 'run'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--full-context-ref'); parser.add_argument('--full-context-sha256')
    parser.add_argument('--archive-ref'); parser.add_argument('--archive-sha256')
    parser.add_argument('--library-ref'); parser.add_argument('--library-sha256')
    parser.add_argument('--ids', type=int, nargs='+')
    parser.add_argument('--original-trigger-id', type=int,
        help='Actual original ID to read from the same archive; --ids keeps the complete selected group. Defaults to the reference ID.')
    parser.add_argument('--parent-onset-from-trigger-ns', type=float)
    parser.add_argument('--draws-per-atom', type=int)
    parser.add_argument('--noise-seed-base', type=int)
    parser.add_argument('--batch-size', type=int, default=32)
    args = parser.parse_args()
    if args.stage == 'prepare':
        value = prepare(args.output,
            {'ref': args.full_context_ref, 'sha256': args.full_context_sha256},
            {'ref': args.archive_ref, 'sha256': args.archive_sha256},
            {'ref': args.library_ref, 'sha256': args.library_sha256}, selected_original_trigger_ids=args.ids,
            parent_onset_from_trigger_ns=args.parent_onset_from_trigger_ns, draws_per_atom=args.draws_per_atom,
            noise_seed_base=args.noise_seed_base, batch_size=args.batch_size, original_trigger_id=args.original_trigger_id)
    else:
        value = {'numerator': evaluate_numerator, 'selection': evaluate_selection,
                 'combine': combine, 'run': evaluate}[args.stage](args.output)
    print(json.dumps({key: value[key] for key in ('kind', 'status', 'original_trigger_id', 'source_mm', 'new_native', 'new_noise') if key in value}, allow_nan=False))


if __name__ == '__main__':
    main()
