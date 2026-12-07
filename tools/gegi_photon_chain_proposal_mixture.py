"""A declared numerical mixture of saved normalized photon-chain Student-t q's.

An independently bound target model supplies the fixed physical stratum and
original observation/response/clock identity.  Component sources, lines, atoms,
orders and cells describe guidance origins only.  They never create target
priors or separate event denominators: q(x)=sum(alpha_k*t_k(x)) corrects ONE
independently evaluated target at each retained draw.  No component is selected
by truth, an outlier, or a target score.  Every positive declared component must
be available; an unavailable component makes the complete mixture unavailable.

Log densities delegate to the existing normalized Student-t providers and the
existing multimode stable log-sum.  Sampling uses their unchanged normal/chi2
Student-t transform in one PCG64 stream, with an explicit component uniform in
that same stream.  It never invokes a component's independent seeded sampler.
No fit, SVD, derivative, ridge, physical density, native, ADC or noise is run.
The distinct physical-mixture kind additionally accepts a bounded box/ray base;
only that branch uses its external-stream raw-uniform draw implementation.
"""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path
import platform

import numpy as np

import gegi_photon_chain_proposal as single
import gegi_photon_chain_saved_proposal as saved
import scenario_workflow as W

KIND = 'gegi_declared_photon_chain_student_t_mixture_v1'
DECLARATION_KIND = KIND+'_declaration'
AVAILABLE = 'available_numerical_student_t_proposal'
MIXED_KIND = 'gegi_declared_photon_chain_physical_mixture_v1'
MIXED_DECLARATION_KIND = MIXED_KIND+'_declaration'
MIXED_AVAILABLE = 'available_numerical_continuous_proposal'
MIXED_SOURCE_KIND = 'declared_continuous_physical_model_mixture'
SAVED_DONOR_KIND = 'gegi_saved_photon_chain_student_t_donor_v1'
PHYSICAL_KIND = 'gegi_fixed_atom_box_ray_proposal_v1'
PHYSICAL_AVAILABLE = 'available_numerical_physical_proposal'
SCOPE = ('A complete explicitly weighted numerical full-support continuous mixture, '
    'not a source/line/atom/N/order prior or a mixture of physical target integrals. '
    'The independently declared target model supplies one fixed stratum. All '
    'component origins, unresolved fits and declared weights remain. No truncation, '
    'target self-normalization, component dropping, fallback, new fitting/native/ADC '
    'calculation, calibrated uncertainty or scientific convergence is supplied.')


class _Unavailable(ValueError):
    pass


def _need(condition, message):
    if not condition:
        raise _Unavailable(message)


def _positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0.


def _logsum(values):
    from gegi_multimode_latent_proposal import _logsum as stable_logsum
    return stable_logsum(values)


def _provider(model):
    if model.get('kind') == single.KIND:
        return single
    if model.get('kind') == saved.KIND:
        return saved
    if model.get('kind') == SAVED_DONOR_KIND:
        import gegi_photon_chain_saved_donor as donor
        return donor
    if model.get('kind') == PHYSICAL_KIND:
        import gegi_photon_chain_physical_proposal as physical
        return physical
    raise _Unavailable('Bind an existing normalized Student-t guide or explicit bounded physical base; no nested/unknown model is substituted')


def _continuous(model):
    provider = _provider(model)
    return model if provider is single else provider._continuous(model)


def _metadata(model, read, bound):
    """Read actual target/component metadata; never construct a q or target."""
    provider = _provider(model)
    if model.get('kind') == PHYSICAL_KIND:
        _need(model.get('donor_only') is True and model.get('target_model_eligible') is False,
            'The bounded physical base is a numerical component, never a replacement physical target')
        for item in model['input_bindings']:
            bound(item)
        for ref, digest in model['source_sha256'].items():
            bound({'ref':ref, 'sha256':digest})
        return None, deepcopy(model['compatibility_contract']), {
            'proposal_source_kind': 'bounded_physical_numerical_component',
            'guidance_origin': deepcopy(model['guidance_origin'])}
    if model.get('kind') == SAVED_DONOR_KIND:
        _need(model.get('donor_only') is True and model.get('target_model_eligible') is False,
            'A legacy saved shape must retain its donor-only identity without an invented target atom or fit')
        return None, deepcopy(model['compatibility_contract']), {
            'proposal_source_kind': 'saved_shape_donor_only', 'guidance_origin': deepcopy(model['guidance_origin'])}
    identity = model['identity']; stratum = model['stratum']
    if provider is saved:
        inputs = deepcopy(model['source_inputs'])
        _need(inputs['source_provenance']['saved_case_complete'] == model['saved_case_complete'],
            'The saved metric target/source contract lost its actual case binding')
        observation = inputs['observation_identity']; adc = inputs['source_adc_identity']
        measured = read(observation['candidate_observation'])
        archive = inputs['archive']; code_sha = adc['archive_adc_sha256']
        record_sha = measured['archive_record_sha256']; shape = observation['full_shape']
        times_sha = observation['sample_times_ns_sha256']; volts_sha = observation['observed_volts_sha256']
        provenance = {'proposal_source_kind': 'saved_bounded_native_case', 'fit_complete': None,
            'saved_case_complete': deepcopy(model['saved_case_complete']), 'fit_plan': None}
        _need(measured['original_trigger_id'] == model['original_trigger_id'] and
            measured['archive_adc_sha256'] == code_sha, 'The saved metric observation belongs to another original ADC')
    else:
        plan = read(model['fit_plan']); declaration = plan['configuration']
        _need(plan['kind'] == single.FIT_KIND+'_plan' and
            identity['observation_identity'] == plan['observation_identity'] and
            identity['native_response_identity'] == plan['native_response_identity'] and
            identity['clock_contract'] == plan['clock_contract'] and
            plan['clock_contract']['source_to_first_flight_added'] is False,
            'The saved chain target metadata has another fit-plan/first-onset clock identity')
        inputs = {'kernel': deepcopy(declaration['kernel']), 'geometry': deepcopy(declaration['geometry']),
            'native_request': deepcopy(declaration['native_request']), 'electron_rest_keV': declaration['electron_rest_keV'],
            'native_response_identity': deepcopy(plan['native_response_identity']),
            'observation_identity': deepcopy(plan['observation_identity']),
            'original_trigger_id': declaration['original_trigger_id'],
            'source_provenance': {'fit_complete': deepcopy(model['fit_complete']), 'fit_plan': deepcopy(model['fit_plan'])}}
        observation = plan['observation_identity']; archive = observation['archive']
        code_sha = observation['original_archive_adc_sha256']; record_sha = observation['original_archive_record_sha256']
        shape = observation['full_shape']; times_sha = observation['sample_times_from_trigger_ns_sha256']
        volts_sha = plan['observed_volts_sha256']
        provenance = {'proposal_source_kind': 'chain_fit_complete', 'fit_complete': deepcopy(model['fit_complete']),
            'saved_case_complete': None, 'fit_plan': deepcopy(model['fit_plan'])}
        _need(all(stratum[key] == declaration[key] for key in
            ('source_mm', 'incident_keV', 'atom_identity', 'vertex_count', 'branch', 'interaction_order', 'cells')),
            'The saved target stratum differs from its actual declaration')
    n = stratum['vertex_count']; branch = stratum['branch']; clock = identity['clock_contract']
    expected_names = [f'vertex_{index}_{axis}_mm' for index in range(n) for axis in ('x', 'y', 'z')]
    if branch == 'escape':
        expected_names.append('last_deposit_keV')
    expected_names.append('first_interaction_onset_ns')
    expected_units = ['mm']*(3*n)+(['keV'] if branch == 'escape' else [])+['ns']
    _need(type(n) is int and n >= 2 and branch in ('absorption', 'escape') and
        model['parameter_order'] == expected_names and model['parameter_units'] == expected_units and
        type(model['original_trigger_id']) is int and model['original_trigger_id'] > 0 and
        identity['original_trigger_id'] == inputs['original_trigger_id'] == model['original_trigger_id'] and
        inputs['native_response_identity'] == identity['native_response_identity'] and
        clock['external_origin'] == 'original_trigger' and clock['original_trigger_id'] == model['original_trigger_id'] and
        type(clock['trigger_time_ns']) in (int, float) and math.isfinite(clock['trigger_time_ns']) and
        len(stratum['source_mm']) == 3 and all(type(x) in (int, float) and math.isfinite(x) for x in stratum['source_mm']) and
        _positive(stratum['incident_keV']) and _positive(inputs['electron_rest_keV']) and
        stratum['atom_identity']['incident_keV'] == stratum['incident_keV'] and
        all(key in stratum['atom_identity'] for key in ('angular_bin_index', 'residual_index', 'residual_value')) and
        sorted(stratum['interaction_order']) == list(range(n)) and len(stratum['cells']) == n and
        len(shape) == 2 and shape[0] == 34,
        'Use complete physical-ordered free coordinates and the original target ADC/native/first-onset clock contract')
    for key in ('kernel', 'geometry', 'native_request'):
        bound(inputs[key])
    # File paths for a source-dependent saved observation can differ.  Compare
    # its actual original ADC/record/full-window values, not the producer path.
    contract = {'original_trigger_id': model['original_trigger_id'], 'vertex_count': n, 'branch': branch,
        'parameter_order': deepcopy(model['parameter_order']), 'parameter_units': deepcopy(model['parameter_units']),
        'archive': deepcopy(archive), 'archive_adc_sha256': code_sha, 'archive_record_sha256': record_sha,
        'observed_volts_sha256': volts_sha, 'full_shape': deepcopy(shape), 'sample_times_ns_sha256': times_sha,
        'native_response_identity': deepcopy(identity['native_response_identity']), 'geometry': deepcopy(inputs['geometry']),
        'clock': {'external_origin': 'original_trigger', 'trigger_time_ns': clock['trigger_time_ns'],
            'free_last_coordinate': 'first_interaction_onset_ns_relative_to_original_trigger',
            'internal_flight': 'complete_intervertex_L_over_c', 'source_to_first_flight_added': False}}
    return inputs, contract, provenance


def proposal_model(root, target_model_binding, components):
    """Read an explicit target and ALL declared {model, numerical_weight} rows.

    The target needs complete real metadata, not an available proposal shape.
    Components need available normalized shapes and the same measured-coordinate
    contract.  No SVD/model builder, target evaluator or draw is called.
    """
    if (not isinstance(components, (list, tuple)) or not components or
        any(type(row) is not dict or 'model' not in row or not _positive(row.get('numerical_weight')) for row in components)):
        raise ValueError('Explicitly declare every component model binding and positive finite numerical_weight')
    root = Path(root).resolve(); files = {}; documents = {}
    base = {'kind': KIND, 'status': 'unavailable_declared_mixture',
        'proposal_source_kind': 'declared_continuous_model_mixture', 'target_model': deepcopy(target_model_binding),
        'target_model_status': None, 'target_provenance': {'target_model': deepcopy(target_model_binding),
            'proposal_source_kind': None, 'fit_complete': None, 'saved_case_complete': None, 'fit_plan': None},
        'stratum': None, 'identity': None,
        'source_inputs': None, 'fit_complete': None, 'saved_case_complete': None,
        'components': [{'component_index': index, 'model': deepcopy(row['model']),
            'numerical_weight': row['numerical_weight'], 'alpha': None, 'logalpha': None,
            'status': 'not_read', 'component_model': None} for index, row in enumerate(components)],
        'input_bindings': [], 'source_sha256': {'tools/'+Path(__file__).name: W.sha(__file__),
            'tools/gegi_photon_chain_proposal.py': W.sha(single.__file__),
            'tools/gegi_photon_chain_saved_proposal.py': W.sha(saved.__file__),
            'tools/gegi_photon_chain_saved_donor.py': W.sha(Path(__file__).with_name('gegi_photon_chain_saved_donor.py')),
            'tools/gegi_multimode_latent_proposal.py': W.sha(Path(__file__).with_name('gegi_multimode_latent_proposal.py')),
            'tools/gegi_latent_history_proposal.py': W.sha(Path(__file__).with_name('gegi_latent_history_proposal.py'))},
        'component_weights_are_physical_priors': False, 'target_evaluations_per_draw': 1,
        'proposal_support': 'Full R^d; no component/fit/physical support truncation or accepted-draw renormalization.',
        'scope': SCOPE}

    def bound(item):
        _need(type(item) is dict and set(item) == {'ref', 'sha256'}, 'Use exact ref/SHA256 model/input bindings')
        path = W.safe_path(root, item['ref'])
        if item['ref'] not in files:
            _need(path.is_file() and W.sha(path) == item['sha256'], 'A declared saved model/input is missing or changed: '+item['ref'])
            files[item['ref']] = deepcopy(item)
        else:
            _need(files[item['ref']] == item, 'One declared path has conflicting bindings')
        return path

    def read(item):
        path = bound(item)
        if item['ref'] not in documents:
            documents[item['ref']] = W.read(path)
        return documents[item['ref']]

    try:
        target = read(target_model_binding); base['target_model_status'] = target.get('status')
        _need(target.get('kind') in (single.KIND, saved.KIND) and target.get('donor_only') is not True,
            'The explicit target must be a real fixed-stratum model; a donor-only shape without atom identity is never a target')
        inputs, contract, provenance = _metadata(target, read, bound)
        provenance['target_model'] = deepcopy(target_model_binding)
        base.update(stratum=deepcopy(target['stratum']), identity=deepcopy(target['identity']),
            original_trigger_id=target['original_trigger_id'], parameter_order=deepcopy(target['parameter_order']),
            parameter_units=deepcopy(target['parameter_units']), source_inputs=inputs,
            target_provenance=provenance, fit_complete=deepcopy(provenance['fit_complete']),
            saved_case_complete=deepcopy(provenance['saved_case_complete']),
            compatibility_contract=contract, target_shape_required=False)
    except (_Unavailable, OSError, KeyError, ValueError, TypeError, W.ControlError) as error:
        base['reason'] = 'Unavailable explicit target metadata: '+str(error)
    failure = 'compatibility_contract' not in base
    for row in base['components']:
        try:
            model = read(row['model']); row['component_model'] = deepcopy(model)
            row['model_status'] = model.get('status')
            row['guidance_origin'] = {'stratum': deepcopy(model.get('stratum')),
                'identity': deepcopy(model.get('identity')), 'metric_origin': deepcopy(model.get('metric_origin')),
                'fit_optimization_status': model.get('fit_optimization_status'),
                'fit_stop_reason': model.get('fit_stop_reason')}
            if model.get('kind') in (SAVED_DONOR_KIND, PHYSICAL_KIND):
                row['guidance_origin'] = deepcopy(model['guidance_origin'])
                row['donor_only'] = True
                row['target_model_eligible'] = False
            physical = model.get('kind') == PHYSICAL_KIND
            _need(model.get('status') == (PHYSICAL_AVAILABLE if physical else AVAILABLE),
                'A positive declared component is unavailable; none is dropped')
            _, own_contract, _ = _metadata(model, read, bound)
            _need(base.get('compatibility_contract') == own_contract,
                'The component has another original ADC/native/clock or physical-ordered free-coordinate contract')
            if physical:
                _need(model['parameter_order']==base['parameter_order'] and model['parameter_units']==base['parameter_units'],
                    'The bounded physical component must use the same complete free coordinates and units')
                for ref, digest in model['source_sha256'].items():
                    _need(ref not in base['source_sha256'] or base['source_sha256'][ref]==digest,
                        'The physical numerical q producer differs from the declared mixed proposal producer')
                    base['source_sha256'][ref] = digest
            else:
                center, scale = single._available(_continuous(model))
                _need(center.shape == (len(base['parameter_order']),), 'A component has a different free dimension')
                np.linalg.cholesky(scale)  # Validate the saved normalized shape; no repair or SVD.
            row['status'] = 'available_component'
        except (_Unavailable, OSError, KeyError, ValueError, TypeError, W.ControlError, np.linalg.LinAlgError) as error:
            row.update(status='unavailable_component', reason=str(error)); failure = True
    physical_rows = [row for row in base['components'] if (row['component_model'] or {}).get('kind')==PHYSICAL_KIND]
    if physical_rows:
        base.update(kind=MIXED_KIND, status='unavailable_declared_physical_mixture',
            proposal_source_kind=MIXED_SOURCE_KIND,
            proposal_support='Full R^d from positive available Student-t components, together with bounded physical numerical components. No target support is cut to the numerical base box, fitted cells or its time interval.')
        for row in base['components']:
            row['component_family'] = ('bounded_physical' if (row['component_model'] or {}).get('kind')==PHYSICAL_KIND else 'student_t')
        available_t = [row for row in base['components'] if row['component_family']=='student_t' and row['status']=='available_component']
        available_physical = [row for row in physical_rows if row['status']=='available_component']
        if not available_t or not available_physical:
            base['full_support_reason'] = 'A physical mixture requires a positive available full-support Student-t and a positive available physical base; no component is dropped or substituted.'
            if 'reason' not in base:base['reason'] = base['full_support_reason']
            failure = True
    try:
        largest = max(row['numerical_weight'] for row in base['components'])
        relative = [row['numerical_weight']/largest for row in base['components']]
        _need(all(value > 0. and math.isfinite(value) for value in relative),
            'Positive component mass was lost in Float64 weight scaling')
        total = math.fsum(relative); alphas = [value/total for value in relative]
        _need(all(value > 0. and math.isfinite(value) for value in alphas),
            'Positive component mass was lost in Float64 normalization')
        cdf = np.cumsum(alphas); cdf[-1] = 1.
        _need(np.isfinite(cdf).all() and np.all(np.diff(np.r_[0., cdf]) > 0.),
            'The Float64 categorical CDF cannot retain every positive declared component')
        for row, alpha in zip(base['components'], alphas, strict=True):
            row.update(alpha=alpha, logalpha=math.log(alpha))
        base['component_cdf'] = cdf.tolist()
        base['weight_normalization'] = 'All declared positive numerical weights divided by their complete max-scaled sum; final CDF endpoint represents one. No component is removed or target weight self-normalized.'
    except (_Unavailable, ValueError, OverflowError) as error:
        base['weight_normalization_reason'] = str(error); failure = True
    if not failure:
        base['status'] = MIXED_AVAILABLE if physical_rows else AVAILABLE
    elif 'reason' not in base:
        base['reason'] = 'The whole declared mixture is unavailable; retain all positive components and their reasons without fallback or subset normalization.'
    return {**base, 'input_bindings': list(files.values())}


def _available(model):
    if not ((model.get('kind')==KIND and model.get('status')==AVAILABLE) or
            (model.get('kind')==MIXED_KIND and model.get('status')==MIXED_AVAILABLE)):
        raise ValueError('The complete declared numerical mixture must be available before density evaluation or sampling')
    rows = model['components']
    if not rows or any(row['status'] != 'available_component' or not _positive(row['alpha']) for row in rows):
        raise ValueError('Keep every original positive mixture component and its complete normalized mass')
    physical = [row for row in rows if row['component_model'].get('kind')==PHYSICAL_KIND]
    if model['kind']==MIXED_KIND:
        if not physical or not any(row['component_model'].get('kind') in (single.KIND,saved.KIND,SAVED_DONOR_KIND) for row in rows):
            raise ValueError('The declared physical mixture needs both its bounded base and full-support Student-t components')
    elif physical:
        raise ValueError('A bounded physical component must not masquerade as the original pure Student-t mixture kind')
    return rows


def _density(model, free_vector):
    rows = _available(model)
    if model['kind']==MIXED_KIND:
        terms=[]
        for row in rows:
            try:
                value=float(_provider(row['component_model']).logq(row['component_model'],free_vector))
            except TypeError as error:
                raise ValueError('A component did not provide a numerical log density; the full q is unknown') from error
            if not math.isfinite(value) and not (row['component_model']['kind']==PHYSICAL_KIND and value==-math.inf):
                raise ValueError('A component density is numerically unavailable; only physical outside-support minus infinity is a known zero')
            terms.append(row['logalpha']+value)
        value=float(_logsum(terms))
        if not math.isfinite(value):
            raise ValueError('The complete mixed density is numerically unavailable, not a physical zero')
        return terms,value
    terms = [row['logalpha']+_provider(row['component_model']).logq(row['component_model'], free_vector) for row in rows]
    value = float(_logsum(terms))
    if not math.isfinite(value):
        raise ValueError('The full mixture log density is numerically unavailable, not a physical zero')
    return terms, value


def logq(model, free_vector):
    """Normalized complete continuous mixture density, not a selected t alone."""
    return _density(model, free_vector)[1]


def sample(model, draw_count, seed):
    """One PCG64 stream: component uniform, normal vector, chi2, full-mixture q."""
    if model.get('kind')==MIXED_KIND:
        return _sample_mixed(model,draw_count,seed)
    rows = _available(model)
    if type(draw_count) is not int or draw_count <= 0 or type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError('Explicitly declare positive draw_count and uint64 seed, without a count ceiling')
    continuous = [_continuous(row['component_model']) for row in rows]
    centers_scales = [single._available(model) for model in continuous]
    lower = [np.linalg.cholesky(scale) for _, scale in centers_scales]
    rng = np.random.Generator(np.random.PCG64(seed)); before = deepcopy(rng.bit_generator.state)
    model_sha = W.digest(model); samples = []; dimension = len(model['parameter_order'])
    for index in range(draw_count):
        rng_before = deepcopy(rng.bit_generator.state); uniform = float(rng.random())
        selected = int(np.searchsorted(model['component_cdf'], uniform, side='right'))
        component = rows[selected]; center = centers_scales[selected][0]; df = continuous[selected]['df']
        z = rng.standard_normal(dimension); chi2 = float(rng.chisquare(df))
        value = density = terms = None; reason = None
        ratio = chi2/df
        if chi2 > 0. and math.isfinite(chi2) and ratio > 0. and math.isfinite(ratio):
            with np.errstate(over='ignore', under='ignore', divide='ignore', invalid='ignore'):
                trial = center+lower[selected]@z/math.sqrt(ratio)
            if np.isfinite(trial).all():
                value = trial.tolist()
                try:
                    terms, density = _density(model, trial)
                except (ValueError, W.ControlError, np.linalg.LinAlgError) as error:
                    reason = str(error)
            else:
                reason = 'The original continuous draw is not finitely representable; retain it without redrawing.'
        else:
            reason = 'The original chi-square draw or its df scaling is zero/nonfinite in machine arithmetic; retain it as numerical unknown without redrawing.'
        samples.append({'sample_id': f'{KIND}:{model_sha}:{seed}:{index}', 'sample_index': index, 'seed': seed,
            'proposal_sha256': model_sha, 'status': 'drawn' if density is not None else 'unavailable_numerical_draw',
            'free_vector': value, 'logq_continuous': density, 'component_logq_terms': terms,
            'sampled_component_index': selected, 'sampled_component_model': deepcopy(component['model']),
            'sampled_component_probability': component['alpha'], 'component_selection_uniform': uniform,
            'standard_normal': z.tolist(), 'chi_square': chi2 if math.isfinite(chi2) else None,
            'rng_before': rng_before, 'rng_after': deepcopy(rng.bit_generator.state), 'reason': reason,
            'physical_support_status': 'not_evaluated', 'native_status': 'not_requested'})
    return {'kind': KIND+'_samples', 'status': 'samples_retained' if all(row['status'] == 'drawn' for row in samples)
        else 'samples_retained_with_numerical_unavailable', 'proposal': deepcopy(model), 'proposal_sha256': model_sha,
        'proposal_source_kind': model['proposal_source_kind'], 'target_model': deepcopy(model['target_model']),
        'target_provenance': deepcopy(model['target_provenance']), 'stratum': deepcopy(model['stratum']),
        'declared_samples': draw_count, 'seed': seed, 'rng_kind': 'numpy.random.PCG64',
        'numpy_version': np.__version__, 'python_version': platform.python_version(),
        'rng_before': before, 'rng_after': deepcopy(rng.bit_generator.state), 'samples': samples,
        'component_probabilities': [row['alpha'] for row in rows],
        'denominator_rule': 'One original draw_count for the explicit target stratum; no per-component integral, accepted-draw normalization or physical prior is inserted.',
        'new_native': 0, 'new_transport': 0, 'new_adc_scores': 0, 'new_noise': 0, 'scope': SCOPE}


def _sample_mixed(model, draw_count, seed):
    """One stream: choose component, draw its q, evaluate the complete mixture.

    Student-t components retain the original normal-then-chi2 transform. A
    selected bounded base consumes its own declared raw uniforms from the SAME
    Generator. No component sampler is reseeded, and no unavailable draw repeats.
    """
    rows = _available(model)
    if type(draw_count) is not int or draw_count <= 0 or type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError('Explicitly declare positive draw_count and uint64 seed, without a count ceiling')
    t_shapes = {}
    for index, row in enumerate(rows):
        if row['component_model']['kind']!=PHYSICAL_KIND:
            continuous = _continuous(row['component_model']); center, scale = single._available(continuous)
            t_shapes[index] = (center, np.linalg.cholesky(scale), continuous['df'])
    rng = np.random.Generator(np.random.PCG64(seed)); before = deepcopy(rng.bit_generator.state)
    model_sha = W.digest(model); samples = []; dimension = len(model['parameter_order'])
    for index in range(draw_count):
        rng_before = deepcopy(rng.bit_generator.state); uniform = float(rng.random())
        selected = int(np.searchsorted(model['component_cdf'], uniform, side='right')); component = rows[selected]
        physical = component['component_model']['kind']==PHYSICAL_KIND
        value = density = terms = z = chi2 = raw_draw = None; reason = None
        if physical:
            try:
                drawn = _provider(component['component_model']).draw(component['component_model'], rng)
                raw_draw = deepcopy(drawn['raw_draw']); reason = drawn['reason']
                if drawn['free_vector'] is not None and reason is None:
                    trial = np.asarray(drawn['free_vector'], dtype=float)
                    if trial.shape==(dimension,) and np.isfinite(trial).all():
                        value = trial.tolist()
                    else:
                        reason = 'The original bounded-base draw is not finitely representable in the complete free coordinates; retain it without redrawing.'
                elif reason is None:
                    reason = 'The bounded-base draw is numerically unavailable; retain the original draw index without redrawing.'
            except (ValueError, OverflowError, FloatingPointError, W.ControlError) as error:
                reason = str(error)
        else:
            center, lower, df = t_shapes[selected]
            z = rng.standard_normal(dimension); chi2 = float(rng.chisquare(df)); ratio = chi2/df
            if chi2 > 0. and math.isfinite(chi2) and ratio > 0. and math.isfinite(ratio):
                with np.errstate(over='ignore', under='ignore', divide='ignore', invalid='ignore'):
                    trial = center+lower@z/math.sqrt(ratio)
                if np.isfinite(trial).all():
                    value = trial.tolist()
                else:
                    reason = 'The original continuous draw is not finitely representable; retain it without redrawing.'
            else:
                reason = 'The original chi-square draw or its df scaling is zero/nonfinite in machine arithmetic; retain it as numerical unknown without redrawing.'
        if value is not None:
            try:
                terms, density = _density(model, value)
            except (ValueError, OverflowError, W.ControlError, np.linalg.LinAlgError) as error:
                reason = str(error)
        samples.append({'sample_id': f'{MIXED_KIND}:{model_sha}:{seed}:{index}', 'sample_index': index, 'seed': seed,
            'proposal_sha256': model_sha, 'status': 'drawn' if density is not None else 'unavailable_numerical_draw',
            'free_vector': value, 'logq_continuous': density,
            'component_logq_terms': None if terms is None else [term if math.isfinite(term) else None for term in terms],
            'component_logq_term_is_negative_infinity': None if terms is None else [term==-math.inf for term in terms],
            'sampled_component_index': selected, 'sampled_component_model': deepcopy(component['model']),
            'sampled_component_probability': component['alpha'], 'component_selection_uniform': uniform,
            'sampled_component_family': 'bounded_physical' if physical else 'student_t',
            'standard_normal': None if z is None else z.tolist(),
            'chi_square': chi2 if chi2 is not None and math.isfinite(chi2) else None,
            'physical_raw_draw': raw_draw, 'rng_before': rng_before, 'rng_after': deepcopy(rng.bit_generator.state),
            'reason': reason, 'physical_support_status': 'not_evaluated', 'native_status': 'not_requested'})
    return {'kind': MIXED_KIND+'_samples', 'status': 'samples_retained' if all(row['status']=='drawn' for row in samples)
        else 'samples_retained_with_numerical_unavailable', 'proposal': deepcopy(model), 'proposal_sha256': model_sha,
        'proposal_source_kind': model['proposal_source_kind'], 'target_model': deepcopy(model['target_model']),
        'target_provenance': deepcopy(model['target_provenance']), 'stratum': deepcopy(model['stratum']),
        'declared_samples': draw_count, 'seed': seed, 'rng_kind': 'numpy.random.PCG64',
        'numpy_version': np.__version__, 'python_version': platform.python_version(),
        'rng_before': before, 'rng_after': deepcopy(rng.bit_generator.state), 'samples': samples,
        'component_probabilities': [row['alpha'] for row in rows],
        'denominator_rule': 'One original draw_count for the independent fixed target; use the complete Student-t/physical-base q. No component integral, accepted-draw normalization or inherited physical prior.',
        'new_native': 0, 'new_transport': 0, 'new_adc_scores': 0, 'new_noise': 0, 'scope': SCOPE}
