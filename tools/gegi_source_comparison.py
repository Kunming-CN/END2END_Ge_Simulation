"""Summarize saved conditional diagnostics without running a scientific stage."""
from __future__ import annotations

import copy
from hashlib import sha256
import itertools
import json
import math
from pathlib import Path
import re

import scenario_workflow as W

KIND = 'gegi_source_hypothesis_comparison_v1'
NORMALIZATION = 'gegi_finite_conditional_normalization_diagnostic_v1'
EXECUTION_PRODUCER = 'tools/gegi_full_context_integral.py'
PHYSICAL_FIELDS = ('physical_inputs', 'physical_context', 'native_response_identity', 'native_channels',
    'incident_lines_keV', 'line_masses', 'branches', 'azimuth_samples', 'first_interaction_onset_prior',
    'physical_and_adc_producers', 'finite_response_operator')
SCOPE = ('Saved conditional-log diagnostics for declared source hypotheses. Scores sum only the explicitly '
    'reported common modeled original-ID subset; they are not the complete selected-population joint likelihood. '
    'No physical-event independence, calibrated source probability, distance or coverage is established. '
    'Distinct declared Monte Carlo streams do not establish physical-event independence. '
    'Missing independent numerical-error evidence stays unresolved. Finite-MC unknown envelopes are not confidence intervals.')


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def physical_target_signature(target):
    """Separate execution bookkeeping from the declared physical/ADC measure.

    Full-context preparation/scoring dispatches the separately bound native,
    pulse and conditional-ADC operators. Its wrapper hash remains in the raw
    target and artifact provenance, but changing reuse/receipts does not define
    another physical measure. Every actual model/operator, observation, clock,
    conditioning contract and numerical target setting remains in this signature.
    """
    result = copy.deepcopy(target)
    if (result.get('measurement_contract', {}).get('kind') == 'gegi_all_pre_codes_conditional_adc_target_v1'
            and result.get('finite_response_operator', {}).get('kind') == 'same_causal_two_pole_native_window_v1'):
        result['physical_and_adc_producers'].pop(EXECUTION_PRODUCER, None)
        result['finite_response_operator']['sources'].pop(EXECUTION_PRODUCER, None)
    return result


def _sum(rows, key):
    values = [row.get(key) for row in rows]
    return math.fsum(values) if values and all(map(_finite, values)) else None


def _dependency_reader(root):
    cache, bindings = {}, {}
    def read(binding, *, declared=True):
        ref = binding['ref']
        if declared and not binding.get('sha256'):
            raise ValueError('Numerical-stream input has no saved hash: ' + ref)
        if ref not in cache:
            try:
                body = W.safe_path(root, ref).read_bytes()
                cache[ref] = (json.loads(body), sha256(body).hexdigest())
            except (OSError, ValueError, W.ControlError) as error:
                cache[ref] = error
        saved = cache[ref]
        if isinstance(saved, Exception):
            raise ValueError('Unavailable numerical-stream input: ' + ref) from saved
        value, digest = saved
        if binding.get('sha256') not in (None, digest):
            raise ValueError('Numerical-stream input hash differs: ' + ref)
        actual = dict(ref=ref, sha256=digest)
        bindings[ref] = actual
        return value, actual
    return read, bindings


def _case_streams(diagnostic, read):
    """Use only each saved batch's direct experiment, plan and selection rows."""
    streams, checks = [], []
    try:
        for lane in ('numerator', 'selection'):
            batches = diagnostic['lanes'][lane]['batches']
            if not batches:
                raise ValueError('No saved numerical batches in ' + lane)
            for batch in batches:
                bindings = batch['bindings']
                experiment, _ = read(bindings['experiment'])
                plan, _ = read(bindings['plan'])
                if (plan['experiment'] != bindings['experiment']
                        or [row['seed'] for row in plan['strata']] != experiment['seeds']):
                    raise ValueError('Saved experiment and plan declare different physical streams.')
                streams.extend(experiment['seeds'])
                streams.extend(experiment['proposal'].get('energy_seeds', []))
                if lane == 'selection':
                    score, _ = read(bindings['score'])
                    if len(score['rows']) != len(plan['histories']):
                        raise ValueError('Selection stream metadata omits original history slots.')
                    # Unknown or undrawn slots still own their original noise stream.
                    streams.extend(row['noise_seed'] for row in score['rows'])
            check = dict(lane=lane, batch_count=len(batches), status='unavailable', log_B_minus_A=None,
                         first_order_log_difference_mcse=None, within_declared_two_mcse=None,
                         scope='Independent numerical-stream diagnostic, not physical-event coverage.')
            if len(batches) == 2:
                a, b = (row.get('summary', {}) for row in batches)
                logs = [row.get('log_known_mc_numerator') for row in (a, b)]
                errors = [row.get('known_mc_relative_standard_error') for row in (a, b)]
                if all(map(_finite, logs + errors)) and all(error >= 0 for error in errors):
                    delta, error = logs[1] - logs[0], math.hypot(*errors)
                    check.update(status='available', log_B_minus_A=delta,
                                 first_order_log_difference_mcse=error,
                                 within_declared_two_mcse=abs(delta) <= 2. * error)
            checks.append(check)
        if not streams or any(type(seed) is not int or not 0 <= seed < 2**64 for seed in streams):
            raise ValueError('Saved numerical streams lack valid explicit seeds.')
    except (KeyError, OSError, TypeError, ValueError, W.ControlError) as error:
        for check in checks:
            check.update(status='unavailable', first_order_log_difference_mcse=None, within_declared_two_mcse=None)
        return [], dict(status='unavailable', stream_count=len(streams), reason=str(error)), checks
    overlap = len(streams) - len(set(streams))
    if overlap:
        for check in checks:
            check.update(status='unavailable', first_order_log_difference_mcse=None, within_declared_two_mcse=None)
    return streams, dict(status='overlap' if overlap else 'confirmed_disjoint',
                         stream_count=len(streams), overlap_count=overlap), checks


def _independence(cases, evidence):
    streams = []
    available = bool(cases)
    for row in cases:
        seeds, status = evidence.get((row['original_trigger_id'], row['source_id']), ([], {}))
        available &= status.get('status') == 'confirmed_disjoint'
        streams.extend(seeds)
    overlap = len(streams) - len(set(streams))
    return dict(status='confirmed_disjoint' if available and not overlap else 'overlap' if overlap else 'unavailable',
                stream_count=len(streams), distinct_stream_count=len(set(streams)), overlap_count=overlap)


def _replicates(rows):
    checks = [check for row in rows for check in row.get('independent_stream_checks', [])]
    available = len(checks) == 2 * len(rows) and bool(rows) and all(check['status'] == 'available' for check in checks)
    return all(check['within_declared_two_mcse'] for check in checks) if available else None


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
    targets, bindings, sources, evidence = {}, [], [], {}
    read, dependency_bindings = _dependency_reader(root)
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
                    value, file_binding = read(dict(ref=declared['diagnostic_ref']), declared=False)
                    binding = dict(file_binding, original_trigger_id=tid, source_id=sid)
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
                            streams, stream_status, checks = _case_streams(value, read)
                            evidence[tid, sid] = streams, stream_status
                            row['numerical_stream_evidence'] = stream_status
                            row['independent_stream_checks'] = checks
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
    same_target = all(len({W.digest({key: value for key, value in physical_target_signature(targets[tid, row['source_id']]).items()
                                    if key != 'source_mm'}) for row in sources}) == 1 for tid in common)
    physical = [{key: physical_target_signature(target).get(key) for key in PHYSICAL_FIELDS} for target in targets.values()]
    same_physics = not physical or all(row == physical[0] for row in physical)
    compatible = bool(common) and same_target and same_physics
    source_cases = {}
    for source in sources:
        rows = [row for row in source['cases'] if row['original_trigger_id'] in common]
        source_cases[source['source_id']] = rows
        stream_status = _independence(rows, evidence)
        errors = [row['first_order_log_ratio_mcse'] for row in rows]
        error_available = stream_status['status'] == 'confirmed_disjoint' and all(map(_finite, errors)) and all(error >= 0 for error in errors)
        mcse = math.sqrt(math.fsum(error * error for error in errors)) if error_available else None
        replicas = _replicates(rows)
        accuracy = dict(mcse_at_most_one=mcse <= 1. if mcse is not None else None,
                        all_A_B_within_two_mcse=replicas)
        comparable = compatible and all(value is True for value in accuracy.values())
        source.update(score_original_trigger_ids=common.copy(), log_score=_sum(rows, 'log_conditional_estimate'),
            first_order_log_score_mcse=mcse,
            log_mc_envelope_lower=_sum(rows, 'log_mc_envelope_lower'),
            log_mc_envelope_upper=_sum(rows, 'log_mc_envelope_upper'),
            comparable=comparable, status='conditional_model_diagnostic' if comparable else 'numerically_unresolved',
            numerical_stream_evidence=stream_status, accuracy_checks=accuracy,
            numeric_error_evidence='First-order conditional error from saved case MCSEs and distinct declared MC streams; not physical-event independence or confidence coverage.'
                if error_available else 'Missing or overlapping direct numerical-stream evidence; source-sum error unavailable.')
    contrasts = []
    for left, right in itertools.combinations(sources, 2):
        available = compatible and _finite(left['log_score']) and _finite(right['log_score'])
        rows = source_cases[left['source_id']] + source_cases[right['source_id']]
        stream_status = _independence(rows, evidence)
        errors = [row['first_order_log_ratio_mcse'] for row in rows]
        error_available = stream_status['status'] == 'confirmed_disjoint' and all(map(_finite, errors)) and all(error >= 0 for error in errors)
        # Sum the original case squares directly, as in the sealed compare.py.
        mcse = math.sqrt(math.fsum(error * error for error in errors)) if error_available else None
        delta = right['log_score'] - left['log_score'] if available else None
        lower = [right['log_mc_envelope_lower'], left['log_mc_envelope_upper']]
        upper = [right['log_mc_envelope_upper'], left['log_mc_envelope_lower']]
        envelope = [lower[0]-lower[1] if available and all(map(_finite, lower)) else None,
                    upper[0]-upper[1] if available and all(map(_finite, upper)) else None]
        accuracy = dict(mcse_at_most_one=mcse <= 1. if mcse is not None else None,
            all_A_B_within_two_mcse=_replicates(rows),
            difference_exceeds_two_mcse=abs(delta) > 2. * mcse if _finite(delta) and mcse is not None else None,
            unknown_envelope_preserves_sign=(envelope[0] > 0 or envelope[1] < 0) if all(map(_finite, envelope)) else None)
        comparable = available and all(value is True for value in accuracy.values())
        contrasts.append(dict(left_source_id=left['source_id'], right_source_id=right['source_id'],
            log_right_minus_left=delta, first_order_log_contrast_mcse=mcse,
            finite_mc_unknown_envelope=envelope, numerical_stream_evidence=stream_status,
            accuracy_checks=accuracy, comparable=comparable,
            status='conditional_model_diagnostic' if comparable else 'numerically_unresolved',
            reason='First-order conditional error uses saved case MCSEs and distinct declared MC streams; A/B and precision conditions remain explicit.'
                if error_available else 'Missing or overlapping direct numerical-stream evidence; contrast error unavailable.'))
    common_rows = [row for rows in source_cases.values() for row in rows]
    independence = _independence(common_rows, evidence)
    ab_checks = [check for row in common_rows for check in row.get('independent_stream_checks', [])]
    replicas = _replicates(common_rows)
    diagnostic_refs = {row['ref'] for row in bindings}
    error_evidence = dict(independence, distinct_declared_mc_streams=independence['distinct_stream_count'],
        input_bindings=[binding for ref, binding in dependency_bindings.items() if ref not in diagnostic_refs],
        A_B=dict(status='unavailable' if replicas is None else 'within_two_mcse' if replicas else 'failed',
                 available_checks=sum(check['status'] == 'available' for check in ab_checks),
                 unavailable_checks=2 * len(common_rows) - sum(check['status'] == 'available' for check in ab_checks),
                 failed_checks=sum(check['within_declared_two_mcse'] is False for check in ab_checks),
                 all_within_two_mcse=replicas),
        policy=dict(max_log_contrast_mcse=1., two_mcse_multiplier=2.),
        scope='Only direct saved batch bindings are read once per ref. Every original physical, proposal-energy and future-noise stream slot is retained. Distinct declared MC streams support first-order conditional error arithmetic, not physical-event independence or calibrated confidence.')
    unresolved = any(row['unknown_original_trigger_ids'] or row['missing_original_trigger_ids'] for row in sources)
    status = 'conditional_model_diagnostic' if contrasts and all(row['comparable'] for row in contrasts) else 'numerically_unresolved'
    return dict(kind=KIND, status=status, selected_original_trigger_ids=ids,
        common_modeled_original_trigger_ids=common, source_points=copy.deepcopy(points), sources=sources, contrasts=contrasts,
        acquisition=copy.deepcopy(config['acquisition']), input_diagnostics=bindings,
        target_compatibility=dict(same_target_except_source=same_target, common_physical_model=same_physics,
                                  log_scores_comparable=compatible,
                                  execution_provenance_outside_target_identity=[EXECUTION_PRODUCER]),
        full_joint_status='unresolved_original_cases_retained' if unresolved else 'physical_event_independence_and_accuracy_not_established',
        conditional_model_preference=None, source_distance_mm=None,
        numerical_error_evidence=error_evidence, scientific_stages_recomputed=False, scope=SCOPE)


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
