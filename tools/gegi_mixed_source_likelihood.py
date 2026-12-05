"""Mix saved independent-photon source laws before selection conditioning.

For each original ADC event, L_mix=sum(w_j I_j)/sum(w_j S_j). Explicit positive
weights are relative emitted-photon component weights, never isotope activities
or weights on already conditioned I_j/S_j. Each component keeps its own source
position and exact-line physical target. No saved scientific producer is run.

Declaration: {kind: DECLARATION_KIND, selected_original_trigger_ids: [26,30,31],
 components: [{id: 'A', photon_weight: 1., diagnostics: {'31': {ref,sha256}}}, ...]}.
Missing evidence remains unknown for that original ID; no product across physical
events, posterior probability, cascade, overlap, background or coverage is given.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path

import scenario_workflow as W
from gegi_source_comparison import physical_target_signature

KIND = 'gegi_saved_spatial_single_photon_mixture_v1'
DECLARATION_KIND = 'gegi_saved_spatial_single_photon_mixture_declaration_v1'
NORMALIZATION_KIND = 'gegi_finite_conditional_normalization_diagnostic_v1'
WEIGHT_MEASURE = 'explicit_relative_emitted_photon_component_weights'
COMPONENT_FIELDS = ('source_mm', 'incident_lines_keV', 'line_masses')


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _logsum(values):
    if not values:
        return None
    maximum = max(values)
    return maximum + math.log(math.fsum(math.exp(value - maximum) for value in values))


def _reader(root):
    documents, decoded, bindings = {}, {}, {}
    def read(item, *, json_document=True):
        ref = item['ref']
        W.require(isinstance(item.get('sha256'), str), 'Bind every saved mixture input by its exact SHA256.')
        if ref not in documents:
            body = W.safe_path(root, ref).read_bytes()
            documents[ref] = (body, sha256(body).hexdigest())
        body, digest = documents[ref]
        W.require(digest == item['sha256'], 'A bound saved mixture input changed: ' + ref)
        actual = {'ref': ref, 'sha256': digest}
        W.require(ref not in bindings or bindings[ref] == actual, 'One saved input has conflicting hashes.')
        bindings[ref] = actual
        if not json_document:
            return body
        if ref not in decoded:
            decoded[ref] = json.loads(body)
        return decoded[ref]
    return read, bindings


def _hash_bindings(value, read):
    """Compare authenticated identical bytes across local/portable path aliases."""
    if isinstance(value, dict):
        if set(value) == {'ref', 'sha256'}:
            read(value, json_document=False)
            return {'sha256': value['sha256']}
        return {key: _hash_bindings(child, read) for key, child in value.items()}
    if isinstance(value, list):
        return [_hash_bindings(child, read) for child in value]
    return deepcopy(value)


def _shared_target(diagnostic, read):
    """Only explicitly permitted component-law fields leave the common target.

    The shared physical-target helper separates only its explicitly identified
    execution-wrapper provenance. Full physical_context, rates/passive geometry,
    actual physics/ADC producers, clock, state conditioning, native model and
    finite response remain compared; no further mismatch is discarded.
    """
    target = physical_target_signature(diagnostic['common_target'])
    for key in COMPONENT_FIELDS:
        target.pop(key)
    inputs = target['physical_inputs']
    for role in ('kernel', 'normalization'):
        read(inputs.pop(role))
    target['physical_inputs'] = _hash_bindings(inputs, read)
    return {'target': target, 'observed_selection': diagnostic['observed_selection']}


def _observation_signature(observation, read):
    result = deepcopy(observation)
    plan = result.get('bindings', {}).get('plan')
    if plan is not None:
        document = read(plan)
        if document.get('kind') == 'gegi_candidate_latent_observation_binding_v1':
            result['bindings']['plan'] = {'kind': document['kind'], 'sha256': plan['sha256']}
    return result


def _lane_evidence(diagnostic, lane_name, read):
    """Authenticate direct saved batches and their numerical streams only."""
    from gegi_latent_integral_stability import compact_summary
    lane = diagnostic['lanes'][lane_name]
    common = diagnostic['common_target']
    streams, checks = [], []
    W.require(lane['batches'], 'A saved mixture component needs directly bound lane batches.')
    for batch in lane['batches']:
        bindings = batch['bindings']
        values = {key: read(item) for key, item in bindings.items()}
        plan, experiment, prepared, score = (values[key] for key in ('plan', 'experiment', 'prepared', 'score'))
        W.require(plan['experiment'] == bindings['experiment'] and
            plan['original_trigger_id'] == prepared['original_trigger_id'] == common['original_trigger_id'] and
            plan['source_mm'] == common['source_mm'] and plan['physical_inputs'] == common['physical_inputs'] and
            plan['native_response_identity'] == common['native_response_identity'] and
            plan['native_channels'] == common['native_channels'] and
            prepared['measurement_contract'] == common['measurement_contract'] and
            prepared['sample_time_from_trigger_ns'] == common['full_sample_time_from_trigger_ns'] and
            _observation_signature(plan['observation'], read) == common['observation'],
            'Saved component numerator/selection batches differ from their complete physical/ADC target.')
        for key in ('incident_lines_keV', 'line_masses', 'branches', 'azimuth_samples', 'first_interaction_onset_prior'):
            W.require(experiment[key] == common[key], 'Saved component line/branch/onset target differs: ' + key)
        W.require(len(plan['histories']) == len(score['rows']) == batch['physical_histories'] and
            all(row['ordinal'] == i and row['history_id'] == history['history_id']
                for i, (row, history) in enumerate(zip(score['rows'], plan['histories'], strict=True))),
            'Keep complete original history IDs and denominators in each saved lane.')
        W.require(batch['summary'] == compact_summary(score['summary']),
                  'Saved compact batch summary differs from its directly bound score.')
        W.require([row['seed'] for row in plan['strata']] == experiment['seeds'],
                  'Original physical numerical stream declarations differ.')
        streams.extend(experiment['seeds'])
        energy_seeds = experiment['proposal'].get('energy_seeds', [])
        if energy_seeds:
            W.require([row['energy_seed'] for row in plan['strata']] == energy_seeds,
                      'Original energy numerical stream declarations differ.')
            streams.extend(energy_seeds)
        if lane_name == 'selection':
            selection_plan = values['selection_plan']
            W.require(score['selection_event'] == selection_plan['selection_event'] ==
                diagnostic['observed_selection']['selection_event'] and
                score['bindings'] == {'selection_plan_sha256': bindings['selection_plan']['sha256']},
                'Selection normalization must retain the same fixed original trigger anchor.')
            streams.extend(row['noise_seed'] for row in score['rows'])
        else:
            W.require(score['bindings']['prepared_sha256'] == bindings['prepared']['sha256'],
                      'Saved full-context numerator binds another prepared ADC context.')
        checks.append({'bindings': bindings, 'physical_histories': batch['physical_histories']})
    W.require(sum(row['physical_histories'] for row in checks) == lane['physical_histories'],
              'Keep the saved lane\'s complete physical-history denominator.')
    valid = all(type(seed) is int and 0 <= seed < 2**64 for seed in streams)
    status = 'confirmed_disjoint' if valid and len(streams) == len(set(streams)) else 'unavailable'
    # Same exact saved estimator reused by several components gets one coefficient.
    fingerprint = W.digest({'physical_target_sha256': W.digest(physical_target_signature(diagnostic['common_target'])),
        'lane': lane_name, 'batches': [{key: {'sha256': value['sha256']} for key, value in row['bindings'].items()}
                                    for row in lane['batches']], 'summary': lane['summary']})
    return {'fingerprint': fingerprint, 'streams': streams, 'stream_status': status,
            'summary': lane['summary'], 'lane': lane_name, 'batch_count': len(checks)}


def _load(item, original_id, read):
    diagnostic = read(item)
    W.require(diagnostic['kind'] == NORMALIZATION_KIND and
        diagnostic['common_target_sha256'] == W.digest(diagnostic['common_target']) and
        diagnostic['common_target']['original_trigger_id'] == original_id and
        diagnostic['observed_selection']['observed_passes_actual_selector'] is True and
        diagnostic['observed_selection']['selection_event']['kind'] == 'fixed_original_trigger_anchor',
        'Bind the complete original-ID finite-context numerator and fixed-anchor selection diagnostic.')
    evidence = {name: _lane_evidence(diagnostic, name, read) for name in ('numerator', 'selection')}
    return {'binding': item, 'diagnostic': diagnostic, 'shared': _shared_target(diagnostic, read), 'evidence': evidence}


def _weighted_lane(components, lane):
    summaries = [row['saved']['diagnostic']['lanes'][lane]['summary'] for row in components]
    known = _logsum([math.log(row['photon_weight']) + summary['log_known_mc_numerator']
        for row, summary in zip(components, summaries, strict=True) if summary['log_known_mc_numerator'] is not None])
    unavailable = sum(summary['unknown_bound_unavailable_rows'] for summary in summaries)
    upper_terms = _logsum([math.log(row['photon_weight']) + summary['log_finite_unknown_upper_terms_mc_estimate']
        for row, summary in zip(components, summaries, strict=True) if summary['log_finite_unknown_upper_terms_mc_estimate'] is not None])
    combined_upper = None if unavailable else _logsum([value for value in (known, upper_terms) if value is not None])
    return {'log_known_weighted_sum': known, 'unknown_rows': sum(summary['unknown_rows'] for summary in summaries),
        'unknown_bound_unavailable_rows': unavailable, 'log_finite_unknown_upper_weighted_sum': upper_terms,
        'log_known_plus_unknown_upper_weighted_sum': combined_upper,
        'component_status_counts': [{'component_id': row['id'], 'status_counts': summary['status_counts'],
             'physical_histories': row['saved']['diagnostic']['lanes'][lane]['physical_histories'],
             'original_stratum_denominators': [{'stratum_id': stratum['stratum_id'], 'proposal_count': stratum['proposal_count']}
                                              for stratum in summary['strata']]}
            for row, summary in zip(components, summaries, strict=True)]}


def _error(components, numerator_log, selection_log):
    result = {'status': 'unavailable', 'first_order_log_mixture_mcse': None,
        'scope': 'Conditional numerical Monte Carlo error only; not physical-event independence, model uncertainty, posterior or interval coverage.'}
    if numerator_log is None or selection_log is None:
        return {**result, 'reason': 'A positive known numerator and selection estimate are required.'}
    groups = {}
    for component in components:
        for lane in ('numerator', 'selection'):
            evidence = component['saved']['evidence'][lane]
            key = evidence['fingerprint']
            if key not in groups:
                groups[key] = {**evidence, 'weights': [], 'components': []}
            groups[key]['weights'].append(math.log(component['photon_weight']))
            groups[key]['components'].append(component['id'])
    streams, terms, reused = set(), [], []
    for group in groups.values():
        if group['stream_status'] != 'confirmed_disjoint':
            return {**result, 'reason': 'A directly bound estimator has overlapping or unavailable numerical stream declarations.'}
        overlap = streams.intersection(group['streams'])
        if overlap:
            return {**result, 'reason': 'Partially shared numerical streams lack directly saved cross-moments/covariances; independence is not assumed.',
                    'shared_stream_count': len(overlap), 'reused_complete_estimators': reused}
        streams.update(group['streams'])
        summary = group['summary']
        log_value = summary['log_known_mc_numerator']
        relative = summary['known_mc_relative_standard_error']
        if not _finite(relative) or relative < 0.:
            return {**result, 'reason': 'A saved estimator has no finite relative numerical variance.'}
        if log_value is not None:
            log_coefficient = _logsum(group['weights'])
            total = numerator_log if group['lane'] == 'numerator' else selection_log
            sensitivity = math.exp(log_coefficient + log_value - total)
            terms.append((sensitivity * relative) ** 2)
        if len(group['components']) > 1:
            reused.append({'lane': group['lane'], 'component_ids': group['components'],
                'handling': 'Exact complete saved estimator reused: add coefficients before applying its variance (full reuse covariance).',
                'fingerprint': group['fingerprint']})
    return {**result, 'status': 'available_first_order', 'first_order_log_mixture_mcse': math.sqrt(math.fsum(terms)),
        'distinct_direct_stream_count': len(streams), 'complete_estimator_groups': len(groups),
        'reused_complete_estimators': reused,
        'method': 'Delta variance for log(sum wI)-log(sum wS). Identical saved estimators grouped with summed coefficients; all remaining directly declared streams are disjoint.'}


def _mismatch(left, right, path=''):
    if isinstance(left, dict) and isinstance(right, dict):
        result = []
        for key in sorted(set(left) | set(right)):
            ref = path + '.' + key if path else key
            if key not in left or key not in right:
                result.append(ref)
            else:
                result.extend(_mismatch(left[key], right[key], ref))
        return result
    return [] if left == right else [path]


def summarize(root, declaration):
    """Return only per-original-ID mixture arithmetic from bound saved evidence."""
    root = Path(root).resolve()
    W.require(declaration.get('kind') == DECLARATION_KIND and declaration.get('weight_measure') == WEIGHT_MEASURE,
              'Declare positive emitted-photon component weights before selection conditioning.')
    ids = declaration['selected_original_trigger_ids']
    components = declaration['components']
    W.require(ids and len(set(ids)) == len(ids) and all(type(value) is int and value > 0 for value in ids) and
        components and len({row['id'] for row in components}) == len(components) and all(
        isinstance(row['id'], str) and row['id'] and _finite(row['photon_weight']) and row['photon_weight'] > 0.
        and isinstance(row['diagnostics'], dict) for row in components),
        'Retain explicit distinct original IDs and named components with positive photon weights.')
    read, dependencies = _reader(root)
    saved, component_models = {}, []
    for component in components:
        laws = []
        for key, item in component['diagnostics'].items():
            W.require(str(int(key)) == key and int(key) in ids, 'A diagnostic key must be an explicitly selected original integer ID.')
            original_id = int(key)
            try:
                row = _load(item, original_id, read)
                saved[component['id'], original_id] = row
                common = physical_target_signature(row['diagnostic']['common_target'])
                laws.append({name: deepcopy(common[name]) for name in COMPONENT_FIELDS +
                    ('physical_inputs', 'physical_context', 'native_response_identity', 'native_channels',
                     'branches', 'azimuth_samples', 'first_interaction_onset_prior',
                     'physical_and_adc_producers', 'finite_response_operator')})
            except (OSError, ValueError, KeyError, TypeError, W.ControlError) as error:
                saved[component['id'], original_id] = {'unavailable': str(error), 'binding': item}
        W.require(not laws or all(value == laws[0] for value in laws),
                  'One component must retain the same complete declared source/physical law across original IDs.')
        component_models.append({'id': component['id'], 'photon_weight': component['photon_weight'],
                                 'physical_model': laws[0] if laws else None})
    events = []
    for original_id in ids:
        rows = [{**row, 'saved': saved.get((row['id'], original_id))} for row in components]
        missing = [{'component_id': row['id'], 'reason': 'No bound component diagnostic for this original ID.'
                    if row['saved'] is None else row['saved']['unavailable']}
                   for row in rows if row['saved'] is None or 'unavailable' in row['saved']]
        if missing:
            events.append({'original_trigger_id': original_id, 'status': 'unknown_component_evidence',
                'unavailable_components': missing, 'log_mixture_known_part': None,
                'numerical_error': {'status': 'unavailable', 'reason': 'All positive-weight components are required.'}})
            continue
        reference = rows[0]['saved']['shared']
        mismatch = [{'component_id': row['id'], 'differing_target_fields': _mismatch(reference, row['saved']['shared'])}
                    for row in rows[1:] if row['saved']['shared'] != reference]
        if mismatch:
            events.append({'original_trigger_id': original_id, 'status': 'not_comparable',
                'identity_mismatches': mismatch, 'log_mixture_known_part': None,
                'numerical_error': {'status': 'unavailable', 'reason': 'Complete common observation/selection target differs.'}})
            continue
        numerator, selection = (_weighted_lane(rows, lane) for lane in ('numerator', 'selection'))
        n, s = numerator['log_known_weighted_sum'], selection['log_known_weighted_sum']
        ratio = n - s if n is not None and s is not None else None
        upper_n = numerator['log_known_plus_unknown_upper_weighted_sum']
        upper_s = selection['log_known_plus_unknown_upper_weighted_sum']
        events.append({'original_trigger_id': original_id,
            'status': 'computed_known_part_numerical_diagnostic' if ratio is not None else 'unknown_positive_selection_or_numerator',
            'shared_target_sha256': W.digest(reference),
            'components': [{'id': row['id'], 'photon_weight': row['photon_weight'],
                'diagnostic': row['saved']['binding'], 'complete_component_target_sha256': row['saved']['diagnostic']['common_target_sha256'],
                'complete_component_target': deepcopy(row['saved']['diagnostic']['common_target']),
                'saved_conditional_diagnostic': row['saved']['diagnostic']['conditional_diagnostic']} for row in rows],
            'numerator': numerator, 'selection': selection, 'log_mixture_known_part': ratio,
            'log_finite_mc_unknown_envelope_lower': n - upper_s if n is not None and upper_s is not None else None,
            'log_finite_mc_unknown_envelope_upper': upper_n - s if upper_n is not None and s is not None else None,
            'unknown_contributions_present': bool(numerator['unknown_rows'] or selection['unknown_rows']),
            'numerical_error': _error(rows, n, s)})
    return {'kind': KIND, 'status': 'completed_per_original_id_diagnostic',
        'selected_original_trigger_ids': ids, 'weight_measure': WEIGHT_MEASURE,
        'components': component_models, 'events': events,
        'retained_unresolved_original_ids': [row['original_trigger_id'] for row in events if row['log_mixture_known_part'] is None],
        'formula': 'L_mix = sum_j(w_j I_j) / sum_j(w_j S_j), before selection conditioning; never sum_j(w_j I_j/S_j).',
        'component_specific_target_fields': list(COMPONENT_FIELDS) + ['physical_inputs.kernel', 'physical_inputs.normalization'],
        'input_bindings': list(dependencies.values()), 'source_sha256': {
            'tools/' + Path(__file__).name: W.sha(__file__),
            'tools/gegi_source_comparison.py': W.sha(Path(__file__).with_name('gegi_source_comparison.py')),
            'tools/gegi_latent_integral_stability.py': W.sha(Path(__file__).with_name('gegi_latent_integral_stability.py'))},
        'new_physical_histories': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'new_normalizations': 0,
        'scope': 'Saved per-event independent-single-photon spatial mixture only. Original physical/response unknowns and finite-MC upper estimates are retained; algebraic MC envelopes are not physical bounds or confidence intervals. No multiplication across physical events, event independence, source posterior, cascade, overlap, background, distance or coverage is established.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    declaration_path = args.declaration.resolve()
    W.require(declaration_path.is_relative_to(root), 'Keep the mixture declaration in this project.')
    declaration = W.read(declaration_path)
    result = summarize(root, declaration)
    result['declaration'] = {'ref': declaration_path.relative_to(root).as_posix(), 'sha256': W.sha(declaration_path)}
    output = args.output.resolve()
    W.require(output.is_relative_to(root / '.local'), 'Keep this scientific diagnostic project-local.')
    if output.exists():
        W.require(W.read(output) == result, 'Preserve a different existing mixture result.')
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        # This owned final artifact uses the existing exclusive-create convention;
        # cloud-backed Windows folders may reject the generic hard-link publish.
        with output.open('xb') as stream:
            stream.write(W.encoded(result) + b'\n')
    print(json.dumps({'output': str(output), 'status': result['status'], 'events': len(result['events']),
        'retained_unresolved_original_ids': result['retained_unresolved_original_ids']}, allow_nan=False))


if __name__ == '__main__':
    main()
