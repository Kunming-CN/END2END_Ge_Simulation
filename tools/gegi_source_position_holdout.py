"""Score a sealed, ordered roster of held-out acquisitions after reconstruction."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

import gegi_study_artifacts as studies
import scenario_workflow as W

KIND=studies.SOURCE_HOLDOUT
COVERAGE=(('position','position_set'),('distance','distance_set_mm'),('distance_interval','distance_interval_mm'))
SCOPE=('One original acquisition per independent case under the declared holdout protocol. '
       'Replays, conditional noise and the two numerical runs add no independent cases. '
       'Errors use available estimates. Coverage bounds retain missing outcomes. '
       'Truth is the configured common position or the explicitly designated family in a joint model. '
       'No trigger is assigned to a parent. '
       'Discrete set containment does not establish continuous or experimental calibration.')


def _decision(estimate):
    comparison=estimate['summary'].get('position_comparison')
    if comparison is None:
        comparison=studies.position_comparison(estimate['positions'],estimate['checks']['contrasts'])
    return comparison['reference_id'] if comparison['status']=='separated' else None


def _radial_decision(estimate):
    """Pool directions first. Use paired log contrasts without assuming independent directions."""
    integration=estimate['summary']['uncertainty'].get('numerical_integration',{})
    comparison=integration.get('distance_comparison')
    if comparison:
        if comparison['status']=='separated':
            return comparison['reference_mm'],None
        return None,comparison['status']
    # Older results have paired position contrasts but no radial influence rows.
    rows=estimate['positions']
    radii=estimate['summary']['distance_distribution']
    if len(radii)==1:
        return None,'fixed'
    if any('independent_log_probability' not in r for r in rows):
        return None,'unavailable'
    pairs={frozenset(c['source_ids']):c for c in estimate['checks']['contrasts']}
    winner=None
    for field,error in (('log_probability','primary_mcse'),('independent_log_probability','check_mcse')):
        logs={r['id']:r[field] for r in rows}
        shells={}
        for group in radii:
            high=max(logs[k] for k in group['ids'])
            weights={k:math.exp(logs[k]-high) for k in group['ids']}
            total=math.fsum(weights.values())
            shells[group['distance_mm']]=(high+math.log(total),{k:w/total for k,w in weights.items()})
        best=max(shells,key=lambda d:shells[d][0])
        if winner is not None and winner!=best:
            return None,'undecided'
        winner=best
        top,left=shells[best]
        for radius,(other,right) in shells.items():
            if radius==best:
                continue
            # d log(P_A/P_B) is the weighted sum of all cross-shell
            # d log(p_i/p_j). The triangle inequality bounds its standard error.
            bound=math.fsum(a*b*pairs[frozenset((i,j))][error]
                            for i,a in left.items() for j,b in right.items())
            if top-other<=2.*bound:
                return None,'undecided'
    return winner,None


def _containment(row,name,truth,region):
    """Track membership changes without turning a second integration into a case."""
    covered=(truth in region['values'] if 'values' in region else region['lower_mm']<=truth<=region['upper_mm'])
    row[name+'_covered']=covered
    row['returned_mass'][name]=region['mass']
    other=region.get('independent_integration')
    if other and other['status']=='same_observation_independent_integration':
        row['second_containment'][name]=((covered and truth not in other['removed']) or truth in other['added'])


def _truth_scores(estimate,true_id):
    """Change in log score at sealed truth, relative to the same conditional prior."""
    summary=estimate['summary']
    comparison=summary['uncertainty'].get('numerical_integration',{}).get('distance_comparison')
    if not comparison:
        return None
    position=next(r for r in estimate['positions'] if r['id']==true_id)
    radii=summary['distance_distribution']
    i=next(i for i,r in enumerate(radii) if true_id in r['ids'])
    radius=radii[i]
    a,b=comparison['primary'][i],comparison['independent_check'][i]
    lib=summary.get('forward_library_error')
    library=lib['distance_errors'][i] if lib and lib.get('distance_errors') else None
    def member(row):
        return next(r for r in row['positions'] if r['id']==true_id)
    x,y=member(a),member(b)
    z=member(library) if library else None

    def score(prior,primary,second,errors,field='log_probability_error'):
        u,v,w=errors
        out=dict(log_prior=prior,primary_gain=primary-prior,second_gain=second-prior,
                 primary_error=u[field],second_error=v[field])
        if lib:
            out['library_error']=w[field] if w else dict(status=lib['status'],reason=lib['reason'])
        return out

    base=math.log(position['prior_mass'])
    radial=math.log(radius['prior_mass'])
    return dict(position=score(base,position['log_probability'],position['independent_log_probability'],(x,y,z)),
                distance=score(radial,a['log_probability'],b['log_probability'],(a,b,library)) if len(radii)>1 else None,
                within_radius=score(base-radial,x['within_radius_log_probability'],y['within_radius_log_probability'],
                                    (x,y,z),'within_radius_error') if len(radius['ids'])>1 else None)


def _score_summary(rows):
    """The second integration uses the same cases. Do not pool their numerical errors."""
    summary={}
    names=['position','distance','within_radius']
    if rows and 'position_activity_covered' in rows[0]:
        names.extend(('activity_marginal','activity_at_position','activity_joint_position'))
        if 'distance_activity_covered' in rows[0]:
            names.append('activity_joint_distance')
    for name in names:
        available=[r['truth_log_scores'] for r in rows if name in (r.get('truth_log_scores') or {})]
        entries=[s[name] for s in available if s[name] is not None]
        n=len(entries)
        summary[name]=dict(denominator=len(rows),available=n,fixed=len(available)-n,unavailable=len(rows)-len(available),
                           mean_gain=math.fsum(s['primary_gain'] for s in entries)/n if n else None,
                           mean_second_gain=math.fsum(s['second_gain'] for s in entries)/n if n else None,
                           both_increased=sum(min(s['primary_gain'],s['second_gain'])>0 for s in entries),
                           both_decreased=sum(max(s['primary_gain'],s['second_gain'])<0 for s in entries))
        if name.startswith('activity_'):
            summary[name]['numerically_unresolved']=sum(name in r.get('unresolved_activity_scores',[]) for r in rows)
    return summary


def _displacement_error(delta,errors,pairs):
    """Project on the observed displacement, retaining coordinate cross terms."""
    from gegi_incident_finite_source import _mean_error,paired
    length=math.hypot(*delta)
    result=dict(displacement_mm=length,standard_error_mm=None,ln_standard_error_mm=None,
                correlation_with_distance_error=None)
    if not length:
        return dict(result,status='undefined_direction_at_zero_displacement')
    unit={k:(1 if d>0 else -1,math.log(abs(d))-math.log(length))
          for k,d in zip(('x','y','z'),delta,strict=True) if d}
    terms=[]
    cross=[]
    for k,(_,log_u) in unit.items():
        e=errors[k]
        if e['status']=='constant_on_declared_support':
            continue
        if e['ln_mcse_mm'] is None:
            return dict(result,status=e['status'])
        terms.append((1,2.*(log_u+e['ln_mcse_mm'])))
    for pair in pairs:
        i,j=pair['axes']
        if i not in unit or not pair['sign']:
            continue
        a,z=unit[i]
        sign=a*pair['sign']
        v=z+pair['ln_abs_covariance_mm2']
        if j=='distance':
            cross.append((sign,v))
        elif j in unit:
            b,w=unit[j]
            terms.append((sign*b,math.fsum((math.log(2.),v,w))))
    sign,variance=paired._signed_sum(terms)
    if sign<=0:
        return dict(result,status='unresolved_projected_variance')
    status,se,logse=_mean_error(False,variance)
    result.update(status=status,standard_error_mm=se,ln_standard_error_mm=logse)
    distance=errors['distance']['ln_mcse_mm']
    if distance is not None:
        sign,z=paired._signed_sum(cross)
        if not sign:
            result['correlation_with_distance_error']=0.
        else:
            log_corr=math.fsum((z,-distance,-logse))
            if log_corr<=0.:
                result['correlation_with_distance_error']=sign*math.exp(log_corr) or None
    return result


def _displacement_errors(row,summary):
    first=summary['uncertainty'].get('numerical_integration',{})
    if not first.get('mean_covariance'):
        return
    delta=row['position_error_mm']
    result=dict(primary=_displacement_error(delta,first['coordinates'],first['mean_covariance']))
    other=first['mean_comparison']
    if other.get('mean_covariance'):
        errors={k:r['independent_error'] for k,r in other['coordinates'].items()}
        result['independent_check']=_displacement_error(row['second_position_error_mm'],errors,other['mean_covariance'])
    library=summary.get('forward_library_error')
    if library:
        result['forward_library']=(_displacement_error(delta,library['coordinates'],library['mean_covariance'])
                                   if library.get('mean_covariance') else dict(status=library.get('reason','unavailable')))
    row['displacement_errors']=result


def _interval_baseline(roster):
    """Freeze a distance interval from the original conditional prior, pooling equal radii."""
    from gegi_incident_finite_source import _distance_interval
    prior=roster['conditioned_prior']
    points=[dict(id=p['id'],probability=p['mass'],distance_mm=math.dist(p['source_mm'],roster['crystal_center_mm']))
            for p in prior['points']]
    support=studies.distance_distribution(points)
    return dict(_distance_interval(support,prior['credible_mass']),credible_mass=prior['credible_mass'],
                distinct_radii=len(support))


def _interval_outcome(truth,interval,radii,baseline):
    """Use the issued endpoints. A boundary atom lies inside the closed interval."""
    level=baseline['credible_mass']
    def assess(lo,hi):
        side='nearer' if truth<lo else 'farther' if truth>hi else 'inside'
        gap=max(lo-truth,truth-hi,0.)
        width=hi-lo
        score=width+2.*gap/(1.-level) if level<1. and baseline['distinct_radii']>1 else None
        return dict(lower_mm=lo,upper_mm=hi,side=side,miss_mm=gap,width_mm=width,score_mm=score)
    primary=assess(interval['lower_mm'],interval['upper_mm'])
    prior=assess(baseline['lower_mm'],baseline['upper_mm'])
    second=None
    comparison=interval.get('independent_integration')
    if comparison and comparison['status']=='same_observation_independent_integration':
        # The sealed result records membership changes on the same distinct radii.
        included={r['distance_mm'] for r in radii if interval['lower_mm']<=r['distance_mm']<=interval['upper_mm']}
        included.difference_update(comparison['removed'])
        included.update(comparison['added'])
        second=assess(min(included),max(included))
    return dict(primary=primary,second=second,prior_score_mm=prior['score_mm'],
                nearer_mass=interval['lower_tail_mass'],farther_mass=interval['upper_tail_mass'])


def _interval_metrics(rows):
    records=[r['distance_interval'] for r in rows if r.get('distance_interval')]
    paired=[r for r in records if r['second'] is not None]
    def mean(values):
        values=list(values)
        return math.fsum(values)/len(values) if values else None
    out=dict(denominator=len(rows),returned=len(records),unavailable=len(rows)-len(records),matched=len(paired))
    for side in ('nearer','farther'):
        gaps=[r['primary']['miss_mm'] for r in records if r['primary']['side']==side]
        out[side]=dict(count=len(gaps),mean_miss_mm=mean(gaps),
                       mean_tail_mass=mean(r[side+'_mass'] for r in records),
                       second_count=sum(r['second']['side']==side for r in paired))
    for end in ('lower_mm','upper_mm'):
        out['mean_absolute_change_'+end]=mean(abs(r['second'][end]-r['primary'][end]) for r in paired)
    scores=[r for r in records if r['primary']['score_mm'] is not None]
    matched=[r for r in scores if r['second'] is not None]
    out['scores']=dict(available=len(scores),prior_mm=mean(r['prior_score_mm'] for r in scores),
                       primary_mm=mean(r['primary']['score_mm'] for r in scores),
                       improvement_mm=mean(r['prior_score_mm']-r['primary']['score_mm'] for r in scores),
                       matched=len(matched),matched_primary_mm=mean(r['primary']['score_mm'] for r in matched),
                       matched_second_mm=mean(r['second']['score_mm'] for r in matched))
    return out


def _reported_spread(uncertainty):
    """Keep physical position and distance spread apart from integration noise."""
    result={}
    for lane,record in uncertainty.get('position_spread',{}).items():
        if record:
            result[lane]=dict(position=record['within_distance_mm2']+record['between_centres_mm2'],
                              distance=record['distance_variance_mm2'])
    if not result and 'position_covariance_mm2' in uncertainty:
        covariance=uncertainty['position_covariance_mm2']
        result['primary']=dict(position=math.fsum(covariance[i][i] for i in range(3)),
                               distance=uncertainty['distance_sd_mm']**2)
    return result


def _spread_comparison(rows):
    """Compare squared errors and posterior variances on exactly the same original cases."""
    scored=[r for r in rows if r.get('posterior_variance_mm2')]
    matched=[r for r in scored if 'independent_check' in r['posterior_variance_mm2'] and 'second_position_error_mm' in r]
    def scores(items,lane,prefix):
        n=len(items)
        result=dict(available=n)
        for axis in ('position','distance'):
            if not n:
                continue
            errors=[r[prefix+axis+'_error_mm'] for r in items]
            squares=[math.fsum(x*x for x in e) if axis=='position' else e*e for e in errors]
            variances=[r['posterior_variance_mm2'][lane][axis] for r in items]
            result[axis]=dict(error_rms_mm=math.sqrt(math.fsum(squares)/n),
                              spread_rms_mm=math.sqrt(math.fsum(variances)/n),
                              excess_mm2=math.fsum([*squares,*(-v for v in variances)])/n)
        return result
    return dict(denominator=len(rows),primary=scores(scored,'primary',''),
                matched_primary=scores(matched,'primary',''),matched_second=scores(matched,'independent_check','second_'))


def _score(item,estimate,roster,baseline):
    truth=item['truth_position_mm']
    points=roster['conditioned_prior']['points']
    true_id=next((p['id'] for p in points if p['source_mm']==truth),None)
    result=dict(input=item,estimate_status=estimate['status'] if estimate else 'missing',
                truth_source_id=true_id,truth_distance_mm=None,position_error_mm=None,
                distance_error_mm=None,position_covered=None,distance_covered=None,distance_interval_covered=None,
                returned_mass={},second_containment={},distance_interval_width_mm=None,
                choice=None,choice_status='unavailable',radius_choice_mm=None,radius_status='unavailable',reasons=[])
    if item.get('forward_library_seed_overlap'):
        result['reasons'].append('forward_library_independence_unresolved')
    if truth is None:
        result['reasons'].append(item['truth_status'])
    else:
        result['truth_distance_mm']=math.dist(truth,roster['crystal_center_mm'])
        if true_id is None:
            result['reasons'].append('truth_outside_declared_support')
    if estimate is None:
        result['reasons'].append(item['unavailable_reason'])
    elif estimate['status'] not in ('conditional_finite_source_only','conditional_joint_population_position_only'):
        result['reasons'].extend(estimate['summary']['reasons'])
    if result['reasons']:
        return result
    summary=estimate['summary']
    uncertainty=summary['uncertainty']
    means=uncertainty.get('numerical_integration',{}).get('mean_comparison',{}).get('coordinates')
    if means:
        result['second_position_error_mm']=[means[k]['independent_mm']-t for k,t in zip(('x','y','z'),truth,strict=True)]
        result['second_distance_error_mm']=means['distance']['independent_mm']-result['truth_distance_mm']
    result['posterior_variance_mm2']=_reported_spread(uncertainty)
    result['truth_log_scores']=_truth_scores(estimate,true_id)
    for name,key in COVERAGE:
        if key in uncertainty:
            _containment(result,name,true_id if name=='position' else result['truth_distance_mm'],uncertainty[key])
    interval=uncertainty.get('distance_interval_mm')
    if interval is not None:
        result['distance_interval']=_interval_outcome(result['truth_distance_mm'],interval,summary['distance_distribution'],baseline)
        result['distance_interval_width_mm']=result['distance_interval']['primary']['width_mm']
    choice=_decision(estimate)
    radius,status=_radial_decision(estimate)
    result['radius_method']=('fixed' if status=='fixed' else 'unavailable' if status=='unavailable' else
                             'paired_projection' if uncertainty.get('numerical_integration',{}).get('distance_comparison')
                             else 'legacy_triangle_bound')
    result['radius_choice_mm']=radius
    result['radius_status']=status or ('correct' if radius==result['truth_distance_mm'] else 'wrong')
    result.update(position_error_mm=[x-y for x,y in zip(summary['source_position_mm'],truth,strict=True)],
                  distance_error_mm=summary['source_distance_mm']-result['truth_distance_mm'],
                  choice=choice,choice_status='undecided' if choice is None else 'correct' if true_id==choice else 'wrong')
    _displacement_errors(result,summary)
    return result


def _activity_score(row,estimate,target,support):
    """Compare the designated parent's activity only after position scoring."""
    sources=[s for s in row['input']['sources'] if s['id']==target['source_id'] and s['activity_Bq']>0
             and s['position_global_mm']==row['input']['truth_position_mm']]
    truth=sources[0]['activity_Bq'] if len(sources)==1 else None
    result=dict(truth_Bq=truth,mean_Bq=None,error_Bq=None,status='unavailable_position')
    if truth is None:
        return dict(result,status='no_unique_active_parent')
    if row['position_error_mm'] is None:
        return result
    family=target['family_id']
    if truth not in support:
        return dict(result,status='activity_outside_declared_support')
    if len(support)<2:
        return dict(result,status='fixed_parent_activity')
    strength=estimate['summary']['joint_strength']
    if strength['status']!='conditional_discrete_position_and_rates_only':
        return dict(result,status=strength['reason'])
    source=next(s for s in strength['sources'] if s['source_id']==family and s['unit']=='activity_Bq')
    region=source.get('credible_set')
    if region:
        _containment(row,'activity',truth,region)
    mean=source['mean']
    if source.get('independent_mean') is not None:
        result['second_error_Bq']=source['independent_mean']-truth
    return dict(result,status='available',mean_Bq=mean,error_Bq=mean-truth)


def _share_score(row,estimate,target,components):
    """Score a parent's isotope share only on the joint nuclear-rate support."""
    parents=[s for s in row['input']['sources'] if s['activity_Bq']>0]
    shares=studies.parent_activity_fractions((s['id'],s['activity_Bq']) for s in parents)
    key=target['source_id']
    truth=shares.get(key) if shares else None
    result=dict(truth=truth,mean=None,error=None,status='unavailable_position')
    if row['position_error_mm'] is None:
        return result
    strength=estimate['summary']['joint_strength']
    if strength['reason']:
        return dict(result,status=strength['reason'])
    if not strength.get('isotope_shares'):
        return dict(result,status=strength.get('share_status','missing_share_estimate'))
    owners={fid:s['source_id'] for s in strength['isotope_shares'] for fid in s['family_ids']}
    actual=sorted((s['id'],s['activity_Bq']) for s in parents)
    if truth is None or not any(actual==sorted((owners[a['source_id']],a['activity_Bq'])
                               for a in c['source_activities_Bq'] if a['activity_Bq']>0) for c in components):
        return dict(result,status='outside_joint_nuclear_support')
    source=next(s for s in strength['isotope_shares'] if s['source_id']==key)
    region=source['credible_set']
    if region is None:
        return dict(result,status='fixed_isotope_share')
    _containment(row,'share',truth,region)
    if source.get('independent_mean') is not None:
        result['second_error']=source['independent_mean']-truth
    return dict(result,status='available',mean=source['mean'],error=source['mean']-truth)


def _match_activities(sources,keys,vectors):
    """Match a multiset of configured nuclei without assigning individual decays."""
    actual=Counter(((s['id'],tuple(s['position_global_mm'])),s['activity_Bq']) for s in sources if s['activity_Bq']>0)
    if not {key for key,_ in actual}<=set(keys):
        return None,'outside_joint_source_configuration'
    for v in vectors:
        if Counter((k,a) for k,a in zip(keys,v,strict=True) if a>0)!=actual:
            continue
        # Even a single matching grid entry cannot break a physical tie.
        rates={}
        for key,activity in zip(keys,v,strict=True):
            if rates.setdefault(key,activity)!=activity:
                return None,'ambiguous_family_vector'
        return list(v),'available'
    return None,'outside_joint_nuclear_support'


def _position_rate_error(row,source,actual):
    """Pair marginal errors for the same acquisition and integration."""
    moments=source.get('spatial_covariance')
    if not moments or row.get('position_error_mm') is None:
        return
    entry=dict(source_id=source['source_id'],unit=source['unit'],aggregate=source.get('aggregate',False))
    for name,prefix,field in (('primary','','mean'),('independent_check','second_','independent_mean')):
        if source.get(field) is None or row.get(prefix+'position_error_mm') is None:
            continue
        displacement=[*row[prefix+'position_error_mm'],row[prefix+'distance_error_mm']]
        error=source[field]-actual
        entry[name]={axis:dict(error_product=delta*error,covariance=moments[axis][name]['covariance'])
                     for axis,delta in zip(('x','y','z','distance'),displacement,strict=True)
                     if name in moments[axis] and moments[axis]['numerical_integration']['status']!='constant_on_declared_support'}
    row.setdefault('position_rate_errors',[]).append(entry)


def _position_rate_errors(row,strength,model,truth):
    rates=dict(zip(model['family_ids'],truth,strict=True))
    shares=studies.parent_activity_fractions(zip(model['isotope_ids'],truth,strict=True))
    for source in strength['sources']+strength.get('isotope_shares',[]):
        if source['unit']=='emitted_photons_per_second':
            continue
        key=source['source_id']
        actual=rates[key] if source['unit']=='activity_Bq' else shares.get(key,0.)
        _position_rate_error(row,source,actual)


def _position_rate_summary(rows):
    grouped={}
    for row in rows:
        for record in row.get('position_rate_errors',[]):
            key=(record['source_id'],record['unit'],record['aggregate'])
            grouped.setdefault(key,[]).append(record)
    def average(records,lane):
        result={}
        if records:
            for axis in records[0][lane]:
                values=[r[lane][axis] for r in records]
                result[axis]={field:math.fsum(v[field] for v in values)/len(values)
                              for field in ('error_product','covariance')}
        return result
    result=[]
    for (key,unit,aggregate),records in grouped.items():
        matched=[r for r in records if r.get('independent_check')]
        result.append(dict(source_id=key,unit=unit,aggregate=aggregate,available=len(records),denominator=len(rows),matched=len(matched),
                           primary=average(records,'primary'),matched_primary=average(matched,'primary'),
                           matched_second=average(matched,'independent_check')))
    return result


def _activity_conditioned_errors(row,spread,truth):
    """Score a sealed conditional centre only for an unambiguous complete vector."""
    state=next(v for v in spread['conditional'] if v['value']==truth)
    comparison={}
    for lane,prefix in (('primary',''),('independent_check','second_')):
        if lane not in state or prefix+'position_error_mm' not in row:
            continue
        centre=state[lane]
        spatial=math.dist(centre['source_position_mm'],row['input']['truth_position_mm'])
        radial=centre['source_distance_mm']-row['truth_distance_mm']
        comparison[lane]={}
        for axis,error in (('position',spatial),('distance',radial)):
            marginal=row[prefix+axis+'_error_mm']
            if axis=='position':
                marginal=math.hypot(*marginal)
            comparison[lane][axis]=dict(marginal_mm2=marginal*marginal,conditional_mm2=error*error,
                                        conditional_variance_mm2=centre[axis+'_variance_mm2'])
    row['given_true_activity']=comparison


def _activity_conditioned_summary(rows):
    def summarize(items,lane):
        result=dict(available=len(items))
        if items:
            for axis in ('position','distance'):
                errors=[row['given_true_activity'][lane][axis] for row in items]
                result[axis]={key:math.fsum(r[key] for r in errors)/len(errors) for key in errors[0]}
        return result
    first=[r for r in rows if 'primary' in r.get('given_true_activity',{})]
    paired=[r for r in first if 'independent_check' in r['given_true_activity']]
    return dict(denominator=len(rows),primary=summarize(first,'primary'),
                matched_primary=summarize(paired,'primary'),matched_second=summarize(paired,'independent_check'))


def _joint_activity_score(row,estimate):
    """Identify the full vector by isotope and configured position after sealing."""
    if row['position_error_mm'] is None:
        return 'unavailable_position'
    strength=estimate['summary']['joint_strength']
    model=strength.get('joint_parent_activities_Bq')
    if not model or len(model['distribution'])==1:
        return strength['reason'] or 'no_variable_joint_activity_set'
    point=next(h for h in estimate['hypotheses'] if h['source']['id']==row['truth_source_id'])
    by_id={s['id']:(s['source_id'],tuple(s['source_mm'])) for s in point['primary']['physical_sources']
           if s['unit']=='activity_Bq'}
    keys=[by_id[k] for k in model['family_ids']]
    truth,status=_match_activities(row['input']['sources'],keys,(r['value'] for r in model['distribution']))
    if truth is None:
        return status
    row['joint_truth_Bq']=truth
    _position_rate_errors(row,strength,model,truth)
    if model.get('spatial_spread'):
        _activity_conditioned_errors(row,model['spatial_spread'],truth)
    choices=strength.get('rate_choices')
    if choices:
        # Use exactly the stored marginal decision. Truth identifies the
        # activity vector after pooling backgrounds, never a photon setting.
        decision=choices.get('parent_activities') or choices['complete_rates']
        vectors={tuple(r['component_ids']):r['value'] for r in model['distribution']}
        def activities(i):
            return list(vectors[tuple(decision['vectors'][i]['component_ids'])])
        if decision['competing_indices']:
            row['parent_choice_status']='undecided'
            row['competing_activities_Bq']=[activities(i) for i in
                                            [decision['reference_index'],*decision['competing_indices']]]
        else:
            chosen=activities(decision['reference_index'])
            row['chosen_activities_Bq']=chosen
            row['parent_choice_status']='correct' if truth==chosen else 'wrong'
    if model.get('updates_by_position') and row.get('truth_log_scores'):
        at=next(v for v in model['updates_by_position'] if v['position_id']==row['truth_source_id'])
        def store(name,vector,qualified):
            if not qualified:
                row.setdefault('unresolved_activity_scores',[]).append(name)
                return
            observed=vector['readout']
            score=dict(log_prior=vector['selected_log_probability'],second_log_prior=vector['independent_selected_log_probability'],
                       primary_gain=observed['log_change'],second_gain=observed['independent_log_change'],
                       primary_error=observed['numerical_integration'],second_error=observed['independent_error'])
            if 'forward_library_error' in observed:
                score['library_error']=observed['forward_library_error']
            row['truth_log_scores'][name]=score
        for name,site in (('activity_marginal',model.get('position_marginal_update')),('activity_at_position',at)):
            if not site:
                continue
            vector=next(v for v in site['vectors'] if list(v['value'])==truth)
            store(name,vector,site['qualified'])
            for field,axis,coordinate in (('position_set','position','truth_source_id'),
                                          ('distance_set_mm','distance','truth_distance_mm')):
                if field in vector:
                    cell=next(c for c in vector[field] if c['coordinate']==row[coordinate])
                    valid=all(c['readout']['qualified'] for v in site['vectors'] for c in v[field])
                    store('activity_joint_'+axis,cell,valid)
    if model['credible_set']:
        _containment(row,'joint_activity',truth,model['credible_set'])
    for label,field,key in (('position_activity','position_set','truth_source_id'),
                            ('distance_activity','distance_set_mm','truth_distance_mm')):
        if model.get(field):
            _containment(row,label,[row[key],*truth],model[field])
            choice=model[field].get('choice')
            if choice:
                ref=choice['reference_index']
                if choice['competing_indices']:
                    row[label+'_choice']='undecided'
                    row[label+'_alternatives']=[choice['vectors'][i]['value']
                                               for i in [ref,*choice['competing_indices']]]
                else:
                    coordinate,*activities=choice['vectors'][ref]['value']
                    row[label+'_estimate']=[coordinate,*activities]
                    row[label+'_choice']={ (True,True):'correct',(True,False):'wrong_activities',
                                           (False,True):'wrong_coordinate',(False,False):'both_wrong'
                                         }[coordinate==row[key],activities==truth]
    return 'available'


def _coverage(rows,name,confidence,comparisons):
    field=name+'_covered'
    n=len(rows)
    hits=sum(r[field] is True for r in rows)
    misses=sum(r[field] is False for r in rows)
    missing=n-hits-misses
    issued=[r['returned_mass'][name] for r in rows if r[field] is not None]
    observed=hits/len(issued) if issued else None
    expected=math.fsum(issued)/len(issued) if issued else None
    success=hits/n if n else None
    pairs=Counter((r[field],r['second_containment'][name]) for r in rows if name in r['second_containment'])
    paired=sum(pairs.values())
    bounds=None
    if n and confidence is not None:
        # Hoeffding for independent Bernoulli indicators with potentially
        # different means. The union bound does not assume independent
        # endpoints, or independent pooled and position-specific counts.
        radius=math.sqrt((math.log(2.*comparisons)-math.log1p(-confidence))/(2.*n))
        bounds=[max(0.,success-radius),min(1.,success+radius)]
    return dict(denominator=n,hits=hits,misses=misses,unavailable=missing,
                integration_comparison=dict(paired=paired,unavailable=n-paired,
                    both_cover=pairs[True,True],both_miss=pairs[False,False],
                    only_primary=pairs[True,False],only_second=pairs[False,True]),
                completion_bounds=[hits/n,(hits+missing)/n] if n else None,
                conditional_on_available=observed,mean_mass_on_available=expected,
                available_containment_minus_mass=observed-expected if issued else None,
                returned_and_covered_fraction=success,simultaneous_returned_and_covered_bounds=bounds)


def _metrics(rows,confidence,comparisons,targets):
    good=[r for r in rows if r['position_error_mm'] is not None]
    n=len(good)
    out=dict(denominator=len(rows),available=n,unavailable=len(rows)-n,
             truth_log_scores=_score_summary(rows),distance_intervals=_interval_metrics(rows),
             reported_spread=_spread_comparison(rows),
             choice_counts={key:sum(r['choice_status']==key for r in rows)
                            for key in ('correct','wrong','undecided','unavailable')},
             radius_counts={key:sum(r['radius_status']==key for r in rows)
                            for key in ('correct','wrong','undecided','fixed','unavailable')},
             radius_methods=dict(Counter(r.get('radius_method','unavailable') for r in rows)),
             unavailable_reasons=dict(Counter(reason for r in rows for reason in r['reasons'])),
             **{name+'_coverage':_coverage(rows,name,confidence,comparisons) for name,_ in COVERAGE},
             available_position_bias_mm=None,available_position_rmse_mm=None,
             available_distance_bias_mm=None,available_distance_rmse_mm=None)
    widths=[r['distance_interval_width_mm'] for r in good if r['distance_interval_width_mm'] is not None]
    out['available_mean_interval_width_mm']=math.fsum(widths)/len(widths) if widths else None
    if rows and 'joint_activity_status' in rows[0]:
        for name in ('joint_activity','position_activity','distance_activity'):
            if name+'_covered' in rows[0]:
                out[name+'_coverage']=_coverage(rows,name,confidence if name in targets else None,comparisons)
                if name!='joint_activity':
                    out[name+'_choices']=dict(Counter(r.get(name+'_choice','unavailable') for r in rows))
        out['joint_activity_status_counts']=dict(Counter(r['joint_activity_status'] for r in rows))
        out['parent_choice_counts']={key:sum(r['parent_choice_status']==key for r in rows)
                                     for key in ('correct','wrong','undecided','unavailable')}
    for field,suffix in (('activity','_Bq'),('share','')):
        if not rows or field not in rows[0]:
            continue
        errors=[r[field]['error'+suffix] for r in rows if r[field]['error'+suffix] is not None]
        count=len(errors)
        stats=dict(denominator=len(rows),available=count,status_counts=dict(Counter(r[field]['status'] for r in rows)),
                   coverage=_coverage(rows,field,None,comparisons))
        stats['bias'+suffix]=math.fsum(errors)/count if count else None
        stats['rmse'+suffix]=math.hypot(*errors)/math.sqrt(count) if count else None
        paired=[(r[field]['error'+suffix],r[field]['second_error'+suffix]) for r in rows
                if r[field].get('second_error'+suffix) is not None]
        if paired:
            def rms(pairs):
                return math.hypot(*pairs)/math.sqrt(len(paired))
            stats['matched_means']=dict(available=len(paired),denominator=len(rows),
                primary_rmse=rms(x for x,y in paired),second_rmse=rms(y for x,y in paired),
                change_rms=rms(y-x for x,y in paired))
        out[field]=stats
    if n:
        errors=[r['position_error_mm'] for r in good]
        radial=[r['distance_error_mm'] for r in good]
        out.update(available_position_bias_mm=[math.fsum(v)/n for v in zip(*errors,strict=True)],
                   available_position_rmse_mm=math.sqrt(math.fsum(x*x for v in errors for x in v)/n),
                   available_distance_bias_mm=math.fsum(radial)/n,
                   available_distance_rmse_mm=math.sqrt(math.fsum(x*x for x in radial)/n))
    paired=[r for r in good if 'second_position_error_mm' in r]
    if paired:
        def rms(terms):
            return math.sqrt(math.fsum(t*t for t in terms)/len(paired))
        matched=dict(denominator=len(rows),available=len(paired))
        for axis in ('position','distance'):
            field=axis+'_error_mm'
            first=[r[field] for r in paired]
            second=[r['second_'+field] for r in paired]
            if axis=='position':
                delta=rms(math.dist(a,b) for a,b in zip(first,second,strict=True))
                first,second=([math.hypot(*v) for v in group] for group in (first,second))
            else:
                delta=rms(a-b for a,b in zip(first,second,strict=True))
            matched[axis]=dict(primary_rmse_mm=rms(first),second_rmse_mm=rms(second),change_rms_mm=delta)
        out['matched_means']=matched
    return out


def _confusion(points,originals):
    """A source choice is distinct from identifying the correct radial shell."""
    rows=[]
    for truth in points:
        group=[r for r in originals if r['truth_source_id']==truth['id']]
        counts=Counter(r['choice'] for r in group if r['choice_status'] in ('correct','wrong'))
        cells=[]
        for pred in points:
            cells.append(dict(chosen_id=pred['id'],count=counts[pred['id']],
                              same_radius=math.dist(truth['source_mm'],[0,0,0])==math.dist(pred['source_mm'],[0,0,0])))
        undecided=sum(r['choice_status']=='undecided' for r in group)
        unavailable=sum(r['choice_status']=='unavailable' for r in group)
        W.require(undecided+unavailable+sum(c['count'] for c in cells)==len(group),
                  'Every held-out acquisition has exactly one decision, undecided state or failure.')
        rows.append(dict(truth_id=truth['id'],truth_position_mm=truth['source_mm'],denominator=len(group),
                         choices=cells,undecided=undecided,unavailable=unavailable,
                         wrong_at_same_radius=sum(c['count'] for c in cells if c['chosen_id']!=truth['id'] and c['same_radius'])))
    outside=[r['input']['case_id'] for r in originals if r['truth_source_id'] is None]
    W.require(sum(row['denominator'] for row in rows)+len(outside)==len(originals),
              'Retain off-support or ambiguous acquisitions outside the named truth rows.')
    return dict(candidate_ids=[p['id'] for p in points],rows=rows,unassigned_truth_case_ids=outside,
                original_denominator=len(originals))


def _distance_groups(roster,originals,per_position,targets):
    """Pool actual radial decisions by distance, retaining the frozen source grid."""
    shells={}
    for point in roster['conditioned_prior']['points']:
        d=math.dist(point['source_mm'],roster['crystal_center_mm'])
        shells.setdefault(d,[]).append(point['id'])
    members={d:[] for d in shells}
    for row in originals:
        if row['truth_source_id'] is not None:
            members[row['truth_distance_mm']].append(row)
    by_id={group['source_id']:group for group in per_position if group['source_id'] is not None}
    result=[]
    for radius,keys in sorted(shells.items()):
        items=members[radius]
        chosen=Counter(r['radius_choice_mm'] for r in items if r['radius_status'] in ('correct','wrong'))
        deferred=Counter(r['radius_status'] for r in items if r['radius_choice_mm'] is None)
        errors=[r['distance_error_mm'] for r in items if r['distance_error_mm'] is not None]
        n=len(errors)
        group=dict(truth_mm=radius,source_ids=keys,denominator=len(items),available=n,
                   choices=[dict(distance_mm=d,count=chosen[d]) for d in sorted(shells)],
                   undecided=deferred['undecided'],fixed=deferred['fixed'],unavailable=deferred['unavailable'],
                   bias_mm=math.fsum(errors)/n if n else None,rmse_mm=math.hypot(*errors)/math.sqrt(n) if n else None)
        for name in targets:
            if not name.startswith('distance'):
                continue
            field=name+'_coverage'
            cov=group[field]=_coverage(items,name,None,1)
            # A weighted sum of the existing simultaneous bounds remains
            # within their joint event. It requires no additional comparisons.
            bounds='simultaneous_returned_and_covered_bounds'
            terms=[by_id[k][field] for k in keys if k in by_id]
            if terms and all(c[bounds] is not None for c in terms):
                cov[bounds]=[math.fsum(c['denominator']*c[bounds][j] for c in terms)/len(items) for j in (0,1)]
        result.append(group)
    return result


def _activity_layout(roster):
    """The frozen roster supplies family identities even for missing cases."""
    group=[roster['designated_source'],*roster.get('co_located_sources',[])]
    owners={s['family_id']:s['source_id'] for s in [*group,*roster.get('fixed_parents',[])]}
    components=roster['joint_rate_prior']['components']
    ids=[p['source_id'] for p in components[0]['source_activities_Bq']]
    support=list(dict.fromkeys(tuple(p['activity_Bq'] for p in c['source_activities_Bq']) for c in components))
    axes=[]
    if set(ids)==set(owners):  # Older rosters may omit the identities of fixed parents.
        labels=[owners[k] for k in ids]
        axes=[name for name,_ in studies.parent_presence_axes(ids,labels,support)]
    return ids,owners,support,axes


def _binary_score(present,model):
    entry=dict(present=present,decision='unavailable')
    if model is not None and present is not None:
        on=model['vectors'][1]
        yes,no=model['vectors'][int(present)],model['vectors'][int(not present)]
        entry.update(probability=on['probability'],second_log_probability=on['independent_log_probability'],
                     decision='undecided' if model['competing_indices'] else ('present' if model['reference_index'] else 'absent'),
                     brier=no['probability']**2,second_brier=math.exp(2.*no['independent_log_probability']),
                     log_loss=-math.log(yes['probability']),second_log_loss=-yes['independent_log_probability'])
    return entry


def _presence(row,roster,owners,axes,strength):
    """Score optional families only if the configured nuclei determine their on/off state."""
    item=row['input']
    active=Counter((s['id'],tuple(s['position_global_mm'])) for s in item['sources'] if s['activity_Bq']>0)
    position=(roster.get('known_position') or {}).get('source_mm',item.get('truth_position_mm'))
    fixed={f['family_id']:f['source_mm'] for f in roster.get('fixed_parents',[])}
    sites={k:(isotope,tuple(fixed.get(k,position) or ())) for k,isotope in owners.items()}
    expected=Counter(sites.values())
    choices=(strength or {}).get('rate_choices',{})
    row['presence']={}
    row['family_presence']={}
    for name in axes:
        if name.startswith('presence_'):
            key=name.removeprefix('presence_')
            present=any(isotope==key for isotope,_ in active)
            row['presence'][key]=_binary_score(present,choices.get(name))
        else:
            key=name.removeprefix('family_presence_')
            site=sites[key]
            count=active[site]
            # Partial occupancy at one isotope and location cannot identify an individual family.
            present=None
            if position is not None and count in (0,expected[site]):
                present=bool(count)
            row['family_presence'][key]=dict(_binary_score(present,choices.get(name)),parent_isotope=owners[key])


def _presence_scores(originals,field='presence'):
    scores=[]
    for key in originals[0][field]:
        rows=[r[field][key] for r in originals]
        returned=[r for r in rows if r['decision']!='unavailable']
        means={metric:math.fsum(r[metric] for r in returned)/len(returned) if returned else None
               for metric in ('brier','second_brier','log_loss','second_log_loss')}
        counts=[]
        for present in (False,True,None):
            block=[r for r in rows if r['present'] is present]
            if present is None and not block:
                continue
            counts.append(dict(present=present,denominator=len(block),decisions=dict(Counter(r['decision'] for r in block))))
        meta=(dict(isotope_id=key) if field=='presence' else
              dict(parent_family_id=key,parent_isotope=rows[0]['parent_isotope']))
        scores.append(dict(meta,scored=len(returned),mean=means,by_truth=counts))
    return scores


def _family_errors(row,ids,vector,strength):
    """Use each parent's marginal result without conditioning on the true position."""
    row['activities']={}
    for key,truth,source in zip(ids,vector,strength['sources'][:len(vector)],strict=True):
        if source['credible_set'] is None:
            continue
        other=source.get('independent_mean')
        row['activities'][key]=dict(error_Bq=source['mean']-truth,
                                    second_error_Bq=other-truth if other is not None else None)
        _containment(row,'family_'+key,truth,source['credible_set'])


def _family_metrics(originals,variable,owners,coordinates,common=None):
    families=[]
    for key in variable:
        errors=[r['activities'][key] for r in originals if key in r.get('activities',{})]
        families.append(dict(family_id=key,source_id=owners[key],source_mm=coordinates.get(key,common),
                             **_activity_accuracy(originals,'family_'+key,errors)))
    return families


def _activity_accuracy(originals,label,errors):
    paired=[e for e in errors if e['second_error_Bq'] is not None]
    n=len(errors)
    return dict(available=n,bias_Bq=math.fsum(e['error_Bq'] for e in errors)/n if n else None,
                rmse_Bq=math.hypot(*(e['error_Bq'] for e in errors))/math.sqrt(n) if n else None,
                matched=len(paired),change_rms_Bq=math.hypot(*(e['second_error_Bq']-e['error_Bq'] for e in paired))
                /math.sqrt(len(paired)) if paired else None,coverage=_coverage(originals,label,None,1))


def _total_activity_metrics(cases,records,roster,owners):
    """A permutation of identical parent families leaves each isotope total unchanged."""
    axes=studies.pooled_activity_axes(roster['joint_rate_prior']['components'],owners)
    originals=[r for r in cases if r['input']['repeat_of'] is None]
    output=[]
    for i,(meta,support) in enumerate(axes):
        if len(set(support))==1:
            continue
        label='total_activity_'+str(i)
        isotope=meta['source_id']
        errors=[]
        ambiguous=0
        for row,(_,estimate) in zip(cases,records,strict=True):
            row[label+'_covered']=None
            status=row.get('joint_activity_status',row.get('activity_status'))
            if row['reasons'] or status not in ('available','ambiguous_family_vector'):
                continue
            totals=estimate['summary']['joint_strength'].get('activity_totals')
            if not totals:
                continue
            source=totals[i]
            W.require(source['family_ids']==meta['family_ids'] and source['source_id']==isotope,
                      'Use the frozen parent families when scoring an activity sum.')
            truth=math.fsum(s['activity_Bq'] for s in row['input']['sources'] if isotope is None or s['id']==isotope)
            other=source['independent_mean']
            item=dict(source_id=isotope,family_ids=meta['family_ids'],truth_Bq=truth,error_Bq=source['mean']-truth,
                      second_error_Bq=None if other is None else other-truth)
            row.setdefault('activity_totals',[]).append(item)
            _position_rate_error(row,source,truth)
            _containment(row,label,truth,source['credible_set'])
            if row['input']['repeat_of'] is None:
                errors.append(item)
                ambiguous+=status=='ambiguous_family_vector'
        output.append(dict(meta,ambiguous_family_cases=ambiguous,**_activity_accuracy(originals,label,errors)))
    return output


def _known_activity(binding,roster,records,declaration):
    """Score sealed, known-site mixtures without creating spatial observations."""
    site=roster['known_position']
    fixed=roster.get('fixed_parents',[])
    ids,owners,support,axes=_activity_layout(roster)
    coordinates={f['family_id']:f['source_mm'] for f in fixed}
    keys=[(owners[k],tuple(coordinates.get(k,site['source_mm']))) for k in ids]
    variable=[key for i,key in enumerate(ids) if len({v[i] for v in support})>1]
    cases=[]
    for item,estimate in records:
        vector,status=_match_activities(item['sources'],keys,support)
        row=dict(input=item,estimate_status=estimate['status'] if estimate else 'missing',
                 reasons=[],activity_status=status,truth_Bq=vector,
                 joint_activity_covered=None,returned_mass={},second_containment={})
        row.update({'family_'+key+'_covered':None for key in variable})
        cases.append(row)
        if status not in ('available','ambiguous_family_vector'):
            row['reasons'].append(status)
        if item.get('forward_library_seed_overlap'):
            row['reasons'].append('forward_library_independence_unresolved')
        if estimate is None:
            row['reasons'].append(item['unavailable_reason'])
        else:
            strength=estimate['summary']['joint_strength']
            if strength['status']!=studies.KNOWN_RATES:
                row['reasons'].extend(estimate['summary']['reasons'] or [strength['reason']])
        _presence(row,roster,owners,axes,None if row['reasons'] else strength)
        if row['reasons'] or vector is None:
            continue
        if len(support)==1:
            row['activity_status']='fixed_parent_activity'
            continue
        _family_errors(row,ids,vector,strength)
        if len(vector)==1:
            _containment(row,'joint_activity',vector[0],strength['sources'][0]['credible_set'])
        else:
            _containment(row,'joint_activity',vector,strength['joint_parent_activities_Bq']['credible_set'])

    originals=[r for r in cases if r['input']['repeat_of'] is None]
    overlaps=[r['input']['case_id'] for r in originals if r['input'].get('forward_library_seed_overlap')]
    missing=[item['case_id'] for item,_ in records if item.get('unidentified_forward_streams')]
    confidence=None if overlaps or missing else roster.get('coverage_confidence')
    families=_family_metrics(originals,variable,owners,coordinates,site['source_mm'])
    totals=_total_activity_metrics(cases,records,roster,owners)
    summary=dict(known_position=site,declared_cases=len(cases),repeated_cases=len(cases)-len(originals),
                 joint_rate_prior=roster['joint_rate_prior'],fixed_parents=fixed,
                 forward_overlap_case_ids=overlaps,missing_forward_seed_case_ids=missing,
                 independent=dict(denominator=len(originals),isotopes=_presence_scores(originals),families=families,activity_totals=totals,
                                  family_presence=_presence_scores(originals,'family_presence'),
                                  joint_activity_coverage=_coverage(originals,'joint_activity',confidence,1)),
                 coverage_confidence=roster.get('coverage_confidence'),calibrated_coverage=False)
    return dict(kind=KIND,status='held_out_activity_diagnostics_only',declaration=declaration,roster=binding,
                summary=summary,cases=cases,source_sha256=W.sha(__file__),
                scope='Known coordinates. Each parent retains its declared world position. '
                      'Replays and numerical checks add no acquisitions. Missing cases stay in the denominator.')


def _background_groups(rows,roster):
    """Keep the marginal estimator and split by the frozen background configuration."""
    moving={s['source_id'] for s in [roster['designated_source'],*roster.get('co_located_sources',[])]}
    fixed={s['family_id'] for s in roster.get('fixed_parents',[])}
    groups={}
    for row in rows:
        isotopes=tuple(sorted({s['id'] for s in row['input']['sources']
                               if s['activity_Bq']>0 and s['id'] not in moving}))
        states=tuple((key,r['present']) for key,r in row.get('family_presence',{}).items() if key in fixed)
        groups.setdefault((isotopes,states),[]).append(row)
    result=[]
    for (isotopes,states),items in groups.items():
        available=[r for r in items if r['position_error_mm'] is not None]
        n=len(available)
        result.append(dict(other_active_isotopes=list(isotopes),fixed_family_states=dict(states),
                           denominator=len(items),available=n,
                           original_case_ids=[r['input']['case_id'] for r in items],
                           position_rmse_mm=math.hypot(*(math.hypot(*r['position_error_mm']) for r in available))/math.sqrt(n) if n else None,
                           distance_rmse_mm=math.hypot(*(r['distance_error_mm'] for r in available))/math.sqrt(n) if n else None,
                           **{name+'_coverage':_coverage(items,name,None,1) for name,_ in COVERAGE}))
    return result


def summarize(root,declaration):
    binding,roster,records=studies.source_holdout_inputs(root,declaration,studies._reader(root))
    if roster.get('known_position') is not None:
        return _known_activity(binding,roster,records,declaration)
    baseline=_interval_baseline(roster)
    cases=[_score(item,result,roster,baseline) for item,result in records]
    if roster.get('joint_rate_prior') is not None:
        target=roster['designated_source']
        components=roster['joint_rate_prior']['components']
        ids,owners,grid,axes=_activity_layout(roster)
        named=[key for i,key in enumerate(ids) if set(ids)==set(owners) and len(ids)>1
               and len({v[i] for v in grid})>1]
        support={s['activity_Bq'] for c in components
                 for s in c['source_activities_Bq'] if s['source_id']==target['family_id']}
        variable=len({tuple(s['activity_Bq'] for s in c['source_activities_Bq']) for c in components})>1
        multiple=len(components[0]['source_activities_Bq'])>1
        radii={math.dist(p['source_mm'],roster['crystal_center_mm']) for p in roster['conditioned_prior']['points']}
        for row,(_,estimate) in zip(cases,records,strict=True):
            row['activity_covered']=None
            row['activity']=_activity_score(row,estimate,target,support)
            if multiple:
                row['share_covered']=None
                row['share']=_share_score(row,estimate,target,components)
            if variable or multiple:
                row['parent_choice_status']='unavailable'
                if multiple:
                    row['joint_activity_covered']=None
                if variable:
                    row['position_activity_covered']=None
                    if len(radii)>1:
                        row['distance_activity_covered']=None
                row['joint_activity_status']=_joint_activity_score(row,estimate)
                if named:
                    row.update({'family_'+key+'_covered':None for key in named})
                    if row['joint_activity_status']=='available':
                        _family_errors(row,ids,row['joint_truth_Bq'],estimate['summary']['joint_strength'])
                if axes:
                    eligible=row['joint_activity_status'] in ('available','ambiguous_family_vector')
                    strength=estimate['summary']['joint_strength'] if eligible else None
                    _presence(row,roster,owners,axes,strength)
    originals=[r for r in cases if r['input']['repeat_of'] is None]
    grouped={}
    for row in originals:
        truth=row['input']['truth_position_mm']
        if truth is not None:
            grouped.setdefault(tuple(truth),[]).append(row)
    overlaps=[r['input']['case_id'] for r in originals if r['input'].get('forward_library_seed_overlap')]
    missing=[item['case_id'] for item,_ in records if item.get('unidentified_forward_streams')]
    confidence=None if overlaps or missing else roster.get('coverage_confidence')
    # Only the pooled roster and declared positions are pre-specified.
    # Off-grid truth stays visible without a post-hoc position bound.
    targets=studies.spatial_coverage_targets(roster)
    comparisons=len(targets)*(1+len(roster['conditioned_prior']['points']))
    per_position=[dict(source_mm=list(x),source_id=group[0]['truth_source_id'],
                       **_metrics(group,confidence if group[0]['truth_source_id'] is not None else None,comparisons,targets))
                  for x,group in grouped.items()]
    summary=dict(declared_cases=len(cases),independent=_metrics(originals,confidence,comparisons,targets),
                 designated_source=roster.get('designated_source'),
                 fixed_parents=roster.get('fixed_parents',[]),
                 co_located_sources=roster.get('co_located_sources',[]),
                 joint_rate_prior=roster.get('joint_rate_prior'),
                 coverage_confidence=roster.get('coverage_confidence'),forward_overlap_case_ids=overlaps,
                 missing_forward_seed_case_ids=missing,
                 sampling_bounds=None if confidence is None else dict(
                     method='Hoeffding_union_bound',comparison_count=comparisons,targets=targets,
                     scope='Frequency of returning a scoreable region containing truth among all original cases. '
                           'Conditional on the frozen protocol and independent acquisitions. Unavailable outcomes '
                           'do not count as successes. The observed completion bounds are separate.'),
                 distance_interval_prior=baseline,source_confusion=_confusion(roster['conditioned_prior']['points'],originals),
                 repeated_cases=len(cases)-len(originals),distinct_truth_positions=len(grouped),
                 no_unique_position=sum(r['input']['truth_position_mm'] is None for r in originals),
                 by_truth_position=per_position,by_truth_distance=_distance_groups(roster,originals,per_position,targets),
                 credible_mass=roster['conditioned_prior']['credible_mass'],
                 independence=('unresolved_forward_library_overlap' if overlaps else
                               'unidentified_forward_streams' if missing else
                               'declared_holdout_with_distinct_archives_histories_and_clocks'),
                 calibrated_coverage=False)
    if roster.get('joint_rate_prior') is not None and named:
        coordinates={f['family_id']:f['source_mm'] for f in roster.get('fixed_parents',[])}
        summary['independent']['families']=_family_metrics(originals,named,owners,coordinates)
        summary['independent']['activity_totals']=_total_activity_metrics(cases,records,roster,owners)
    if any('position_rate_errors' in row for row in originals):
        summary['independent']['position_rate_errors']=_position_rate_summary(originals)
    if any('given_true_activity' in row for row in originals):
        summary['independent']['given_true_activity']=_activity_conditioned_summary(originals)
    if 'presence' in originals[0]:
        summary['independent']['isotopes']=_presence_scores(originals)
        summary['independent']['family_presence']=_presence_scores(originals,'family_presence')
    if any('base_rate_id' in c for c in (roster.get('joint_rate_prior') or {}).get('components',[])):
        summary['by_other_active_isotopes']=_background_groups(originals,roster)
    return dict(kind=KIND,status='held_out_source_diagnostics_only',declaration=declaration,roster=binding,
                summary=summary,cases=cases,scope=SCOPE,source_sha256=W.sha(__file__))


def run(root,declaration,output,study=None):
    root=Path(root).resolve()
    output=Path(output).resolve()
    W.require(output.is_relative_to(root/'.local') and output.suffix=='.json','Use a new local holdout result.')
    if output.exists():
        saved=W.read(output)
        W.require(saved['kind']==KIND and saved['declaration']==declaration,'Keep the previous holdout result.')
        studies._identity(root,None,saved,output,studies._reader(root))
    else:
        saved=summarize(root,declaration)
        W.write(output,saved,fresh=True)
    binding=dict(ref=output.relative_to(root).as_posix(),sha256=W.sha(output))
    if study is not None:
        path=Path(study).resolve()
        W.require(path.is_relative_to(root/'.local') and path.suffix=='.json' and path!=output,
                  'Keep the aggregate study in its own project-local JSON file.')
        # Each acquisition and original ID roster belongs to its case. No single
        # acquisition is the parent of this multi-acquisition diagnostic.
        known=saved['status']=='held_out_activity_diagnostics_only'
        manifest=dict(kind=studies.KIND,title='Held-out parent activities' if known else 'Held-out source positions',
                      acquisition={},source_points=[],stages=[],
                      artifacts=[dict(key='source-holdout',role='source_position_holdout',kind=KIND,
                                      title='Isotope presence and activity sets' if known else 'Position and distance set containment',
                                      **binding)])
        if path.exists():
            W.require(W.read(path)==manifest,'Preserve the previous study and choose a different path.')
        else:
            W.write(path,manifest,fresh=True)
    return binding


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--study',type=Path,help='Optional new Control study manifest')
    args=parser.parse_args()
    path=args.declaration.resolve()
    W.require(path.is_relative_to(W.ROOT),'Use an explicit local source holdout declaration.')
    item=dict(ref=path.relative_to(W.ROOT).as_posix(),sha256=W.sha(path))
    print(json.dumps(run(W.ROOT,item,args.output,args.study),allow_nan=False))
