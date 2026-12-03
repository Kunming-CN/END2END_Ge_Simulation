"""Summarize saved conditional diagnostics without running a scientific stage."""
from __future__ import annotations

import copy
import itertools
import math
from pathlib import Path
import re

import scenario_workflow as W

KIND = 'gegi_source_hypothesis_comparison_v1'
NORMALIZATION = 'gegi_finite_conditional_normalization_diagnostic_v1'
PHYSICAL_FIELDS = ('physical_inputs', 'physical_context', 'native_response_identity', 'native_channels',
    'incident_lines_keV', 'line_masses', 'branches', 'azimuth_samples', 'first_interaction_onset_prior',
    'physical_and_adc_producers', 'finite_response_operator')
SCOPE = ('Saved conditional-log diagnostics for declared source hypotheses. Scores sum only the explicitly '
    'reported common modeled original-ID subset; they are not the complete selected-population joint likelihood. '
    'No physical-event independence, calibrated source probability, distance or coverage is established. '
    'Missing independent numerical-error evidence stays unresolved. Finite-MC unknown envelopes are not confidence intervals.')


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _sum(rows, key):
    values = [row.get(key) for row in rows]
    return math.fsum(values) if values and all(map(_finite, values)) else None


def _same_archive(config, target):
    acquisition = config['acquisition']
    found = False
    for observation in (target.get('observation', {}), target.get('fit_observation_identity', {}), target):
        bindings = observation.get('source_adc_identity', {}).get('input_binding', {})
        for role, expected in (('acquisition', acquisition['report']), ('candidate_archive', acquisition['candidate_archive'])):
            if role in bindings:
                W.require(bindings[role] == expected, 'A saved diagnostic belongs to another acquisition or archive.')
                found |= role == 'candidate_archive'
    return found


def summarize(root, config, stage):
    """Return one small derived comparison; unavailable cases never disappear."""
    root = Path(root)
    ids = list(config.get('original_trigger_ids', config['acquisition']['selected_original_trigger_ids']))
    points = config['source_points']
    specifications = stage.get('candidate_sources', config.get('candidate_sources', []))
    indexed = {(row['original_trigger_id'], str(row['source_id'])): row for row in specifications}
    W.require(len(indexed) == len(specifications), 'Keep one diagnostic declaration per original ID and source.')
    targets, bindings, sources = {}, [], []
    for point in points:
        sid = str(point['id'])
        cases = []
        for tid in ids:
            declared = indexed.get((tid, sid), {})
            row = dict(original_trigger_id=tid, source_id=sid, status='missing',
                       log_conditional_estimate=None, first_order_log_ratio_mcse=None)
            if declared.get('status') in ('unsupported', 'unknown'):
                row.update(status='unknown', reason=declared.get('unsupported_reason', declared.get('reason')))
            elif declared.get('diagnostic_ref'):
                path = W.safe_path(root, declared['diagnostic_ref'])
                if path.is_file():
                    value = W.read(path)
                    binding = dict(ref=declared['diagnostic_ref'], sha256=W.sha(path),
                                   original_trigger_id=tid, source_id=sid)
                    bindings.append(binding)
                    row['diagnostic'] = binding
                    if value.get('kind') != NORMALIZATION:
                        row.update(status='unknown', reason='Saved artifact is not the full-context conditional normalization diagnostic.')
                    else:
                        target = value['common_target']
                        W.require(target['original_trigger_id'] == tid and target['source_mm'] == point['source_mm'],
                                  'Saved diagnostic changed the declared original ID or source point.')
                        if _same_archive(config, target):
                            conditional = value['conditional_diagnostic']
                            row.update(status='modeled' if _finite(conditional.get('log_conditional_estimate')) else 'unknown',
                                log_conditional_estimate=conditional.get('log_conditional_estimate'),
                                first_order_log_ratio_mcse=conditional.get('first_order_log_ratio_mcse'),
                                log_mc_envelope_lower=conditional.get('log_mc_envelope_lower'),
                                log_mc_envelope_upper=conditional.get('log_mc_envelope_upper'),
                                unknown_contributions_present=conditional.get('unknown_contributions_present'),
                                unknowns=copy.deepcopy(conditional.get('unknowns', {})),
                                numeric_error_scope=conditional.get('error_method'),
                                saved_scientific_status=value.get('status'))
                            targets[tid, sid] = target
                        else:
                            row.update(status='unknown', reason='Saved diagnostic has no bound original archive provenance.')
            cases.append(row)
        sources.append(dict(source_id=sid, source_mm=copy.deepcopy(point['source_mm']),
            selected_original_trigger_ids=ids.copy(),
            modeled_original_trigger_ids=[row['original_trigger_id'] for row in cases if row['status'] == 'modeled'],
            unknown_original_trigger_ids=[row['original_trigger_id'] for row in cases
                if row['status'] == 'unknown' or row.get('unknown_contributions_present') is True],
            missing_original_trigger_ids=[row['original_trigger_id'] for row in cases if row['status'] == 'missing'],
            cases=cases))
    common = [tid for tid in ids if sources and all(tid in row['modeled_original_trigger_ids'] for row in sources)]
    same_target = all(len({W.digest({key: value for key, value in targets[tid, row['source_id']].items()
                                    if key != 'source_mm'}) for row in sources}) == 1 for tid in common)
    physical = [{key: target.get(key) for key in PHYSICAL_FIELDS} for target in targets.values()]
    same_physics = not physical or all(row == physical[0] for row in physical)
    compatible = bool(common) and same_target and same_physics
    for source in sources:
        rows = [row for row in source['cases'] if row['original_trigger_id'] in common]
        source.update(score_original_trigger_ids=common.copy(), log_score=_sum(rows, 'log_conditional_estimate'),
            first_order_log_score_mcse=rows[0]['first_order_log_ratio_mcse'] if len(rows) == 1 else None,
            log_mc_envelope_lower=_sum(rows, 'log_mc_envelope_lower'),
            log_mc_envelope_upper=_sum(rows, 'log_mc_envelope_upper'),
            comparable=False, status='numerically_unresolved',
            numeric_error_evidence='Saved per-candidate estimates only; no independent error for this source sum is established.')
    contrasts = []
    for left, right in itertools.combinations(sources, 2):
        available = compatible and _finite(left['log_score']) and _finite(right['log_score'])
        lower = [right['log_mc_envelope_lower'], left['log_mc_envelope_upper']]
        upper = [right['log_mc_envelope_upper'], left['log_mc_envelope_lower']]
        contrasts.append(dict(left_source_id=left['source_id'], right_source_id=right['source_id'],
            log_right_minus_left=right['log_score'] - left['log_score'] if available else None,
            first_order_log_contrast_mcse=None,
            finite_mc_unknown_envelope=[lower[0]-lower[1] if available and all(map(_finite, lower)) else None,
                                        upper[0]-upper[1] if available and all(map(_finite, upper)) else None],
            comparable=False, status='numerically_unresolved',
            reason='No saved independent numerical-error evidence for this cross-source contrast.'))
    unresolved = any(row['unknown_original_trigger_ids'] or row['missing_original_trigger_ids'] for row in sources)
    return dict(kind=KIND, status='numerically_unresolved', selected_original_trigger_ids=ids,
        common_modeled_original_trigger_ids=common, source_points=copy.deepcopy(points), sources=sources, contrasts=contrasts,
        acquisition=copy.deepcopy(config['acquisition']), input_diagnostics=bindings,
        target_compatibility=dict(same_target_except_source=same_target, common_physical_model=same_physics,
                                  log_scores_comparable=compatible),
        full_joint_status='unresolved_original_cases_retained' if unresolved else 'physical_event_independence_and_accuracy_not_established',
        conditional_model_preference=None, source_distance_mm=None,
        scientific_stages_recomputed=False, scope=SCOPE)


def legacy_summary(value, selected_ids):
    """Present a sealed fixed-comparison result without altering its original science."""
    modeled = value.get('modeled_original_trigger_ids', [])
    unknown = value.get('unresolved_original_trigger_ids', [])
    hypotheses = value.get('compared_source_hypotheses_mm', {})
    logs = value.get('modeled_pair_log_conditional_by_source', {})
    checks = value.get('accuracy_checks', {})
    comparable = bool(checks) and all(checks.values()) and not unknown
    sources = [dict(source_id=str(sid), source_mm=xyz, selected_original_trigger_ids=list(selected_ids),
        modeled_original_trigger_ids=copy.deepcopy(modeled), unknown_original_trigger_ids=copy.deepcopy(unknown),
        missing_original_trigger_ids=[], score_original_trigger_ids=copy.deepcopy(modeled),
        log_score=logs.get(str(sid)), first_order_log_score_mcse=None, comparable=comparable,
        status=value.get('status'), cases=[row for row in value.get('per_candidate_source', [])
                                          if str(row.get('source_index')) == str(sid)]) for sid, xyz in hypotheses.items()]
    contrasts = []
    for key, delta in value.items():
        match = re.fullmatch(r'source(.+)_minus_source(.+)_log_conditional', key)
        if match:
            contrasts.append(dict(left_source_id=match[2], right_source_id=match[1], log_right_minus_left=delta,
                first_order_log_contrast_mcse=value.get('first_order_independent_mcse'),
                finite_mc_unknown_envelope=copy.deepcopy(value.get('finite_mc_unknown_contrast_envelope')),
                comparable=comparable, status=value.get('status'), numeric_error_evidence='Unchanged sealed fixed-comparison estimate.'))
    return dict(kind=value['kind'], status=value.get('status'), selected_original_trigger_ids=list(selected_ids),
        common_modeled_original_trigger_ids=copy.deepcopy(modeled), sources=sources, contrasts=contrasts,
        full_joint_status=value.get('full_fixed_three_candidate_joint_status'),
        conditional_model_preference=None, source_distance_mm=None, scope=value.get('scope'),
        legacy_accuracy_checks=copy.deepcopy(checks))
