"""Read sealed batches and pool their original proposal draws.

For batch b/component j, the saved row term z already includes
f_bj=N_b*alpha_j/n_bj. Undo that factor, multiply by the pooled
f_j=N_total*alpha_j/n_j_total, then reuse the frozen integral's fixed-component
mean/variance estimator. This permits unequal batch sizes and allocations.
For normalized IID mixture proposals, every original draw is from the same q:
pool without an allocation correction and estimate variance with one group of
mass one per physical stratum, never with sampled mode/order labels.
Known and finite unknown-upper terms are transformed separately; unbounded
unknowns remain unbounded. No native response or ADC probability is recomputed.
The output is a compact MC diagnostic at a common declared source, not a source
fit, convergence demonstration or calibrated confidence statement.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
from pathlib import Path

import gegi_candidate_latent_integral as integral
import scenario_workflow as W

KIND = 'gegi_latent_integral_stability_v1'
CORE_PRODUCERS = {f'tools/{name}.py' for name in (
    'gegi_candidate_latent_integral', 'gegi_candidate_latent_prepare', 'gegi_latent_history_proposal',
    'gegi_photon_vertex_density', 'gegi_measured_conditional_atom_proposal', 'gegi_candidate_adc_window',
    'gegi_adc_measurement_kernel', 'gegi_photon_continuation', 'gegi_first_compton_arrival',
    'gegi_empirical_compton_joint', 'gegi_passive_source', 'gegi_physical_history_native',
    'gegi_pulse_stream', 'gegi_calibration_admission', 'gegi_digital_readout')}


def binding(path):
    return integral.bridge.binding(path)


def _stratum_signature(row):
    design = row.get('sampling_design')
    W.require(design in ('fixed_component_counts', 'iid_mixture'),
              'Use an explicitly declared fixed-component or normalized IID mixture sampling design.')
    if design == 'fixed_component_counts':
        # Preserve the existing fixed-allocation signature exactly.
        return {key: row[key] for key in ('stratum_id', 'branch', 'incident_keV',
            'line_mass', 'source_mm', 'component_masses', 'proposal_sha256')}
    return {**{key: row[key] for key in ('stratum_id', 'branch', 'incident_keV',
                'line_mass', 'source_mm', 'proposal_sha256')}, 'sampling_design': design,
            **{key: row[key] for key in ('mode_count', 'mode_masses') if key in row}}


def target_signature(plan, experiment):
    """Exclude only sampling counts/seeds; retain the complete common model."""
    proposal = {key: value for key, value in experiment['proposal'].items() if key != 'component_counts'}
    fields = ('source_mm', 'original_trigger_id', 'physical_inputs', 'physical_context',
              'native_response_identity', 'native_channels', 'sample_time_from_trigger_ns',
              'observation', 'onset_support_ns', 'fit', 'proposals', 'source_sha256')
    return {**{key: plan[key] for key in fields}, 'atom_proposal_config': plan.get('atom_proposal_config'),
            'proposal_configuration': proposal, 'azimuth_samples': experiment['azimuth_samples'],
            'onset_prior': experiment['first_interaction_onset_prior'],
            'incident_lines_keV': experiment['incident_lines_keV'], 'line_masses': experiment['line_masses'],
            'branches': experiment['branches'],
            'strata': sorted([_stratum_signature(row) for row in plan['strata']],
                key=lambda row: row['stratum_id'])}


def load_batch(output):
    """Verify existing stage bindings and census, without running their stages."""
    output, plan = integral.checked(output)
    W.require(CORE_PRODUCERS <= plan['source_sha256'].keys() and all(
        row.get('sampling_design') in ('fixed_component_counts', 'iid_mixture') for row in plan['strata']),
        'Use sealed fixed-component or normalized IID plans with the original physical/proposal/ADC producers.')
    complete = integral.checked_complete(output, plan)
    score_path = output/'score.json'; score_binding = binding(score_path)
    score = W.read(score_path)
    W.require(score['kind'] == integral.KIND and score['status'] in (
        'completed_known_conditional_numerator', 'completed_with_unknown_contributions') and
        score['bindings'] == {'plan_sha256': W.sha(output/'plan.json'),
                             'native_complete_sha256': W.sha(output/'native-complete.json')} and
        score['source_mm'] == plan['source_mm'] and score['observation'] == plan['observation']['bindings'],
        'Score must bind the same sealed native batch, source and complete ADC observation.')
    summary = integral.summarize_rows(plan, score['rows'])
    W.require(summary == score['summary'], 'Saved score summary differs from its complete original row census.')
    for history, row, record in zip(plan['histories'], score['rows'], complete['records'], strict=True):
        W.require(row['log_importance_weight_before_draw_average'] == history['log_importance_weight_before_draw_average'] and
                  row['native_status'] == record['status'], 'Original scored weights or native history status changed.')
    experiment = W.read(integral.bridge.selection._bound(plan['experiment']))
    W.require(binding(score_path) == score_binding, 'Score changed while reading the sealed batch.')
    return {'plan': plan, 'score': score, 'signature': target_signature(plan, experiment),
            'bindings': {'plan': binding(output/'plan.json'), 'native_complete': binding(output/'native-complete.json'),
                         'score': score_binding, 'experiment': plan['experiment']}}


def _sampling_summary(plan, rows):
    """Keep the frozen fixed estimator; give each complete IID q one group."""
    summary = integral.summarize_rows(plan, rows)
    if not any(s.get('sampling_design') == 'iid_mixture' for s in plan['strata']):
        return summary
    iid_scope = ('IID Monte Carlo sample variance of all original draws from the complete normalized '
                 'mixture, conditional on the frozen proposal. Sampled modes/orders are auxiliaries, '
                 'not fixed allocations. Unknown contributions remain separate; zero sample variance '
                 'does not establish convergence.')
    for stratum in summary['strata']:
        if stratum.get('sampling_design') != 'iid_mixture':
            continue
        selected = [row for row in rows if row['stratum_id'] == stratum['stratum_id']]
        count = stratum['proposal_count']
        for name, field in (('known', 'log_known_numerator_term_before_draw_average'),
                            ('finite_unknown_upper_terms', 'log_unknown_numerator_upper_term_before_draw_average')):
            variance = integral._component_variance([row[field] for row in selected], [0]*count, [count], count)
            variance.update(variance_method='IID sample variance / N; one complete-mixture group of mass one.',
                            uncertainty_scope=iid_scope,
                            concentration_scope='ESS and largest fraction describe concentration, not independent mode allocations.')
            if variance['variance_status'] == 'unestimable_singleton_component':
                variance['variance_status'] = 'unestimable_singleton_iid_stratum'
            elif variance['variance_status'] == 'zero_within_component_sample_variance':
                variance['variance_status'] = 'zero_iid_sample_variance'
            stratum[name].update(variance)
    values = []; components = []; counts = []
    for stratum in plan['strata']:
        selected = [row for row in rows if row['stratum_id'] == stratum['stratum_id']]
        fixed = stratum.get('sampling_design') == 'fixed_component_counts'
        offset = len(counts)
        counts.extend(stratum['component_counts'] if fixed else [stratum['proposal_count']])
        for row in selected:
            value = row['log_known_numerator_term_before_draw_average']
            values.append(value-math.log(stratum['proposal_count']) if value is not None else None)
            components.append(offset+row['sampled_component_index'] if fixed else offset)
    combined = integral._component_variance(values, components, counts, 1)
    all_iid = all(s.get('sampling_design') == 'iid_mixture' for s in plan['strata'])
    scope = (iid_scope if all_iid else 'Independent physical strata: fixed allocation within fixed strata; '
             'one complete-mixture IID group within each IID stratum. Unknown contributions remain separate.')
    status = combined['variance_status']
    if all_iid:
        status = {'unestimable_singleton_component': 'unestimable_singleton_iid_stratum',
                  'zero_within_component_sample_variance': 'zero_iid_sample_variance'}.get(status, status)
    summary.update(known_mc_relative_standard_error=combined['relative_standard_error'],
        known_mc_log_relative_standard_error=combined['log_relative_standard_error'],
        known_mc_variance_estimate=combined['variance_estimate'], known_mc_log_variance_estimate=combined['log_variance_estimate'],
        known_mc_standard_error=combined['standard_error'], known_mc_log_standard_error=combined['log_standard_error'],
        known_mc_variance_status=status, known_mc_uncertainty_scope=scope)
    return summary


def pooled_summary(batches):
    """Build only in-memory namespaces and corrected terms; retain all zeros."""
    W.require(bool(batches), 'Supply at least one completed batch.')
    first = batches[0]['plan']
    plan = {'kind': integral.KIND, 'strata': [], 'histories': []}; rows = []
    strata = {row['stratum_id']: row for row in first['strata']}
    totals = {}; draw_counts = {}; component_draw_counts = {}
    for key, original in strata.items():
        by_batch = [next(s for s in b['plan']['strata'] if s['stratum_id'] == key) for b in batches]
        count = sum(s['proposal_count'] for s in by_batch)
        stratum = {name: value for name, value in original.items() if name not in ('seed', 'rng')}
        design = original.get('sampling_design')
        W.require(design in ('fixed_component_counts', 'iid_mixture') and
                  all(s.get('sampling_design') == design for s in by_batch),
                  'Pool the same explicit sampling design within each physical stratum.')
        if design == 'fixed_component_counts':
            counts = [sum(s['component_counts'][j] for s in by_batch) for j in range(len(original['component_counts']))]
            stratum.update(proposal_count=count, declared_samples=count, component_counts=counts,
                           pooling_rule='Original independent draws, reweighted to pooled component allocations.')
            for j in range(len(counts)):
                component_draw_counts[key, j] = 0
        else:
            stratum.update(proposal_count=count, declared_samples=count,
                           pooling_rule='Original IID draws from the same complete normalized mixture; no allocation correction.')
        plan['strata'].append(stratum); totals[key] = stratum
        draw_counts[key] = 0
    for batch in batches:
        namespace = batch['bindings']['plan']['sha256']
        for history, saved in zip(batch['plan']['histories'], batch['score']['rows'], strict=True):
            key = history['stratum_id']
            stratum = totals[key]
            if stratum['sampling_design'] == 'iid_mixture':
                metadata = dict(history_id=namespace+':'+history['history_id'], ordinal=len(rows),
                                draw_index=draw_counts[key])
                plan['histories'].append({**history, **metadata}); rows.append({**saved, **metadata})
                draw_counts[key] += 1
                continue
            j = history['sampled_component_index']
            factor = stratum['proposal_count']*stratum['component_masses'][j]/stratum['component_counts'][j]
            log_factor = math.log(factor)
            old_log_factor = history.get('log_allocation_importance_factor', math.log(history['allocation_importance_factor']))
            shift = log_factor-old_log_factor
            metadata = dict(history_id=namespace+':'+history['history_id'], ordinal=len(rows),
                draw_index=draw_counts[key], component_draw_index=component_draw_counts[key, j],
                allocation_importance_factor=factor, log_allocation_importance_factor=log_factor)
            pooled_history = {**history, **metadata}; row = {**saved, **metadata}
            for field in ('log_importance_weight_before_draw_average',
                          'log_unknown_importance_upper_bound_before_draw_average'):
                value = history[field]
                pooled_history[field] = value+shift if value is not None else None
            for field in ('log_importance_weight_before_draw_average', 'log_known_numerator_term_before_draw_average',
                          'log_unknown_numerator_upper_term_before_draw_average'):
                value = saved[field]
                row[field] = value+shift if value is not None else None
            plan['histories'].append(pooled_history); rows.append(row)
            draw_counts[key] += 1; component_draw_counts[key, j] += 1
    return _sampling_summary(plan, rows), len(rows)


def compact_summary(summary):
    top = {key: value for key, value in summary.items() if key != 'strata'}
    stats = ('log_estimate', 'proposal_count', 'positive_terms', 'effective_sample_size', 'largest_fraction',
             'relative_standard_error', 'log_relative_standard_error', 'variance_estimate',
             'log_variance_estimate', 'variance_status')
    top['strata'] = []
    for row in summary['strata']:
        if row.get('sampling_design') == 'iid_mixture':
            descriptor = {key: row[key] for key in ('stratum_id', 'incident_keV', 'branch', 'proposal_count',
                'status_counts', 'unknown_rows', 'unknown_bound_unavailable_rows')}
            descriptor.update(sampling_design='iid_mixture', component_counts=None, component_masses=None,
                component_census=None, iid_variance_group={'proposal_count': row['proposal_count'],
                                                         'normalized_mixture_mass': 1.})
        else:
            # Preserve the compact representation of every sealed fixed batch.
            descriptor = {key: row[key] for key in ('stratum_id', 'incident_keV', 'branch', 'proposal_count',
                'component_counts', 'component_masses', 'status_counts', 'component_census', 'unknown_rows',
                'unknown_bound_unavailable_rows')}
        top['strata'].append({**descriptor, **{field: {key: row[field][key] for key in stats if key in row[field]}
            for field in ('known', 'finite_unknown_upper_terms')}})
    return top


def compare_known(left, right):
    """Difference in estimated MC standard errors of two independent batches."""
    a, b = left['log_known_mc_numerator'], right['log_known_mc_numerator']
    variances = [s['known_mc_log_variance_estimate'] for s in (left, right)
                 if s['known_mc_log_variance_estimate'] is not None]
    status = [s['known_mc_variance_status'] for s in (left, right)]
    result = {'log_estimate_ratio': a-b if a is not None and b is not None else None,
              'difference_in_estimated_standard_errors': None,
              'scope': 'Known-part MC diagnostic conditional on the shared frozen proposal; not a confidence test.'}
    unestimable = any(s in ('unestimable_singleton_component', 'unestimable_singleton_iid_stratum') for s in status)
    if unestimable or not variances or a == b:
        if a == b and variances and not unestimable:
            result['difference_in_estimated_standard_errors'] = 0.
        return result
    reference = max(x for x in (a, b) if x is not None)
    difference = (math.exp(a-reference) if a is not None else 0.)-(math.exp(b-reference) if b is not None else 0.)
    log_se = .5*integral._logsum(variances)
    log_difference = reference+math.log(abs(difference))-log_se
    result['difference_in_estimated_standard_errors'] = (math.copysign(math.exp(log_difference), difference)
        if log_difference <= math.log(float.fromhex('0x1.fffffffffffffp+1023')) else None)
    return result


def analyze(batch_paths):
    batches = []; hashes = set(); streams = set()
    for path in batch_paths:
        batch = load_batch(path); digest = batch['bindings']['plan']['sha256']
        W.require(digest not in hashes, 'Do not count the same sealed plan twice.')
        hashes.add(digest)
        if batches:
            W.require(batch['signature'] == batches[0]['signature'],
                      'Pool only the same mathematical target, full proposal, ADC observation and frozen model.')
        for stratum in batch['plan']['strata']:
            stream = stratum['rng'], stratum['seed']
            W.require(stream not in streams, 'Independent pooled MC variance requires unique RNG/seed in every batch/stratum.')
            streams.add(stream)
        batches.append(batch)
    W.require(bool(batches), 'Supply completed sealed batches for comparison.')
    summary, count = pooled_summary(batches)
    signature = batches[0]['signature']; first = batches[0]['plan']
    return {'kind': KIND, 'target_sha256': W.digest(signature),
            'target': {'source_mm': first['source_mm'], 'original_trigger_id': first['original_trigger_id'],
                'observation': first['observation']['bindings'], 'physical_inputs': first['physical_inputs'],
                'onset_support_ns': first['onset_support_ns'], 'line_masses': signature['line_masses'],
                'incident_lines_keV': signature['incident_lines_keV'], 'atom_proposal_config': first.get('atom_proposal_config'),
                'proposals_sha256': W.digest(first['proposals']), 'fit_sha256': W.digest(first['fit'])},
            'batches': [{'bindings': b['bindings'], 'original_draws': len(b['plan']['histories']),
                'summary': compact_summary(b['score']['summary'])} for b in batches],
            'pooled_draws': count, 'pooled_summary': compact_summary(summary),
            'pairwise_known_mc': [dict(left_batch=i, right_batch=j, **compare_known(
                _sampling_summary(batches[i]['plan'], batches[i]['score']['rows']),
                _sampling_summary(batches[j]['plan'], batches[j]['score']['rows'])))
                for i, j in itertools.combinations(range(len(batches)), 2)],
            'independence': {'rng_seed_pairs_checked': len(streams), 'status': 'unique_across_all_batches_and_strata'},
            'pooling_rule': ('Pool original IID draws under the complete normalized mixture without allocation correction; fixed-component strata retain N_b*alpha/n_b to N_total*alpha/n_total correction. Use original pooled N, including zeros and unknowns; never group IID draws by sampled modes/orders.'
                if any(s.get('sampling_design') == 'iid_mixture' for s in first['strata']) else
                'Undo each saved N_b*alpha/n_b factor; apply N_total*alpha/n_total to known and finite unknown-upper row terms. Sum over original pooled N. No accepted-subset normalization.'),
            'scope': 'Conditional ADC-window numerator at the unchanged declared source. No source fit, full selection normalizer, global uncertainty bound or convergence claim.',
            'producer_sha256': {Path(__file__).resolve().relative_to(W.ROOT).as_posix(): W.sha(__file__),
                'tools/gegi_candidate_latent_integral.py': W.sha(integral.__file__)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', action='append', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); output = args.output.resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and not output.exists(),
              'Preserve existing evidence; choose a new project-local stability receipt.')
    result = analyze(args.batch)
    output.parent.mkdir(parents=True, exist_ok=True)
    integral.write_new(output, result)
    print(json.dumps({'output': str(output), 'batches': len(result['batches']), 'pooled_draws': result['pooled_draws'],
        'log_known_mc_numerator': result['pooled_summary']['log_known_mc_numerator'],
        'known_mc_relative_standard_error': result['pooled_summary']['known_mc_relative_standard_error'],
        'unknown_rows': result['pooled_summary']['unknown_rows']}, allow_nan=False))


if __name__ == '__main__':
    main()
