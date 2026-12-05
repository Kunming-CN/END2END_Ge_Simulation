"""Saved arithmetic for explicit prior mixtures of complete-parent sources.

Weights describe initial source-parent components before observing any pre ADC
codes. Each saved component numerator/selection already contains its original
1/N parent measure and pre evidence D. The result is sum(w N)/sum(w S), never
an average of conditional ratios. No response, quadrature, noise or transport
is computed here, and no product across observed physical events is formed.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path

import scenario_workflow as W

KIND = 'gegi_saved_complete_parent_source_mixture_v1'
DECLARATION_KIND = KIND + '_declaration'
WEIGHT_MEASURE = 'explicit_relative_initial_parent_prior_weights_before_pre_codes'
PARENT_KIND = 'gegi_finite_parent_history_evaluation_v1'
MEASUREMENT_KIND = 'gegi_all_pre_codes_empirical_parent_history_adc_target_v1'
LIBRARY_KIND = 'gegi_declared_forward_parent_history_library_v1'
SCOPE = ('Explicit finite mixture of independently declared complete source-parent libraries. '
    'Initial-parent prior weights precede pre-code conditioning; they are neither emitted-photon '
    'weights nor activities. Original component positions, isotope laws, fixed onsets, parent '
    'denominators, zero-input mass and native/quadrature unknowns are preserved. Every original '
    'observed ID is separate. No physical-event independence/product, continuous source precision, '
    'posterior, activity rate or calibrated interval/coverage is established. Numerical error, when '
    'available, concerns only the directly bound fresh selection-noise estimators.')


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _logsum(values):
    if not values:
        return None
    largest = max(values)
    return largest + math.log(math.fsum(math.exp(value - largest) for value in values))


def _reader(root):
    bindings, documents = {}, {}
    def read(item, *, document=True):
        W.require(type(item) is dict and set(item) == {'ref', 'sha256'}, 'Bind saved parent mixture inputs by exact ref and SHA256.')
        ref = item['ref']; path = W.safe_path(root, ref)
        if ref not in bindings:
            W.require(W.sha(path) == item['sha256'], 'A saved parent mixture input changed: ' + ref)
            bindings[ref] = deepcopy(item)
        else:
            W.require(bindings[ref] == item, 'One saved parent input has conflicting bindings.')
        if not document:
            return path
        if ref not in documents:
            documents[ref] = W.read(path)
        return documents[ref]
    return read, bindings


def _common_measure(result, plan, library, read):
    """Separate actual ADC variables/measure from component law and file storage.

    Only complete component physical_source/onset_measure and explicitly typed
    observation-reference/storage bindings leave this comparison. Actual ADC
    bytes, clock, conditioning coordinates, geometry, native identity, selector
    and all recorded evaluation/ADC operator hashes remain exact.
    """
    target = deepcopy(result['common_target'])
    physical = target.pop('physical_source')
    target.pop('onset_measure')
    observation = target['observation']
    for key in ('full_context_prepared', 'reference', 'observed'):
        if key in observation:
            observation.pop(key)
    read(observation['archive'], document=False)
    observation['archive'] = {'sha256': observation['archive']['sha256']}
    provenance = library['provenance']
    geometry = provenance['transport_inputs']['geometry.gdml']
    read(geometry, document=False)
    geometry_identity = {'model_contract': physical['model_contract'],
        'coordinate_transform': physical['coordinate_transform'],
        'geometry_gdml_sha256': geometry['sha256'], 'physics': provenance['physics'],
        'material_tables': provenance['material_tables']}
    return {'target': target, 'transport_geometry': geometry_identity,
            'physical_and_adc_operator_sha256': deepcopy(plan['source_sha256'])}


def _load(item, tid, ids, read):
    value = read(item)
    W.require(value.get('kind') == PARENT_KIND + '_result' and value.get('measurement_kind') == MEASUREMENT_KIND,
        'Unsupported component: only completed full-parent numerator/selection results can enter this parent-prior mixture.')
    plan = read(value['plan'])
    W.require(plan['kind'] == PARENT_KIND and plan['measurement_kind'] == MEASUREMENT_KIND and
        value['original_trigger_id'] == plan['original_trigger_id'] == tid and
        value['selected_original_trigger_ids'] == plan['selected_original_trigger_ids'] == ids and
        value['common_target'] == plan['common_target'] and
        value['common_target_sha256'] == plan['common_target_sha256'] == W.digest(value['common_target']) and
        value['library'] == plan['library'] and value['archive'] == plan['archive'] and
        value['source_mm'] == plan['source_mm'], 'Saved parent result changed its actual observation, group or source target.')
    library = read(value['library']); source = value['common_target']['physical_source']
    W.require(library['kind'] == LIBRARY_KIND and library['role'] == 'independently_declared_forward_source_library' and
        library['selection'] == 'all_initial_source_parents_before_detector_readout' and
        source['library'] == value['library'] and source['library_id'] == library['library_id'] and
        source['source_contract'] == library['source_contract'] and source['model_contract'] == library['model_contract'] and
        source['coordinate_transform'] == library['coordinate_transform'] and source['source_mm'] == value['source_mm'] ==
        library['source_contract']['position_global_mm'] and source['initial_parent_count'] == library['initial_parent_count'] ==
        value['initial_parent_count'] and source['seed'] == library['seed'],
        'Keep every independently declared complete-parent source library at its original physical position and measure.')
    observation = value['common_target']['observation']
    W.require(observation['archive'] == value['archive'] and observation['original_trigger_id'] == tid and
        observation['selected_original_trigger_ids'] == ids and
        sum(atom['prior_count'] for atom in plan['atoms']) == library['initial_parent_count'] and
        [row['atom_id'] for row in value['rows']] == [row['atom_id'] for row in plan['atoms']] ==
        [row['atom_id'] for row in value['weighted_parent_factors']],
        'Preserve all original parent/zero-aggregate denominators and actual original ADC identity.')
    for name in ('numerator', 'selection'):
        summary = value['summary'][name]
        W.require(all(summary[key] is None or _finite(summary[key]) for key in
            ('log_known_weighted_sum', 'log_finite_unknown_upper_weighted_sum', 'log_known_plus_unknown_upper_weighted_sum')) and
            _finite(summary['unknown_prior_mass']) and 0. <= summary['unknown_prior_mass'] <= 1.,
            'Preserve finite saved known/unknown component terms and their positive parent-prior mass.')
    common = _common_measure(value, plan, library, read)
    return {'result': value, 'plan': plan, 'library': library, 'shared_measure': common}


def _side(components, name):
    known, upper, masses = [], [], []
    unavailable = 0
    for row in components:
        summary = row['saved']['result']['summary'][name]
        logw = math.log(row['initial_parent_weight'])
        if summary['log_known_weighted_sum'] is not None:
            known.append(logw + summary['log_known_weighted_sum'])
        if summary['log_finite_unknown_upper_weighted_sum'] is not None:
            upper.append(logw + summary['log_finite_unknown_upper_weighted_sum'])
        unavailable += summary['unknown_bound_unavailable_parent_count']
        masses.append(row['normalized_initial_parent_share'] * summary['unknown_prior_mass'])
    return {'log_known_weighted_sum': _logsum(known), 'log_finite_unknown_upper_weighted_sum': _logsum(upper),
        'log_known_plus_unknown_upper_weighted_sum': None if unavailable else _logsum(known + upper),
        'component_unknown_bound_unavailable_parent_count': unavailable,
        'normalized_initial_parent_unknown_mass': math.fsum(masses)}


def _noise_error(components, log_n, log_s, read):
    unavailable = {'status': 'unavailable', 'first_order_log_ratio_mcse': None,
        'scope': 'Fresh selection noise only; no finite-library parent Monte Carlo error, quadrature error or physical uncertainty is inferred.'}
    if log_n is None or log_s is None:
        return {**unavailable, 'reason': 'The combined known numerator and selection mass must both be positive.'}
    groups, seeds, boundary = {}, {}, []
    try:
        for component in components:
            value, plan = component['saved']['result'], component['saved']['plan']
            for atom, row, factor in zip(plan['atoms'], value['rows'], value['weighted_parent_factors'], strict=True):
                logd = factor['log_scaled_pre_evidence']
                if logd is None:
                    continue
                numerator = read(row['numerator']); selected = read(row['selection'])
                evidence = numerator['pre_evidence']
                W.require(evidence['status'] == 'available_saved_pre_evidence' and evidence['log_scaled_evidence'] == logd and
                    selected['bindings']['plan'] == value['plan'] == numerator['bindings']['plan'] and
                    selected['bindings']['atom_id'] == numerator['bindings']['atom_id'] == atom['atom_id'],
                    'Direct saved parent factors do not match their original numerator/selection bindings.')
                m, k, u = (selected[key] for key in ('declared_draws', 'selected_count', 'unknown_count'))
                W.require(type(m) is int and m >= 2 and all(type(v) is int and 0 <= v <= m for v in (k, u)) and
                    k + u <= m and selected['evaluated_draws'] == m and
                    factor['conditional_selection_known_estimate'] == k / m,
                    'Noise variance needs complete saved draws and original M>=2 for every weighted atom.')
                draw = selected['draws']; read(draw, document=False)
                context = selected['draw_receipt']['conditioning']
                W.require(context == numerator['response']['conditioning'] and selected['noise_seed'] ==
                    plan['noise']['atom_noise_seeds'][row['atom_ordinal']],
                    'Selection noise and numerator must reference the exact same complete-parent pre context and declared stream.')
                key = (draw['sha256'], W.digest(context))
                seed = selected['noise_seed']
                W.require(type(seed) is int and 0 <= seed < 2**64, 'Keep the original uint64 selection-noise stream.')
                if seed in seeds and seeds[seed] != key:
                    raise ValueError('Different saved noise/context estimators share a declared stream; cross-estimator covariance has not been computed.')
                seeds[seed] = key
                group = groups.setdefault(key, {'m': m, 'k': k, 'u': u, 'seed': seed, 'coefficients': [], 'uses': []})
                W.require((group['m'], group['k'], group['u'], group['seed']) == (m, k, u, seed),
                    'Exactly reused noise bytes/context have conflicting saved counts or stream identity.')
                group['coefficients'].append(math.log(component['initial_parent_weight']) + atom['log_prior_mass'] + logd)
                group['uses'].append({'component_id': component['id'], 'atom_id': atom['atom_id'], 'selection': row['selection'],
                    'noise': draw, 'conditioning_sha256': key[1]})
        variances, public = [], []
        for (noise_sha, context_sha), group in groups.items():
            log_coefficient = _logsum(group['coefficients']); m, k = group['m'], group['k']
            if 0 < k < m:
                variances.append(math.exp(2 * (log_coefficient - log_s)) * (k / m) * (1 - k / m) / (m - 1))
            else:
                boundary.append({'noise_sha256': noise_sha, 'conditioning_sha256': context_sha, 'selected_count': k, 'declared_draws': m})
            public.append({'noise_sha256': noise_sha, 'conditioning_sha256': context_sha,
                'combined_log_coefficient': log_coefficient, 'declared_draws': m, 'selected_count': k,
                'unknown_count': group['u'], 'noise_seed': group['seed'], 'uses': group['uses']})
        variance = math.fsum(variances)
        return {'status': 'available_first_order_known_part_noise_only', 'first_order_log_ratio_mcse': math.sqrt(variance),
            'selection_relative_variance_estimate': variance, 'distinct_saved_noise_estimators': len(groups),
            'noise_estimators': public, 'boundary_frequency_estimators': boundary,
            'method': 'Combine w*pi*D coefficients for exactly identical noise NPZ bytes and full conditioning references before estimating each saved Bernoulli mean variance p_hat(1-p_hat)/(M-1). Distinct directly declared streams support numerical variance only.',
            'scope': unavailable['scope'] + ' Zero/one plug-in frequencies are not proof of certainty or calibrated precision.'}
    except (OSError, ValueError, KeyError, TypeError, W.ControlError, OverflowError) as error:
        return {**unavailable, 'reason': str(error)}


def summarize(root, declaration):
    """Combine bound per-ID complete-parent results, with all missing IDs retained."""
    root = Path(root).resolve()
    W.require(declaration.get('kind') == DECLARATION_KIND and declaration.get('weight_measure') == WEIGHT_MEASURE,
        'Declare initial-parent component weights before pre-code observation, not photon weights or activities.')
    ids, specs = declaration['selected_original_trigger_ids'], declaration['components']
    W.require(type(ids) is list and ids and len(ids) == len(set(ids)) and all(type(tid) is int and tid > 0 for tid in ids) and
        type(specs) is list and len(specs) >= 2 and len({row['id'] for row in specs}) == len(specs) and all(
            type(row['id']) is str and row['id'] and _finite(row['initial_parent_weight']) and row['initial_parent_weight'] > 0. and
            type(row.get('results', {})) is dict for row in specs), 'Keep the full original-ID group and at least two explicit positive parent-prior components.')
    log_total = _logsum([math.log(row['initial_parent_weight']) for row in specs])
    prior = [{**deepcopy(row), 'normalized_initial_parent_share': math.exp(math.log(row['initial_parent_weight']) - log_total)} for row in specs]
    read, bindings = _reader(root)
    events = []
    for tid in ids:
        available, evidence, issues = [], [], []
        for spec in prior:
            item = spec.get('results', {}).get(str(tid))
            base = {key: deepcopy(spec[key]) for key in ('id', 'initial_parent_weight', 'normalized_initial_parent_share')}
            if spec.get('status') == 'unsupported':
                row = {**base, 'status': 'unsupported', 'reason': spec.get('reason', 'This complete-parent source component is unsupported.')}
            elif item is None:
                row = {**base, 'status': 'missing', 'reason': 'No saved complete-parent numerator/selection result is bound for this original ID.'}
            else:
                try:
                    saved = _load(item, tid, ids, read)
                    available.append({**base, 'saved': saved})
                    value = saved['result']
                    row = {**base, 'status': 'bound_saved_parent_result', 'result': item, 'plan': value['plan'],
                        'library': value['library'], 'source_mm': value['source_mm'],
                        'physical_source': value['common_target']['physical_source'],
                        'onset_measure': value['onset_measure'], 'complete_component_target': value['common_target'],
                        'saved_scientific_status': value['status'], 'summary': value['summary']}
                except (OSError, ValueError, KeyError, TypeError, W.ControlError) as error:
                    row = {**base, 'status': 'unsupported_or_unavailable_input', 'result': item, 'reason': str(error)}
            evidence.append(row)
            if row['status'] != 'bound_saved_parent_result':
                issues.append({'component_id': spec['id'], 'status': row['status'], 'reason': row['reason']})
        shared = available[0]['saved']['shared_measure'] if available else None
        incompatible = [row['id'] for row in available if row['saved']['shared_measure'] != shared]
        if incompatible:
            issues.append({'status': 'incompatible_actual_measure', 'component_ids': incompatible,
                'reason': 'Actual ADC variables/clock, flat residual coordinates, geometry, native response, selector or physical/ADC operator identity differ.'})
        sides = {name: _side(available, name) for name in ('numerator', 'selection')}
        missing_mass = math.fsum(row['normalized_initial_parent_share'] for row in evidence if row['status'] != 'bound_saved_parent_result')
        for side in sides.values():
            side['missing_or_unsupported_component_prior_mass'] = missing_mass
            if issues:
                side['log_known_plus_unknown_upper_weighted_sum'] = None
        ln, ls = (sides[name]['log_known_weighted_sum'] for name in ('numerator', 'selection'))
        unknown_mass = math.fsum([missing_mass, *[row['normalized_initial_parent_share'] *
            row['saved']['result']['summary']['unknown_prior_mass'] for row in available]])
        unknown = bool(issues or any(row['saved']['result']['summary']['conditional_diagnostic']['unknown_contributions_present'] for row in available))
        diagnostic = {'log_conditional_estimate': ln - ls if not issues and ln is not None and ls is not None else None,
            'partial_known_components_log_ratio': ln - ls if issues and ln is not None and ls is not None else None,
            'unknown_contributions_present': unknown,
            'log_known_unknown_envelope_lower': ln - sides['selection']['log_known_plus_unknown_upper_weighted_sum'] if not issues and ln is not None and sides['selection']['log_known_plus_unknown_upper_weighted_sum'] is not None else None,
            'log_known_unknown_envelope_upper': sides['numerator']['log_known_plus_unknown_upper_weighted_sum'] - ls if not issues and ls is not None and sides['numerator']['log_known_plus_unknown_upper_weighted_sum'] is not None else None,
            'formula': 'sum_j(w_j saved_parent_numerator_j) / sum_j(w_j saved_parent_selection_j); each component already includes 1/N and D(pre).'}
        error = _noise_error(available, ln, ls, read) if not issues else {'status': 'unavailable',
            'first_order_log_ratio_mcse': None, 'reason': 'Every positive-prior component must have a compatible saved target before assigning a full-mixture numerical error.'}
        status = ('unavailable_components_or_measure' if issues else 'unavailable_positive_known_mass' if ln is None or ls is None
                  else 'computed_known_part_with_unknown' if unknown else 'computed_finite_parent_source_mixture')
        events.append({'original_trigger_id': tid, 'status': status, 'components': evidence,
            'shared_measure': shared, 'unavailable_components_or_identity': issues,
            **sides, 'conditional_diagnostic': diagnostic, 'numerical_error': error,
            'normalized_initial_parent_unknown_mass': unknown_mass})
    covered = [row['original_trigger_id'] for row in events if row['conditional_diagnostic']['log_conditional_estimate'] is not None]
    unknown_ids = [row['original_trigger_id'] for row in events if row['conditional_diagnostic']['unknown_contributions_present'] or row['original_trigger_id'] not in covered]
    return {'kind': KIND, 'status': 'complete_saved_arithmetic_with_unresolved_inputs' if unknown_ids else 'complete_saved_parent_source_mixture',
        'weight_measure': WEIGHT_MEASURE, 'selected_original_trigger_ids': ids, 'covered_original_trigger_ids': covered,
        'missing_original_trigger_ids': [row['original_trigger_id'] for row in events if any(item['status'] == 'missing' for item in row['components'])],
        'unknown_original_trigger_ids': unknown_ids, 'components': prior, 'log_initial_parent_weight_total': log_total,
        'events': events, 'input_bindings': list(bindings.values()),
        'source_sha256': {'tools/' + Path(__file__).name: W.sha(__file__)},
        'new_transport': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'scope': SCOPE}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); root = args.root.resolve(); source = args.declaration.resolve(); output = args.output.resolve()
    W.require(source.is_relative_to(root) and output.is_relative_to(root / '.local'), 'Keep parent-mixture declarations and results project-local.')
    value = summarize(root, W.read(source))
    value['declaration'] = {'ref': source.relative_to(root).as_posix(), 'sha256': W.sha(source)}
    W.require(not output.exists(), 'Preserve an existing parent-source mixture result.')
    W.write(output, value)
    print(json.dumps({key: value[key] for key in ('kind', 'status', 'covered_original_trigger_ids', 'missing_original_trigger_ids', 'unknown_original_trigger_ids', 'new_scores')}, allow_nan=False))


if __name__ == '__main__':
    main()
