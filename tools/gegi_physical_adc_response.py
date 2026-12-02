"""Normal ADC response for an explicit weighted two-interaction history measure.

Raw per-emitted-photon Sobol weights remain raw. Missing native, physical and
selection mass is retained; no available-history renormalization is applied.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import platform

import numpy as np

import gegi_adc_measurement_kernel as kernel
import gegi_adc_selection_response as selection
import gegi_event_store as storage
import scenario_workflow as W

KIND = 'gegi_weighted_physical_adc_response_v1'
INDEX_KIND = 'gegi_physical_adc_history_index_v1'
MEASURE_KIND = 'gegi_empirical_physical_history_measure_v1'
WEIGHTS = ('proposal_weight', 'per_emitted_photon_weight', 'unresolved_proposal_weight',
           'per_emitted_photon_unknown_weight')


def _write_new(path, value):
    with Path(path).open('xb') as stream:
        stream.write(storage.encoded(value)+b'\n')


def _weight_audit(rows, proposal_count):
    for row in rows:
        if any(type(row[k]) not in (int, float) or not math.isfinite(row[k]) or row[k] < 0. for k in WEIGHTS):
            raise ValueError('Keep finite nonnegative original physical weights, including unknown-weight bounds.')
        for raw, divided in (('proposal_weight', 'per_emitted_photon_weight'),
                             ('unresolved_proposal_weight', 'per_emitted_photon_unknown_weight')):
            if not math.isclose(row[divided], row[raw]/proposal_count, rel_tol=1e-12, abs_tol=0.):
                raise ValueError('Physical weight does not equal its declared original proposal weight/N.')
    return {'proposal_count': proposal_count, 'history_records': len(rows),
            'sum_proposal_weight': math.fsum(r['proposal_weight'] for r in rows),
            'sum_per_emitted_photon_weight': math.fsum(r['per_emitted_photon_weight'] for r in rows),
            'sum_unresolved_proposal_weight': math.fsum(r['unresolved_proposal_weight'] for r in rows),
            'sum_per_emitted_photon_unknown_weight_upper': math.fsum(r['per_emitted_photon_unknown_weight'] for r in rows),
            'by_branch': {branch: {'records': sum(r['branch'] == branch for r in rows),
                'known_weight': math.fsum(r['per_emitted_photon_weight'] for r in rows if r['branch'] == branch),
                'unknown_weight_upper': math.fsum(r['per_emitted_photon_unknown_weight'] for r in rows if r['branch'] == branch)}
                for branch in ('absorption', 'escape')},
            'weight_rule': 'per_emitted_photon_weight was already proposal_weight/N in the physical measure; never divide by N again.',
            'count_rule': 'Absorption/escape rows are alternative integration branches of original Sobol proposals, not additional emitted photons.'}


def load_index(path):
    path = Path(path); document = W.read(path)
    if document.get('kind') != INDEX_KIND:
        raise ValueError('Select the explicit physical-to-native ADC history index.')
    measure = W.read(selection._bound(document['physical_histories']))
    n = document['proposal_count']
    if (measure.get('kind') != MEASURE_KIND or type(n) is not int or n <= 0 or measure['proposal_count'] != n or
            len(document['histories']) != len(measure['histories'])):
        raise ValueError('The index does not retain the complete original physical-history measure.')
    ids = []
    for row, physical in zip(document['histories'], measure['histories'], strict=True):
        if (row['branch'] not in ('absorption', 'escape') or
                any(row[key] != physical[key] for key in ('history_id', 'sobol_row_index', 'branch', *WEIGHTS)) or
                row['measure_status'] != physical['status'] or row['status'] not in ('available', 'unknown_native')):
            raise ValueError('Physical history ordering, identity, status or raw weight was changed by the native bridge.')
        ids.append(row['history_id'])
    if len(ids) != len(set(ids)):
        raise ValueError('Physical history IDs must remain unique.')
    audit = _weight_audit(document['histories'], n)
    return document, measure, audit


def capture_targets(rows):
    """Choose before native availability/noise; never substitute a successful rise."""
    result = []
    for branch in ('absorption', 'escape'):
        first = next((r for r in rows if r['branch'] == branch and r['per_emitted_photon_weight'] > 0.), None)
        result.append({'branch': branch, 'history_id': first['history_id'] if first else None,
            'trial_id': first['history_id']+':noise-0' if first else None,
            'status': 'predeclared' if first else 'no_positive_weight_history',
            'choice_rule': 'First positive original physical row before native/selection availability; no fallback.'})
    return result


def _capture(output, ordinal, target, trial, blocks):
    """Preserve the chosen full record once, using original digest operations."""
    cursor = -kernel.exposure.PREAMBLE_SAMPLES
    for first, code in blocks:
        if first != cursor or code.shape[0] != 34:
            raise ValueError('Chosen ADC blocks have missing/overlapping frames or changed channels.')
        cursor += code.shape[1]
    if not blocks:
        return {**target, 'status': 'unknown_no_adc_blocks', 'trial_execution_status': trial['execution_status']}
    codes = np.asarray(np.concatenate([code for _,code in blocks], axis=1), dtype='<i2', order='C')
    path = output/f'capture-{ordinal:04d}.npz'
    with path.open('xb') as stream:
        np.savez_compressed(stream, adc_codes=codes)
    result = {**target, 'status': 'partial_unknown_trial', 'trial_execution_status': trial['execution_status'],
        'full_adc': {'ref': path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(path),
            'codes_sha256': storage.sha(codes.tobytes()), 'dtype': '<i2', 'shape': list(codes.shape),
            'first_sample_index': -kernel.exposure.PREAMBLE_SAMPLES,
            'all_contact_ids': list(kernel.digital.CONTACT_IDS), 'sample_period_ns': kernel.digital._DT}}
    if trial['execution_status'] != 'completed':
        return result
    chain, count = kernel._record_chain(codes); digest = trial['readout_statistics']['adc_digest']
    if (chain != digest['chain_sha256'] or count != digest['blocks'] or
            codes.shape[1] != digest['frames_including_preamble']):
        raise ValueError('Chosen complete ADC differs from its normal-readout chain.')
    for trigger in trial['triggers']:
        context = trigger['context']
        lo = context['first_sample_index']+kernel.exposure.PREAMBLE_SAMPLES
        hi = context['stop_sample_index']+kernel.exposure.PREAMBLE_SAMPLES
        if storage.sha(codes[:, lo:hi].tobytes()) != trigger['adc_context_sha256']:
            raise ValueError('Chosen ADC context differs from its original all34 sample digest.')
    result.update(status='captured_complete', full_record_chain_exact=True, all_context_samples_exact=True)
    return result


def _history_inputs(row, adc):
    document = W.read(selection._bound(row['history']))
    declared = selection._trials(W.read(selection._bound(row['trials'])))
    if (document['history_id'] != row['history_id'] or document['live_time_ns'] != adc['live_time_ns'] or
            document['electronics_initial_state'] != selection.QUIET_START or
            document.get('trigger_profile', 'standard') != adc.get('trigger_profile', 'standard') or
            document.get('readout_settings', {}) != adc.get('readout_settings', {}) or
            len(declared) != adc['noise_draws'] or any(r['adc_phase_ns'] != adc['adc_phase_ns'] for r in declared) or
            len(document['components']) != 1 or document['components'][0]['onset_ns'] != adc['first_interaction_onset_ns'] or
            document['components'][0]['scale'] != 1. or document['components'][0]['event_id'] != row['native_event_ordinal'] or
            document['components'][0]['group_id'] != 0 or
            declared[0]['trial_id'] != row['history_id']+':noise-0'):
        raise ValueError('History/trials differ from the explicit quiet recording, phase, draw count or draw00 identity.')
    components, channels, provenance = selection.load_history(document)
    return document, declared, components, channels, provenance


def select_batch(index_path, output):
    index_path, output = Path(index_path), Path(output).resolve()
    if not index_path.resolve().is_relative_to(W.ROOT) or not output.is_relative_to(W.ROOT/'.local') or output.exists():
        raise ValueError('Use a new project-local batch output; never overwrite scientific records.')
    index_sha = W.sha(index_path); plan, measure, audit = load_index(index_path)
    targets = capture_targets(plan['histories']); output.mkdir(parents=True)
    state = {'kind': KIND, 'status': 'selection_running', 'input_index': {'ref': index_path.resolve().relative_to(W.ROOT).as_posix(), 'sha256': index_sha},
        'physical_histories': plan['physical_histories'], 'adc': plan['adc'], 'weight_audit': audit,
        'physical_measure_census': measure.get('line_census'), 'physical_weight_summary': measure.get('weight_summary'),
        'captures': targets, 'histories': [], 'runtime': {'python': platform.python_version(), 'numpy': np.__version__},
        'producer_sha256': {**selection.producer_hashes(), Path(__file__).name: W.sha(__file__)},
        'scope': 'Coarse finite Sobol estimator of the declared single-photon point-deposit two-interaction model. First-interaction onset is conditional; no transport, native solve, source fitting or converged efficiency claim.'}
    # The same compact index records the predeclared observation IDs before noise.
    W.write(output/'response-index.json', state)
    seen_seeds = set(); seen_trial_ids = set(); common_channels = None
    for ordinal, original in enumerate(plan['histories']):
        row = {**original, 'response_available': False, 'selection': None, 'selected_mass': None, 'error': None}
        target = next((r for r in targets if r['history_id'] == row['history_id']), None)
        if row['status'] != 'available':
            if target is not None:
                target.update(status='unknown_native_history', native_failure=row.get('native_failure'))
        else:
            blocks = []
            try:
                document, declared, components, channels, provenance = _history_inputs(row, plan['adc'])
                if common_channels is not None and channels != common_channels:
                    raise ValueError('Physical histories must share the same original all34 channel geometry/selector contract.')
                common_channels = channels
                row['response_available'] = True
                ids = {r['trial_id'] for r in declared}; seeds = {r['noise_seed'] for r in declared}
                if len(seeds) != len(declared) or ids & seen_trial_ids or seeds & seen_seeds:
                    raise ValueError('Explicit independent noise trial IDs/seeds must be unique across physical histories.')
                seen_trial_ids |= ids; seen_seeds |= seeds
                def sink(trial, first, code):
                    if target is not None and trial['trial_id'] == target['trial_id']:
                        blocks.append((first, code.copy()))
                result = selection.evaluate_history(history_id=row['history_id'], components=components, channels=channels,
                    trials=declared, live_time_ns=document['live_time_ns'],
                    electronics_initial_state=document['electronics_initial_state'],
                    trigger_profile=document.get('trigger_profile', 'standard'), readout_settings=document.get('readout_settings'),
                    input_provenance=provenance, on_adc_block=sink if target is not None else None)
                result['input_sha256'] = {'history': row['history']['sha256'], 'trials': row['trials']['sha256']}
                for binding in (row['history'], row['trials'], *(document[name] for name in ('native_store', 'native_ready', 'native_complete'))):
                    selection._bound(binding)
                path = output/f'history-{ordinal:04d}.selection.json'; _write_new(path, result)
                row['selection'] = {'ref': path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(path)}
                row['selected_mass'] = kernel.measured_selected_mass(result, plan['adc']['adc_phase_ns'])
                if target is not None:
                    actual = next(r for r in result['trials'] if r['trial_id'] == target['trial_id'])
                    captured = _capture(output, ordinal, target, actual, blocks)
                    target.clear(); target.update(captured)
            except Exception as error:
                row['error'] = {'type': type(error).__name__, 'message': str(error)}
                if row['selection'] is None:
                    row['response_available'] = False
                if target is not None and target['status'] == 'predeclared':
                    target.update(status='unknown_history_or_capture', error=row['error'])
                    failed_path = output/f'capture-{ordinal:04d}.npz'
                    if failed_path.is_file():
                        target['unverified_adc_failure_artifact'] = {'ref': failed_path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(failed_path)}
        state['histories'].append(row); W.write(output/'response-index.json', state)
    if W.sha(index_path) != index_sha:
        raise ValueError('Physical ADC input index changed during selection.')
    audit_after = _weight_audit(state['histories'], plan['proposal_count'])
    if audit_after != audit:
        raise ValueError('Original physical weight/census changed during selection.')
    state.update(status='selection_complete', weight_audit=audit_after)
    W.write(output/'response-index.json', state)
    return output/'response-index.json'


def physical_mixture(rows, log_probabilities, *, observation_selected):
    """Raw physical numerator and matching selected mass, without dropping unknowns."""
    from scipy.special import logsumexp
    if type(observation_selected) is not bool:
        raise ValueError('Use the actual completed observation selection decision.')
    terms = []; missing_numerator = 0.; unknown_native = 0.; unknown_selection = 0.
    known_denominator = []; lower = []; upper = []; physical_unknown = 0.
    for row in rows:
        w = row['per_emitted_photon_weight']; physical_unknown += row['per_emitted_photon_unknown_weight']
        if not math.isfinite(w) or w < 0. or not math.isfinite(row['per_emitted_photon_unknown_weight']) or row['per_emitted_photon_unknown_weight'] < 0.:
            raise ValueError('Raw known/unknown physical weights must stay finite and nonnegative.')
        if not w:
            continue
        value = log_probabilities.get(row['history_id'])
        if value is None:
            missing_numerator += w
        else:
            if not math.isfinite(value) or value > 0.:
                raise ValueError('Physical ADC likelihood must be a finite log probability.')
            terms.append(math.log(w)+value)
        mass = row.get('selected_mass')
        if not row['response_available'] or mass is None:
            unknown_native += w; lower.append(0.); upper.append(w)
        else:
            lo, hi = mass['bounds']
            if not 0. <= lo <= hi <= 1.:
                raise ValueError('Keep valid original conditional selection identification bounds.')
            if mass['estimate'] is not None and not lo <= mass['estimate'] <= hi:
                raise ValueError('Physical history selection estimate differs from its original trial bounds.')
            lower.append(w*lo); upper.append(w*hi)
            if mass['estimate'] is None:
                unknown_selection += w
            else:
                known_denominator.append(w*mass['estimate'])
    log_known = float(logsumexp(terms)) if terms else None
    numerator_missing_upper = math.fsum((missing_numerator, physical_unknown))
    log_upper = (float(logsumexp([v for v in (log_known, math.log(numerator_missing_upper) if numerator_missing_upper else None) if v is not None]))
                 if log_known is not None or numerator_missing_upper else None)
    denominator_known = math.fsum(known_denominator)
    denominator_bounds = [math.fsum(lower), math.fsum((*upper, physical_unknown))]
    all_known = not any(v > 0. for v in (physical_unknown, missing_numerator, unknown_native, unknown_selection))
    conditional = None; algebra = None
    if all_known and observation_selected and denominator_known > 0. and log_known is not None:
        conditional = log_known-math.log(denominator_known)
        total = math.fsum(r['per_emitted_photon_weight'] for r in rows)
        normalized_log = float(logsumexp([math.log(r['per_emitted_photon_weight']/total)+log_probabilities[r['history_id']]
                                         for r in rows if r['per_emitted_photon_weight'] > 0.]))
        normalized_mass = denominator_known/total
        alternate = normalized_log-math.log(normalized_mass)
        algebra = {'raw_total_weight': total, 'conditional_raw_log_probability': conditional,
                   'conditional_unit_weight_log_probability': alternate, 'absolute_difference': abs(conditional-alternate),
                   'scope': 'Diagnostic only when every positive physical/native/selection weight is known; raw weights remain the reported estimator.'}
        if abs(conditional-alternate) > 1e-10:
            raise ValueError('Raw physical and diagnostic normalized-weight conditional algebra differ.')
    return {'raw_physical_weight_sum': math.fsum(r['per_emitted_photon_weight'] for r in rows),
        'known_raw_log_probability_contribution': log_known,
        'observation_selected': observation_selected,
        'known_selected_numerator_log_contribution': log_known if observation_selected else None,
        'selected_numerator_log_bounds': {'lower': log_known if observation_selected else None,
            'upper': log_upper if observation_selected else None, 'null_means_zero_mass': True},
        'selected_numerator_status': 'known_plus_missing_bound' if observation_selected else 'zero_by_observed_selection',
        'missing_numerator_weight_upper_bound': numerator_missing_upper if observation_selected else 0.,
        'unknown_physical_exit_weight_upper': physical_unknown, 'unknown_native_or_response_weight': unknown_native,
        'unknown_selection_weight': unknown_selection,
        'known_denominator_MC_estimate_contribution': denominator_known,
        'denominator_unknown_trial_or_history_identification_bounds': denominator_bounds,
        'denominator_MC_estimate': denominator_known if all_known else None,
        'conditional_selected_log_probability': conditional,
        'conditional_status': ('unknown_positive_missing_weight' if not all_known else 'zero_by_observed_selection' if not observation_selected else
                               'computed_with_coarse_physical_and_noise_MC_estimates' if conditional is not None else 'undefined_zero_estimated_selected_mass'),
        'all_known_normalized_weight_algebra': algebra,
        'uncertainty_scope': 'History/failed-trial bounds are identification bounds, not confidence intervals. Component Wilson intervals retain independent noise MC uncertainty separately; no weighted joint95 or Sobol convergence claim.',
        'numerator_rule': '1[S(Y)] sum_h per_emitted_photon_weight[h] P(Y|h); never multiply history retention into the numerator again.'}


def score_batch(response_index_path, output):
    import scipy
    response_index_path, output = Path(response_index_path), Path(output).resolve()
    if not output.is_relative_to(W.ROOT/'.local') or (output/'physical-response.json').exists():
        raise ValueError('Use a project-local score directory and preserve previous physical responses.')
    state_sha = W.sha(response_index_path); state = W.read(response_index_path)
    if state.get('kind') != KIND or state['status'] != 'selection_complete':
        raise ValueError('Select a completed compact physical ADC response index.')
    plan_path = selection._bound(state['input_index'])
    plan, _, audit = load_index(plan_path)
    if audit != state['weight_audit'] or len(plan['histories']) != len(state['histories']):
        raise ValueError('Complete physical weight/census audit differs from the saved selection batch.')
    loaded = {}; records = {}
    for original, row in zip(plan['histories'], state['histories'], strict=True):
        if any(original[k] != row[k] for k in ('history_id', 'branch', *WEIGHTS)):
            raise ValueError('Physical history or raw mass changed after selection.')
        if row['selection'] is not None:
            result = W.read(selection._bound(row['selection']))
            mass = kernel.measured_selected_mass(result, plan['adc']['adc_phase_ns'])
            if mass != row['selected_mass']:
                raise ValueError('Saved history selection estimator/uncertainty changed.')
            records[row['history_id']] = result
        if row['response_available']:
            loaded[row['history_id']] = _history_inputs(row, plan['adc'])
    observations = []
    for capture in state['captures']:
        if capture['status'] != 'captured_complete':
            observations.append({'capture': capture, 'status': 'unknown_observation', 'cross_history': [], 'physical_response': None})
            continue
        path = selection._bound(capture['full_adc'])
        with np.load(path, allow_pickle=False) as archive:
            codes = archive['adc_codes']
        if (codes.dtype != np.dtype('<i2') or list(codes.shape) != capture['full_adc']['shape'] or
                storage.sha(codes.tobytes()) != capture['full_adc']['codes_sha256']):
            raise ValueError('Captured physical ADC samples changed.')
        actual = next(r for r in records[capture['history_id']]['trials'] if r['trial_id'] == capture['trial_id'])
        chain, blocks = kernel._record_chain(codes); digest = actual['readout_statistics']['adc_digest']
        if chain != digest['chain_sha256'] or blocks != digest['blocks'] or codes.shape[1] != digest['frames_including_preamble']:
            raise ValueError('Captured physical record differs from its normal ADC chain.')
        likelihoods = {}; cross = []
        for row in state['histories']:
            value = None; error = None
            if row['history_id'] in loaded:
                try:
                    document, _, components, _, _ = loaded[row['history_id']]
                    value = kernel.record_log_likelihood(codes, components, live_time_ns=document['live_time_ns'], adc_phase_ns=plan['adc']['adc_phase_ns'])
                except Exception as exc:
                    error = {'type': type(exc).__name__, 'message': str(exc)}
            likelihoods[row['history_id']] = None if value is None else value['log_probability']
            cross.append({'history_id': row['history_id'], 'branch': row['branch'], 'likelihood': value,
                          'per_emitted_photon_weight': row['per_emitted_photon_weight'], 'error': error})
        response = physical_mixture(state['histories'], likelihoods, observation_selected=actual['retained_at_least_one'])
        observations.append({'capture': capture, 'status': response['conditional_status'], 'cross_history': cross, 'physical_response': response})
    if W.sha(response_index_path) != state_sha:
        raise ValueError('Physical response index changed during scoring.')
    output.mkdir(parents=True, exist_ok=True)
    result = {'kind': KIND+'_score', 'response_index': {'ref': str(response_index_path), 'sha256': state_sha},
        'weight_audit': audit, 'history_selection': [{'history_id': r['history_id'], 'selection': r['selection'],
            'response_available': r['response_available'], 'selected_mass': r['selected_mass'], 'error': r['error']} for r in state['histories']],
        'observations': observations, 'selection_runtime': state['runtime'],
        'scoring_runtime': {'python': platform.python_version(), 'numpy': np.__version__, 'scipy': scipy.__version__},
        'producer_sha256': {**selection.producer_hashes(), Path(kernel.__file__).name: W.sha(kernel.__file__), Path(__file__).name: W.sha(__file__)},
        'scope': state['scope']}
    _write_new(output/'physical-response.json', result)
    return {'output': str(output/'physical-response.json'), 'sha256': W.sha(output/'physical-response.json'),
            'weight_audit': audit, 'observations': [{'history_id': r['capture']['history_id'], 'status': r['status'],
                                                    'physical_response': r['physical_response']} for r in observations]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('all', 'select', 'score'), default='all')
    args = parser.parse_args()
    if args.stage == 'score':
        result = score_batch(args.index, args.output)
    else:
        indexed = select_batch(args.index, args.output)
        result = ({'response_index': str(indexed), 'sha256': W.sha(indexed)} if args.stage == 'select' else
                  score_batch(indexed, args.output))
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
