"""Paired whole-stratum source contrasts from completed CRN executions only.

The independent units are complete stratum/batch replicates, never histories or
inner noise draws. This permits source-dependent rejection within each batch.
No simulation, native response, likelihood, selection or normalization is run.

Declaration: {kind: DECLARATION_KIND, original_trigger_id, left/right:
 {source_id, source_mm, diagnostic:{ref,sha256}}, paired_execution:{ref,sha256},
 paired_receipt:{ref,sha256}}. Omitting pairing evidence returns unavailable.

Execution: {kind: EXECUTION_KIND, status:'declared_before_sampling',
 original_trigger_id, producer:{ref,sha256}, sampler_producers:{source_ref:binding},
 groups:[{id,stratum_id,unit_kind:'whole_stratum_batch',
   replicates:[{id,configuration:binding,shared_base:binding,
     members:{coordinate:{experiment_ref,plan_ref,score_ref,sampler_refs:[ref],
       stream_ids:[stream_id]}}}]}]}.
Configuration documents have kind CONFIG_KIND and experiments:{coordinate:full
 experiment without its paired_source_execution binding}. Shared-base documents
 have kind BASE_KIND, scope:'one_complete_stratum_batch', and streams:[{id,role,
 rng:'numpy.random.PCG64',numpy_version,domain,seed_sequence:[uint64,...],
 initial_state:<complete PCG64 state>,producer_ref:<sampler_producers key>}].

Receipt: {kind: RECEIPT_KIND,status:'completed_paired_stratum_batches',execution:
 binding,producer:binding,groups:[{id,replicates:[{id,executed_shared_base:binding,
 members:{coordinate:{plan:binding,score:binding,experiment:binding,
 executed_shared_base:binding,stream_initial_state_sha256:{stream_id:hash}}}}]}]}.
Every actual experiment must bind paired_source_execution before sampling.
Coordinates are left_numerator,left_selection,right_numerator,right_selection.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import gegi_source_comparison as comparison
import scenario_workflow as W

KIND = 'gegi_paired_source_contrast_v1'
DECLARATION_KIND = KIND + '_declaration'
EXECUTION_KIND = 'gegi_predeclared_paired_source_execution_v1'
RECEIPT_KIND = 'gegi_completed_paired_source_streams_v1'
CONFIG_KIND = 'gegi_paired_source_batch_configuration_v1'
BASE_KIND = 'gegi_shared_stratum_rng_initialization_v1'
GROUP_KIND = 'gegi_paired_source_contrast_group_v1'
GROUP_DECLARATION_KIND = 'gegi_paired_source_contrast_group_declaration_v1'
COORDINATES = ('left_numerator', 'left_selection', 'right_numerator', 'right_selection')
SIGNS = (-1., 1., 1., -1.)


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _logsum(values):
    values = [value for value in values if value is not None]
    if not values:
        return None
    high = max(values)
    return high + math.log(math.fsum(math.exp(value - high) for value in values))


def _close(a, b):
    return a is None and b is None or _finite(a) and _finite(b) and math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-10)


def _reader(root):
    cache, bindings = {}, {}
    def bound(item):
        W.require(type(item) is dict and set(item) == {'ref', 'sha256'}, 'Bind each saved input by exact ref/SHA256.')
        path = W.safe_path(root, item['ref'])
        W.require(path.is_file() and W.sha(path) == item['sha256'], 'A bound paired input is missing/changed: ' + item['ref'])
        W.require(item['ref'] not in bindings or bindings[item['ref']] == item, 'One input has conflicting hashes.')
        bindings[item['ref']] = deepcopy(item)
        return path
    def read(item):
        path = bound(item)
        if item['ref'] not in cache:
            cache[item['ref']] = W.read(path)
        return cache[item['ref']]
    return read, bound, bindings


def _lane(diagnostic, lane_name, read):
    """Read original before-/N terms; preserve every zero and unknown row."""
    lane = diagnostic['lanes'][lane_name]; cells = {}; strata = {}
    for batch in lane['batches']:
        bindings = batch['bindings']; plan, score, experiment = (read(bindings[key]) for key in ('plan', 'score', 'experiment'))
        W.require(plan['experiment'] == bindings['experiment'] and plan['original_trigger_id'] == diagnostic['common_target']['original_trigger_id'] and
            plan['source_mm'] == diagnostic['common_target']['source_mm'] and
            plan['physical_inputs'] == diagnostic['common_target']['physical_inputs'] and
            len(plan['histories']) == len(score['rows']) and len({row['history_id'] for row in plan['histories']}) == len(plan['histories']),
            'A saved lane changed its event, source, proposal or complete original history census.')
        for ordinal, (history, row) in enumerate(zip(plan['histories'], score['rows'], strict=True)):
            W.require(history['ordinal'] == row['ordinal'] == ordinal and history['history_id'] == row['history_id'] and
                history['stratum_id'] == row['stratum_id'] and history['draw_index'] == row['draw_index'] and
                row['log_importance_weight_before_draw_average'] == history['log_importance_weight_before_draw_average'],
                'Every saved scored history must retain its original target/q weight and ordinal.')
        for stratum in plan['strata']:
            sid = stratum['stratum_id']; n = stratum['proposal_count']
            pairs = [(history, row) for history, row in zip(plan['histories'], score['rows'], strict=True) if history['stratum_id'] == sid]
            W.require(type(n) is int and n > 0 and len(pairs) == n and sorted(history['draw_index'] for history, _ in pairs) == list(range(n)),
                      'Keep the full original stratum N, including physical zeros and unavailable histories.')
            design = stratum.get('sampling_design', 'iid_mixture')
            W.require(design in ('iid_mixture', 'fixed_component_counts'), 'Unsupported original stratum sampling design.')
            if design == 'fixed_component_counts':
                counts = stratum['component_counts']
                W.require(sum(counts) == n and all(sum(history['sampled_component_index'] == j for history, _ in pairs) == count
                    for j, count in enumerate(counts)), 'Fixed allocations changed their original complete component census.')
            model = plan['proposals'].get(sid, plan['proposals'].get(stratum['branch']))
            W.require(model is not None, 'Bind the complete original proposal model for this stratum.')
            configuration = {'proposal_count': n, 'sampling_design': design, 'proposal_model': model,
                'component_counts': stratum.get('component_counts'), 'component_masses': stratum.get('component_masses'),
                'incident_keV': stratum['incident_keV'], 'branch': stratum['branch'],
                'noise_draws_per_history': None if lane_name == 'numerator' else sorted({row['response']['declared_draws'] for _, row in pairs})}
            known = [row['log_known_numerator_term_before_draw_average'] for _, row in pairs]
            unknown = [row['log_unknown_numerator_upper_term_before_draw_average'] for _, row in pairs]
            W.require(all(value is None or _finite(value) for value in known + unknown), 'Saved terms must be finite logs or explicit zero/unknown slots.')
            key = (bindings['plan']['sha256'], bindings['score']['sha256'], sid)
            W.require(key not in cells, 'Do not count an exact original stratum estimate twice.')
            sources = dict(plan['source_sha256'])
            for role in ('prepared', 'selection_plan'):
                if role in bindings:
                    sources.update(read(bindings[role]).get('source_sha256', {}))
            cell = {'key': key, 'bindings': bindings, 'plan': plan, 'experiment': experiment, 'configuration': configuration,
                'sampler_source_sha256': sources,
                'log_known': None if _logsum(known) is None else _logsum(known) - math.log(n),
                'unknown_rows': sum(bool(row['has_unknown']) for _, row in pairs),
                'unbounded_unknown_rows': sum(bool(row.get('unknown_bound_unavailable')) for _, row in pairs),
                'history_count': n}
            cells[key] = cell; strata.setdefault(sid, []).append(cell)
    reasons = []
    means = []
    for sid, batches in strata.items():
        if any(batch['configuration'] != batches[0]['configuration'] for batch in batches):
            reasons.append('Unequal counts/proposal/fixed allocations within ' + sid + '; whole-batch iid replicate covariance is unavailable.')
        value = _logsum(batch['log_known'] for batch in batches)
        means.append(None if value is None else value - math.log(len(batches)))
    log_estimate = lane['summary']['log_known_mc_numerator']
    if not reasons and not _close(_logsum(means), log_estimate):
        reasons.append('The saved pooled estimator is not the equal-replicate sum of complete stratum means.')
    return {'cells': cells, 'log_estimate': log_estimate, 'reasons': reasons,
        'unknown': any(cell['unknown_rows'] or cell['unbounded_unknown_rows'] for cell in cells.values()),
        'estimator_id': W.digest({'lane': lane_name, 'target': diagnostic['common_target'],
            'batches': [batch['bindings'] for batch in lane['batches']]})}


def _pairing(declaration, lanes, read, bound):
    """Validate executed common whole-batch states, not equality of seed labels."""
    evidence = declaration.get('paired_execution'); receipt_binding = declaration.get('paired_receipt')
    if evidence is None or receipt_binding is None:
        return None, ['No executed shared-base declaration/receipt; existing independent seeds cannot supply cross moments.']
    execution, receipt = read(evidence), read(receipt_binding)
    W.require(execution['kind'] == EXECUTION_KIND and execution['status'] == 'declared_before_sampling' and
        execution['original_trigger_id'] == declaration['original_trigger_id'] and receipt['kind'] == RECEIPT_KIND and
        receipt['status'] == 'completed_paired_stratum_batches' and receipt['execution'] == evidence and
        receipt['producer'] == execution['producer'], 'Use the exact predeclared and actually completed paired execution.')
    bound(execution['producer'])
    for item in execution['sampler_producers'].values():
        bound(item)
    completed = {group['id']: group for group in receipt['groups']}
    W.require(len(completed) == len(receipt['groups']) == len(execution['groups']), 'Preserve every independent paired group.')
    all_streams, all_states, assigned, statistics, reasons = set(), set(), {}, [], []
    for group in execution['groups']:
        gid, sid = group['id'], group['stratum_id']; actual = completed[gid]
        W.require(group['unit_kind'] == 'whole_stratum_batch',
                  'Variable-consumption samplers require the entire stratum/batch as one independent unit here.')
        units = {unit['id']: unit for unit in actual['replicates']}
        W.require(len(units) == len(actual['replicates']) == len(group['replicates']) and units,
                  'Keep all declared independent replicates; inner noise is not another replicate.')
        values = []; group_coordinates = None
        for spec in group['replicates']:
            unit = units[spec['id']]; configuration = read(spec['configuration']); base = read(spec['shared_base'])
            W.require(configuration['kind'] == CONFIG_KIND and base['kind'] == BASE_KIND and
                base['scope'] == 'one_complete_stratum_batch' and unit['executed_shared_base'] == spec['shared_base'] and
                set(spec['members']) == set(unit['members']) == set(configuration['experiments']) and
                set(spec['members']) <= set(COORDINATES), 'Bind complete executed shared-base state and both side configurations.')
            coordinates = set(spec['members'])
            W.require(group_coordinates is None or coordinates == group_coordinates, 'All paired replicates need the same estimator vector.')
            group_coordinates = coordinates; states = {}; stream_keys = set()
            W.require(base['streams'], 'An integer seed without complete executed stream initialization is not CRN evidence.')
            for stream in base['streams']:
                seed = stream['seed_sequence']
                W.require(stream['rng'] == 'numpy.random.PCG64' and type(stream['numpy_version']) is str and stream['numpy_version'] and
                    type(stream['domain']) is str and stream['domain'] and type(seed) is list and seed and
                    all(type(value) is int and 0 <= value < 2**64 for value in seed) and
                    stream['initial_state'].get('bit_generator') == 'PCG64' and
                    stream['producer_ref'] in execution['sampler_producers'] and stream['id'] not in states,
                    'Record the complete PCG64/NumPy/domain/SeedSequence/state and exact sampler producer.')
                state = stream['initial_state']
                W.require(set(state) == {'bit_generator', 'state', 'has_uint32', 'uinteger'} and
                    set(state['state']) == {'state', 'inc'} and
                    all(type(state['state'][key]) is int and 0 <= state['state'][key] < 2**128 for key in ('state', 'inc')) and
                    state['state']['inc'] % 2 == 1 and type(state['has_uint32']) is int and state['has_uint32'] in (0, 1) and
                    type(state['uinteger']) is int and 0 <= state['uinteger'] < 2**32,
                    'A seed label or partial state is not the complete executed PCG64 initialization.')
                key = (stream['rng'], tuple(seed)); state_key = W.digest(state)
                W.require(key not in all_streams and key not in stream_keys and state_key not in all_states and
                    state_key not in states.values(),
                    'Independent whole-batch units must not reuse the same underlying RNG stream under another role label.')
                stream_keys.add(key); states[stream['id']] = state_key
            all_streams.update(stream_keys); all_states.update(states.values()); vector = {}
            for coordinate, paths in spec['members'].items():
                member = unit['members'][coordinate]; lane = lanes[coordinate]
                key = (member['plan']['sha256'], member['score']['sha256'], sid)
                W.require(key in lane['cells'], 'Pair only an exact complete stratum from the saved original estimator.')
                cell = lane['cells'][key]
                used = paths['stream_ids']; samplers = paths['sampler_refs']
                W.require(type(used) is list and used and len(set(used)) == len(used) and set(used) <= set(states) and
                    type(samplers) is list and samplers and len(set(samplers)) == len(samplers) and
                    set(samplers) <= set(execution['sampler_producers']) and
                    all(stream['producer_ref'] in samplers for stream in base['streams'] if stream['id'] in used),
                    'Declare each member actual stream roles and sampler call chain, not a shared umbrella hash.')
                W.require(all(member[key] == cell['bindings'][key] for key in ('plan', 'score', 'experiment')) and
                    all(member[key]['ref'] == paths[key + '_ref'] for key in ('plan', 'score', 'experiment')) and
                    member['executed_shared_base'] == spec['shared_base'] and
                    member['stream_initial_state_sha256'] == {key: states[key] for key in used} and
                    cell['experiment'].get('paired_source_execution') == evidence and
                    {key: value for key, value in cell['experiment'].items() if key != 'paired_source_execution'} == configuration['experiments'][coordinate] and
                    all(cell['sampler_source_sha256'].get(ref) == execution['sampler_producers'][ref]['sha256'] for ref in samplers),
                    'Actual side execution must bind the shared initial state, full configuration and exact sampler implementation.')
                item = (lane['estimator_id'], key)
                location = (gid, spec['id'])
                W.require(item not in assigned or assigned[item] == location,
                          'An exact estimator/stratum replicate cannot be counted in multiple independent units.')
                assigned[item] = location; vector[coordinate] = cell['log_known']
            values.append(vector)
        if len(values) < 2:
            reasons.append(gid + ': fewer than two independent whole-batch replicates.')
        statistics.append({'id': gid, 'stratum_id': sid, 'replicate_count': len(values), 'values': values,
            'scope': 'One complete source-dependent sampling/inner-noise calculation per side and replicate; no row-level iid claim.'})
    for coordinate, lane in lanes.items():
        for key in lane['cells']:
            if (lane['estimator_id'], key) not in assigned:
                reasons.append(coordinate + ': a complete original stratum/batch has no paired unit.')
    return statistics, reasons


def summarize(root, declaration):
    root = Path(root).resolve(); read, bound, bindings = _reader(root)
    W.require(declaration.get('kind') == DECLARATION_KIND and type(declaration.get('original_trigger_id')) is int,
              'Declare one original event and its two saved source hypotheses.')
    diagnostics = {}; lanes = {}; targets = []
    for side in ('left', 'right'):
        spec = declaration[side]; diagnostic = read(spec['diagnostic']); target = diagnostic['common_target']
        W.require(diagnostic['kind'] == comparison.NORMALIZATION and target['original_trigger_id'] == declaration['original_trigger_id'] and
            target['source_mm'] == spec['source_mm'], 'Keep each side original event, source and complete physical/ADC target.')
        diagnostics[side] = diagnostic
        signature = comparison.physical_target_signature(target); signature.pop('source_mm'); targets.append(signature)
        for lane_name in ('numerator', 'selection'):
            lanes[side + '_' + lane_name] = _lane(diagnostic, lane_name, read)
    W.require(targets[0] == targets[1], 'Paired source contrasts require the same event/ADC/physical law except source coordinates.')
    logs = {key: lanes[key]['log_estimate'] for key in COORDINATES}
    coefficients = {}
    for coordinate, sign in zip(COORDINATES, SIGNS):
        identity = lanes[coordinate]['estimator_id']; coefficients[identity] = coefficients.get(identity, 0.) + sign
    known = math.fsum(sign * logs[key] for key, sign in zip(COORDINATES, SIGNS)) if all(_finite(value) for value in logs.values()) else None
    left = diagnostics['left']['conditional_diagnostic']; right = diagnostics['right']['conditional_diagnostic']
    lower = (right['log_mc_envelope_lower'] - left['log_mc_envelope_upper']
             if _finite(right.get('log_mc_envelope_lower')) and _finite(left.get('log_mc_envelope_upper')) else None)
    upper = (right['log_mc_envelope_upper'] - left['log_mc_envelope_lower']
             if _finite(right.get('log_mc_envelope_upper')) and _finite(left.get('log_mc_envelope_lower')) else None)
    reasons = [reason for lane in lanes.values() for reason in lane['reasons']]
    try:
        statistics, missing = _pairing(declaration, lanes, read, bound)
    except (KeyError, TypeError, ValueError, W.ControlError) as error:
        statistics, missing = None, ['Unavailable/misaligned executed pairing evidence: ' + str(error)]
    reasons.extend(missing)
    unknown = any(lane['unknown'] for lane in lanes.values())
    matrix = [[0.] * 4 for _ in range(4)]; group_results = []
    if known is not None and statistics is not None and not reasons:
        for group in statistics:
            vectors = [[0. if key not in unit or unit[key] is None else math.exp(unit[key] - logs[key]) for key in COORDINATES]
                       for unit in group['values']]
            n = len(vectors); averages = [math.fsum(row[j] for row in vectors) / n for j in range(4)]
            covariance = [[math.fsum((row[i] - averages[i]) * (row[j] - averages[j]) for row in vectors) / (n * (n - 1))
                           for j in range(4)] for i in range(4)]
            for i in range(4):
                for j in range(4):
                    matrix[i][j] += covariance[i][j]
            signed = [math.fsum(sign * value for sign, value in zip(SIGNS, row)) for row in vectors]
            average = math.fsum(signed) / n
            variance = math.fsum((value - average)**2 for value in signed) / (n * (n - 1))
            group_results.append({'id': group['id'], 'stratum_id': group['stratum_id'], 'independent_paired_units': n,
                'normalised_mean_covariance': covariance, 'first_order_contrast_variance': variance})
    variance = math.fsum(group['first_order_contrast_variance'] for group in group_results) if group_results else None
    exact_reuse = known is not None and not unknown and all(value == 0. for value in coefficients.values())
    status = ('exact_reused_estimator_cancellation' if exact_reuse else 'unavailable' if known is None or reasons or unknown or variance is None or variance == 0. else 'available_paired_first_order')
    if variance == 0. and not exact_reuse:
        reasons.append('Zero empirical variance with finite paired units does not establish exact contrast precision.')
    if unknown:
        reasons.append('Unknown physical/native/selector contributions remain; covariance describes known parts only.')
    return {'kind': KIND, 'status': 'numerically_unresolved_paired_source_diagnostic',
        'original_trigger_id': declaration['original_trigger_id'], 'left': deepcopy(declaration['left']), 'right': deepcopy(declaration['right']),
        'log_right_minus_left_known_part': known, 'log_finite_unknown_envelope_lower': lower,
        'log_finite_unknown_envelope_upper': upper, 'unknown_contributions_present': unknown,
        'numerical_error': {'status': status, 'first_order_log_contrast_mcse': 0. if exact_reuse else math.sqrt(variance) if status == 'available_paired_first_order' else None,
            'empirical_first_order_log_contrast_mcse': None if variance is None else math.sqrt(variance),
            'coordinate_order': list(COORDINATES), 'contrast_gradient_signs': list(SIGNS),
            'normalised_mean_covariance': matrix if group_results else None, 'groups': group_results,
            'reasons': reasons, 'exact_estimator_reuse_counted_once': True,
            'scope': 'Delta covariance over independent complete stratum/batch replicates. Inner history/noise samples and source-dependent rejection are inside the unit. Two replicates provide only finite-sample first-order empirical error, not convergence, confidence, source posterior or coverage.'},
        'estimator_identity': {key: lane['estimator_id'] for key, lane in lanes.items()},
        'input_bindings': list(bindings.values()), 'source_sha256': {'tools/' + Path(__file__).name: W.sha(__file__)},
        'new_histories': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'new_normalizations': 0,
        'scope': 'Saved paired numerical contrast for one original event. Shared streams require executed full-base evidence; matching integer seeds alone are insufficient. Finite unknown envelopes are completion envelopes, not confidence intervals. No physical-event independence is inferred.'}


def _executed_ids(value, read, bound):
    """Read already-certified execution evidence; do not recompute a contrast."""
    declaration = read(value['declaration'])
    W.require(declaration['kind'] == DECLARATION_KIND and declaration['original_trigger_id'] == value['original_trigger_id'] and
        declaration['left'] == value['left'] and declaration['right'] == value['right'],
        'A saved event contrast must retain its exact original declaration and source orientation.')
    for item in value['input_bindings']:
        bound(item)
    execution = read(declaration['paired_execution']); receipt = read(declaration['paired_receipt'])
    W.require(execution['kind'] == EXECUTION_KIND and execution['status'] == 'declared_before_sampling' and
        execution['original_trigger_id'] == value['original_trigger_id'] and receipt['kind'] == RECEIPT_KIND and
        receipt['status'] == 'completed_paired_stratum_batches' and receipt['execution'] == declaration['paired_execution'] and
        receipt['producer'] == execution['producer'], 'Cross-event independence needs completed, executed shared-base evidence.')
    actual = {group['id']: group for group in receipt['groups']}; identities = set(); evidence = []
    W.require(len(actual) == len(receipt['groups']) == len(execution['groups']), 'Retain every executed paired group.')
    for group in execution['groups']:
        W.require(group['unit_kind'] == 'whole_stratum_batch', 'Only whole-batch independent units are admitted.')
        units = {unit['id']: unit for unit in actual[group['id']]['replicates']}
        W.require(len(units) == len(actual[group['id']]['replicates']) == len(group['replicates']),
                  'Retain all independent batch replicates when examining event streams.')
        for spec in group['replicates']:
            unit = units[spec['id']]; base = read(spec['shared_base'])
            W.require(base['kind'] == BASE_KIND and base['scope'] == 'one_complete_stratum_batch' and
                unit['executed_shared_base'] == spec['shared_base'] and set(unit['members']) == set(spec['members']),
                'Compare actual executed bases, not matching integer seed declarations.')
            states = {stream['id']: W.digest(stream['initial_state']) for stream in base['streams']}
            W.require(states and len(states) == len(base['streams']), 'Each complete base needs distinct recorded stream IDs.')
            for coordinate, member in unit['members'].items():
                used = spec['members'][coordinate]['stream_ids']
                W.require(member['executed_shared_base'] == spec['shared_base'] and set(used) <= set(states) and
                    member['stream_initial_state_sha256'] == {key: states[key] for key in used},
                    'Each side must authenticate its actually executed full initial states.')
            for stream in base['streams']:
                W.require(stream['rng'] == 'numpy.random.PCG64' and stream['initial_state'].get('bit_generator') == 'PCG64' and
                    set(stream['initial_state']) == {'bit_generator', 'state', 'has_uint32', 'uinteger'} and
                    type(stream['seed_sequence']) is list and stream['seed_sequence'] and
                    all(type(seed) is int and 0 <= seed < 2**64 for seed in stream['seed_sequence']) and
                    stream['numpy_version'] and stream['domain'], 'Keep full PCG64 state, version and stream-domain evidence.')
                identities.add(('seed_sequence', stream['rng'], tuple(stream['seed_sequence'])))
                identities.add(('executed_state', stream['rng'], states[stream['id']]))
            evidence.append({'group_id': group['id'], 'replicate_id': spec['id'], 'shared_base': spec['shared_base'],
                'executed_streams': len(base['streams'])})
    W.require(identities and evidence, 'No complete actually executed stream identities are available for this event.')
    return identities, evidence


def summarize_group(root, declaration):
    """Sum saved numerical contrasts, keeping the full group and subset apart.

    declaration={kind:GROUP_DECLARATION_KIND,selected_original_trigger_ids:[...],
      source_points:[left,right],events:[{original_trigger_id,contrast:binding}
      or {original_trigger_id,status:'unknown'|'unsupported'|'missing',reason:...}]}.
    No physical-event product model or cross-event covariance is inferred.
    """
    root = Path(root).resolve(); read, bound, bindings = _reader(root)
    ids, points = declaration['selected_original_trigger_ids'], declaration['source_points']
    W.require(declaration.get('kind') == GROUP_DECLARATION_KIND and type(ids) is list and ids and
        all(type(tid) is int and tid > 0 for tid in ids) and len(set(ids)) == len(ids) and
        type(points) is list and len(points) == 2 and
        all(type(point['source_mm']) is list and len(point['source_mm']) == 3 and all(_finite(x) for x in point['source_mm']) for point in points),
        'Declare the complete ordered original-ID group and the same ordered two source hypotheses.')
    events = declaration.get('events', []); indexed = {event['original_trigger_id']: event for event in events}
    W.require(len(indexed) == len(events) and set(indexed) <= set(ids), 'Keep distinct requested original IDs; never silently add or drop events.')
    rows, values, streams, stream_evidence, missing_evidence = [], {}, {}, {}, {}
    for tid in ids:
        item = indexed.get(tid, {}); row = {'original_trigger_id': tid, 'status': item.get('status', 'missing'),
            'contrast': item.get('contrast'), 'reason': item.get('reason'), 'log_known_score': None,
            'log_finite_unknown_envelope_lower': None, 'log_finite_unknown_envelope_upper': None,
            'unknown_contributions_present': True, 'first_order_log_contrast_mcse': None}
        if item.get('contrast') is not None:
            value = read(item['contrast'])
            W.require(value['kind'] == KIND and value['original_trigger_id'] == tid and
                all(str(value[side]['source_id']) == str(point['id']) and value[side]['source_mm'] == point['source_mm']
                    for side, point in zip(('left', 'right'), points, strict=True)),
                'Every event must use the exact same left/right source contrast and its original ID.')
            row.update(status='known_part_numerical_contrast' if _finite(value['log_right_minus_left_known_part']) else 'unknown_numerical_contrast',
                source_status=value['status'], log_known_score=value['log_right_minus_left_known_part'],
                log_finite_unknown_envelope_lower=value['log_finite_unknown_envelope_lower'],
                log_finite_unknown_envelope_upper=value['log_finite_unknown_envelope_upper'],
                unknown_contributions_present=value['unknown_contributions_present'],
                first_order_log_contrast_mcse=value['numerical_error']['first_order_log_contrast_mcse'])
            values[tid] = value
            try:
                streams[tid], stream_evidence[tid] = _executed_ids(value, read, bound)
            except (KeyError, TypeError, ValueError, W.ControlError) as error:
                missing_evidence[tid] = str(error)
        rows.append(row)

    def score(selected, *, full):
        modeled = [row for row in rows if row['original_trigger_id'] in selected and _finite(row['log_known_score'])]
        absent = [tid for tid in selected if tid not in {row['original_trigger_id'] for row in modeled}]
        overlapping, shared_estimators = [], []
        for i, left in enumerate(modeled):
            a = left['original_trigger_id']
            for right in modeled[i + 1:]:
                b = right['original_trigger_id']; common = streams.get(a, set()) & streams.get(b, set())
                if common:
                    overlapping.append({'left_original_trigger_id': a, 'right_original_trigger_id': b,
                        'shared_seed_sequence_or_executed_state_identities': len(common)})
                reused = set(values[a]['estimator_identity'].values()) & set(values[b]['estimator_identity'].values())
                if reused:
                    shared_estimators.append({'left_original_trigger_id': a, 'right_original_trigger_id': b,
                        'shared_estimator_ids': sorted(reused)})
        evidence_missing = [{'original_trigger_id': row['original_trigger_id'], 'reason': missing_evidence.get(
            row['original_trigger_id'], 'No executed stream evidence.')} for row in modeled if row['original_trigger_id'] not in streams]
        independent = bool(modeled) and not (overlapping or shared_estimators or evidence_missing)
        complete = bool(modeled) and not absent
        unknown = bool(absent or any(row['unknown_contributions_present'] for row in modeled))
        def total(key):
            data = [row[key] for row in modeled]
            return math.fsum(data) if complete and all(_finite(value) for value in data) else None
        errors = [row['first_order_log_contrast_mcse'] for row in modeled]
        formal = complete and independent and not unknown and all(_finite(value) and value >= 0. for value in errors)
        variance = math.fsum(value * value for value in errors) if formal else None
        numerical_status = 'available_sum_paired_first_order_numerical_variances' if formal and variance > 0. else 'unavailable'
        return {'status': 'unavailable_missing_event_contrasts' if absent else 'known_part_numerical_score' if complete else 'unavailable_no_modeled_events',
            'original_trigger_ids': list(selected), 'missing_or_unknown_original_trigger_ids': absent,
            'unknown_contribution_original_ids': [tid for tid in selected if tid in absent or any(
                row['original_trigger_id'] == tid and row['unknown_contributions_present'] for row in modeled)],
            'log_source_contrast_known_part': total('log_known_score'),
            'log_finite_unknown_envelope_lower': total('log_finite_unknown_envelope_lower'),
            'log_finite_unknown_envelope_upper': total('log_finite_unknown_envelope_upper'),
            'unknown_contributions_present': unknown,
            'numerical_error': {'status': numerical_status, 'first_order_log_contrast_mcse': math.sqrt(variance) if numerical_status.startswith('available') else None,
                'sum_independent_event_contrast_variances': variance,
                'executed_numerical_stream_independence': 'confirmed_disjoint' if independent else 'unavailable',
                'overlapping_event_streams': overlapping, 'shared_event_estimators': shared_estimators,
                'missing_event_stream_evidence': evidence_missing,
                'unavailable_event_mcse_original_ids': [row['original_trigger_id'] for row in modeled
                    if not _finite(row['first_order_log_contrast_mcse'])],
                'scope': 'Add event variances only after complete executed batch-state/stream evidence is disjoint. Shared estimates or cross-event streams require unavailable cross moments; equal integer labels do not establish independence. Zero empirical variance is not exact precision.'},
            'scope': 'Full requested-group numerical score only; no physical-event product model.' if full else
                'Only the listed modeled subset; excluded original IDs remain in the full group. This numerical score is not a joint likelihood.'}

    modeled_ids = [row['original_trigger_id'] for row in rows if _finite(row['log_known_score'])]
    subset = score(modeled_ids, full=False)
    subset['excluded_original_trigger_ids'] = [tid for tid in ids if tid not in modeled_ids]
    return {'kind': GROUP_KIND, 'status': 'numerically_unresolved_saved_event_contrast_scores',
        'selected_original_trigger_ids': list(ids), 'source_points': deepcopy(points), 'event_contrasts': rows,
        'full_group': score(ids, full=True), 'modeled_subset': subset,
        'executed_stream_evidence': [{'original_trigger_id': tid, 'groups': stream_evidence[tid]} for tid in modeled_ids if tid in stream_evidence],
        'input_bindings': list(bindings.values()), 'source_sha256': {'tools/' + Path(__file__).name: W.sha(__file__)},
        'new_histories': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'new_normalizations': 0,
        'scope': 'Saved numerical source-contrast scores in original requested ID order. Unknown, missing and unsupported IDs are retained. No physical-event independence, joint likelihood, posterior, confidence interval, source accuracy or coverage is declared.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True); parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); root = args.root.resolve(); output = args.output.resolve()
    W.require(output.is_relative_to(root / '.local') and not output.exists(), 'Save a new derived contrast; preserve original science.')
    declaration = W.read(args.declaration)
    result = summarize_group(root, declaration) if declaration.get('kind') == GROUP_DECLARATION_KIND else summarize(root, declaration)
    result['declaration'] = {'ref': args.declaration.resolve().relative_to(root).as_posix(), 'sha256': W.sha(args.declaration)}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as stream:
        stream.write(W.encoded(result) + b'\n')
    print(json.dumps({'kind': result['kind'], 'status': result['status'], 'numerical_error':
        result['full_group']['numerical_error'] if result['kind'] == GROUP_KIND else result['numerical_error']}, allow_nan=False))


if __name__ == '__main__':
    main()
