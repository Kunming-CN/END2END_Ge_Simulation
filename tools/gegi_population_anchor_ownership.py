"""Export existing fixed-anchor proofs for saved complete-population noise.

This adapter only reads bound metadata and calls the unchanged
gegi_anchor_ownership.operator_contract/certify_anchor. No new exclusion rule,
selector execution, ADC/noise operation or integration is introduced. All
original flags and scientific sums remain in their sealed source artifacts.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path

import gegi_anchor_ownership as ownership
import gegi_population_selection_refinement as refinement

W = ownership.W
KIND = 'gegi_saved_population_anchor_ownership_certificates_v1'
DECLARATION_KIND = KIND+'_declaration'
DECLARED_SCOPE = 'all_saved_population_noise_anchor_decisions'
IDENTITY = ('target_population', 'observation', 'archive', 'selected_original_trigger_ids',
    'electronic_initial_state', 'common_measure', 'common_measure_sha256',
    'population_count', 'noise_draws_per_population')


def summarize(root, declaration):
    """Certify every saved population/draw/anchor without changing old flags."""
    root = Path(root).resolve(); read, bound, bindings = refinement._reader(root)
    W.require(declaration.get('kind') == DECLARATION_KIND and declaration.get('scope') == DECLARED_SCOPE,
        'Declare metadata certificates for the complete saved population/noise/anchor group.')
    source = read(declaration['source_refinement'])
    W.require(source['kind'] == refinement.KIND and
        source['status'] == 'numerically_unresolved_fixed_population_selection_refinement' and
        source['population_count'] == len(source['rows']) and
        len({row['id'] for row in source['rows']}) == len(source['rows']) and
        W.digest(source['common_measure']) == source['common_measure_sha256'],
        'Use the complete sealed population refinement with its original measure and row identities.')
    for key in ('target_population', 'observation', 'archive',
                'selected_original_trigger_ids', 'electronic_initial_state'):
        W.require(declaration[key] == source[key], 'Retain the original certificate input identity: '+key)
    observation = read(source['observation']); ids = source['selected_original_trigger_ids']
    W.require(observation['kind'] == 'gegi_original_adc_union_observation_v1' and
        observation['archive'] == source['archive'] and
        observation['selected_original_trigger_ids'] == ids and
        observation['electronic_initial_state'] == source['electronic_initial_state'] and
        observation == source['common_measure']['observation'] and
        not observation['unavailable_original_trigger_ids'] and
        [event['original_trigger_id'] for event in observation['events']] == ids,
        'Bind every original finite context and fixed anchor; no ADC arrays are loaded.')
    context = observation['shared_clock_and_adc_operator']
    saved_sources = deepcopy(source['common_measure']['factor_source_sha256'])
    # The original union contract stores the pulse/grouping bytes under the
    # context role rather than among the factor's direct source filenames.
    saved_sources['tools/gegi_pulse_stream.py'] = context['readout_source_sha256']['pulse_stream']
    operator = ownership.operator_contract(saved_sources, context['readout_source_sha256'])
    original_events = {event['original_trigger_id']: event for event in observation['events']}
    total = {'population_count': len(source['rows']), 'declared_noise_draws': 0,
        'evaluated_noise_draws': 0, 'original_selected_noise_draws': 0,
        'original_unknown_noise_draws': 0, 'original_unknown_anchor_decisions': 0,
        'proved_not_anchor_decisions': 0, 'remaining_unknown_anchor_decisions': 0,
        'unchanged_known_anchor_decisions': 0}
    rows = []
    for population in source['rows']:
        item = population['new_selection']; saved = read(item)
        W.require(saved['kind'] == 'gegi_population_union_noise_importance_selection_v1' and
            saved['selected_original_trigger_ids'] == ids and
            saved['source_sha256'] == source['common_measure']['factor_source_sha256'] and
            saved['common_target']['observation'] == observation and
            saved['common_target']['electronic_initial_state'] == source['electronic_initial_state'] and
            W.digest(saved['common_target']) == saved['common_target_sha256'] ==
                population['response_specific_common_target_sha256'] and
            saved['declared_draws'] == source['noise_draws_per_population'] and
            saved['noise_seed'] == population['new_noise_seed'] and
            saved['evaluated_draws'] == len(saved['rows']) <= saved['declared_draws'],
            'Keep the original population-specific selector target, draw denominator and seed.')
        bound(saved['plan']); decisions = []
        for ordinal, draw in enumerate(saved['rows']):
            W.require(draw['draw_ordinal'] == ordinal and
                [event['original_trigger_id'] for event in draw['events']] == ids,
                'Retain every original noise ordinal and per-anchor decision in order.')
            certificates = []
            for event in draw['events']:
                original = original_events[event['original_trigger_id']]; anchor = original['anchor_index']
                decision = event['selection']
                W.require(event['anchor_index'] == anchor and
                    decision['provided_sample_bounds'] == [original['first_sample_index'], original['stop_sample_index']] and
                    anchor*context['sample_period_ns']+context['adc_phase_ns'] == original['trigger_time_ns'],
                    'The saved decision must use the original integer anchor, scalar clock and finite support.')
                certificate = ownership.certify_anchor(decision, anchor, operator=operator)
                W.require(certificate['original_anchor_value'] is event['selected_at_original_anchor'],
                    'The original per-anchor flag disagrees with its saved selector metadata.')
                certificates.append({'original_trigger_id': event['original_trigger_id'],
                    'anchor_index': anchor, 'context_metadata_sha256': original['context_metadata_sha256'],
                    'original_selected_at_original_anchor': event['selected_at_original_anchor'],
                    'certificate': certificate})
                unknown = event['selected_at_original_anchor'] is None
                proved = certificate['status'] == 'proved_not_original_anchor'
                total['original_unknown_anchor_decisions'] += int(unknown)
                total['proved_not_anchor_decisions'] += int(proved)
                total['remaining_unknown_anchor_decisions'] += int(unknown and not proved)
                total['unchanged_known_anchor_decisions'] += int(not unknown)
            flags = [event['selected_at_original_anchor'] for event in draw['events']]
            joint_flag = False if any(value is False for value in flags) else None if any(
                value is None for value in flags) else True
            W.require(joint_flag is draw['selected_at_all_original_anchors'],
                'Preserve the original intersection flag, including false-dominates-unknown semantics.')
            decisions.append({'draw_ordinal': ordinal, 'noise_seed': saved['noise_seed'],
                'draw': deepcopy(draw['draw']), 'union_adc_codes_sha256': draw['union_adc_codes_sha256'],
                'original_selected_at_all_original_anchors': draw['selected_at_all_original_anchors'],
                'original_log_noise_importance_weight': draw['log_weight'], 'events': certificates})
        selected = sum(draw['selected_at_all_original_anchors'] is True for draw in saved['rows'])
        unknown = sum(draw['selected_at_all_original_anchors'] is None for draw in saved['rows'])
        W.require(selected == saved['selected_count'] and
            unknown+saved['declared_draws']-saved['evaluated_draws'] == saved['unknown_count'],
            'Retain every original selected/unknown/unattempted noise slot.')
        rows.append({'id': population['id'], 'selection': deepcopy(item), 'noise_plan': deepcopy(saved['plan']),
            'noise_seed': saved['noise_seed'], 'declared_draws': saved['declared_draws'],
            'evaluated_draws': saved['evaluated_draws'], 'original_selected_count': saved['selected_count'],
            'original_unknown_count': saved['unknown_count'], 'rows': decisions})
        for name, value in (('declared_noise_draws', saved['declared_draws']),
            ('evaluated_noise_draws', saved['evaluated_draws']), ('original_selected_noise_draws', selected),
            ('original_unknown_noise_draws', saved['unknown_count'])):
            total[name] += value
    return {'kind': KIND, 'status': 'saved_metadata_certificates_only',
        'source_refinement': deepcopy(declaration['source_refinement']),
        **{key: deepcopy(source[key]) for key in IDENTITY},
        'operator_contract': operator, 'operator_sha256': W.digest(operator),
        'operator_source_evidence': {'factor_source_sha256': deepcopy(source['common_measure']['factor_source_sha256']),
            'readout_source_sha256': deepcopy(context['readout_source_sha256']),
            'pulse_source_role': 'observation.shared_clock_and_adc_operator.readout_source_sha256.pulse_stream'},
        'summary': total, 'rows': rows, 'input_bindings': list(bindings.values()),
        'source_sha256': {'tools/'+Path(__file__).name: W.sha(__file__),
            'tools/gegi_anchor_ownership.py': W.sha(ownership.__file__),
            'tools/gegi_population_selection_refinement.py': W.sha(refinement.__file__)},
        'new_noise': 0, 'new_scores': 0, 'new_native': 0, 'new_selector_evaluations': 0,
        'sealed_scientific_sums_replaced': False, 'old_flags_replaced': False,
        'scope': ownership.SCOPE}


def write_certificates(root, declaration_path, output):
    root, declaration_path, output = (Path(path).resolve() for path in (root, declaration_path, output))
    W.require(declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local'),
        'Keep the explicit declaration and new certificate artifact in this project.')
    item = refinement.binding(root, declaration_path)
    result = summarize(root, W.read(declaration_path)); result['declaration'] = item
    W.require(refinement.binding(root, declaration_path) == item, 'The certificate declaration changed during export.')
    refinement._save(output, result)
    return {'kind': KIND, 'artifact': refinement.binding(root, output), 'summary': result['summary']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('certify',))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(write_certificates(args.root, args.declaration, args.output), allow_nan=False))


if __name__ == '__main__':
    main()
