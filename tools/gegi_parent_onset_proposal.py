"""Full-support numerical onset guidance for one complete source parent.

The physical onset law is the explicitly declared finite uniform prior. The
observed ADC enters only the proposal's projected Gaussian-residual fit. No
native worker, exact-bin likelihood, noise or selector is called here. Each
query uses the unchanged complete correlated parent response, including every
internal group delay; missing native responses remain unknown.
"""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path

import numpy as np

import gegi_digital_readout as digital
import gegi_full_context_proposal as projection
import gegi_known_history_context as known
import gegi_native_forward_refinement as forward
import gegi_parent_history_response as response_module
import scenario_workflow as W

KIND = 'gegi_complete_parent_onset_proposal_v1'
DRAW_KIND = KIND + '_draws'
PRIOR_KIND = 'uniform_finite_onset_ns'
UNIFORM_KIND = 'uniform'
GAUSSIAN_KIND = 'uniform_floor_truncated_gaussian'
DEFAULT_CONFIG = {'uniform_mass_fraction': .1, 'scale_multiplier': 1.,
    'minimum_scale_ns': .1, 'derivative_step_ns': .1,
    'xatol_ns': .01, 'maxiter': 128}
SCOPE = ('A finite uniform parent-onset prior and an observation-guided numerical proposal only. '
    'The complete independently declared parent, its source position, energies, internal times and '
    'positive prior mass are unchanged. Two-pole-projected Gaussian residuals are not exact-bin ADC '
    'likelihoods, physical posterior probabilities, arrival-rate estimates or calibrated uncertainty. '
    'The bounded scalar fit is local numerical guidance, not a global source/onset estimator. '
    'Unknown complete responses retain their original parent mass and an explicit uniform proposal; '
    'a zero-input response does not imply an absent trigger or zero selection probability.')


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _json(value):
    if isinstance(value, np.ndarray):
        return _json(value.tolist())
    if isinstance(value, np.generic):
        return _json(value.item())
    if isinstance(value, dict):
        return {key: _json(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json(item) for item in value]
    return value


def checked_config(config=None):
    config = {} if config is None else config
    if type(config) is not dict or set(config) - set(DEFAULT_CONFIG):
        raise ValueError('Use the declared onset-proposal numerical configuration fields.')
    result = {**DEFAULT_CONFIG, **config}
    if (type(result['maxiter']) is not int or result['maxiter'] < 1 or
        any(not _finite(result[key]) or result[key] <= 0. for key in result if key != 'maxiter') or
        result['uniform_mass_fraction'] >= 1.):
        raise ValueError('Use positive finite numerical scales/tolerances, maxiter>=1 and 0<uniform_mass_fraction<1.')
    return result


def _bounds(bounds):
    if (type(bounds) not in (list, tuple, np.ndarray) or len(bounds) != 2 or
        not all(_finite(_json(value)) for value in bounds)):
        raise ValueError('Declare finite [lo,hi] parent-onset bounds in ns relative to the original trigger.')
    lo, hi = map(float, bounds)
    if not lo < hi or not math.isfinite(hi-lo):
        raise ValueError('The finite parent-onset prior requires lo<hi and a finite positive width in ns.')
    return lo, hi


def _sources():
    return {name: W.sha(Path(__file__).with_name(name)) for name in (
        Path(__file__).name, 'gegi_parent_history_response.py', 'gegi_full_context_proposal.py',
        'gegi_native_forward_refinement.py', 'gegi_known_history_context.py', 'gegi_digital_readout.py')}


def _bindings(value):
    """Retain explicit file bindings without expanding any producer/native data."""
    result = {}
    def visit(item):
        if type(item) is dict:
            if set(item) == {'ref', 'sha256'}:
                previous = result.setdefault(item['ref'], deepcopy(item))
                if previous != item:
                    raise ValueError('An onset-guidance input path has conflicting hashes.')
            else:
                for child in item.values():
                    visit(child)
        elif type(item) is list:
            for child in item:
                visit(child)
    visit(value)
    return [result[key] for key in sorted(result)]


def fit(reader, parent_record, observed_volts, times_from_trigger_ns, *, trigger_time_ns,
        onset_prior_bounds_ns, observation_identity, config=None, checkpoint=None):
    """Return a serializable proposal; run only when explicitly requested.

    ``reader`` is an open ParentResponseReader for the independently declared
    complete library. ``onset`` is ns relative to the original trigger; each
    reader query uses ``trigger_time_ns+onset`` on its absolute acquisition
    clock. Supply original signed ADC-code centers ``codes*digital._LSB_V``
    without baseline subtraction. All34 original channels/times enter only
    this numerical fit. ``observation_identity`` must retain the bound ADC/archive/
    original-ID/clock contract; the actual values and times are also hashed.

    Optional ``checkpoint`` receives JSON-compatible progress after each new
    objective query and the final descriptor. No file is written here. Persist
    the completed descriptor before drawing; loading it and calling sample
    needs no repeated fit or native-response query.
    """
    from scipy.optimize import minimize_scalar
    import scipy

    config = checked_config(config); lo, hi = _bounds(onset_prior_bounds_ns)
    observed = np.asarray(observed_volts, dtype=float)
    times = np.asarray(times_from_trigger_ns, dtype=float)
    if (times.ndim != 1 or len(times) < 3 or not np.isfinite(times).all() or
        np.any(np.diff(times) <= 0.) or observed.shape != (34, len(times)) or
        not np.isfinite(observed).all() or not _finite(trigger_time_ns) or
        type(observation_identity) is not dict or not observation_identity):
        raise ValueError('Retain finite original full34 ADC volts, increasing sample times, trigger clock and bound observation identity.')
    codes = np.rint(observed/digital._LSB_V)
    if (np.any(codes < digital._ADC_MIN) or np.any(codes > digital._ADC_MAX) or
        not np.array_equal(codes*digital._LSB_V, observed)):
        raise ValueError('Use original signed-code quantization centers code*LSB_V, without baseline subtraction or an invented code offset.')
    if not isinstance(reader, response_module.ParentResponseReader):
        raise ValueError('Use the read-only complete-parent ParentResponseReader for onset guidance.')
    observation_identity = _json(deepcopy(observation_identity))
    # Canonical JSON checks also reject nonfinite identity fields before work.
    W.encoded(observation_identity)
    records = []; cache = {}; unavailable = []
    result = {'kind': KIND, 'status': 'fitting_numerical_guidance',
        'onset_coordinate': 'parent_onset_ns_relative_to_original_trigger',
        'prior': {'kind': PRIOR_KIND, 'bounds_ns': [lo, hi], 'log_density': -math.log(hi-lo),
            'measure': 'continuous_time_ns', 'observation_dependent': False},
        'proposal': {'kind': UNIFORM_KIND, 'uniform_mass_fraction': 1., 'mean_ns': None, 'scale_ns': None},
        'config': deepcopy(config), 'observation_identity': observation_identity,
        'observed_voltage_contract': {'digital_kind': digital.KIND,
            'digital_profile_sha256': digital.PROFILE_SHA256, 'adc_lsb_V': digital._LSB_V,
            'signed_code_range': [digital._ADC_MIN, digital._ADC_MAX],
            'quantization_center': 'original signed ADC code * adc_lsb_V; no code offset or baseline subtraction',
            'adc_convention': digital._PROFILE['adc_convention'],
            'analog_noise_rms_V': digital._PROFILE['optional_noise_rms_V'],
            'analog_noise_convention': digital._PROFILE['optional_noise_method'],
            'proposal_sigma_V': forward.SIGMA_V,
            'proposal_sigma_rule': 'sqrt(analog_noise_rms_V^2 + adc_lsb_V^2/12); Gaussian guidance only, not exact-bin scoring'},
        'fit': {'objective': 'squared_all34_two_pole_projected_residual_over_sigma_V',
            'sigma_V': forward.SIGMA_V, 'evaluations': records, 'optimizer': None,
            'stop_reason': None, 'local_metric': None},
        'scope': SCOPE, 'source_sha256': _sources(),
        'numerical_library_versions': {'numpy': np.__version__, 'scipy': scipy.__version__},
        'new_transport': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0}

    def publish():
        if checkpoint is not None:
            checkpoint(_json(deepcopy(result)))

    def evaluate(onset):
        onset = float(onset)
        if onset in cache:
            return cache[onset]
        if not lo <= onset <= hi:
            raise ValueError('The onset objective must stay within the unchanged finite physical prior.')
        receipt, mean = reader.sample(parent_record, times, trigger_time_ns=trigger_time_ns,
                                      parent_onset_absolute_ns=float(trigger_time_ns+onset))
        row = {'onset_from_trigger_ns': onset, 'parent_response_status': receipt['status'],
            'response_receipt_sha256': W.digest(receipt), 'chi2': None}
        residual = None
        if mean is None:
            row['unavailable_components'] = deepcopy(receipt['unavailable_components'])
            unavailable.append(deepcopy(row))
        else:
            mean = np.asarray(mean, dtype=float)
            if mean.shape != observed.shape or not np.isfinite(mean).all():
                raise ValueError('The qualified complete parent must retain finite full34 values at the original sample times.')
            residual = projection.project_two((mean-observed)/forward.SIGMA_V, times).ravel()
            cost = float(residual@residual)
            if not np.isfinite(residual).all() or not math.isfinite(cost):
                residual = None
                row['numerical_status'] = 'unavailable_nonfinite_projected_residual'
            else:
                row['chi2'] = cost
        records.append(row)
        cache[onset] = (receipt, residual, row)
        publish()
        return cache[onset]

    middle = lo+(hi-lo)/2.
    initial_receipt, initial_r, _ = evaluate(middle)
    identity = initial_receipt['identity']
    result['parent_identity'] = deepcopy(identity['parent'])
    result['response_identity'] = deepcopy(identity)
    result['initial_parent_response_receipt'] = deepcopy(initial_receipt)
    result['parent_response_status'] = initial_receipt['status']
    result['input_identity'] = {'source_library_binding': deepcopy(reader.library_binding),
        'parent': deepcopy(identity['parent']), 'native_response_identity': deepcopy(identity['native_response_identity']),
        'channels': deepcopy(identity['channels']), 'native_groups': deepcopy(identity['groups']),
        'reference_response_receipt_sha256': W.digest(initial_receipt),
        'response_source_sha256': deepcopy(initial_receipt['source_sha256']),
        'library_model_contract': deepcopy(identity['library_model_contract']),
        'coordinate_transform': deepcopy(identity['coordinate_transform']),
        'trigger_time_ns': float(trigger_time_ns), 'observed_volts_sha256': known._array_sha(observed),
        'observed_signed_int16_codes_sha256': digital.sha(np.asarray(codes, dtype='<i2', order='C')),
        'observed_voltage_contract': deepcopy(result['observed_voltage_contract']),
        'observed_full_shape': list(observed.shape),
        'sample_times_from_trigger_ns': times.tolist(),
        'sample_times_from_trigger_ns_sha256': known._array_sha(times),
        'observation_identity': deepcopy(observation_identity), 'prior': deepcopy(result['prior']),
        'config': deepcopy(config), 'source_sha256': deepcopy(result['source_sha256']),
        'numerical_library_versions': deepcopy(result['numerical_library_versions'])}
    result['input_identity_sha256'] = W.digest(result['input_identity'])
    result['input_bindings'] = _bindings(result['input_identity'])

    def finish(status, reason):
        result['status'] = status
        if unavailable:
            result['parent_response_status'] = 'unknown_parent_response'
        result['fit']['stop_reason'] = reason
        result['fit']['objective_evaluation_count'] = len(records)
        result['fit']['unavailable_responses'] = deepcopy(unavailable)
        result['proposal_definition'] = ('q(t)=epsilon/(hi-lo)+(1-epsilon)*TN(t;mean,scale,[lo,hi]); '
            'the Gaussian is normalized on the same finite prior interval.' if
            result['proposal']['kind'] == GAUSSIAN_KIND else
            'q(t)=p(t)=1/(hi-lo) on the unchanged finite prior interval; guidance status is explicit.')
        final = _json(result)
        validate(final)
        if checkpoint is not None:
            checkpoint(deepcopy(final))
        return final

    if initial_receipt['status'] == 'unknown_parent_response':
        return finish('uniform_unknown_parent_response', 'complete_parent_native_response_unknown')
    if initial_receipt['status'] == 'available_zero_input_response':
        result['fit']['onset_invariant_response'] = True
        return finish('uniform_zero_input_parent', 'positive_mass_zero_input_response_is_onset_invariant')
    if initial_r is None:
        return finish('uniform_unavailable_numerical_guidance', 'projected_residual_is_nonfinite')

    def objective(onset):
        receipt, residual, row = evaluate(onset)
        if residual is None:
            # Availability is onset invariant because Reader checks every group
            # even outside the sample window. Stop, preserving the whole parent.
            raise _GuidanceUnavailable(receipt['status'])
        return row['chi2']

    try:
        optimum = minimize_scalar(objective, method='bounded', bounds=(lo, hi),
            options={'xatol': config['xatol_ns'], 'maxiter': config['maxiter']})
        result['fit']['optimizer'] = {'method': 'scipy.optimize.minimize_scalar:bounded',
            'success': bool(optimum.success), 'status': int(optimum.status),
            'message': str(optimum.message), 'nfev': int(optimum.nfev),
            'x_ns': float(optimum.x), 'chi2': float(optimum.fun)}
        # Endpoints are physical support and receive the same fixed rule for
        # every parent; this does not choose/drop source parents or events.
        objective(lo); objective(hi)
        best_onset, (_, _, best_row) = min(
            ((onset, value) for onset, value in cache.items() if value[1] is not None),
            key=lambda item: (item[1][2]['chi2'], item[0]))
        result['fit'].update(best_onset_ns=best_onset, best_chi2=best_row['chi2'],
            best_response_receipt_sha256=best_row['response_receipt_sha256'],
            best_at_prior_boundary=best_onset in (lo, hi))
        step = min(config['derivative_step_ns'], (hi-lo)/2.)
        left, right = max(lo, best_onset-step), min(hi, best_onset+step)
        _, rleft, _ = evaluate(left); _, rright, _ = evaluate(right)
        if rleft is None or rright is None:
            raise _GuidanceUnavailable('unavailable_derivative_parent_response')
        jacobian = (rright-rleft)/(right-left)
        information = float(jacobian@jacobian)
        result['fit']['local_metric'] = {'definition': 'J_onset^T J_onset in ns^-2; projected Gaussian-residual proposal information only.',
            'finite_difference_nodes_ns': [left, right], 'information_per_ns2': information if math.isfinite(information) else None,
            'scale_rule': 'max(minimum_scale_ns,scale_multiplier/sqrt(information_per_ns2))',
            'one_sided_at_prior_boundary': left == best_onset or right == best_onset}
        if not math.isfinite(information) or information <= 0.:
            return finish('uniform_uninformative_residual_metric', 'nonpositive_or_nonfinite_local_onset_information')
        scale = max(config['minimum_scale_ns'], config['scale_multiplier']/math.sqrt(information))
        if not math.isfinite(scale):
            return finish('uniform_uninformative_residual_metric', 'nonfinite_local_gaussian_scale')
        result['proposal'] = {'kind': GAUSSIAN_KIND, 'uniform_mass_fraction': config['uniform_mass_fraction'],
            'mean_ns': best_onset, 'scale_ns': scale}
        return finish('available_gaussian_residual_guidance', 'bounded_optimizer_converged' if optimum.success else
                      'bounded_optimizer_stopped_at_configured_numerical_limit')
    except _GuidanceUnavailable as error:
        return finish('uniform_unknown_parent_response' if unavailable else 'uniform_unavailable_numerical_guidance', str(error))


class _GuidanceUnavailable(Exception):
    """Internal stop of numerical guidance; never a new physical failure type."""


def validate(proposal):
    """Validate a saved descriptor without loading native or observation files."""
    if type(proposal) is not dict or proposal.get('kind') != KIND:
        raise ValueError('Use a saved complete-parent onset proposal descriptor.')
    prior = proposal['prior']; lo, hi = _bounds(prior['bounds_ns'])
    config = checked_config(proposal['config']); shape = proposal['proposal']
    if (prior.get('kind') != PRIOR_KIND or prior.get('observation_dependent') is not False or
        prior.get('log_density') != -math.log(hi-lo) or
        proposal.get('onset_coordinate') != 'parent_onset_ns_relative_to_original_trigger' or
        proposal.get('input_identity_sha256') != W.digest(proposal['input_identity']) or
        proposal['input_identity']['prior'] != prior or proposal['input_identity']['config'] != config or
        proposal['input_identity']['parent'] != proposal['parent_identity'] or
        proposal['input_identity']['observed_voltage_contract'] != proposal['observed_voltage_contract'] or
        proposal['input_identity']['observation_identity'] != proposal['observation_identity']):
        raise ValueError('The onset prior and complete parent/observation/numerical input identity must remain unchanged.')
    if shape.get('kind') == UNIFORM_KIND:
        if shape != {'kind': UNIFORM_KIND, 'uniform_mass_fraction': 1., 'mean_ns': None, 'scale_ns': None}:
            raise ValueError('Explicit uniform guidance has no fitted Gaussian shape.')
    elif shape.get('kind') == GAUSSIAN_KIND:
        if (not _finite(shape.get('mean_ns')) or not lo <= shape['mean_ns'] <= hi or
            not _finite(shape.get('scale_ns')) or shape['scale_ns'] < config['minimum_scale_ns'] or
            shape.get('uniform_mass_fraction') != config['uniform_mass_fraction']):
            raise ValueError('Retain the bounded Gaussian mean, positive scale and declared positive uniform floor.')
    else:
        raise ValueError('Only explicit uniform or uniform-floor truncated-Gaussian onset guidance is supported.')
    W.encoded(proposal)
    return proposal


def _log_density(proposal, onsets, *, prior_only):
    validate(proposal)
    values = np.asarray(onsets, dtype=float)
    if not np.isfinite(values).all():
        raise ValueError('Evaluate onset densities only at finite ns coordinates.')
    lo, hi = proposal['prior']['bounds_ns']; log_uniform = proposal['prior']['log_density']
    inside = (values >= lo) & (values <= hi)
    shape = proposal['proposal']
    result = np.full(values.shape, log_uniform, dtype=float)
    if not prior_only and shape['kind'] == GAUSSIAN_KIND:
        from scipy.stats import truncnorm
        mean, scale, epsilon = shape['mean_ns'], shape['scale_ns'], shape['uniform_mass_fraction']
        gaussian = truncnorm.logpdf(values, (lo-mean)/scale, (hi-mean)/scale, loc=mean, scale=scale)
        result = np.logaddexp(math.log(epsilon)+log_uniform, math.log1p(-epsilon)+gaussian)
    result = np.where(inside, result, -np.inf)
    return float(result) if values.ndim == 0 else result


def log_prior(proposal, onsets):
    """Uniform physical-prior log density per ns; -inf outside [lo,hi]."""
    return _log_density(proposal, onsets, prior_only=True)


def log_q(proposal, onsets):
    """Actual normalized proposal log density per ns, including its floor."""
    return _log_density(proposal, onsets, prior_only=False)


def sample(proposal, *, count, seed):
    """Draw seeded onset guidance only, returning actual log(p/q) per draw."""
    validate(proposal)
    if type(count) is not int or count < 1 or type(seed) is not int or seed < 0:
        raise ValueError('Declare a positive onset draw count and nonnegative integer PCG64 seed.')
    rng = np.random.Generator(np.random.PCG64(seed))
    lo, hi = proposal['prior']['bounds_ns']; shape = proposal['proposal']
    if shape['kind'] == UNIFORM_KIND:
        values = rng.uniform(lo, hi, size=count)
        uniform = np.ones(count, dtype=bool)
    else:
        from scipy.stats import truncnorm
        uniform = rng.random(count) < shape['uniform_mass_fraction']
        values = np.empty(count)
        values[uniform] = rng.uniform(lo, hi, size=int(uniform.sum()))
        gaussian_count = int((~uniform).sum())
        if gaussian_count:
            mean, scale = shape['mean_ns'], shape['scale_ns']
            values[~uniform] = truncnorm.rvs((lo-mean)/scale, (hi-mean)/scale,
                loc=mean, scale=scale, size=gaussian_count, random_state=rng)
    lp = log_prior(proposal, values); lq = log_q(proposal, values)
    if not np.isfinite(lp).all() or not np.isfinite(lq).all():
        raise ValueError('Every drawn onset must have finite unchanged prior and actual proposal log density.')
    return {'kind': DRAW_KIND, 'proposal_sha256': W.digest(proposal), 'count': count, 'seed': seed,
        'generator': 'numpy.random.Generator(PCG64)',
        'numpy_version': np.__version__,
        'onset_coordinate': proposal['onset_coordinate'], 'prior': deepcopy(proposal['prior']),
        'draws': [{'ordinal': index, 'onset_from_trigger_ns': float(onset),
            'proposal_component': 'uniform' if uniform[index] else 'truncated_gaussian',
            'log_prior': float(lp[index]), 'log_q': float(lq[index]),
            'log_prior_minus_log_q': float(lp[index]-lq[index])} for index, onset in enumerate(values)],
        'new_transport': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0,
        'scope': 'Seeded numerical importance-proposal draws only; preserve each original parent prior separately.'}
