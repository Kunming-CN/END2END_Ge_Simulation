"""Normalized continuous Student-t guidance for one fixed photon-chain stratum.

Read only the sealed fit's CURRENT accepted point and complete projected
Jacobian. C=(J.T J)^-1 uses the existing scaled-SVD inverse, without ridge or
pseudoinverse; the Student-t scale is C*scale_multiplier^2, matching the old
proposal_model convention. C is local Gaussian inverse curvature, not posterior
covariance. A t covariance exists only for df>2 and equals df/(df-2) times scale.
The center is a location parameter (a t mean only for df>1).

Only one fixed source/line/original atom/N/branch/order/cell stratum is modeled.
No discrete prior or mixture is created. All continuous coordinates have full
real support; original fit bounds are never sampling cuts, rejection rules or
normalization factors. No fit, native, density, ADC or physics support is rerun.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
import platform

import numpy as np

import gegi_photon_chain_fit as fit
import scenario_workflow as W

KIND = 'gegi_fixed_stratum_photon_chain_student_t_proposal_v1'
FIT_KIND = 'gegi_declared_photon_chain_fit_v1'
SCOPE = ('A normalized numerical continuous proposal only for one declared fixed source/line/'
    'original empirical atom/N/branch/physical order/cell stratum. Original fit stopping/unknown '
    'states and all original observation/native identities remain. Local inverse curvature and '
    'Student-t scale are not calibrated source/posterior uncertainty. Full continuous support '
    'is retained outside the fit box; target physics decides zero/unknown later without deleting '
    'draws. No line/atom/N/order/source prior, accepted-sample normalization, fallback or outlier '
    'mixture, new fit/native/ADC score or scientific convergence is supplied.')


class _Unavailable(ValueError):
    pass


def _need(condition, message):
    if not condition:
        raise _Unavailable(message)


def _positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0.


def proposal_model(root, fit_complete_binding, *, df, scale_multiplier):
    """Return a JSON model or explicit unavailable state; never fill missing J."""
    if not _positive(df) or not _positive(scale_multiplier):
        raise ValueError('Explicitly declare positive finite Student-t df and scale_multiplier')
    root = Path(root).resolve(); files = {}; documents = {}
    base = {'kind': KIND, 'status': 'unavailable_saved_fit_inputs', 'fit_complete': deepcopy(fit_complete_binding),
        'df': float(df), 'scale_multiplier': float(scale_multiplier), 'center': None,
        'gaussian_inverse_curvature': None, 'student_t_scale_matrix': None,
        'local_metric_diagnostics': None, 'input_bindings': [],
        'source_sha256': {'tools/'+Path(__file__).name: W.sha(__file__),
            'tools/gegi_photon_chain_fit.py': W.sha(fit.__file__)}, 'scope': SCOPE}

    def bound(item):
        _need(type(item) is dict and set(item) == {'ref', 'sha256'}, 'Use exact saved-fit ref/SHA256 bindings')
        path = W.safe_path(root, item['ref'])
        if item['ref'] not in files:
            _need(path.is_file() and W.sha(path) == item['sha256'], 'A bound saved-fit input is missing or changed: '+item['ref'])
            files[item['ref']] = deepcopy(item)
        else:
            _need(files[item['ref']] == item, 'A saved-fit path has conflicting hashes')
        return path

    def read(item):
        path = bound(item)
        if item['ref'] not in documents:
            documents[item['ref']] = W.read(path)
        return documents[item['ref']]

    try:
        complete = read(fit_complete_binding)
        _need(complete['kind'] == FIT_KIND and complete['status'] == 'completed_numerical_proposal_accuracy_unresolved',
            'Bind the sealed fixed-chain numerical fit, including its unresolved state')
        plan = read(complete['plan']); wrapper = read(complete['result']); state = wrapper['result']
        checkpoint = read(wrapper['checkpoint']); declaration = plan['configuration']; original_declaration = read(plan['declaration'])
        _need(plan['kind'] == FIT_KIND+'_plan' and wrapper['kind'] == FIT_KIND+'_result' and
            wrapper['plan'] == checkpoint['plan'] == complete['plan'] and
            checkpoint['kind'] == FIT_KIND+'_checkpoint' and checkpoint['solver_state'] == state and
            state['kind'] == fit.KIND and state['phase'] == 'finished' and
            complete['optimization_status'] == state['optimization_status'] and
            original_declaration == declaration and complete['artifacts']['checkpoint.json'] == wrapper['checkpoint'] and
            complete['artifacts']['result.json'] == complete['result'] and
            complete['artifacts']['accepted-arrays'] == checkpoint['arrays'],
            'The result/checkpoint/accepted arrays must identify one current accepted fit state')
        binding = state['input_binding']; identity = binding['identity']
        binding_sha = sha256(json.dumps(binding, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
        _need(state['input_binding_sha256'] == binding_sha and
            identity == state['identity'] and identity['plan'] == complete['plan'] and
            identity['original_trigger_id'] == declaration['original_trigger_id'] == complete['original_trigger_id'] and
            identity['observation_identity'] == plan['observation_identity'] and
            identity['native_response_identity'] == plan['native_response_identity'] and
            identity['kernel'] == declaration['kernel'] and identity['atom_identity'] == declaration['atom_identity'] and
            identity['clock_contract'] == plan['clock_contract'] == wrapper['clock_contract'] == complete['clock_contract'] and
            all(binding[key] == declaration[key] for key in ('vertex_count', 'branch', 'source_mm',
                'incident_keV', 'atom_identity', 'electron_rest_keV', 'cells', 'interaction_order', 'parameter_scales')) and
            binding['bounds'] == declaration['free_bounds'] and binding['config'] == state['config'] == plan['config'] and
            binding['sigma_V'] == plan['sigma_V'] and
            binding['observed_volts_sha256'] == plan['observed_volts_sha256'] and
            binding['sample_times_ns_sha256'] == fit._hash_array(plan['sample_times_ns']),
            'Retain exact source/line/atom/N/order/cells, original ADC clock/native identity, scales and fit target')
        for item in complete['artifacts'].values():
            bound(item)
        bound(plan['observation']); bound(plan['native_request'])
        base.update(fit_plan=deepcopy(complete['plan']), fit_result=deepcopy(complete['result']),
            fit_checkpoint=deepcopy(wrapper['checkpoint']), accepted_arrays=deepcopy(checkpoint['arrays']),
            original_trigger_id=declaration['original_trigger_id'], fit_completion_status=complete['status'],
            fit_scientific_status=wrapper['scientific_status'], fit_solver_kind=state['kind'],
            fit_algorithm_identity=state['algorithm_identity'],
            identity=deepcopy(identity), fit_input_binding_sha256=state['input_binding_sha256'],
            fit_optimization_status=state['optimization_status'], fit_stop_reason=state['stop_reason'],
            fit_accepted_response_status=state['accepted_response_status'],
            fit_native_failure=deepcopy(state['native_failure']), linearization_pending=state['linearization_pending'],
            stratum={key: deepcopy(declaration[key]) for key in
                ('source_mm', 'incident_keV', 'atom_identity', 'vertex_count', 'branch', 'interaction_order', 'cells')},
            parameter_order=deepcopy(state['parameter_order']), parameter_units=deepcopy(state['parameter_units']),
            parameter_scales=deepcopy(state['parameter_scales']), center=deepcopy(state['accepted_free_vector']),
            original_fit_bounds=deepcopy(binding['bounds']), original_fit_status_preserved=True,
            continuous_measure='Product of ordered Cartesian position d3r for every vertex, terminal dE only for escape, and first-interaction onset dt; fixed original atom counting coordinate is not sampled.',
            proposal_support='Full R^d, untruncated and not conditioned on fit bounds or physical/native support.',
            scale_definition='student_t_scale_matrix=gaussian_inverse_curvature*scale_multiplier^2; no df-dependent covariance-to-scale conversion is inserted.',
            student_t_covariance_factor=float(df/(df-2.)) if df > 2. else None,
            student_t_covariance_definition='df/(df-2)*student_t_scale_matrix when df>2; undefined as a finite covariance for df<=2.',
            center_definition='Current accepted free-vector location, with no GN shift; not a t mean for df<=1 or a source posterior estimate.')
        if state['linearization_pending'] or state['accepted_response_status'] != 'available':
            base.update(status='unavailable_current_linearization', reason='The accepted point has pending/missing native linearization; no earlier point or new native calculation is substituted.')
            return {**base, 'input_bindings': list(files.values())}
        with np.load(bound(checkpoint['arrays']), allow_pickle=False) as archive:
            hashes = json.loads(archive['metadata_utf8'].tobytes())
            arrays = {key: archive[key].copy() if key in archive else None for key in fit.ARRAY_NAMES}
        _need(hashes == state['current_arrays_sha256'] == fit._array_hashes(arrays),
            'The saved current arrays changed their canonical identities')
        dimension = len(state['accepted_free_vector']); n = declaration['vertex_count']; t = len(plan['sample_times_ns'])
        shapes = {'free_vector': (dimension,), 'point5N': (5*n,), 'embedding': (5*n, dimension),
            'prediction_volts': (34, t), 'residual': (34*t,), 'projected_jacobian': (34*t, dimension),
            'raw_jacobian_V': (34*t, 5*n), 'jacobian_free_V': (34*t, dimension)}
        _need(all(value is not None and value.shape == shapes[key] and np.isfinite(value).all() for key, value in arrays.items()) and
            arrays['free_vector'].tolist() == state['accepted_free_vector'] and arrays['point5N'].tolist() == state['accepted_point5N'] and
            state['embedding_metadata']['free_vector'] == state['accepted_free_vector'],
            'Use a complete finite Jacobian at this exact accepted point; missing or stale arrays are unavailable')
        scales = np.asarray(state['parameter_scales'], dtype=float)
        _need(scales.shape == (dimension,) and np.isfinite(scales).all() and np.all(scales > 0.),
            'Keep the original finite positive free-parameter scales')
        import gegi_conditional_proposal_metric as metric
        covariance, diagnostic = metric._covariance(arrays['projected_jacobian'], scales)
        base['source_sha256']['tools/gegi_conditional_proposal_metric.py'] = W.sha(metric.__file__)
        base['local_metric_diagnostics'] = diagnostic
        if covariance is None:
            base.update(status='unavailable_rank_deficient_current_metric', reason='The unchanged scaled-SVD inverse has no full-rank covariance; no ridge/pseudoinverse/fallback is used.')
            return {**base, 'input_bindings': list(files.values())}
        with np.errstate(over='ignore', under='ignore', invalid='ignore'):
            scale = covariance*float(scale_multiplier)*float(scale_multiplier)
        _need(np.isfinite(covariance).all() and np.isfinite(scale).all(), 'The Gaussian inverse curvature or scaled t shape is not finitely representable')
        try:
            np.linalg.cholesky(scale)
        except np.linalg.LinAlgError:
            base.update(status='unavailable_nonpositive_student_t_scale', reason='The computed scale is not numerically positive definite; no jitter/eigen repair is applied.')
            return {**base, 'input_bindings': list(files.values())}
        import gegi_latent_history_proposal as proposal
        base['source_sha256']['tools/gegi_latent_history_proposal.py'] = W.sha(proposal.__file__)
        base.update(status='available_numerical_student_t_proposal', gaussian_inverse_curvature=covariance.tolist(),
            student_t_scale_matrix=scale.tolist(), normalized_logpdf_kernel='gegi_latent_history_proposal.student_t_logpdf',
            metric_definition='Local Gaussian inverse projected-GN curvature in the original free units; numerical proposal guidance, not posterior covariance.')
    except (_Unavailable, OSError, KeyError, ValueError, W.ControlError, np.linalg.LinAlgError) as error:
        base.update(status='unavailable_saved_current_metric', reason=str(error))
    return {**base, 'input_bindings': list(files.values())}


def _available(model):
    if model.get('kind') != KIND or model.get('status') != 'available_numerical_student_t_proposal':
        raise ValueError('An unavailable current-point proposal cannot be evaluated or sampled')
    center = np.asarray(model['center'], dtype=float); scale = np.asarray(model['student_t_scale_matrix'], dtype=float)
    if (center.ndim != 1 or len(center) != len(model['parameter_order']) or not np.isfinite(center).all() or
        scale.shape != (len(center), len(center)) or not np.isfinite(scale).all() or not _positive(model['df'])):
        raise ValueError('Keep the finite original free-vector location, positive Student-t df and exact scale')
    return center, scale


def logq(model, free_vector):
    """Normalized continuous log density, never clipped or support-rejected."""
    center, scale = _available(model)
    import gegi_latent_history_proposal as proposal
    value = float(proposal.student_t_logpdf(free_vector, center, scale, model['df']))
    if not math.isfinite(value):
        raise ValueError('The finite full-support Student-t log density is numerically unavailable, not physical zero')
    return value


def sample(model, draw_count, seed):
    """Retain every independent original index, including numeric failures."""
    center, scale = _available(model)
    if type(draw_count) is not int or draw_count <= 0 or type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError('Explicitly declare a positive draw count and uint64 seed, without a count ceiling')
    lower = np.linalg.cholesky(scale); rng = np.random.Generator(np.random.PCG64(seed))
    before = deepcopy(rng.bit_generator.state); model_sha = W.digest(model); rows = []
    for index in range(draw_count):
        z = rng.standard_normal(len(center)); chi2 = float(rng.chisquare(model['df']))
        value = None; density = None; reason = None
        if chi2 > 0. and math.isfinite(chi2):
            with np.errstate(over='ignore', under='ignore', divide='ignore', invalid='ignore'):
                trial = center+lower@z/math.sqrt(chi2/model['df'])
            if np.isfinite(trial).all():
                value = trial.tolist()
                try:
                    density = logq(model, trial)
                except (ValueError, np.linalg.LinAlgError, W.ControlError) as error:
                    reason = str(error)
            else:
                reason = 'The original continuous draw is outside finite machine representation; it is retained, not resampled.'
        else:
            reason = 'The original chi-square draw is numerically zero/nonfinite; it is retained, not resampled.'
        rows.append({'sample_id': f'{KIND}:{model_sha}:{seed}:{index}', 'sample_index': index, 'seed': seed,
            'proposal_sha256': model_sha, 'status': 'drawn' if density is not None else 'unavailable_numerical_draw',
            'free_vector': value, 'logq_continuous': density, 'standard_normal': z.tolist(),
            'chi_square': chi2 if math.isfinite(chi2) else None, 'reason': reason,
            'physical_support_status': 'not_evaluated', 'native_status': 'not_requested'})
    return {'kind': KIND+'_samples', 'status': 'samples_retained' if all(row['status'] == 'drawn' for row in rows)
        else 'samples_retained_with_numerical_unavailable', 'proposal': deepcopy(model), 'proposal_sha256': model_sha,
        'stratum': deepcopy(model['stratum']), 'declared_samples': draw_count, 'seed': seed,
        'rng_kind': 'numpy.random.PCG64', 'numpy_version': np.__version__, 'python_version': platform.python_version(),
        'rng_before': before, 'rng_after': deepcopy(rng.bit_generator.state), 'samples': rows,
        'denominator_rule': 'Keep the original draw_count for this single fixed stratum; no physical/box rejection, accepted-sample renormalization or discrete prior is applied.',
        'new_native': 0, 'new_transport': 0, 'new_adc_scores': 0, 'scope': SCOPE}
