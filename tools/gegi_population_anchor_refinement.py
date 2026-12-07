"""Discharge only fully certified unknown component upper contributions.

Saved marginal densities, subset-DP results, ADC numerators, known selection
terms and complete paired errors are copied, never recomputed. A population's
old unknown upper is removed only when every original unknown component slot
is certified False, with complete slot coverage and no native/missing unknown.
Partial or unsupported exclusions leave that population upper unchanged.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import gegi_population_selection_refinement as refinement

W = refinement.W
integral = refinement.integral
KIND = 'gegi_saved_population_anchor_refinement_v1'
DECLARATION_KIND = KIND+'_declaration'
SOURCE_KIND = 'gegi_saved_population_noise_factorization_v1'
CERTIFICATE_KIND = 'gegi_saved_population_anchor_ownership_certificates_v1'
DRAW_CERTIFICATE_KIND = 'gegi_fixed_anchor_ownership_certificate_v1'
PROVED_REASON = 'all_open_activity_is_closed_left_and_strictly_after_complete_quiet_anchor_support'
IDENTITY = ('source_refinement', 'target_population', 'observation', 'archive',
    'selected_original_trigger_ids', 'electronic_initial_state', 'common_measure',
    'common_measure_sha256', 'population_count', 'noise_draws_per_population')
SCOPE = ('Only complete saved-decision None-to-False ownership certificates can remove an entire '
    'population unknown selection upper. Every original unknown component slot must be excluded; '
    'partial proofs, missing noise slots and native unknowns retain the original upper. Original '
    'known terms, ADC numerator, point ratio, concentration and full paired-error snapshot are '
    'unchanged. This is finite-estimator completion accounting, not convergence, calibrated '
    'precision, source accuracy, posterior or coverage. No q/marginal/DP/selector/noise/native '
    'or old normalization is rerun.')


def _proof(event, certified, operator_sha):
    proof = certified['certificate']; original = event['selected_at_original_anchor']
    W.require(certified['original_trigger_id'] == event['original_trigger_id'] and
        certified['anchor_index'] == event['anchor_index'] and
        certified['original_selected_at_original_anchor'] is original and
        proof['kind'] == DRAW_CERTIFICATE_KIND and proof['anchor_index'] == event['anchor_index'] and
        proof['decision_sha256'] == W.digest(event['selection']) and
        proof['operator_sha256'] == operator_sha and proof['original_anchor_value'] is original,
        'A certificate must authenticate the exact original saved anchor decision.')
    if proof['status'] == 'proved_not_original_anchor':
        W.require(original is None and proof['anchor_value'] is False and proof['reason'] == PROVED_REASON,
            'Only the existing narrow None-to-False proof may change an unknown anchor.')
    else:
        W.require(proof['status'] in ('unchanged_original_decision', 'unresolved_anchor_ownership') and
            proof['anchor_value'] is original and (original is None or proof['status'] == 'unchanged_original_decision'),
            'No certificate may change known flags or create a True selection.')
    return proof['anchor_value']


def _coverage(source, observation):
    events = observation['events']; ids = source['selected_original_trigger_ids']
    seen_windows, seen_columns = [], []
    for component in source['components']:
        indices = component['window_indices']
        W.require(indices == sorted(set(indices)) and all(type(index) is int and
            0 <= index < len(events) for index in indices) and
            component['original_trigger_ids'] == [events[index]['original_trigger_id'] for index in indices] and
            component['anchor_indices'] == [events[index]['anchor_index'] for index in indices] and
            component['context_metadata_sha256'] == [events[index]['context_metadata_sha256'] for index in indices] and
            component['union_columns'] == sorted({value for index in indices for value in events[index]['union_columns']}),
            'Each saved component must cover its exact original windows, anchors and ADC columns.')
        seen_windows.extend(indices); seen_columns.extend(component['union_columns'])
    W.require(sorted(seen_windows) == list(range(len(events))) and
        [event['original_trigger_id'] for event in events] == ids and
        len(seen_columns) == len(set(seen_columns)) and
        sorted(seen_columns) == list(range(observation['full_shape'][1])),
        'Require full disjoint original component coverage; partial certificates cannot discharge a row upper.')


def _row_evidence(row, certified, selected, components, original_events, operator_sha, m):
    W.require(certified['id'] == row['id'] and certified['selection'] == row['new_selection'] and
        certified['noise_plan'] == selected['plan'] and certified['noise_seed'] == selected['noise_seed'] == row['new_noise_seed'] and
        certified['declared_draws'] == selected['declared_draws'] == m and
        certified['evaluated_draws'] == selected['evaluated_draws'] == len(selected['rows']) == len(certified['rows']) and
        certified['original_selected_count'] == selected['selected_count'] and
        certified['original_unknown_count'] == selected['unknown_count'],
        'Retain each population selection binding, noise stream, denominator and complete certificate rows.')
    nf = row['noise_factorization']; draws = nf['component_draws']
    known_native = nf['status'] == 'computed_saved_marginal_distinct_index_outside_cell'
    if known_native:
        W.require(len(draws) == nf['retained_original_noise_draws'] == len(selected['rows']) and
            nf['original_noise_denominator'] == m and
            nf['unattempted_original_noise_slots'] == m-len(draws),
            'Retain every original marginal slot and all unattempted slots.')
    unknown_slots = []; covered = 0
    for ordinal, (draw, certificate) in enumerate(zip(selected['rows'], certified['rows'], strict=True)):
        W.require(draw['draw_ordinal'] == certificate['draw_ordinal'] == ordinal and
            draw['draw'] == certificate['draw'] and
            draw['union_adc_codes_sha256'] == certificate['union_adc_codes_sha256'] and
            certificate['noise_seed'] == selected['noise_seed'] and
            certificate['original_selected_at_all_original_anchors'] is draw['selected_at_all_original_anchors'] and
            certificate['original_log_noise_importance_weight'] == draw['log_weight'] and
            [event['original_trigger_id'] for event in draw['events']] == list(original_events) ==
                [event['original_trigger_id'] for event in certificate['events']],
            'Authenticate exact draw ordinal, original flags, NPZ binding and complete anchor order.')
        refined = {}; event_map = {}
        for event, certified_event in zip(draw['events'], certificate['events'], strict=True):
            original = original_events[event['original_trigger_id']]
            W.require(event['anchor_index'] == original['anchor_index'] and
                certified_event['context_metadata_sha256'] == original['context_metadata_sha256'],
                'Certificates must use the exact original fixed-anchor covariates.')
            refined[event['original_trigger_id']] = _proof(event, certified_event, operator_sha)
            event_map[event['original_trigger_id']] = event
        if not known_native:
            continue
        marginal = draws[ordinal]
        W.require(marginal['draw_ordinal'] == ordinal and marginal['draw'] == draw['draw'] and
            marginal['union_adc_codes_sha256'] == draw['union_adc_codes_sha256'] and
            [term['component_id'] for term in marginal['component_marginals']] ==
                [component['id'] for component in components], 'Every original draw must cover every saved component once.')
        for component, term in zip(components, marginal['component_marginals'], strict=True):
            flags = [event_map[tid]['selected_at_original_anchor'] for tid in component['original_trigger_ids']]
            original_flag = False if any(flag is False for flag in flags) else None if any(
                flag is None for flag in flags) else True
            W.require(term['selected_at_all_component_anchors'] is original_flag,
                'The saved marginal component flag must match its original per-anchor decisions.')
            if original_flag is None:
                false_ids = [tid for tid in component['original_trigger_ids'] if
                    event_map[tid]['selected_at_original_anchor'] is None and refined[tid] is False]
                excluded = bool(false_ids); covered += int(excluded)
                unknown_slots.append({'draw_ordinal': ordinal, 'draw': deepcopy(draw['draw']),
                    'component_id': component['id'], 'original_trigger_ids': deepcopy(component['original_trigger_ids']),
                    'certified_false_original_trigger_ids': false_ids, 'component_certified_false': excluded})
    if known_native:
        W.require(len(unknown_slots) == nf['unknown_component_slot_count']-
            nf['unattempted_original_noise_slots']*len(components),
            'All original unknown component slots must be explicitly accounted for.')
    complete = known_native and nf['unattempted_original_noise_slots'] == 0
    discharge = (row['log_unknown_selection_upper'] is not None and complete and
        bool(unknown_slots) and covered == len(unknown_slots))
    return {'id': row['id'], 'original_log_unknown_selection_upper': row['log_unknown_selection_upper'],
        'status': 'entire_unknown_upper_certified_excluded' if discharge else 'original_upper_preserved',
        'complete_native_and_noise_coverage': complete, 'unknown_component_slots': unknown_slots,
        'original_unknown_component_slot_count': nf.get('unknown_component_slot_count'),
        'certified_false_component_slot_count': covered, 'unknown_upper_removed': discharge,
        'certificate_population_id': certified['id'],
        'log_refined_unknown_selection_upper': None if discharge else row['log_unknown_selection_upper']}


def summarize(root, declaration):
    root = Path(root).resolve(); read, bound, bindings = refinement._reader(root)
    W.require(declaration.get('kind') == DECLARATION_KIND, 'Declare the exact saved factorization and ownership certificates.')
    original = read(declaration['source_result']); certificate = read(declaration['anchor_ownership'])
    W.require(original['kind'] == SOURCE_KIND and
        original['status'] == 'numerically_unresolved_conditional_noise_factorization' and
        certificate['kind'] == CERTIFICATE_KIND and certificate['status'] == 'saved_metadata_certificates_only' and
        all(original[key] == certificate[key] for key in IDENTITY) and
        W.digest(certificate['operator_contract']) == certificate['operator_sha256'] and
        all(original['source_sha256'].get(ref) == digest for ref, digest in
            certificate['operator_contract']['source_sha256'].items()),
        'Bind the same complete populations, original anchor operator, physical target and ADC measure.')
    for ref, digest in certificate['source_sha256'].items():
        bound({'ref': ref, 'sha256': digest})
    baseline = read(original['source_refinement']); observation = read(original['observation'])
    W.require(baseline['kind'] == refinement.KIND and
        original['population_count'] == len(original['rows']) == len(certificate['rows']) == len(baseline['rows']) and
        [row['id'] for row in original['rows']] == [row['id'] for row in certificate['rows']] ==
            [row['id'] for row in baseline['rows']] and
        original['numerator'] == baseline['numerator'] and
        observation == original['common_measure']['observation'],
        'Retain the complete original population order and sealed numerator/observation.')
    _coverage(original, observation)
    original_events = {event['original_trigger_id']: event for event in observation['events']}
    rows = deepcopy(original['rows']); evidence = []
    for row, certified, saved in zip(rows, certificate['rows'], baseline['rows'], strict=True):
        W.require(all(row[key] == saved[key] for key in ('id', 'new_selection', 'new_noise_seed',
            'numerator', 'response', 'log_importance_weight', 'log_weighted_numerator', 'log_unknown_numerator_upper')),
            'Do not alter original known ADC/outer-weight identities while refining only unknown selection bounds.')
        selected = read(row['new_selection'])
        W.require(selected['common_target']['observation'] == observation and
            selected['common_target_sha256'] == row['response_specific_common_target_sha256'] and
            selected['source_sha256'] == original['common_measure']['factor_source_sha256'],
            'The source per-anchor decisions must share the exact original population-specific selector target.')
        proof = _row_evidence(row, certified, selected, original['components'], original_events,
            certificate['operator_sha256'], original['noise_draws_per_population'])
        evidence.append(proof)
        if proof['unknown_upper_removed']:
            row['log_unknown_selection_upper'] = None
    derived = deepcopy(original); selection = derived['selection']; ratio = derived['conditional_diagnostic']
    upper = [row['log_unknown_selection_upper'] for row in rows if row['log_unknown_selection_upper'] is not None]
    selection['unknown_population_ids'] = [row['id'] for row in rows if row['log_unknown_selection_upper'] is not None]
    if any(item['unknown_upper_removed'] for item in evidence):
        total = integral._logsum(upper)
        selection['log_unknown_upper_estimate'] = None if total is None else total-math.log(original['population_count'])
        selection['log_known_plus_unknown_upper_estimate'] = integral._logsum([
            selection['log_known_estimate'], selection['log_unknown_upper_estimate']])
        ratio['unknown_contributions_present'] = bool(derived['numerator']['unknown_population_ids'] or selection['unknown_population_ids'])
        ln = derived['numerator']['log_known_estimate']; us = selection['log_known_plus_unknown_upper_estimate']
        un = derived['numerator']['log_known_plus_unknown_upper_estimate']; ls = selection['log_known_estimate']
        ratio['log_unknown_envelope_lower'] = None if ln is None or us is None else ln-us
        ratio['log_unknown_envelope_upper'] = None if un is None or ls is None else un-ls
    derived.update(kind=KIND, status='anchor_selection_boundary_refined_numerically_unresolved',
        formal_target_status='unavailable_unknown_contributions' if ratio['unknown_contributions_present'] else 'numerically_unresolved',
        source_result=deepcopy(declaration['source_result']), anchor_ownership=deepcopy(declaration['anchor_ownership']),
        rows=rows, point_and_error_unchanged=True,
        anchor_refinement={'population_rows': evidence, 'operator_sha256': certificate['operator_sha256'],
            'certificate_summary': deepcopy(certificate['summary']),
            'original_selection': deepcopy(original['selection']),
            'known_values_and_error_snapshot_unchanged': True,
            'paired_error_source_result': deepcopy(declaration['source_result']),
            'paired_error_recomputed': False,
            'invariance_reason': 'Certified slots only changed None to False. Known DP paths, their saved densities, numerator and known selection stay identical; the original complete covariance/concentration snapshot is copied without upgrading its precision status.',
            'scope': SCOPE},
        derivation_source_sha256={'tools/'+Path(__file__).name: W.sha(__file__)},
        input_bindings=list({item['ref']: item for item in [*original['input_bindings'], *bindings.values()]}.values()),
        new_noise=0, new_native=0, new_transport=0, new_population_draws=0, new_numerator_scores=0,
        new_selector_evaluations=0, new_anchor_evaluations=0, new_marginal_density_calculations=0,
        new_dynamic_programs=0, old_normalizations_recomputed=False,
        scope=original['scope']+' '+SCOPE)
    return derived


def write_result(root, declaration_path, output):
    root, declaration_path, output = (Path(path).resolve() for path in (root, declaration_path, output))
    W.require(declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local'),
        'Keep the explicit declaration and new saved refinement in this project.')
    item = refinement.binding(root, declaration_path)
    result = summarize(root, W.read(declaration_path)); result['declaration'] = item
    W.require(refinement.binding(root, declaration_path) == item, 'The anchor-refinement declaration changed during derivation.')
    refinement._save(output, result)
    return {'kind': KIND, 'status': result['status'], 'result': refinement.binding(root, output),
        'unknown_population_ids': result['selection']['unknown_population_ids'],
        'point_and_error_unchanged': True, 'new_selector_evaluations': 0, 'new_dynamic_programs': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('refine',))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(write_result(args.root, args.declaration, args.output), allow_nan=False))


if __name__ == '__main__':
    main()
