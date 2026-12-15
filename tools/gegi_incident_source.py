"""Common-source evidence from sealed incident paths and their saved period sum.

No detector, selector, fit or random generator is called. The two estimators
share observations and draws. Never combine them as independent measurements.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from itertools import combinations
import json
import math
from pathlib import Path

import gegi_incident_path_integral as incident
import gegi_paired_log_moments as paired

W = incident.W
studies = incident.studies
shared = incident.shared
KIND = studies.INCIDENT_SOURCE
SCOPE = ('The tested coordinates are declared hypotheses in the canonical detector frame. '
         'Each column uses the same source for every original ID. The conditional product '
         'requires the saved isolated-photon assumption. No source prior, ranking, position '
         'estimate or statistical coverage follows from numerical integration errors.')


def _group_rows(inputs, plan, prepared, stages, read):
    """Match all paths before grouping. The original selection streams belong to their outer draws."""
    spec = plan['configuration']
    _, scores = read(stages['period_sum']['scores'])
    _, cfg = read(scores['declaration'])
    _, columns = read(scores['columns'])
    _, settings = read(columns['declaration'])
    _, combination = read(stages['original']['declaration'])
    W.require(scores['prepared']==cfg['prepared']==columns['prepared']==inputs['prepared']
              and cfg['columns']==scores['columns'] and scores['factors']==combination['factors'],
              'Bind the same original terminal factors and their explicit noise design.')
    width = settings['energy_order']+1
    grouped = {label:defaultdict(list) for label in stages}
    roster = incident._terms(prepared,plan,spec,read)
    for (key,event,path),old,new in zip(roster,stages['original']['rows'],stages['period_sum']['rows'],strict=True):
        W.require(all(old[k]==v==new[k] for k,v in key.items()),
                  'Retain each source, line, permutation, spatial weight and original outer index.')
        if 'terminal' in old:
            _, factor = read(old['terminal'])
            bind = factor['bindings']
            W.require(bind['key']==key and bind['plan']==scores['plan'] and bind['anchor']==event['anchor']
                      and bind['first_active_absolute_ns']==path['first_active_absolute_ns']
                      and len(factor['rows'])==width,
                      'Match the complete original absorption and escape contributions to their own anchor.')
            for j,node in enumerate(factor['rows']):
                marker = node['bindings']
                W.require(marker['index']==key['index'] and marker['node_index']==j
                          and marker['noise_seed']==cfg['first_noise_seed']+width*key['index']+j
                          and node['declared_draws']==cfg['draws_per_node'],
                          'Every terminal node must retain its distinct original stream and draw count.')
        slot = (key['source_id'],key['original_trigger_id'],key['sample_index'])
        grouped['original'][slot].append(old)
        grouped['period_sum'][slot].append(new)
    return grouped


def _paired_error(groups,source_id,event,n):
    """Sum both lanes within each complete spatial draw before taking paired moments."""
    tid = event['original_trigger_id']
    blocks = [groups[source_id,tid,i] for i in range(n)]
    W.require(all(blocks) and sum(map(len,blocks))==event['term_count'],
              'Keep all outer slots, including those containing only physical zeros.')
    lanes = ('numerator','selection')
    # The saved terms already include 1/N. A separate common offset in each
    # lane cancels from the normalized influences and protects large log sums.
    shifts = {lane:max((r['log_'+lane][0] for block in blocks for r in block
                        if r['log_'+lane][0] is not None),default=None) for lane in lanes}
    rows,unknown = [],[]
    for i,block in enumerate(blocks):
        row = dict(sample_index=i,term_indices=[r['index'] for r in block],
                   unbounded_pre_indices=[r['index'] for r in block if not r['pre_available']])
        for lane in lanes:
            row[lane+'_unknown_indices'] = [r['index'] for r in block if r[lane+'_unknown']]
            values = (r['log_'+lane][0] for r in block)
            row['shifted_log_'+lane] = incident.logsum(v-shifts[lane] for v in values if v is not None)
        if row['unbounded_pre_indices'] or any(row[l+'_unknown_indices'] for l in lanes):
            unknown.append(i)
        rows.append(row)
    for name in ('unbounded_pre_indices','numerator_unknown_indices','selection_unknown_indices'):
        W.require([i for row in rows for i in row[name]]==event[name],
                  'Unknown terms must stay with the same original ID and outer draw.')
    error = paired.paired_log_moments([r['shifted_log_numerator'] for r in rows],
                                     [r['shifted_log_selection'] for r in rows],
                                     count=n,unknown_population_ids=unknown)
    W.require(event['ratio_available'] or error['first_order_log_ratio_mcse'] is None,
              'An absent event factor cannot supply a full-target numerical error.')
    error.update(original_trigger_id=tid,outer_terms=rows,log_offsets=shifts,
                 population_unit='one original spatial and time draw with every conditional terminal term')
    return error


def _joint_error(joint,errors):
    """Sum variances over distinct numerical ID streams only within a supported joint model."""
    result = dict(status='unavailable',log_ratio_mcse=None,ln_log_ratio_mcse=None,
                  unavailable_original_ids=[e['original_trigger_id'] for e in errors
                      if e['status']!='available_first_order_empirical_log_moment'])
    if joint['log_ratio'] is None:
        result['reason'] = joint['status']
    elif result['unavailable_original_ids']:
        result['reason'] = 'unavailable_paired_outer_moments'
    else:
        # The spatial generator uses (trigger ID, sample index) substreams.
        # Each scored node has a distinct noise seed authenticated above.
        # The two estimates at different source points still share spatial draws.
        ln_error = 0.5*incident.logsum(e['ln_empirical_log_ratio_variance'] for e in errors)
        error = math.exp(ln_error)
        result.update(status='empirical_first_order_only',ln_log_ratio_mcse=ln_error,
                      log_ratio_mcse=error if error>0. else None,linear_underflow=error==0.,
                      scope='Independent numerical ID streams within this estimator. '
                            'No cross-source or cross-estimator independence or statistical interval.')
    return result


def _contrast_error(left,right):
    """Subtract the two influences at each shared draw before taking their variance."""
    n = left['population_count']
    tid = left['original_trigger_id']
    W.require(right['population_count']==n and right['original_trigger_id']==tid,
              'Compare only the same trigger and complete paired draw roster.')
    out = dict(original_trigger_id=tid,population_count=n,status='unavailable',
               ln_empirical_log_ratio_variance=None)
    if left['status']!='available_first_order_empirical_log_moment' or right['status']!=left['status']:
        return dict(out,reason='unavailable_marginal_moments')
    squares = None
    for i,(a,b) in enumerate(zip(left['rows'],right['rows'],strict=True)):
        W.require(a['row_ordinal']==b['row_ordinal']==i,'Preserve the shared spatial draw index.')
        sign,logabs = paired._signed_sum([(a['influence_sign'],a['ln_absolute_influence']),
                                          (-b['influence_sign'],b['ln_absolute_influence'])])
        if sign:
            squares = paired._logadd(squares,2.*logabs)
    if squares is None:
        return dict(out,reason='zero_empirical_contrast_variance')
    out.update(status='available_first_order_empirical_log_moment',
               ln_empirical_log_ratio_variance=squares-math.log(n)-math.log(n-1))
    return out


def _contrasts(hypotheses):
    """Numerical uncertainty of a conditional log difference, never a source ranking."""
    results = []
    for a,b in combinations(hypotheses,2):
        comparison = dict(source_ids=[a['source']['id'],b['source']['id']])
        for label in ('original','period_sum'):
            left,right = a[label],b[label]
            errors = [_contrast_error(x,y) for x,y in zip(left['paired_errors'],right['paired_errors'],strict=True)]
            x,y = left['joint']['log_ratio'],right['joint']['log_ratio']
            joint = dict(log_ratio=None if x is None or y is None else x-y,status='unavailable_joint_factors')
            error = _joint_error(joint,errors)
            comparison[label] = dict(event_errors=errors,numerical_error=error,
                conditional_log_difference=joint['log_ratio'] if error['status']=='empirical_first_order_only' else None)
        results.append(comparison)
    return results


def summarize(phase_item):
    root = W.ROOT
    read = studies._reader(root)
    inputs,plan,prepared,stages = studies.incident_source_inputs(root,phase_item,read)
    n = inputs['original_draws_per_event']
    ids = inputs['selected_original_trigger_ids']
    groups = _group_rows(inputs,plan,prepared,stages,read)
    hypotheses = [dict(source=p,distance_from_crystal_center_mm=math.dist(p['source_mm'],inputs['crystal_center_mm']))
                  for p in inputs['source_points']]
    for label,stage in stages.items():
        _,decl = read(stage['declaration'])
        partition = None
        if stage['dependence']=='isolated_independent_photons':
            _,partition = read(decl['observation_partition'])
        for h,saved in zip(hypotheses,stage['sources'],strict=True):
            events = saved['events']
            W.require(saved['source']==h['source'] and [e['original_trigger_id'] for e in events]==ids
                      and saved['joint']==incident._joint(plan['configuration'],plan,events,partition),
                      'Never multiply overlapping or missing event factors or assume independence implicitly.')
            errors = [_paired_error(groups[label],h['source']['id'],e,n) for e in events]
            h[label] = dict(dependence=stage['dependence'],events=events,joint=saved['joint'],
                            paired_errors=errors,joint_error=_joint_error(saved['joint'],errors))
    radii = sorted({h['distance_from_crystal_center_mm'] for h in hypotheses})
    reasons = ['finite_source_grid_only','numerical_convergence_unresolved','no_calibrated_interval_model']
    if n<2:
        reasons.append('one_outer_draw_per_original_id')
    if any(h['period_sum']['joint']['log_ratio'] is None for h in hypotheses):
        reasons.append('unavailable_period_summed_joint')
    summary = dict(status='numerically_unresolved',original_ids=ids,original_draws_per_event=n,
                   tested_distances_mm=radii,ranked=False,source_position_mm=None,source_distance_mm=None,
                   uncertainty=None,uncertainty_status='unavailable',reasons=reasons,
                   joint_status_by_estimator={label:{h['source']['id']:h[label]['joint']['status']
                                              for h in hypotheses} for label in stages},
                   position_guidance=inputs['position_guidance'])
    return dict(kind=KIND,status=summary['status'],inputs=inputs,hypotheses=hypotheses,summary=summary,
                paired_source_contrasts=_contrasts(hypotheses),
                new_native=0,new_transport=0,new_adc=0,new_draws=0,new_selection=0,scope=SCOPE,
                source_sha256={Path(name).name:W.sha(name) for name in
                               (__file__,incident.__file__,incident.terminal.__file__,paired.__file__,studies.__file__)})


def run(phase_result,output):
    root = W.ROOT
    path,output = Path(phase_result).resolve(),Path(output).resolve()
    W.require(path.is_relative_to(root) and output.is_relative_to(root/'.local') and output.suffix=='.json',
              'Use the bound phase completion and a project-local JSON output.')
    item = shared.binding(root,path)
    if output.exists():
        result = W.read(output)
        W.require(result['kind']==KIND and result['inputs']['phase_result']==item,
                  'Preserve the existing result for its original phase input.')
        studies._incident_source_identity(root,None,result,studies._reader(root))
    else:
        result = summarize(item)
        shared.save(output,result)
    return dict(result=shared.binding(root,output),summary=result['summary'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase-result',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.phase_result,args.output),allow_nan=False))
