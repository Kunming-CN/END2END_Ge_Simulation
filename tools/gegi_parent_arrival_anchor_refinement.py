"""Refine saved arrival-selection unknown bounds using bound anchor certificates.

Only an original None certified as False may change. Original numerator,
known selection mass, point estimate and complete paired error receipt are
copied exactly. No selector, response, score, noise, quadrature or old combine
routine is called. The derived upper bound is not source-accuracy evidence.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import scenario_workflow as W

KIND = 'gegi_parent_arrival_anchor_refinement_v1'
DECLARATION_KIND = KIND + '_declaration'
ARRIVAL_KIND = 'gegi_finite_parent_arrival_evaluation_v1'
CERTIFICATE_KIND = 'gegi_saved_arrival_anchor_ownership_certificates_v1'
DRAW_CERTIFICATE_KIND = 'gegi_fixed_anchor_ownership_certificate_v1'
PROVED_REASON = 'all_open_activity_is_closed_left_and_strictly_after_complete_quiet_anchor_support'
IDENTITY_FIELDS = ('row_id', 'row_ordinal', 'atom_id', 'parent_id', 'parent_ids', 'onset_draw_ordinal',
    'onset_draw_count', 'onset_from_trigger_ns', 'exact_saved_zero_reuse', 'zero_time_integral',
    'prior_count', 'initial_parent_count', 'log_prior_mass', 'log_p_minus_log_q')
SCOPE = ('Saved finite-context fixed-anchor ownership refinement only. An original unknown draw '
    'may become False when its bound certificate proves that all open activity starts after the '
    'original anchor. No new True decision, physical zero, noise precision or source accuracy follows. '
    'Original complete-parent library, uniform finite arrival prior, actual ADC clock, pre frames, '
    'all original IDs and any native/quadrature/model unknowns remain. The known numerator/selection '
    'ratio and paired Monte Carlo error are unchanged. Bounds are finite saved-estimator '
    'known/unknown accounting, not confidence intervals or calibrated coverage. No interaction '
    'reconstruction state is changed or certified, and no product across physical events is formed.')


def _reader(root):
    documents, bindings = {}, {}
    def read(item, *, document=True):
        W.require(type(item) is dict and set(item) == {'ref', 'sha256'}, 'Bind each saved refinement input by exact ref and SHA256.')
        ref = item['ref']; path = W.safe_path(root, ref)
        if ref not in bindings:
            W.require(W.sha(path) == item['sha256'], 'A sealed refinement input changed: ' + ref)
            bindings[ref] = deepcopy(item)
        else:
            W.require(bindings[ref] == item, 'One refinement input has conflicting bindings.')
        if not document:
            return path
        if ref not in documents:
            documents[ref] = W.read(path)
        return documents[ref]
    return read, bindings


def _logsum(values):
    if not values:
        return None
    largest = max(values)
    return largest + math.log(math.fsum(math.exp(value - largest) for value in values))


def _validate_row(arrival, certificate, selected, anchor, operator_sha):
    """Authenticate every ordinal and permit exactly the certified one-way change."""
    for key in IDENTITY_FIELDS:
        W.require((key in arrival) == (key in certificate) and arrival.get(key) == certificate.get(key),
                  'Certificate changed an original arrival/parent/prior identity: ' + key)
    W.require(arrival['selection'] == certificate['selection'] and selected['noise_seed'] ==
        arrival['noise_seed'] == certificate['noise_seed'] and selected['draws'] == certificate['noise_draws'] and
        selected['declared_draws'] == certificate['declared_draws'] and
        selected['evaluated_draws'] == certificate['evaluated_draws'] and
        selected['selected_count'] == certificate['original_selected_count'] and
        selected['unknown_count'] == certificate['original_unknown_count'] and
        len(selected['rows']) == selected['evaluated_draws'] == len(certificate['rows']) and
        selected['evaluated_draws'] in (0, selected['declared_draws']),
        'Preserve every original selection binding, noise seed, draw ordinal and denominator.')
    proved = 0
    original_flags, refined_flags = [], []
    for ordinal, (draw, certified) in enumerate(zip(selected['rows'], certificate['rows'], strict=True)):
        proof = certified['certificate']; original = draw['selected_at_original_anchor']
        W.require(original is True or original is False or original is None, 'Original flags are True, False or unknown.')
        W.require(draw['draw_ordinal'] == certified['draw_ordinal'] == ordinal and
            certified['noise_seed'] == selected['noise_seed'] and
            certified['original_selected_at_original_anchor'] is original and
            proof['kind'] == DRAW_CERTIFICATE_KIND and proof['anchor_index'] == anchor and
            proof['decision_sha256'] == W.digest(draw['selection']) and
            proof['operator_sha256'] == operator_sha and proof['original_anchor_value'] is original,
            'Certificate does not authenticate the exact saved decision/anchor/draw/stream.')
        refined = proof['anchor_value']
        if proof['status'] == 'proved_not_original_anchor':
            W.require(original is None and refined is False and proof['reason'] == PROVED_REASON,
                'Only an original unknown proved not to own this anchor may become False.')
            proved += 1
        else:
            W.require(proof['status'] in ('unchanged_original_decision', 'unresolved_anchor_ownership') and
                refined is original and (original is None or proof['status'] == 'unchanged_original_decision'),
                'A certificate may not create True or alter any known decision.')
        original_flags.append(original); refined_flags.append(refined)
    k = sum(flag is True for flag in original_flags)
    u = sum(flag is None for flag in original_flags) + selected['declared_draws'] - selected['evaluated_draws']
    remaining = sum(flag is None for flag in refined_flags) + selected['declared_draws'] - selected['evaluated_draws']
    W.require(k == selected['selected_count'] == sum(flag is True for flag in refined_flags) and
        u == selected['unknown_count'] and proved == certificate['proved_not_anchor_count'] and
        remaining == certificate['remaining_unknown_count'] == u - proved,
        'The certificate must conserve selected/false/unknown counts with no new True.')
    return {'original_unknown_count': u, 'proved_not_anchor_count': proved,
        'remaining_unknown_count': remaining, 'selected_count_unchanged': k,
        'declared_draws': selected['declared_draws'], 'evaluated_draws': selected['evaluated_draws']}


def summarize(root, declaration):
    """Derive a new result from sealed inputs, preserving all old scientific files."""
    root = Path(root).resolve()
    W.require(declaration.get('kind') == DECLARATION_KIND, 'Declare a saved arrival-result/certificate derivation.')
    result_binding, cert_binding = declaration['source_result'], declaration['anchor_ownership']
    read, bindings = _reader(root); original, certificate = read(result_binding), read(cert_binding)
    W.require(original['kind'] == ARRIVAL_KIND + '_result' and certificate['kind'] == CERTIFICATE_KIND and
        certificate['result'] == result_binding and certificate['plan'] == original['plan'] and
        certificate['archive'] == original['archive'] and
        certificate['original_trigger_id'] == original['original_trigger_id'] and
        certificate['selected_original_trigger_ids'] == original['selected_original_trigger_ids'] and
        len(certificate['rows']) == len(original['rows']), 'Bind the complete original result, physical target and full original-ID group.')
    plan = read(original['plan'])
    W.require(plan['kind'] == ARRIVAL_KIND and original['common_target'] == plan['common_target'] and
        original['common_target_sha256'] == plan['common_target_sha256'] == W.digest(original['common_target']) and
        original['library'] == plan['library'] and original['archive'] == plan['archive'] and
        original['original_trigger_id'] == plan['original_trigger_id'] and
        original['selected_original_trigger_ids'] == plan['selected_original_trigger_ids'] and
        certificate['anchor_index'] == plan['selection_event']['anchor_index'] and
        certificate['operator_sha256'] == W.digest(certificate['operator_contract']),
        'Keep the same arrival model, original ADC/pre clock, library and fixed selection anchor.')
    for ref, digest in certificate['source_sha256'].items():
        read({'ref': ref, 'sha256': digest}, document=False)
    anchor = certificate['anchor_index']; rows = []; upper = []; unknown_priors = []; frequency_priors = []
    unavailable, unknown_rows = 0, 0
    totals = {'arrival_rows': len(original['rows']), 'declared_noise_draws': 0, 'evaluated_noise_draws': 0,
        'original_selected_noise_draws': 0, 'original_unknown_noise_draws': 0,
        'proved_not_anchor_noise_draws': 0, 'remaining_unknown_noise_draws': 0}
    for ordinal, (arrival, certified) in enumerate(zip(original['rows'], certificate['rows'], strict=True)):
        W.require(arrival['row_ordinal'] == certified['row_ordinal'] == ordinal,
                  'Every original arrival row must appear exactly once in the same order.')
        selected = read(arrival['selection']); read(selected['draws'], document=False)
        refinement = _validate_row(arrival, certified, selected, anchor, certificate['operator_sha256'])
        n = read(arrival['numerator']); evidence = n['pre_evidence']
        W.require(evidence == arrival['pre_evidence'], 'Preserve the bound original pre evidence; no score or quadrature may change.')
        d = evidence.get('log_scaled_evidence') if evidence['status'] == 'available_saved_pre_evidence' else None
        logprior = arrival['log_prior_mass'] + arrival['log_p_minus_log_q']
        averaging = math.log(arrival['onset_draw_count'])
        logbase = logprior + d if d is not None else None
        W.require(logbase == arrival['log_unaveraged_parent_pre_weight'],
                  'Retain the exact original pi * (p/q) * D contribution and onset denominator.')
        u, m = refinement['remaining_unknown_count'], refinement['declared_draws']
        if d is None:
            unavailable += 1; unknown_rows += 1; unknown_priors.append(math.exp(logprior - averaging))
            frequency_priors.append(math.exp(logprior - averaging))
        elif u:
            unknown_rows += 1
            upper.append(logbase - averaging + math.log(u / m))
            unknown_priors.append(math.exp(logprior - averaging))
            frequency_priors.append(math.exp(logprior - averaging) * u / m)
        row = deepcopy(arrival)
        row['anchor_refinement'] = {**refinement, 'certificate_row_ordinal': ordinal,
            'certificate': cert_binding, 'original_selection': deepcopy(arrival['selection']),
            'remaining_unknown_frequency': u / m,
            'log_refined_unknown_upper_contribution': logbase - averaging + math.log(u / m) if logbase is not None and u else None}
        rows.append(row)
        for key, value in (('declared_noise_draws', m), ('evaluated_noise_draws', refinement['evaluated_draws']),
            ('original_selected_noise_draws', refinement['selected_count_unchanged']),
            ('original_unknown_noise_draws', refinement['original_unknown_count']),
            ('proved_not_anchor_noise_draws', refinement['proved_not_anchor_count']),
            ('remaining_unknown_noise_draws', u)):
            totals[key] += value
    W.require(totals == certificate['summary'], 'The certificate census must match every sealed arrival/noise row.')
    derived = deepcopy(original); summary = derived['summary']; old_selection = original['summary']['selection']
    selection = summary['selection']
    selection['log_finite_unknown_upper_weighted_sum'] = _logsum(upper)
    selection['log_known_plus_unknown_upper_weighted_sum'] = None if unavailable else _logsum(
        ([selection['log_known_weighted_sum']] if selection['log_known_weighted_sum'] is not None else []) + upper)
    selection['unknown_arrival_row_count'] = unknown_rows
    selection['unknown_D_unavailable_rows'] = unavailable
    selection['unknown_prior_mass_importance_mc_estimate'] = math.fsum(unknown_priors)
    selection['unknown_noise_fraction_prior_mass_importance_mc_estimate'] = math.fsum(frequency_priors)
    selection['refinement_scope'] = 'Only the bound certified None-to-False draws leave the old unknown frequency; D/native/quadrature unknowns cannot be discharged by anchor ownership.'
    numerator = summary['numerator']; ln = numerator['log_known_weighted_sum']; ls = selection['log_known_weighted_sum']
    diagnostic = summary['conditional_diagnostic']
    diagnostic['unknown_contributions_present'] = bool(numerator['unknown_arrival_row_count'] or selection['unknown_arrival_row_count'])
    diagnostic['log_known_unknown_envelope_lower'] = ln - selection['log_known_plus_unknown_upper_weighted_sum'] if ln is not None and selection['log_known_plus_unknown_upper_weighted_sum'] is not None else None
    diagnostic['log_known_unknown_envelope_upper'] = numerator['log_known_plus_unknown_upper_weighted_sum'] - ls if ls is not None and numerator['log_known_plus_unknown_upper_weighted_sum'] is not None else None
    diagnostic['envelope_scope'] = 'Finite saved-Monte-Carlo known/unknown accounting after certified anchor exclusion; not a confidence interval, true-zero probability or source-accuracy claim.'
    W.require(summary['numerator'] == original['summary']['numerator'] and
        selection['log_known_weighted_sum'] == old_selection['log_known_weighted_sum'] and
        diagnostic['log_conditional_estimate'] == original['summary']['conditional_diagnostic']['log_conditional_estimate'] and
        derived['numerical_error'] == original['numerical_error'],
        'Original numerator, known selection, point estimate and complete paired error must remain exactly unchanged.')
    original_counts = {key: deepcopy(original[key]) for key in ('new_transport', 'new_native', 'new_noise',
        'new_scores', 'new_onset_draws', 'reused_zero_noise_draws') if key in original}
    derived.update(kind=KIND, status='anchor_selection_boundary_refined_accuracy_unresolved',
        scientific_status='accuracy_unresolved', original_result=deepcopy(result_binding), source_result=deepcopy(result_binding),
        anchor_ownership=deepcopy(cert_binding), derivation_declaration=deepcopy(declaration), rows=rows,
        point_and_error_unchanged=True, original_computation_counts=original_counts,
        anchor_refinement={'summary': totals, 'original_status': original['status'],
            'original_selection_summary': deepcopy(old_selection),
            'operator_sha256': certificate['operator_sha256'],
            'invariance_reason': 'Only None-to-False changed. Every known selected indicator and all numerator factors are identical, so the saved known ratio and its paired-row/noise variance estimator are mathematically unchanged.',
            'retained_limits': SCOPE},
        derivation_source_sha256={'tools/' + Path(__file__).name: W.sha(__file__)},
        input_bindings=list({item['ref']: item for item in [*original['input_bindings'], *bindings.values()]}.values()),
        new_transport=0, new_native=0, new_noise=0, new_scores=0, new_onset_draws=0,
        new_selector_evaluations=0, reused_saved_noise_draws=totals['evaluated_noise_draws'], scope=original['scope'] + ' ' + SCOPE)
    return derived


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--result', type=Path, required=True)
    parser.add_argument('--certificate', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); root = args.root.resolve(); output = args.output.resolve()
    def binding(path):
        path = path.resolve(); W.require(path.is_relative_to(root), 'Keep certificate derivation inputs project-local.')
        return {'ref': path.relative_to(root).as_posix(), 'sha256': W.sha(path)}
    W.require(output.is_relative_to(root / '.local') and not output.exists(), 'Save a new derived result without replacing original science.')
    value = summarize(root, {'kind': DECLARATION_KIND, 'source_result': binding(args.result),
        'anchor_ownership': binding(args.certificate)})
    W.write(output, value)
    print(json.dumps({'kind': KIND, 'original_trigger_id': value['original_trigger_id'],
        'status': value['status'], 'summary': value['anchor_refinement']['summary'],
        'log_conditional_estimate': value['summary']['conditional_diagnostic']['log_conditional_estimate'],
        'paired_mcse': value['numerical_error']['first_order_log_ratio_mcse'],
        'point_and_error_unchanged': value['point_and_error_unchanged'], 'new_noise': 0, 'new_scores': 0}, allow_nan=False))


if __name__ == '__main__':
    main()
