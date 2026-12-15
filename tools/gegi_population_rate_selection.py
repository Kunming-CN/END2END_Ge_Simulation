"""Apply an existing population rate law to a saved admitted-cell plus outside selection.

No new rate point, physical mark, ADC score or noise draw is generated.
The saved projected selection already includes the observed code cell once.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import gegi_population_activity_profile as full
import gegi_study_artifacts as studies
import scenario_workflow as W

KIND=studies.POPULATION_RATE_SELECTION
STATUS='numerically_unresolved_saved_rate_selection'
SHARED=tuple(k for k in full.INHERITED if k!='noise_draws_per_population')+('source_refinement','source_plan')
RATES=('activity_grid','activity_measure','baseline_grid_index','source_refinement_completion')
SELECTION=('observed_cell','observed_cell_admission','noise_draws_per_population','noise_proposal_kind','floor_mass')
NUMERATOR=('log_weighted_numerator','log_unknown_numerator_upper')
DENOMINATOR=('log_weighted_selection','log_unknown_selection_upper')
# The saved conditional expectation applies to a kernel depending on marks
# only through their native response. Pin the executed mean-only proposal.
MEAN_ONLY={
    'tools/gegi_population_joint_adc.py':'1c56620625bf480e299a7f3e6c9af1bfe15d2d80f23aed99eb7e217cd0b1c939',
    'tools/gegi_population_projected_noise.py':'376489519fb85792418d428d4088e96493b2fce6e74bf139fe1c9aebdafff69c',
    'tools/gegi_population_projected_noise_runner.py':'46fe1318bb5d5f84504b3f946a0d3cda42b4acc2f937a95d7b82fdc9ffee307e'}
SCOPE=('Original finite rate grid and empirical libraries. Each saved selection includes the exact admitted '
       'ADC cell once plus the original weighted outside contribution with its full draw denominator. '
       'The rate factor applies to both lanes before conditioning. The old selection and error remain in '
       'the bound rate profile. No accuracy, convergence, coverage or physical event assignments follow.')


def _points(value):
    return [dict(id=f['family_id'],source_mm=f['source_position_global_mm'])
            for f in value['source_families'] if f['family_kind']=='new_parent']


def inputs(root,config,binding,read):
    def sealed(item):
        W.require(type(item) is dict and set(item)=={'ref','sha256'} and item['sha256'],
                  'Use an exact saved file and digest for the declaration and each result.')
        return read(item)
    _,decl=sealed(binding)
    W.require(set(decl)=={'kind','rate_profile','stable_selection'} and decl['kind']==KIND+'_declaration',
              'Choose an existing rate profile and its saved stable projected selection.')
    p,profile=sealed(decl['rate_profile'])
    s,stable=sealed(decl['stable_selection'])
    W.require(profile['kind'] in (studies.POPULATION_ACTIVITY_PROFILE,studies.POPULATION_ZERO_MARGINAL)
              and stable['kind']==studies.PAIRED_LOG_MOMENTS,'Use the original rate profile and stable paired result.')
    if config is None:
        config=dict(source_model=studies.POPULATION_IMPORTANCE_MODEL,source_points=_points(profile),
                    original_trigger_ids=profile['selected_original_trigger_ids'],acquisition=dict(candidate_archive=profile['archive']))
    W.require(studies._identity(root,config,profile,p,read)=='bound' and studies._identity(root,config,stable,s,read)=='bound'
              and all(profile[k]==stable[k] for k in SHARED)
              and stable['observed_cell_admission']['observed_union_selected_at_all_original_anchors'] is True,
              'The observed cell, original populations, target, observation and absolute clock must coincide.')
    baseline=profile['points'][profile['baseline_grid_index']]
    W.require(baseline['is_baseline'] and baseline['numerator']==stable['numerator']
              and sum(point['is_baseline'] for point in profile['points'])==1
              and len(baseline['rows'])==len(stable['rows'])==stable['population_count'],
              'Retain the unique baseline, all original ADC numerators and the original population count.')
    zero=profile['kind']==studies.POPULATION_ZERO_MARGINAL
    if zero:
        proof=profile['zero_marginalization']['proof']['response_invariance']
        W.require(len(proof)==stable['population_count'] and all(stable['source_sha256'].get(k)==v for k,v in MEAN_ONLY.items()),
                  'This zero-mark proof requires the original mean-only projected noise implementation.')
    decisions=[]
    for i,(old,row) in enumerate(zip(baseline['rows'],stable['rows'],strict=True)):
        _,choice=sealed(row['new_selection'])
        W.require(choice['source_row']==old and all(row[k]==old[k] for k in (
                  'id','population_seed','sample','population_roster','response','mean','numerator','weight',
                  'response_specific_common_target_sha256','log_importance_weight',*NUMERATOR)),
                  'Keep the identical population order and all native, numerator and importance inputs.')
        if zero:
            operator=choice['proposal']
            W.require(proof[i]['population_id']==row['id'] and proof[i]['zero_response_branch_verified'] is True
                      and all(proof[i][k]==row[k] for k in ('population_roster','response','numerator','weight'))
                      and operator['mean']==row['mean'] and operator['common_target']==choice['common_target']
                      and operator['source_sha256'] and all(stable['source_sha256'].get(k)==v
                          for k,v in operator['source_sha256'].items())
                      and all(operator['source_sha256'].get(k)==v for k,v in MEAN_ONLY.items() if not k.endswith('_runner.py')),
                      'Retain the original zero-invariance receipt, response and conditional noise operator.')
        decisions.append(choice)
    return decl,profile,stable,decisions


def _census(original,source,decision,stable):
    W.require(original['id']==source['id']==decision['id'] and original['population_roster']==source['population_roster'],
              'Bind every original mark count to the same population.')
    return dict(original,selection_status=decision['status'],unknown_selection_factor=source['id'] in stable['selection']['unknown_population_ids'],
                selected_noise_draws=source['selected_draws'],unknown_noise_draws=source['unknown_draws'],
                evaluated_noise_draws=source['new_noise_draws_evaluated'],
                selection_record=source['new_selection'],noise_importance_ratio_changed=False)


def _point(old,stable,decisions):
    baseline=old.get('is_baseline',False)
    mixed='component_ids' in old
    n=stable['population_count']
    W.require(old['population_count']==n and old['numerator']['unknown_population_ids']==stable['numerator']['unknown_population_ids'],
              'All saved populations and unknown numerator contributions must survive positive rate changes.')
    rows=[]
    counts=[]
    for row,count,source,decision in zip(old['rows'],old['population_rows'],stable['rows'],decisions,strict=True):
        W.require(row['id']==count['id']==source['id'],'Retain the original population order at each rate point.')
        counts.append(count if mixed else _census(count,source,decision,stable))
        if baseline:
            rows.append(source)
            continue
        change=count['log_mixture_density_ratio' if mixed else 'log_radon_nikodym']
        W.require(math.isfinite(change),'A saved rate change requires a finite density ratio in log space.')
        updated=dict(id=row['id']) if mixed else dict(source,log_importance_weight=row['log_importance_weight'])
        for k in NUMERATOR:
            updated[k]=row[k]
        for k in DENOMINATOR:
            # The admitted-cell term and the outside estimate are already summed.
            updated[k]=None if source[k] is None else source[k]+change
            W.require(updated[k] is None or math.isfinite(updated[k]),'Preserve the full saved log factor without clipping.')
        rows.append(updated)
    unknown=stable['selection']['unknown_population_ids']
    concentration=dict(old['concentration'])
    if baseline:
        selection=stable['selection']
        diagnostic=stable['conditional_diagnostic']
        concentration.update(stable['concentration'])
    else:
        def terms(key):
            return [r[key] for r in rows if r[key] is not None]
        selection=full.integral._mean(terms(DENOMINATOR[0]),terms(DENOMINATOR[1]),n,unknown)
        diagnostic=full._ratio(old['numerator'],selection)
        concentration['selection']=full._concentration([r[DENOMINATOR[0]] for r in rows],n,unknown)
    return dict(old,rows=rows,population_rows=counts,selection=selection,conditional_diagnostic=diagnostic,
                status='numerically_unresolved_projected_rate_point',concentration=concentration,
                noise_draws_per_population=stable['noise_draws_per_population'],
                unknown_contributions_present=diagnostic['unknown_contributions_present'],
                baseline_values_reused_verbatim=baseline)


def _grid(saved,stable,decisions,baseline=None):
    points=[_point(p,stable,decisions) for p in saved['points']]
    grid=full._grid_covariance(points,baseline,saved_baseline_moment=stable['numerical_error'] if baseline is None else None)
    for point,moment in zip(points,grid['paired_moments'],strict=True):
        point['numerical_error']=stable['numerical_error'] if point.get('is_baseline') else moment
    return dict(points=points,grid_pair_covariance=grid)


def _header(declaration,decl,profile,stable):
    return dict(kind=KIND,status=STATUS,declaration=declaration,rate_profile=decl['rate_profile'],
                rate_profile_kind=profile['kind'],stable_selection=decl['stable_selection'],
                original_noise_draws_per_population=profile['noise_draws_per_population'],
                **{k:profile[k] for k in (*SHARED,*RATES)},**{k:stable[k] for k in SELECTION},
                new_population_draws=0,new_transport=0,new_native=0,new_noise=0,new_scores=0,
                new_anchor_admissions=0,old_normalizations_recomputed=0,scope=SCOPE)


def summarize(root,declaration):
    decl,profile,stable,decisions=inputs(root,None,declaration,studies._reader(root))
    result=_header(declaration,decl,profile,stable)
    result.update(_grid(profile,stable,decisions))
    if 'background_marginal' in profile:
        old=profile['background_marginal']
        base=result['points'][result['baseline_grid_index']]
        result['background_marginal']={**old,**_grid(old,stable,decisions,base)}
    result['source_sha256']={'tools/'+Path(p).name:W.sha(p) for p in (
        __file__,full.__file__,full.paired.__file__,full.integral.__file__,studies.__file__)}
    return result

def identity(root,config,value,read):
    decl,profile,stable,decisions=inputs(root,config,value['declaration'],read)
    header=_header(value['declaration'],decl,profile,stable)
    W.require(all(value[k]==v for k,v in header.items()) and 'paired_moments' in value['grid_pair_covariance'],
              'Preserve the projected selection, original rate law, complete population and noise denominators.')
    studies._rate_moment_identity(value,profile.get('background_marginal',{}).get('prior'))
    for key in (None,'background_marginal'):
        if key and key not in profile:
            continue
        grid=value[key] if key else value
        original=profile[key] if key else profile
        moments=grid['grid_pair_covariance']['paired_moments']
        W.require(len(grid['points'])==len(original['points']),'Retain the entire declared rate support.')
        for point,old,moment in zip(grid['points'],original['points'],moments,strict=True):
            baseline=old.get('is_baseline',False)
            W.require(all(point.get(k)==old.get(k) for k in (
                        'id','component_ids','source_activity_scales','source_activities_Bq','photon_rate_scales',
                        'photon_rates','associated_inventory','population_count','is_baseline','numerator','zero_marginal_operator'))
                      and point['noise_draws_per_population']==stable['noise_draws_per_population']
                      and point['selection']['unknown_population_ids']==stable['selection']['unknown_population_ids']
                      and point['status']=='numerically_unresolved_projected_rate_point'
                      and point['baseline_values_reused_verbatim'] is baseline
                      and point['numerical_error']==(stable['numerical_error'] if baseline else moment)
                      and point['unknown_contributions_present']==point['conditional_diagnostic']['unknown_contributions_present']
                          ==bool(moment['unknown_population_ids']),'Keep every rate, numerator and projected unknown.')
            if baseline:
                W.require(all(point[k]==stable[k] for k in ('rows','selection','conditional_diagnostic'))
                          and all(moment[k]==v for k,v in stable['numerical_error'].items()),
                          'The projected baseline and its stable error must be reused verbatim.')
            for row,prior,count,census,source,decision in zip(point['rows'],old['rows'],point['population_rows'],
                    old['population_rows'],stable['rows'],decisions,strict=True):
                W.require(row['id']==source['id']==prior['id']==count['id']
                          and count==(census if key else _census(census,source,decision,stable))
                          and all(row[k]==prior[k] for k in NUMERATOR)
                          and all((source[k] is None)==(row[k] is None) and
                                  (row[k] is None or math.isfinite(row[k])) for k in DENOMINATOR),
                          'Keep the saved rate factors and the support of both projected selection terms.')
                if not key:
                    W.require(row['log_importance_weight']==prior['log_importance_weight']
                              and all(row[k]==v for k,v in source.items() if k not in (*NUMERATOR,*DENOMINATOR,'log_importance_weight')),
                              'Each selection stream must belong to that same saved population.')
    return 'bound'


def run(root,declaration,output,*,study=None,title=None,parent=None):
    root=Path(root).resolve()
    output=Path(output).resolve()
    W.require(output.is_relative_to(root/'.local') and output.suffix=='.json','Use a new local rate-selection result.')
    if output.exists():
        result=W.read(output)
        W.require(result['kind']==KIND and result['declaration']==declaration,'Preserve the existing rate-selection study.')
        identity(root,None,result,studies._reader(root))
    else:
        result=summarize(root,declaration)
        W.write(output,result,fresh=True)
    binding=dict(ref=output.relative_to(root).as_posix(),sha256=W.sha(output))
    if study is not None:
        target=Path(study).resolve()
        W.require(target.is_relative_to(root/'.local') and target.suffix=='.json' and target!=output,
                  'Use a separate study manifest.')
        manifest=dict(kind=studies.KIND,title=title or 'Joint rates with the saved projected selection',
            acquisition=dict(candidate_archive=result['archive'],selected_original_trigger_ids=result['selected_original_trigger_ids']),
            source_model=studies.POPULATION_IMPORTANCE_MODEL,source_points=_points(result),stages=[],
            artifacts=[dict(key='projected-rates',role='population_rate_selection',kind=KIND,
                            title='Rates with admitted-cell and outside noise selection',**binding)])
        if parent is not None:
            manifest['derived_from']=parent
        if target.exists():
            W.require(W.read(target)==manifest,'Use a distinct study manifest for another result.')
        else:
            W.write(target,manifest,fresh=True)
    return binding


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--study',type=Path)
    args=parser.parse_args()
    path=args.declaration.resolve()
    W.require(path.is_relative_to(W.ROOT),'Keep the declaration inside this project.')
    binding=dict(ref=path.relative_to(W.ROOT).as_posix(),sha256=W.sha(path))
    print(json.dumps(run(W.ROOT,binding,args.output,study=args.study),allow_nan=False))
