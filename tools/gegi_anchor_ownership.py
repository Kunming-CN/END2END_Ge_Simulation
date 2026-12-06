"""Certify one narrow fixed-anchor exclusion from saved selector decisions.

No ADC/noise/selector operation is repeated. A right-open activity whose left
boundary is closed and whose start is strictly after the anchor cannot acquire
that earlier trigger start by extending its future. Every other unknown stays
unknown. Certificates do not overwrite the saved decisions or scientific sums.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import zlib

import gegi_candidate_storage as candidates
import gegi_conditional_adc_selector as selector
import gegi_exposure_stream as stream
import gegi_full_context_selection_mass as selection
import gegi_pulse_stream as pulse
import scenario_workflow as W

KIND = 'gegi_fixed_anchor_ownership_certificate_v1'
EXPORT_KIND = 'gegi_saved_arrival_anchor_ownership_certificates_v1'
ARRIVAL_KIND = 'gegi_finite_parent_arrival_evaluation_v1'
BOUND_CONVENTION = 'Half-open absolute ADC sample indices; trigger starts are one sample before change indices.'
SCOPE = ('A local fixed-original-anchor ownership certificate for the known finite-context selector. '
    'Only all-right-open groups with closed left boundaries strictly after the anchor can discharge '
    'the global open-group unknown. Matching unknown triggers, left-open or cross-anchor ownership, '
    'incomplete anchor support and other unexplained unknowns remain unknown. Original decisions, '
    'noise draws, physical priors and sealed numerator/selection sums are unchanged. This is not '
    'a new noise/ADC evaluation, physical-zero probability or whole-acquisition selection claim.')


def _sha(module):
    return W.sha(module.__file__)


def operator_contract(saved_sources, readout_source_sha256):
    """Bind the actual saved selector and original readout/grouping contract."""
    modules = (selector, selection, pulse, stream.digital)
    required = {'tools/'+Path(module.__file__).name: _sha(module) for module in modules}
    W.require(all(saved_sources.get(key) == value for key, value in required.items()),
              'The saved decision must use this exact known selector/anchor/quiet/ADC operator.')
    W.require(readout_source_sha256 == stream._CONTEXT_SOURCES,
              'The original context must bind the exact known activity-group operator.')
    return {'selector_kind': selector.KIND, 'source_sha256': required,
        'readout_source_sha256': deepcopy(readout_source_sha256),
        'quiet_samples': pulse._QUIET_SAMPLES,
        'sample_bound_convention': BOUND_CONVENTION,
        'group_rule': 'Contiguous above-quiet change indices separated by at most quiet_samples; group start is its first change index minus one.',
        'boundary_rule': 'Left open iff start-first<=quiet_samples; right open iff stop-1-end<=quiet_samples.',
        'causality': 'Change at index k uses ADC k,k-1,k-2. Future changes may extend a closed-left group end but cannot move its first change index.'}


def certify_anchor(decision, anchor_index, *, operator):
    """Return a JSON certificate from a saved decision, never rerunning DSP.

    ``operator`` must come from operator_contract with saved producer hashes
    and the original scalar context's readout-source identity. The caller
    binds the enclosing saved selection file and its noise draw ordinal.
    """
    W.require(type(anchor_index) is int and type(decision) is dict,
              'Use the original integer anchor and saved selector decision.')
    expected = operator_contract(operator['source_sha256'], operator['readout_source_sha256'])
    W.require(operator == expected, 'The fixed-anchor operator contract changed.')
    original = selection.anchor_event(decision, anchor_index)
    receipt = {'kind': KIND, 'status': 'unchanged_original_decision',
        'anchor_index': anchor_index, 'original_anchor_value': original, 'anchor_value': original,
        'decision_sha256': W.digest(decision), 'operator_sha256': W.digest(operator),
        'reason': 'original_anchor_decision_already_known',
        'evidence': {'provided_sample_bounds': deepcopy(decision.get('provided_sample_bounds')),
            'activity_change_sample_bounds': deepcopy(decision.get('activity_change_sample_bounds')),
            'activity_groups': deepcopy(decision.get('activity_groups')),
            'unknown_activity_group_indices': deepcopy(decision.get('unknown_activity_group_indices')),
            'unknown_reasons': deepcopy(decision.get('unknown_reasons')),
            'triggers': [{key: row.get(key) for key in ('activity_group_index', 'trigger_start_index', 'decision', 'reason')}
                         for row in decision.get('triggers', [])]},
        'scope': SCOPE}
    if original is not None:
        return receipt

    def unknown(reason):
        receipt.update(status='unresolved_anchor_ownership', reason=reason)
        return receipt

    matching = [row for row in decision['triggers'] if row['trigger_start_index'] == anchor_index]
    if matching:
        return unknown('matching_anchor_trigger_remains_unknown')
    if (decision.get('kind') != selector.KIND or decision.get('execution_status') != 'completed' or
        decision.get('sample_bound_convention') != BOUND_CONVENTION):
        return unknown('unavailable_known_completed_selector_contract')
    bounds = decision.get('provided_sample_bounds'); groups = decision.get('activity_groups')
    opened = decision.get('unknown_activity_group_indices'); q = operator['quiet_samples']
    if (type(bounds) is not list or len(bounds) != 2 or not all(type(i) is int for i in bounds) or
        bounds[0] >= bounds[1] or type(groups) is not list or type(opened) is not list or not opened):
        return unknown('incomplete_provided_interval_or_open_group_identity')
    first, stop = bounds
    if (decision.get('activity_change_sample_bounds') != [first+2, stop] or
        decision.get('search_sample_bounds') != [first+1, stop-1]):
        return unknown('incomplete_activity_search_interval_contract')
    # The causal code support for the quiet increments through the first
    # possible anchor activity change [anchor-q+1,anchor+1] is fully supplied.
    quiet_lo, quiet_hi = anchor_index-q+1, anchor_index+2
    receipt['evidence']['anchor_local_change_support'] = [quiet_lo, quiet_hi]
    receipt['evidence']['anchor_local_adc_support'] = [quiet_lo-2, quiet_hi]
    if quiet_lo < first+2 or quiet_hi > stop:
        return unknown('anchor_local_quiet_and_causal_adc_support_incomplete')
    if (any(type(group) is not list or len(group) != 3 or type(group[0]) is not int or
            type(group[1]) is not int or type(group[2]) is not bool or
            not first+1 <= group[0] < group[1] < stop for group in groups) or
        any(right[0]+1-left[1] <= q for left, right in zip(groups, groups[1:])) or
        any(type(index) is not int or not 0 <= index < len(groups) for index in opened) or
        opened != sorted(set(opened))):
        return unknown('inconsistent_saved_activity_group_partition')
    expected_open = set()
    if groups and groups[0][0]-first <= q:
        expected_open.add(0)
    if groups and stop-1-groups[-1][1] <= q:
        expected_open.add(len(groups)-1)
    if set(opened) != expected_open:
        return unknown('unexplained_open_group_indices')
    trigger_groups = [row.get('activity_group_index') for row in decision['triggers']]
    if (trigger_groups != [index for index, group in enumerate(groups) if group[2]] or
        any(row['trigger_start_index'] != groups[row['activity_group_index']][0] for row in decision['triggers'])):
        return unknown('trigger_and_activity_group_ownership_contract_mismatch')
    allowed = {'right_activity_boundary_unclosed', 'insufficient_adc_context_support', 'unclosed_activity_group'}
    if (not set(decision.get('unknown_reasons', [])) <= allowed or
        'right_activity_boundary_unclosed' not in decision.get('unknown_reasons', []) or
        any(row['decision'] == 'unknown' and row.get('reason') not in allowed for row in decision['triggers'])):
        return unknown('other_unexplained_unknown_condition')
    for index in opened:
        start, end, _ = groups[index]
        if start-first <= q:
            return unknown('left_open_activity_ownership_remains_unknown')
        if start <= anchor_index:
            return unknown('open_activity_at_or_before_anchor_remains_unknown')
        if index != len(groups)-1 or stop-1-end > q:
            return unknown('open_group_is_not_strictly_right_boundary_only')
    # Conservatively keep ownership unknown if the anchor falls in any other
    # observed group's activity envelope or lacks a fully quiet local gap.
    if any(start <= anchor_index <= end for start, end, _ in groups):
        return unknown('observed_activity_envelope_crosses_anchor')
    if any(start+1 < quiet_hi and end >= quiet_lo for start, end, _ in groups):
        return unknown('anchor_local_quiet_gap_not_proven_by_saved_groups')
    receipt.update(status='proved_not_original_anchor', anchor_value=False,
        reason='all_open_activity_is_closed_left_and_strictly_after_complete_quiet_anchor_support')
    receipt['evidence']['right_only_groups'] = [{'activity_group_index': index,
        'start_index': groups[index][0], 'end_index': groups[index][1],
        'start_minus_anchor_samples': groups[index][0]-anchor_index,
        'left_quiet_margin_samples': groups[index][0]-first} for index in opened]
    return receipt


def _binding(path):
    path = Path(path).resolve()
    W.require(path.is_relative_to(W.ROOT), 'Keep saved ownership inputs in the project.')
    return {'ref': path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(path)}


def _read(binding):
    path = W.safe_path(W.ROOT, binding['ref'])
    W.require(W.sha(path) == binding['sha256'], 'A saved ownership input changed: '+binding['ref'])
    return W.read(path)


def export_arrival_result(result_path, output_path):
    """Export metadata certificates for every saved arrival/noise row.

    Only bound JSON and one original scalar context record are read. Native
    responses, ADC/noise arrays, scores and normalization are not evaluated.
    Original scientific files and their aggregate ratios are left untouched.
    """
    result_path, output = Path(result_path).resolve(), Path(output_path).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and not output.exists(),
              'Save certificates as a new local derived metadata artifact.')
    result_binding = _binding(result_path); result = _read(result_binding)
    W.require(result['kind'] == ARRIVAL_KIND+'_result', 'Use a completed saved finite parent-arrival result.')
    plan = _read(result['plan']); anchor = plan['selection_event']['anchor_index']
    W.require(plan['kind'] == ARRIVAL_KIND and plan['common_target_sha256'] == W.digest(plan['common_target']) and
        result['common_target'] == plan['common_target'] and result['archive'] == plan['archive'] and
        result['selected_original_trigger_ids'] == plan['selected_original_trigger_ids'],
        'Keep the exact original arrival target/archive/complete selected-ID group.')
    observation = plan['common_target']['observation']; archive = W.safe_path(W.ROOT, plan['archive']['ref'])
    W.require(W.sha(archive) == plan['archive']['sha256'], 'The original scalar clock/context archive changed.')
    # Read only the scalar/context record; no retained ADC blob is loaded.
    with closing(candidates._open_readonly(archive)) as db:
        row = db.execute('SELECT record,adc_sha256,record_sha256 FROM triggers WHERE trigger_id=?',
                         (plan['original_trigger_id'],)).fetchone()
    W.require(row is not None, 'The original saved context record is unavailable.')
    record = json.loads(zlib.decompress(row[0])); metadata = record['context']
    W.require(candidates._record_digest(record, row[1]) == row[2] == observation['original_archive_record_sha256'] and
        row[1] == observation['original_archive_adc_sha256'] and record['trigger_time_ns'] == observation['trigger_time_ns'],
        'Keep the bound original scalar-record/ADC identity and clock.')
    operator = operator_contract(plan['source_sha256'], metadata['readout_source_sha256'])
    W.require(metadata['sample_period_ns'] == stream.SAMPLE_PERIOD_NS and
        metadata['first_sample_index'] < anchor < metadata['stop_sample_index'] and
        anchor*metadata['sample_period_ns']+metadata['adc_phase_ns'] == record['trigger_time_ns'],
        'The certificate uses the exact original integer trigger anchor and provided ADC clock.')
    output_rows = []; bindings = [result_binding, result['plan'], plan['archive']]
    total = {'arrival_rows': len(result['rows']), 'declared_noise_draws': 0, 'evaluated_noise_draws': 0,
        'original_selected_noise_draws': 0, 'original_unknown_noise_draws': 0,
        'proved_not_anchor_noise_draws': 0, 'remaining_unknown_noise_draws': 0}
    for arrival in result['rows']:
        saved = _read(arrival['selection']); bindings.append(arrival['selection'])
        W.require(saved['noise_seed'] == arrival['noise_seed'] and len(saved['rows']) == saved['evaluated_draws'],
                  'Preserve every saved arrival/noise identity and denominator.')
        decisions = []
        for index, draw in enumerate(saved['rows']):
            W.require(draw['draw_ordinal'] == index and draw['selection']['provided_sample_bounds'] ==
                [metadata['first_sample_index'], metadata['stop_sample_index']],
                'The saved noise decision must retain its full original support and draw ordinal.')
            certificate = certify_anchor(draw['selection'], anchor, operator=operator)
            W.require(certificate['original_anchor_value'] is draw['selected_at_original_anchor'],
                      'The recorded original anchor flag must match its saved decision.')
            decisions.append({'draw_ordinal': index, 'noise_seed': saved['noise_seed'],
                'original_selected_at_original_anchor': draw['selected_at_original_anchor'],
                'certificate': certificate})
        original_k = sum(row['original_selected_at_original_anchor'] is True for row in decisions)
        original_u = sum(row['original_selected_at_original_anchor'] is None for row in decisions)
        W.require(saved['evaluated_draws'] in (0, saved['declared_draws']) and
            original_k == saved['selected_count'] and
            original_u+saved['declared_draws']-saved['evaluated_draws'] == saved['unknown_count'],
                  'Preserve original selected/unknown accounting.')
        proved = sum(row['certificate']['status'] == 'proved_not_original_anchor' for row in decisions)
        remaining = saved['unknown_count']-proved
        identity_keys = ('row_id', 'row_ordinal', 'atom_id', 'parent_id', 'parent_ids', 'onset_draw_ordinal',
            'onset_draw_count', 'onset_from_trigger_ns', 'exact_saved_zero_reuse', 'zero_time_integral',
            'prior_count', 'initial_parent_count', 'log_prior_mass', 'log_p_minus_log_q')
        output_rows.append({**{key: deepcopy(arrival[key]) for key in identity_keys if key in arrival},
            'selection': deepcopy(arrival['selection']), 'noise_draws': deepcopy(saved['draws']),
            'noise_seed': saved['noise_seed'], 'declared_draws': saved['declared_draws'],
            'evaluated_draws': saved['evaluated_draws'], 'original_selected_count': saved['selected_count'],
            'original_unknown_count': saved['unknown_count'], 'proved_not_anchor_count': proved,
            'remaining_unknown_count': remaining, 'rows': decisions})
        for key, value in (('declared_noise_draws', saved['declared_draws']),
            ('evaluated_noise_draws', saved['evaluated_draws']), ('original_selected_noise_draws', saved['selected_count']),
            ('original_unknown_noise_draws', saved['unknown_count']), ('proved_not_anchor_noise_draws', proved),
            ('remaining_unknown_noise_draws', remaining)):
            total[key] += value
    artifact = {'kind': EXPORT_KIND, 'status': 'saved_metadata_certificates_only',
        'result': result_binding, 'plan': deepcopy(result['plan']), 'archive': deepcopy(plan['archive']),
        'original_trigger_id': result['original_trigger_id'],
        'selected_original_trigger_ids': deepcopy(result['selected_original_trigger_ids']),
        'anchor_index': anchor, 'operator_contract': operator, 'operator_sha256': W.digest(operator),
        'provided_sample_bounds': [metadata['first_sample_index'], metadata['stop_sample_index']],
        'summary': total, 'rows': output_rows,
        'input_bindings': list({row['ref']: row for row in bindings}.values()),
        'source_sha256': {'tools/'+Path(__file__).name: W.sha(__file__)},
        'new_noise': 0, 'new_scores': 0, 'new_native': 0, 'new_selector_evaluations': 0,
        'sealed_scientific_sums_replaced': False, 'scope': SCOPE}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as target:
        target.write(W.encoded(artifact)+b'\n')
    return {'kind': EXPORT_KIND, 'artifact': _binding(output), 'summary': total}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('result', type=Path); parser.add_argument('output', type=Path)
    args = parser.parse_args()
    print(json.dumps(export_arrival_result(args.result, args.output), allow_nan=False))


if __name__ == '__main__':
    main()
