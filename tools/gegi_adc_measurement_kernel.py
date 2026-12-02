"""Full-record quantized-Gaussian response on a finite saved-history support.

The numerator and selected mass describe the same normal ADC candidate rule.
These are conditional saved-history probabilities, not photon/source efficiency.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import platform

import numpy as np

import gegi_adc_selection_response as selection
import gegi_digital_readout as digital
import gegi_event_store as storage
import gegi_exposure_stream as exposure
import gegi_streaming_readout as streaming
import scenario_workflow as W

KIND = 'gegi_finite_history_adc_measurement_kernel_v1'
PLAN_KIND = 'gegi_adc_measurement_kernel_plan_v1'
SIGMA_V = digital._PROFILE['optional_noise_rms_V']


def adc_log_probabilities(codes, mean_V):
    """Exact bin masses, with infinite clipping tails and stable CDF differences.

    Noise is the declared pre-ADC 15 microvolt Gaussian only. Ties to even have
    zero measure; no independent quantization-variance term is added.
    """
    from scipy.special import log_ndtr
    codes = np.asarray(codes); mean = np.asarray(mean_V, dtype=float)
    if (codes.dtype.kind not in 'iu' or np.any(codes < digital._ADC_MIN) or np.any(codes > digital._ADC_MAX)
            or not np.isfinite(mean).all()):
        raise ValueError('Use finite analog means and original in-range integer ADC codes.')
    codes, mean = np.broadcast_arrays(codes, mean)
    low = np.where(codes == digital._ADC_MIN, -np.inf, (codes.astype(float)-.5)*digital._LSB_V)
    high = np.where(codes == digital._ADC_MAX, np.inf, (codes.astype(float)+.5)*digital._LSB_V)
    a, b = (low-mean)/SIGMA_V, (high-mean)/SIGMA_V
    # Reflect positive intervals into the lower tail instead of subtracting two
    # floating-point CDFs indistinguishable from one.
    positive = a > 0.
    lo = log_ndtr(np.where(positive, -b, a)); hi = log_ndtr(np.where(positive, -a, b))
    with np.errstate(divide='ignore', invalid='ignore'):
        result = hi+np.log(-np.expm1(lo-hi))
    if not np.isfinite(result).all():
        raise ValueError('ADC interval probability could not be resolved numerically.')
    return result


def analog_mean(components, *, live_time_ns, adc_phase_ns):
    """Use the original unquantized ADCExposure analog, with a zero preamble."""
    source = exposure.ADCExposure([(c['native'], c['onset_ns'], c['scale']) for c in components],
                                 live_time_ns=live_time_ns, phase_ns=adc_phase_ns)
    times = source.sample_time_ns(np.arange(source.live_samples))
    return np.concatenate((np.zeros((34, exposure.PREAMBLE_SAMPLES)), source._analog(times)), axis=1)


def record_log_likelihood(codes, components, *, live_time_ns, adc_phase_ns):
    mean = analog_mean(components, live_time_ns=live_time_ns, adc_phase_ns=adc_phase_ns)
    if np.asarray(codes).shape != mean.shape or mean.shape[0] != 34:
        raise ValueError('Likelihood requires the complete all34 record including the normal quiet preamble.')
    values = adc_log_probabilities(codes, mean)
    return {'log_probability': float(values.sum()), 'per_contact_log_probability': values.sum(axis=1).tolist(),
            'preamble_log_probability': float(values[:, :exposure.PREAMBLE_SAMPLES].sum()),
            'live_log_probability': float(values[:, exposure.PREAMBLE_SAMPLES:].sum()),
            'sample_codes': int(values.size), 'frames_including_preamble': mean.shape[1],
            'analog_mean_sha256': storage.sha(np.asarray(mean, dtype='<f8', order='C').tobytes())}


def measured_selected_mass(result, phase):
    rows = [r for r in result['trials'] if r['adc_phase_ns'] == phase]
    if not rows:
        raise ValueError('The declared phase has no original selection-response trials.')
    n = len(rows); kept = sum(r['retained_at_least_one'] is True for r in rows)
    unknown = sum(r['retained_at_least_one'] is None for r in rows)
    reported = [r for r in result.get('by_adc_phase', []) if r['adc_phase_ns'] == phase]
    return {'declared_trials': n, 'retained_trials': kept, 'unknown_trials': unknown,
            'estimate': None if unknown else kept/n, 'bounds': [kept/n, (kept+unknown)/n],
            'trial_ids': [r['trial_id'] for r in rows],
            'original_phase_sampling_uncertainty': reported[0] if len(reported) == 1 else None,
            'bounds_scope': 'Identification bounds for unresolved original trial outcomes, not a sampling confidence interval.',
            'scope': 'Original fixed-phase conditional noise Monte Carlo estimate. All failed/null trials remain in the denominator; known 0/N is not known-zero true retention.'}


def _weights(values):
    weights = np.asarray(values, dtype=float)
    if (weights.ndim != 1 or not len(weights) or not np.isfinite(weights).all() or np.any(weights < 0.) or
            not math.isclose(math.fsum(weights), 1., rel_tol=0., abs_tol=1e-12)):
        raise ValueError('Declare nonnegative preselection weights summing to one; do not renormalize selected histories.')
    return weights


def finite_mixture(log_probabilities, weights, selected_masses, *, observation_selected):
    """1[S(Y)] sum w_h P(Y|h), divided only by the matched selected mass."""
    from scipy.special import logsumexp
    weights = _weights(weights); logs = np.asarray(log_probabilities, dtype=float)
    if (logs.shape != weights.shape or len(selected_masses) != len(weights) or
            not np.isfinite(logs).all() or np.any(logs > 0.) or
            type(observation_selected) is not bool):
        raise ValueError('Declare matched finite-history probabilities and nonnegative preselection weights summing to one.')
    for mass in selected_masses:
        low, high = mass['bounds']
        if not 0. <= low <= high <= 1.:
            raise ValueError('Retain valid original selected-mass uncertainty bounds.')
        if mass['estimate'] is not None and not low <= mass['estimate'] <= high:
            raise ValueError('Selected-mass estimate differs from its original identification bounds.')
    active = weights > 0.
    raw = float(logsumexp(logs[active]+np.log(weights[active])))
    lower = math.fsum(w*m['bounds'][0] for w,m in zip(weights, selected_masses, strict=True))
    upper = math.fsum(w*m['bounds'][1] for w,m in zip(weights, selected_masses, strict=True))
    known = all(m['estimate'] is not None for w,m in zip(weights, selected_masses, strict=True) if w > 0.)
    mass = math.fsum(w*m['estimate'] for w,m in zip(weights, selected_masses, strict=True) if w > 0.) if known else None
    return {'preselection_weights': weights.tolist(), 'raw_mixture_log_probability': raw,
            'observation_selected': observation_selected,
            'selected_numerator_log_probability': raw if observation_selected else None,
            'selected_numerator_status': 'positive' if observation_selected else 'zero_by_observed_selection',
            'matched_selected_mass_estimate': mass,
            'matched_selected_mass_unknown_trial_identification_bounds': [lower, upper],
            'normalizer_uncertainty_scope': 'Noise Monte Carlo sampling uncertainty remains separately in each component Wilson interval. Weighted identification bounds do not constitute a joint 95% interval.',
            'conditional_selected_log_probability': raw-math.log(mass) if observation_selected and mass is not None and mass > 0. else None,
            'conditional_status': ('zero_by_observed_selection' if not observation_selected else
                                   'computed_with_noise_MC_normalizer_estimate' if mass is not None and mass > 0. else
                                   'unknown_selected_mass' if mass is None else 'undefined_zero_empirical_mass'),
            'numerator_rule': 'No per-history retention factor is multiplied into P(Y|history). ADC likelihood is exact under the nominal model; conditional normalization uses an estimated selected mass, not an exactly normalized proof over all ADC records.'}


def _bound(binding):
    return selection._bound(binding)


def _load_support(plan):
    if plan.get('kind') != PLAN_KIND:
        raise ValueError('Select a finite-history ADC measurement plan.')
    phase = plan['adc_phase_ns']
    if type(phase) not in (int, float) or not math.isfinite(phase) or not 0 <= phase < digital._DT:
        raise ValueError('Declare one fixed ADC phase.')
    rows = []; ids = []; conditions = None; channels = None
    current_sources = selection.producer_hashes()
    for item in plan['histories']:
        document = W.read(_bound(item['history'])); declared = selection._trials(W.read(_bound(item['trials'])))
        old = W.read(_bound(item['selection']))
        if (document['history_id'] != item['history_id'] or old['history_id'] != item['history_id'] or
                old['input_sha256'] != {'history': item['history']['sha256'], 'trials': item['trials']['sha256']} or
                len(declared) != len(old['trials']) or any(any(r[k] != t[k] for k in t)
                    for r,t in zip(old['trials'], declared, strict=True))):
            raise ValueError('Original history/trial/selection identities differ.')
        for name, digest in old['producer_sha256'].items():
            if name != 'gegi_adc_selection_response.py' and current_sources.get(name) != digest:
                raise ValueError('Original readout/selector producer changed: '+name)
        components, geometry, provenance = selection.load_history(document)
        contract = {key: document.get(key, default) for key,default in
                    (('electronics_initial_state', None), ('live_time_ns', None), ('trigger_profile', 'standard'), ('readout_settings', {}))}
        if contract['electronics_initial_state'] != selection.QUIET_START:
            raise ValueError('The finite-history likelihood requires the declared quiet initial state.')
        if conditions is not None and (contract != conditions or geometry != channels):
            raise ValueError('Mixture histories must share recording, phase, channels and selector settings.')
        conditions, channels = contract, geometry
        rows.append({'item': item, 'document': document, 'declared': declared, 'selection': old,
                     'components': components, 'channels': geometry, 'provenance': provenance,
                     'selected_mass': measured_selected_mass(old, phase)})
        ids.append(item['history_id'])
    if not rows or len(ids) != len(set(ids)):
        raise ValueError('Declare distinct finite-support history IDs.')
    _weights([r['item']['preselection_weight'] for r in rows])
    return rows


def _record_chain(codes):
    """Reuse the normal stream's exact digest operation on recovered frames."""
    digest = object.__new__(streaming.StreamingReadout); digest._digest_chain = bytes(32); digest._digest_blocks = 0
    raw = np.asarray(codes.T, dtype='<i2', order='C').tobytes(); size = streaming.DIGEST_BLOCK_FRAMES*34*2
    for start in range(0, len(raw), size):
        digest._chain_block(raw[start:start+size])
    return digest._digest_chain.hex(), digest._digest_blocks


def replay_trial(support, trial_id):
    """Recover one old draw through the same normal selector and verify it exactly."""
    old = [r for r in support['selection']['trials'] if r['trial_id'] == trial_id]
    declared = [r for r in support['declared'] if r['trial_id'] == trial_id]
    if len(old) != 1 or len(declared) != 1 or old[0]['execution_status'] != 'completed':
        raise ValueError('Choose one completed original trial; never fabricate an ADC record for a failed trial.')
    blocks = []
    def receive(trial, first, code):
        if trial['trial_id'] != trial_id:
            raise ValueError('Recovered ADC block changed original trial identity.')
        blocks.append((first, code.copy()))
    document = support['document']
    replay = selection.evaluate_history(history_id=document['history_id'], components=support['components'],
        channels=support['channels'], trials=declared, live_time_ns=document['live_time_ns'],
        electronics_initial_state=document['electronics_initial_state'], trigger_profile=document.get('trigger_profile', 'standard'),
        readout_settings=document.get('readout_settings'), input_provenance=support['provenance'], on_adc_block=receive)
    actual = replay['trials'][0]
    first = -exposure.PREAMBLE_SAMPLES; cursor = first
    for index, code in blocks:
        if index != cursor or code.shape[0] != 34:
            raise ValueError('Recovered full ADC record has a missing/overlapping block or channel.')
        cursor += code.shape[1]
    codes = np.asarray(np.concatenate([code for _,code in blocks], axis=1), dtype='<i2', order='C')
    stats = actual['readout_statistics']; chain, count = _record_chain(codes)
    if (chain != stats['adc_digest']['chain_sha256'] or count != stats['adc_digest']['blocks'] or
            codes.shape[1] != stats['adc_digest']['frames_including_preamble'] or
            stats['adc_digest'] != old[0]['readout_statistics']['adc_digest']):
        raise ValueError('Recovered full-record ADC chain differs from its original receipt.')
    for trigger in actual['triggers']:
        ctx = trigger['context']; left, right = ctx['first_sample_index']-first, ctx['stop_sample_index']-first
        if storage.sha(codes[:, left:right].tobytes()) != trigger['adc_context_sha256']:
            raise ValueError('Recovered original candidate context samples changed.')
    if actual != old[0]:
        raise ValueError('Full ADC chain is exact but original scalar trial record differs: '+
                         str(_first_difference(old[0], actual)))
    return codes, actual, {'original_selection_helper_sha256': support['selection']['producer_sha256']['gegi_adc_selection_response.py'],
        'replay_selection_helper_sha256': replay['producer_sha256']['gegi_adc_selection_response.py'],
        'original_trial_exactly_reproduced': True, 'full_record_chain_exact': True, 'all_context_samples_exact': True}


def _first_difference(expected, actual, path='$'):
    if type(expected) is dict and type(actual) is dict:
        if expected.keys() != actual.keys():
            return {'path': path, 'expected_keys': sorted(expected), 'actual_keys': sorted(actual)}
        for key in expected:
            if expected[key] != actual[key]:
                return _first_difference(expected[key], actual[key], path+'.'+key)
    elif type(expected) is list and type(actual) is list:
        if len(expected) != len(actual):
            return {'path': path, 'expected_length': len(expected), 'actual_length': len(actual)}
        for index, (left, right) in enumerate(zip(expected, actual, strict=True)):
            if left != right:
                return _first_difference(left, right, path+f'[{index}]')
    return {'path': path, 'expected': expected, 'actual': actual}


def capture(plan_path, history_id, trial_id, output):
    """Capture on the original runtime, separately from optional SciPy scoring."""
    plan_path, output = Path(plan_path), Path(output).resolve()
    if not output.is_relative_to(W.ROOT/'.local') or output.exists():
        raise ValueError('Use a new project-local output directory and retain original scientific data.')
    plan_sha = W.sha(plan_path); plan = W.read(plan_path); support = _load_support(plan)
    chosen = [r for r in support if r['item']['history_id'] == history_id]
    if len(chosen) != 1:
        raise ValueError('Observation history is outside the declared finite support.')
    old = [r for r in chosen[0]['declared'] if r['trial_id'] == trial_id]
    if len(old) != 1 or old[0]['adc_phase_ns'] != plan['adc_phase_ns']:
        raise ValueError('Observation must have the explicitly declared fixed ADC phase.')
    codes, observation, proof = replay_trial(chosen[0], trial_id)
    if W.sha(plan_path) != plan_sha:
        raise ValueError('Finite-history plan changed during ADC capture.')
    for row in support:
        for name in ('history', 'trials', 'selection'):
            _bound(row['item'][name])
        for name in ('native_store', 'native_ready', 'native_complete'):
            _bound(row['document'][name])
    output.mkdir(parents=True)
    path = output/'adc-record.npz'
    with path.open('xb') as stream:
        np.savez_compressed(stream, adc_codes=codes)
    result = {'kind': KIND+'_capture', 'history_id': history_id, 'trial_id': trial_id, 'adc_phase_ns': plan['adc_phase_ns'],
        'plan': {'ref': str(plan_path), 'sha256': plan_sha},
        'full_adc': {'ref': path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(path),
                    'codes_sha256': storage.sha(codes.tobytes()), 'dtype': '<i2', 'shape': list(codes.shape),
                    'first_sample_index': -exposure.PREAMBLE_SAMPLES, 'all_contact_ids': list(digital.CONTACT_IDS),
                    'sample_period_ns': digital._DT},
        'original_observation': observation, 'replay_proof': proof,
        'runtime': {'python': platform.python_version(), 'numpy': np.__version__},
        'producer_sha256': {**selection.producer_hashes(), Path(__file__).name: W.sha(__file__)}}
    with (output/'observation.json').open('xb') as stream:
        stream.write(storage.encoded(result)+b'\n')
    return output/'observation.json'


def score_capture(plan_path, capture_path, output):
    """Read preserved ADC samples; no noise/readout replay during this stage."""
    import scipy
    plan_path, capture_path, output = Path(plan_path), Path(capture_path), Path(output).resolve()
    if not output.is_relative_to(W.ROOT/'.local') or (output/'measurement-kernel.json').exists():
        raise ValueError('Keep previous kernel results and use a project-local output directory.')
    plan_sha = W.sha(plan_path); capture_sha = W.sha(capture_path)
    plan = W.read(plan_path); observed = W.read(capture_path)
    if (observed['kind'] != KIND+'_capture' or observed['plan']['sha256'] != plan_sha or
            observed['adc_phase_ns'] != plan['adc_phase_ns'] or
            observed['full_adc']['first_sample_index'] != -exposure.PREAMBLE_SAMPLES or
            observed['full_adc']['all_contact_ids'] != list(digital.CONTACT_IDS) or
            observed['full_adc']['sample_period_ns'] != digital._DT or observed['full_adc']['dtype'] != '<i2'):
        raise ValueError('Captured full-record observation differs from the declared plan/layout.')
    adc_path = _bound(observed['full_adc'])
    with np.load(adc_path, allow_pickle=False) as archive:
        codes = archive['adc_codes']
    if (codes.dtype != np.dtype('<i2') or list(codes.shape) != observed['full_adc']['shape'] or
            storage.sha(codes.tobytes()) != observed['full_adc']['codes_sha256']):
        raise ValueError('Preserved complete ADC samples changed.')
    support = _load_support(plan)
    origin = [r for r in support if r['item']['history_id'] == observed['history_id']]
    original = [r for row in origin for r in row['selection']['trials'] if r['trial_id'] == observed['trial_id']]
    if len(original) != 1 or original[0] != observed['original_observation']:
        raise ValueError('Captured observation no longer matches the original trial and all measured features.')
    chain, blocks = _record_chain(codes); digest = original[0]['readout_statistics']['adc_digest']
    if chain != digest['chain_sha256'] or blocks != digest['blocks'] or codes.shape[1] != digest['frames_including_preamble']:
        raise ValueError('Captured original full-record ADC chain changed.')
    evaluated = []
    for row in support:
        evaluated.append({'history_id': row['item']['history_id'], 'preselection_weight': row['item']['preselection_weight'],
            'likelihood': record_log_likelihood(codes, row['components'], live_time_ns=row['document']['live_time_ns'], adc_phase_ns=plan['adc_phase_ns']),
            'measured_selected_mass': row['selected_mass']})
    mixture = finite_mixture([r['likelihood']['log_probability'] for r in evaluated],
        [r['preselection_weight'] for r in evaluated], [r['measured_selected_mass'] for r in evaluated],
        observation_selected=original[0]['retained_at_least_one'])
    if (W.sha(plan_path) != plan_sha or W.sha(capture_path) != capture_sha or
            W.sha(adc_path) != observed['full_adc']['sha256']):
        raise ValueError('Finite plan, capture receipt or preserved ADC changed during scoring.')
    for row in support:
        for name in ('history', 'trials', 'selection'):
            _bound(row['item'][name])
        for name in ('native_store', 'native_ready', 'native_complete'):
            _bound(row['document'][name])
    output.mkdir(parents=True, exist_ok=True)
    result = {'kind': KIND, 'history_id': observed['history_id'], 'trial_id': observed['trial_id'], 'adc_phase_ns': plan['adc_phase_ns'],
        'plan': {'ref': str(plan_path), 'sha256': plan_sha}, 'finite_support': plan['histories'],
        'capture_binding': {'ref': str(capture_path), 'sha256': capture_sha}, 'full_adc': observed['full_adc'],
        'original_observation': original[0], 'replay_proof': observed['replay_proof'], 'cross_history': evaluated, 'mixture': mixture,
        'noise_model': {'sigma_V': SIGMA_V, 'independent': 'all contacts and sample indices, including preamble',
                       'bin_model': 'interior (k-0.5,k+0.5)*LSB; rail bins extend to infinity',
                       'quantization_variance_added': False},
        'producer_sha256': {**selection.producer_hashes(), Path(__file__).name: W.sha(__file__)},
        'capture_runtime': observed['runtime'],
        'scoring_runtime': {'python': platform.python_version(), 'numpy': np.__version__, 'scipy': scipy.__version__},
        'scope': 'Finite saved-history conditional measurement model at one fixed phase and quiet start. Full ADC probability includes selection-correlated noise. Selected mass is the matching original conditional trial estimate/bounds, not photon/source efficiency or source position response.'}
    with (output/'measurement-kernel.json').open('xb') as stream:
        stream.write(storage.encoded(result)+b'\n')
    return {'kind': KIND, 'history_id': observed['history_id'], 'trial_id': observed['trial_id'], 'output': str(output),
            'sha256': W.sha(output/'measurement-kernel.json'), 'replay_proof': observed['replay_proof'], 'mixture': mixture,
            'cross_history_log_probabilities': {r['history_id']: r['likelihood']['log_probability'] for r in evaluated}}


def run(plan_path, history_id, trial_id, output):
    captured = capture(plan_path, history_id, trial_id, output)
    return score_capture(plan_path, captured, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True); parser.add_argument('--history-id')
    parser.add_argument('--trial-id'); parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('all', 'capture', 'score'), default='all')
    parser.add_argument('--capture', type=Path, help='Existing observation.json for scoring without replay')
    args = parser.parse_args()
    if args.stage == 'score':
        if args.capture is None:
            parser.error('The scoring stage requires --capture observation.json.')
        result = score_capture(args.plan, args.capture, args.output)
    else:
        if args.history_id is None or args.trial_id is None:
            parser.error('Capture requires the original --history-id and --trial-id.')
        result = (run(args.plan, args.history_id, args.trial_id, args.output) if args.stage == 'all' else
                  {'capture': str(capture(args.plan, args.history_id, args.trial_id, args.output))})
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
