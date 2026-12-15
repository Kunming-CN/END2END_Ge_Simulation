"""Conditional inference on an explicitly exhaustive finite set of source positions.

Only the primary period sum enters the likelihood. A second saved calculation
checks numerical stability on the same observations. It contributes no new
observation and never multiplies the primary likelihood.
"""
from __future__ import annotations

import argparse
import json
import math
from itertools import combinations
from pathlib import Path
from struct import Struct

import gegi_paired_log_moments as paired
import gegi_study_artifacts as studies
import scenario_workflow as W

KIND = studies.INCIDENT_FINITE_SOURCE
PRIOR = 'exhaustive_positions_given_selected_group_and_pre_frames'
SCOPE = ('One common source conditional on the explicitly declared finite support, observed '
         'pre frames, trigger selection, fixed quadrature and isolated-photon model. The two '
         'numerical runs do not measure shared quadrature bias. Position and radial means '
         'are distinct posterior summaries. Discrete credible sets do not cover unlisted '
         'positions. Numerical agreement does not establish physical accuracy or coverage.')


def _finite(v):
    return type(v) in (int,float) and math.isfinite(v)


def _prior(spec,points,*,kind=PRIOR):
    if spec is None:
        return None
    W.require(type(spec) is dict and set(spec)=={'kind','points','credible_mass'} and spec['kind']==kind
              and _finite(spec['credible_mass']) and 0.<spec['credible_mass']<=1.,
              'Declare exhaustive positions using the specified conditioning law and a credible mass in (0,1].')
    rows=spec['points']
    W.require(type(rows) is list and len(rows)==len(points)
              and all(type(r) is dict and set(r)=={'id','source_mm','mass'} and r['id']==p['id'] and r['source_mm']==p['source_mm']
                      and _finite(r['mass']) and 0.<r['mass']<=1. for r,p in zip(rows,points,strict=True))
              and math.isclose(math.fsum(r['mass'] for r in rows),1.,rel_tol=0.,abs_tol=1.e-14),
              'Supply positive normalized mass for each original source ID and coordinate in the saved order.')
    return [r['mass'] for r in rows]


def _design(inputs,read):
    """Identify the observation law separately from the proposal and realized path energies."""
    _,plan=read(inputs['plan'])
    _,phase=read(inputs['phase_result'])
    _,model=read(phase['declaration'])
    _,scores=read(phase['scores'])
    _,score_plan=read(scores['plan'])
    _,noise=read(scores['declaration'])
    _,columns=read(scores['columns'])
    _,rule=read(columns['declaration'])
    _,basis=read(columns['site_basis'])
    _,incidence=read(columns['incidence'])
    _,physics=read(incidence['declaration'])
    spec=plan['configuration']
    W.require(phase['prepared']==inputs['prepared']==scores['prepared']==columns['prepared']==incidence['prepared']
              and scores['declaration']==score_plan['declaration'] and scores['columns']==noise['columns']
              and basis['preparation_result']==columns['incidence'] and rule['site_basis']==columns['site_basis'],
              'Bind the same source calculation, observations, terminal quadrature and saved streams.')
    # Different draws request different exact energy tables. Compare the
    # initialization physics and units, retaining each original receipt.
    rates=set()
    for item in noise['passive_rates']:
        _,rate=read(item)
        rates.add(W.digest({k:rate[k] for k in ('kind','asset_sha256','geometry_sha256','source_sha256',
                  'geant4_version','initialized_macro_sha256','physics','units')}))
    target=dict(observations={k:inputs[k] for k in ('archive','selected_original_trigger_ids','source_model',
                    'source_points','geometry','crystal_center_mm','coordinate_frame','detector_asset')},
                law={k:spec[k] for k in ('site_count','families','incident_lines_keV','line_masses','time_reference',
                    'uniform_time_from_trigger_ns','physical_context_experiment')},
                events=[{k:e[k] for k in ('original_trigger_id','anchor','trigger_time_ns','anchor_index','pre_indices',
                         'full_shape','sample_times_from_reference_ns','archive_adc_sha256','archive_record_sha256')}
                        for e in plan['events']],
                dependence=phase['dependence'],partition=model.get('observation_partition'),
                linearity=basis['linearity_contract'],native=basis['native_response_identity'],
                channels=basis['native_channels'],horizon_ns=physics['horizon_ns'],rates=sorted(rates),
                quadrature=[rule['energy_order'],rule['azimuth_points'],noise['quadrature_orders'],noise['quadrature_log_tolerance']],
                score_operators=score_plan['source_sha256'])
    start=noise['first_noise_seed']
    # Reserve even a physical zero's node slots. The score producer uses
    # first_noise_seed + (energy_order+1)*term_index + node_index.
    stop=start+(rule['energy_order']+1)*len(phase['rows'])
    streams=dict(outer_seed=spec['proposal']['seed'],noise_seed_range=[start,stop],
                 draws_per_node=noise['draws_per_node'],outer_count=inputs['original_draws_per_event'])
    return dict(target_sha256=W.digest(target),streams=streams,phase_result=inputs['phase_result'],
                prepared=inputs['prepared'],scores=phase['scores'],plan=inputs['plan'])


def _disjoint(a,b):
    x,y=a['streams'],b['streams']
    lo,hi=x['noise_seed_range']
    low,high=y['noise_seed_range']
    return (a['phase_result']['sha256']!=b['phase_result']['sha256']
            and a['prepared']['sha256']!=b['prepared']['sha256']
            and a['scores']['sha256']!=b['scores']['sha256']
            and x['outer_seed']!=y['outer_seed'] and (hi<=low or high<=lo))


def _comparison(a,b,ea,eb,*,centered_delta=None):
    """Common source-study limits on log error and independent replication."""
    available=all(_finite(v) for v in (a,b,ea,eb)) and ea>0. and eb>0.
    delta=(b-a if centered_delta is None else centered_delta) if available else None
    se=math.hypot(ea,eb) if available else None
    return dict(primary_mcse=ea,check_mcse=eb,log_check_minus_primary=delta,difference_mcse=se,
                mcse_at_most_one=available and max(ea,eb)<=1.,
                within_two_mcse=available and abs(delta)<=2.*se)


def _event_log_terms(moment):
    """Keep large offsets apart from the smaller sums in the saved paired moment."""
    terms=[]
    for lane,key,sign in (('numerator','numerator',1),('selection','denominator',-1)):
        scale=moment['normalization'][key]
        terms.extend((sign*moment['log_offsets'][lane],sign*scale['max_log_row'],sign*scale['ln_relative_sum']))
    return tuple(terms)


def _subtract_terms(left,right):
    return (*left,*(-v for v in right))


def _contrast_terms(terms,source_ids):
    left,right=(terms[sid] for sid in source_ids)
    return [_subtract_terms(x,y) for x,y in zip(left,right,strict=True)]


def _contrast_breakdown(parts,errors):
    # Each half contains the signed numerator and negative selection
    # terms from one source. Preserve the unrounded combined difference.
    result=[]
    for terms,error in zip(parts,errors,strict=True):
        result.append(dict(original_trigger_id=error['original_trigger_id'],
            log_numerator_difference=math.fsum(terms[:3]+terms[6:9]),
            log_selection_difference=-math.fsum(terms[3:6]+terms[9:]),
            log_difference=math.fsum(terms),paired_error=_route_error(error['ln_empirical_log_ratio_variance'])))
    return result


def _eligibility(a,b,read):
    reasons=[]
    evidence=dict(primary=_design(a['inputs'],read),independent_check=None,
                  same_target=None,disjoint_streams=None,events=[],joint=[],contrasts=[])
    for label,run in (('primary',a),('independent_check',b)):
        if run is None:
            reasons.append('missing_independent_check')
            continue
        if run['inputs']['original_draws_per_event']<2:
            reasons.append(label+'_one_outer_draw')
        for h in run['hypotheses']:
            phase=h['period_sum']
            if (phase['dependence']!='isolated_independent_photons'
                or phase['joint']['status']!='conditional_model_numerically_unresolved'
                or phase['joint'].get('physical_independence')!='assumed_for_this_model_only'
                or any(not e['ratio_available'] or e['numerator_unknown_indices'] or e['selection_unknown_indices']
                       or e['unbounded_pre_indices'] for e in phase['events'])):
                reasons.append(label+'_inapplicable_or_incomplete_joint')
            if phase['joint_error']['status']!='empirical_first_order_only':
                reasons.append(label+'_unavailable_joint_error')
    if b is None:
        return evidence,reasons
    first=evidence['primary']
    second=evidence['independent_check']=_design(b['inputs'],read)
    evidence['same_target']=first['target_sha256']==second['target_sha256']
    evidence['disjoint_streams']=_disjoint(first,second)
    if not evidence['same_target']:
        reasons.append('different_observation_or_physical_target')
    if not evidence['disjoint_streams']:
        reasons.append('overlapping_numerical_streams')
    if not evidence['same_target'] or not evidence['disjoint_streams']:
        return evidence,reasons
    first_terms,second_terms={},{}
    if not reasons:
        for run,terms in ((a,first_terms),(b,second_terms)):
            for h in run['hypotheses']:
                terms[h['source']['id']]=[_event_log_terms(e) for e in h['period_sum']['paired_errors']]
        evidence['contrast_reference_id']=next(iter(first_terms))
    for ha,hb in zip(a['hypotheses'],b['hypotheses'],strict=True):
        x,y=ha['period_sum'],hb['period_sum']
        sid=ha['source']['id']
        differences=[]
        for i,(u,v,eu,ev) in enumerate(zip(x['events'],y['events'],x['paired_errors'],y['paired_errors'],strict=True)):
            delta=None
            if first_terms:
                diff=_subtract_terms(second_terms[sid][i],first_terms[sid][i])
                differences.extend(diff)
                delta=math.fsum(diff)
            result=_comparison(u['log_ratio'],v['log_ratio'],eu['first_order_log_ratio_mcse'],
                               ev['first_order_log_ratio_mcse'],centered_delta=delta)
            evidence['events'].append(dict(result,source_id=sid,original_trigger_id=u['original_trigger_id']))
        result=_comparison(x['joint']['log_ratio'],y['joint']['log_ratio'],
                           x['joint_error']['log_ratio_mcse'],y['joint_error']['log_ratio_mcse'],
                           centered_delta=math.fsum(differences) if first_terms else None)
        evidence['joint'].append(dict(result,source_id=sid))
    for ca,cb in zip(a['paired_source_contrasts'],b['paired_source_contrasts'],strict=True):
        x,y=ca['period_sum'],cb['period_sum']
        u,v=x['conditional_log_difference'],y['conditional_log_difference']
        ea,eb=x['numerical_error']['log_ratio_mcse'],y['numerical_error']['log_ratio_mcse']
        if first_terms and u is not None and v is not None:
            parts=_contrast_terms(first_terms,ca['source_ids'])
            other=_contrast_terms(second_terms,cb['source_ids'])
            primary=[z for row in parts for z in row]
            check=[z for row in other for z in row]
            u,v=math.fsum(primary),math.fsum(check)
            result=_comparison(u,v,ea,eb,centered_delta=math.fsum(_subtract_terms(check,primary)))
            result.update(primary_log_difference=u,check_log_difference=v)
            if ca['source_ids'][0]==evidence['contrast_reference_id']:
                result.update(primary_events=_contrast_breakdown(parts,x['event_errors']),
                              check_events=_contrast_breakdown(other,y['event_errors']))
        else:
            result=_comparison(u,v,ea,eb)
        separated=(result['within_two_mcse'] and result['mcse_at_most_one'] and
                   abs(u)>2.*ea and abs(v)>2.*eb and (u>0.)==(v>0.))
        evidence['contrasts'].append(dict(result,source_ids=ca['source_ids'],separated=separated))
    for group in ('events','joint','contrasts'):
        if any(not v['within_two_mcse'] or not v['mcse_at_most_one'] for v in evidence[group]):
            reasons.append(group+'_numerical_agreement_unresolved')
    return evidence,reasons


def _credible(rows,field,level):
    """Include every tie at the probability cutoff, retaining declaration order."""
    ordered=sorted((r['probability'] for r in rows),reverse=True)
    # A position-by-activity grid can have many cells. Locate the first
    # sufficient prefix without summing every shorter prefix in turn.
    lo,hi=0,len(ordered)-1
    while level<1. and lo<hi:
        mid=(lo+hi)//2
        if math.fsum(ordered[:mid+1])>=level:
            hi=mid
        else:
            lo=mid+1
    cutoff=ordered[hi]
    included=[r for r in rows if r['probability']>=cutoff]
    return dict(values=[r[field] for r in included],mass=math.fsum(r['probability'] for r in included))


def _region_comparison(region,other,field,level):
    """Probability on the original region and changes when selecting it again."""
    if not other:
        return dict(status='unavailable_independent_mass_underflow')
    if 'values' in region:
        first=region['values']
        second=_credible(other,field,level)['values']
    else:
        def inside(band):
            return [r[field] for r in other if band['lower_mm']<=r[field]<=band['upper_mm']]
        first=inside(region)
        second=inside(_distance_interval(other,level))
    before,after=set(first),set(second)
    return dict(status='same_observation_independent_integration',
                original_region_mass=math.fsum(r['probability'] for r in other if r[field] in before),
                added=[v for v in second if v not in before],removed=[v for v in first if v not in after])


def _distance_interval(distances,level):
    """Central closed range on distinct ordered radii, retaining boundary atoms."""
    probabilities=[r['probability'] for r in distances]
    tail=(1.-level)/2.
    lower,upper=0,len(distances)-1
    while lower<upper and math.fsum(probabilities[:lower+1])<tail:
        lower+=1
    while upper>lower and math.fsum(probabilities[upper:])<tail:
        upper-=1
    return dict(kind='central_discrete_distance_interval',lower_mm=distances[lower]['distance_mm'],
                upper_mm=distances[upper]['distance_mm'],mass=math.fsum(probabilities[lower:upper+1]),
                lower_tail_mass=math.fsum(probabilities[:lower]),upper_tail_mass=math.fsum(probabilities[upper+1:]))


def _mean_gradient(values,logs):
    """Signed derivative of a finite mean with respect to each log weight."""
    # Pair differences retain small tails even when the mean rounds to a grid value.
    return [paired._signed_sum(
            (1 if x>y else -1,math.fsum((logs[i],logs[j],math.log(abs(x-y)))))
            for j,y in enumerate(values) if x!=y)
            for i,x in enumerate(values)]


def _mass_gradient(mask,logs):
    """Hold membership fixed. Sum both sides directly even when mass rounds to one."""
    mass={True:None,False:None}
    for inside,z in zip(mask,logs,strict=True):
        mass[inside]=paired._logadd(mass[inside],z)
    if None in mass.values():
        return [(0,None)]*len(mask)
    return [(1 if inside else -1,z+mass[not inside]) for inside,z in zip(mask,logs,strict=True)]


# Store four signs, four log magnitudes and the original log denominator.
# Retain the terms for exact opposite-sign cancellation, without keeping
# a nested Python object graph for every population or library mark.
_MEAN_TERMS=Struct('=4b5d')


def _accumulate_variance(variances,gradients,influence,ref,scale,projected=None,component=None):
    """Combine all effects from one original draw before squaring."""
    if ref is not None:
        sign,z=influence[ref]
        influence=[paired._signed_sum([v,(-sign,z)]) for v in influence]
    row=[] if projected is not None else None
    for k,gradient in enumerate(gradients):
        terms=(((influence[i],v) for i,v in gradient.items()) if isinstance(gradient,dict)
               else zip(influence,gradient,strict=True))
        sign,z=paired._signed_sum((a*b,x+y) for (a,x),(b,y) in terms if a and b)
        if sign:
            variances[k]=paired._logadd(variances[k],2.*z-scale)
            if component is not None and k<4:
                component[k]=paired._logadd(component[k],2.*z-scale)
        if projected is not None and k<4:
            row.append((sign,z if sign else 0.))
    if projected is not None:
        signs,logs=zip(*row,strict=True)
        projected.extend(_MEAN_TERMS.pack(*signs,*logs,scale))


def _mean_covariance(axes,variances,fixed,projected):
    """Cross products of the same original draws used for the four diagonal terms."""
    pairs=[]
    for i,j in combinations(range(4),2):
        item=dict(axes=[axes[i],axes[j]],covariance_mm2=None,correlation=None,sign=None,ln_abs_covariance_mm2=None)
        pairs.append(item)
        if fixed[i] or fixed[j]:
            item.update(status='constant_on_declared_support',covariance_mm2=0.,sign=0)
            continue
        if variances[i] is None or variances[j] is None:
            item['status']='unavailable_zero_empirical_variance'
            continue
        sign,z=paired._signed_sum((r[i]*r[j],math.fsum((r[i+4],r[j+4],-r[8])))
                                  for r in _MEAN_TERMS.iter_unpack(projected) if r[i] and r[j])
        if not sign:
            item.update(status='zero_empirical_cross_product',covariance_mm2=0.,correlation=0.,sign=0)
            continue
        log_corr=math.fsum((z,-.5*variances[i],-.5*variances[j]))
        corr=math.exp(log_corr) if log_corr<=0. else None
        try:
            value=math.exp(z)
        except OverflowError:
            value=None
        item.update(status='linear_overflow' if value is None else 'linear_underflow' if not value else 'first_order_empirical_only',
                    sign=sign,ln_abs_covariance_mm2=z,covariance_mm2=sign*value if value else None,
                    correlation=sign*corr if corr else None)
    return pairs


def _mean_error(constant,variance):
    if constant:
        return 'constant_on_declared_support',0.,None
    if variance is None:
        return 'unavailable_zero_empirical_variance',None,None
    logse=variance/2.
    try:
        linear=math.exp(logse)
    except OverflowError:
        return 'linear_overflow',None,logse
    if not linear:
        return 'linear_underflow',None,logse
    return 'first_order_empirical_only',linear,logse


def _position_streams(ids,groups,coupling,streams):
    library=coupling=='shared_forward_libraries'
    required_status='centered_complete_mark_derivative' if library else 'available_first_order_empirical_log_moment'
    used=set()
    for label,moments in groups:
        n=next(iter(moments.values()))['population_count']
        layout=(set(moments)<=set(ids) if library else list(moments)==ids if coupling!='disjoint'
                else len(moments)==1 and used.isdisjoint(moments))
        W.require(n>1 and all(m['status']==required_status
                  and m['population_count']==n and not m['unknown_population_ids']
                  and [r['row_ordinal'] for r in m['rows']]==list(range(n)) for m in moments.values())
                  and layout,
                  'Keep the declared source pairing and the complete original influence roster.')
        used.update(moments)
        streams.append(dict(stream=label,source_ids=list(moments),original_count=n))
        scale=math.log(n)+math.log(n-1)
        for t in range(n):
            influence=[]
            for sid in ids:
                if sid not in moments:
                    influence.append((0,None))
                else:
                    m=moments[sid]['rows'][t]
                    influence.append((m['influence_sign'],m['ln_absolute_influence']))
            yield influence,scale
    W.require(used==set(ids),'Propagate every position exactly within its original integration design.')


def _signed_difference(left,right):
    return paired._signed_sum((left,(-right[0],right[1])))


def _radial_weights(rows,field):
    """Group by the exact stored radius, with one normalized log weight per direction."""
    members={}
    for i,row in enumerate(rows):
        members.setdefault(row['distance_mm'],[]).append(i)
    layout={}
    for radius,indices in sorted(members.items()):
        peak=max(indices,key=lambda i:rows[i][field])
        high=rows[peak][field]
        offsets={i:rows[i][field]-high for i in indices}
        norm=math.log1p(math.fsum(math.exp(z) for i,z in offsets.items() if i!=peak))
        layout[radius]=(0. if len(members)==1 else high+norm,peak,{i:z-norm for i,z in offsets.items()})
    return layout


def _radial_errors(rows,groups,coupling,reference,field,means,components=None):
    """Project a complete original draw onto radius probabilities and log odds."""
    ids=[r['id'] for r in rows]
    layout=_radial_weights(rows,field)
    streams=[]
    odds={d:None for d in layout if d!=reference}
    gains=dict.fromkeys(layout)
    positions=[None]*len(rows)
    within=[None]*len(rows)
    def add(variance,term,scale):
        sign,z=term
        return paired._logadd(variance,2.*z-scale) if sign else variance

    variances,gradients,ref=means
    # In the library projection the same original mark can affect several
    # positions. Form the paired log odds on that mark before squaring.
    alternatives={i:None for i in range(len(rows)) if i!=ref} if coupling=='shared_forward_libraries' else {}
    projected=bytearray()
    for influence,scale in _position_streams(ids,groups,coupling,streams):
        if components is not None and len(components)<len(streams):
            components.append([None]*4)
        _accumulate_variance(variances,gradients,influence,ref,scale,projected,components[-1] if components else None)
        for i in alternatives:
            alternatives[i]=add(alternatives[i],_signed_difference(influence[ref],influence[i]),scale)
        # Each radius has score U = u_peak + sum_i w_i (u_i - u_peak).
        # Keep the small correction separate until the two peaks cancel.
        base={}
        tail={}
        centered=[(0,None)]*len(rows)
        for d,(_,peak,weights) in layout.items():
            base[d]=influence[peak]
            terms=[]
            for i,w in weights.items():
                if i==peak:
                    continue
                centered[i]=_signed_difference(influence[i],base[d])
                sign,z=centered[i]
                if sign:
                    terms.append((sign,z+w))
            tail[d]=paired._signed_sum(terms)
        delta={reference:(0,None)}
        for d in odds:
            delta[d]=paired._signed_sum((_signed_difference(base[reference],base[d]),
                                         _signed_difference(tail[reference],tail[d])))
            odds[d]=add(odds[d],delta[d],scale)
        # d log P(d) = U_d - sum_k P(k) U_k. The prior is fixed.
        mean=paired._signed_sum((a,z+layout[d][0]) for d,(a,z) in delta.items() if a)
        for d,difference in delta.items():
            radial=_signed_difference(mean,difference)
            gains[d]=add(gains[d],radial,scale)
            # log P(position) = log P(radius) + log P(position | radius).
            # Compute the full variance from paired effects, never a sum of variances.
            for i in layout[d][2]:
                local=_signed_difference(centered[i],tail[d])
                within[i]=add(within[i],local,scale)
                positions[i]=add(positions[i],paired._signed_sum((radial,local)),scale)

    def error(variance,fixed=False):
        status,se,logse=_mean_error(fixed,variance)
        return dict(status=status,standard_error=se,ln_standard_error=logse)

    entries=[]
    for d,(logp,_,weights) in layout.items():
        row=dict(distance_mm=d,log_probability=logp,log_probability_error=error(gains[d],len(layout)==1),
                 positions=[dict(id=ids[i],log_probability_error=error(positions[i]),
                                 within_radius_log_probability=w,within_radius_error=error(within[i],len(weights)==1))
                            for i,w in weights.items()])
        if d!=reference:
            row.update(log_odds=layout[reference][0]-logp,log_odds_error=error(odds[d]))
        for i,point in zip(weights,row['positions'],strict=True):
            if i in alternatives:
                point['log_odds_error']=error(alternatives[i])
        entries.append(row)
    return streams,entries,projected


def _distance_comparison(distribution,reference,primary,second,streams):
    """Compare posterior odds on the same support. Both runs use the same prior."""
    priors={r['distance_mm']:r['prior_mass'] for r in distribution}
    pairs=[]
    for a,b in zip(primary,second,strict=True):
        d=a['distance_mm']
        if d==reference:
            continue
        x,y=a['log_odds'],b['log_odds']
        sa,sb=(v['log_odds_error']['standard_error'] for v in (a,b))
        test=_comparison(x,y,sa,sb)
        prior=math.log(priors[reference])-math.log(priors[d])
        resolved=(test['mcse_at_most_one'] and test['within_two_mcse'] and x>2.*sa and y>2.*sb)
        pairs.append(dict(test,alternative_mm=d,prior_log_odds=prior,primary_log_odds=x,check_log_odds=y,
                          observation_log_change=x-prior,separated=resolved))
    status=studies.radial_status(distribution,pairs)
    return dict(reference_mm=reference,status=status,contrasts=pairs,primary=primary,
                independent_check=second,independent_streams=streams)


def _spatial_means(rows):
    """Average the radius itself, even when opposite directions cancel."""
    anchor=max(rows,key=lambda r:r['probability'])
    def coordinate(get):
        x=get(anchor)
        return x+math.fsum(r['probability']*(get(r)-x) for r in rows)
    return [coordinate(lambda r:r['source_mm'][i]) for i in range(3)]+[coordinate(lambda r:r['distance_mm'])]


def _spatial_masks(rows,regions):
    """Evaluate both integrations on the primary discrete regions."""
    positions=set(regions['position_set']['values'])
    radii=set(regions['distance_set_mm']['values'])
    interval=regions['distance_interval_mm']
    return dict(position_set=[p['id'] in positions for p in rows],
                distance_set_mm=[p['distance_mm'] in radii for p in rows],
                distance_interval_mm=[interval['lower_mm']<=p['distance_mm']<=interval['upper_mm'] for p in rows])


def _trigger_components(streams,parts,totals,axes,fixed):
    rows=[]
    for stream,values in zip(streams,parts,strict=True):
        errors={}
        for name,v,total,constant in zip(axes,values,totals[:4],fixed,strict=True):
            status,se,z=_mean_error(constant,v)
            share=None if constant or total is None or v is None else v-total
            errors[name]=dict(status=status,mcse_mm=se,ln_mcse_mm=z,ln_variance_fraction=share,
                              variance_fraction=(math.exp(share) or None) if share is not None else None)
        rows.append(dict(original_trigger_id=stream['stream'],draw_count=stream['original_count'],coordinates=errors))
    return rows


def _mean_integration_error(rows,groups,*,coupling,regions,independent=None):
    """Propagate log-factor error to the four means and the returned region masses.

    Each group is an independent numerical stream. Positions within a group
    share draws. Use the most probable position as a reference and subtract
    its signed influence before applying the softmax derivative.
    """
    library=coupling=='shared_forward_libraries'
    ids=[r['id'] for r in rows]
    ref=max(range(len(rows)),key=lambda i:rows[i]['log_probability'])
    values=[[*r['source_mm'],r['distance_mm']] for r in rows]
    logs=[r['log_probability'] for r in rows]
    axes=['x','y','z','distance']
    fixed=[len({v[k] for v in values})==1 for k in range(4)]
    gradients=[_mean_gradient(column,logs) for column in zip(*values,strict=True)]
    masks=_spatial_masks(rows,regions)
    gradients.extend(_mass_gradient(mask,logs) for mask in masks.values())
    variances=[None]*len(gradients)
    distribution=studies.distance_distribution(rows,include_prior=True)
    reference=max(distribution,key=lambda r:r['probability'])['distance_mm']
    pieces=[] if coupling=='shared_positions_within_original_trigger' else None
    streams,radial,projected=_radial_errors(rows,groups,coupling,reference,'log_probability',(variances,gradients,ref),pieces)
    covariance=_mean_covariance(axes,variances,fixed,projected)
    del projected
    errors={}
    for name,constant,var in zip(axes,fixed,variances[:4],strict=True):
        status,linear,logse=_mean_error(constant,var)
        errors[name]=dict(status=status,mcse_mm=linear,ln_mcse_mm=logse)
    mass_errors={}
    for (name,mask),var in zip(masks.items(),variances[4:],strict=True):
        status,se,logse=_mean_error(all(mask),var)
        mass_errors[name]=dict(mass=regions[name]['mass'],status=status,standard_error=se,ln_standard_error=logse)
    if library:
        return dict(kind='finite_library_first_order_mean_error',coupling=coupling,reference_id=ids[ref],
                    streams=streams,coordinates=errors,region_mass_errors=mass_errors,
                    distance_errors=radial,reference_mm=reference,mean_covariance=covariance,
                    scope='First-order empirical library sampling error in mm conditional on the saved populations, '
                          'fixed proposal and declared independent complete histories. Excludes numerical integration, '
                          'unsampled physics, library bias and experimental uncertainty.')
    other=[r['independent_log_probability'] for r in rows]
    check_variance=[None]*4
    check_gradients=[_mean_gradient(column,other) for column in zip(*values,strict=True)]
    second_pieces=[] if pieces is not None else None
    check_streams,second,projected=_radial_errors(rows,independent,coupling,reference,'independent_log_probability',
                                                 (check_variance,check_gradients,other.index(max(other))),second_pieces)
    check_rows=[dict(r,probability=math.exp(z)) for r,z in zip(rows,other,strict=True)]
    comparison_mm=dict(status='independent_linear_mass_underflow',coordinates=None)
    if all(r['probability'] for r in check_rows):
        coordinates={}
        for name,constant,var,x,y in zip(axes,fixed,check_variance,_spatial_means(rows),_spatial_means(check_rows),strict=True):
            status,se,logse=_mean_error(constant,var)
            first=errors[name]['mcse_mm']
            combined=math.hypot(first,se) if first is not None and se is not None else None
            coordinates[name]=dict(primary_mm=x,independent_mm=y,difference_mm=y-x,difference_mcse_mm=combined,
                                   independent_error=dict(status=status,mcse_mm=se,ln_mcse_mm=logse))
        comparison_mm=dict(status='same_observation_independent_integration',coordinates=coordinates,
                           mean_covariance=_mean_covariance(axes,check_variance,fixed,projected))
    comparison=_distance_comparison(distribution,reference,radial,second,check_streams)
    if pieces is not None:
        comparison_mm['trigger_components']=dict(primary=_trigger_components(streams,pieces,variances,axes,fixed),
            independent_check=_trigger_components(check_streams,second_pieces,check_variance,axes,fixed)
            if comparison_mm['coordinates'] else None)
    return dict(kind='primary_posterior_mean_integration_error',coupling=coupling,reference_id=ids[ref],
                distance_comparison=comparison,mean_comparison=comparison_mm,mean_covariance=covariance,
                streams=streams,coordinates=errors,region_mass_errors=mass_errors,
                scope='First-order Monte Carlo error of the primary posterior means in mm. '
                      'Keep separate from posterior spread, forward-library uncertainty, physical bias and coverage.')


def _log_probabilities(logs,masses):
    # Subtract the common likelihood offset before adding the prior, once.
    high=max(logs)
    weights=[(v-high)+math.log(p) for v,p in zip(logs,masses,strict=True)]
    best=max(weights)
    peak=weights.index(best)
    norm=math.log1p(math.fsum(math.exp(v-best) for i,v in enumerate(weights) if i!=peak))
    return [(w-best)-norm for w in weights]


def _centered_posterior(hypotheses,checks,masses,level):
    """Apply each prior once using contrasts with the first declared position."""
    ref=hypotheses[0]['source']['id']
    def logs(field):
        values={ref:0.}
        for row in checks['contrasts']:
            left,right=row['source_ids']
            if left==ref:
                values[right]=-row[field]
        return [values[h['source']['id']] for h in hypotheses]
    return _discrete_posterior(hypotheses,logs('primary_log_difference'),masses,level,logs('check_log_difference'))


def _discrete_posterior(points,logs,masses,level,independent_logs):
    """Keep the second integration separate on the same prior and observations."""
    rows=[]
    primary=_log_probabilities(logs,masses)
    other=_log_probabilities(independent_logs,masses)
    for h,prior,logp,check in zip(points,masses,primary,other,strict=True):
        rows.append(dict(h['source'],distance_mm=h['distance_from_crystal_center_mm'],
                         prior_mass=prior,log_probability=logp,probability=math.exp(logp) or None,
                         log_probability_change=logp-math.log(prior),
                         independent_log_probability=check))
    if any(r['probability'] is None for r in rows):
        return rows,None
    return rows,_spatial_summary(rows,level,include_prior=True)


def _radius_spread(rows,distances,mean,radius):
    """Separate the position variance within equal distances from variation of their means."""
    index={r['id']:r for r in rows}
    within=[]
    between=[]
    cross=[[],[],[]]
    tied=[]
    for item in distances:
        d,mass=item['distance_mm'],item['probability']
        points=[index[k] for k in item['ids']]
        if len(points)==1:
            centre=points[0]['source_mm']
        else:
            members=[dict(p,probability=p['probability']/mass) for p in points]
            centre=_spatial_means(members)[:3]
            # Form both terms as sums of squares, avoiding the subtraction
            # of two nearly equal second moments for a narrow distribution.
            local=math.fsum(p['probability']*math.dist(p['source_mm'],centre)**2 for p in members)
            within.append(mass*local)
            tied.append(dict(distance_mm=d,position_ids=item['ids'],probability=mass,mean_mm=centre,
                             position_rms_mm=math.sqrt(local)))
        between.append(mass*math.dist(centre,mean)**2)
        for i,terms in enumerate(cross):
            terms.append(mass*(centre[i]-mean[i])*(d-radius))
    return dict(within_distance_mm2=math.fsum(within),between_centres_mm2=math.fsum(between),
                distance_variance_mm2=math.fsum(r['probability']*(r['distance_mm']-radius)**2 for r in distances),
                position_distance_covariance_mm2=[math.fsum(t) for t in cross],tied_distances=tied)


def _spatial_summary(rows,level,*,include_prior=False):
    """Summarize normalized masses, including conditional slices of a joint grid."""
    distances=studies.distance_distribution(rows,include_prior=include_prior)
    *mean,radius=_spatial_means(rows)
    cov=[[math.fsum(r['probability']*(r['source_mm'][i]-mean[i])*(r['source_mm'][j]-mean[j])
                    for r in rows) for j in range(3)] for i in range(3)]
    sd=math.sqrt(math.fsum(r['probability']*(r['distance_mm']-radius)**2 for r in distances))
    uncertainty=dict(credible_mass=level,position_covariance_mm2=cov,distance_sd_mm=sd,
                     distance_interval_mm=_distance_interval(distances,level),
                     position_set=_credible(rows,'id',level),distance_set_mm=_credible(distances,'distance_mm',level))
    second=[dict(r,probability=math.exp(r['independent_log_probability'])) for r in rows]
    if any(not r['probability'] for r in second):
        second=[]
    radii=studies.distance_distribution(second)
    if include_prior:
        spread=_radius_spread(rows,distances,mean,radius)
        other=None
        if second:
            *centre,other_radius=_spatial_means(second)
            other=_radius_spread(second,radii,centre,other_radius)
        uncertainty['position_spread']=dict(primary=spread,independent_check=other)
    for name,items,field in (('position_set',second,'id'),('distance_set_mm',radii,'distance_mm'),
                             ('distance_interval_mm',radii,'distance_mm')):
        region=uncertainty[name]
        region['independent_integration']=_region_comparison(region,items,field,level)
    return dict(source_position_mm=mean,source_distance_mm=radius,distance_distribution=distances,
                uncertainty=uncertainty,uncertainty_status='conditional_discrete_posterior_only')


def _spatial_slice(rows,level):
    """Conditional position and radius for one state, keeping the two integrations separate."""
    for row in rows:
        row['probability']=math.exp(row['log_probability'])
    summary=_spatial_summary(rows,level)
    second=_spatial_means([dict(r,probability=math.exp(r['independent_log_probability'])) for r in rows])
    first=[*summary['source_position_mm'],summary['source_distance_mm']]
    axes={name:dict(primary_mm=x,independent_mm=y) for name,x,y in
          zip(('x','y','z','distance'),first,second,strict=True)}
    return dict(summary,positions=rows,means=axes)


def _spatial_pair(off,on,status):
    shift={name:{key:on['means'][name][key]-off['means'][name][key] for key in ('primary_mm','independent_mm')}
           for name in off['means']}
    return dict(status=status,absent=off,present=on,present_minus_absent=shift)


INCIDENCE=('direct','G4_Al','G4_AIR')
TERMINALS=('absorption','escape')
CELLS=tuple((family,branch) for family in INCIDENCE for branch in TERMINALS)
ENERGIES=('incident_keV','active_deposited_keV','passive_deposited_keV','outgoing_keV')


def _log_product(x,y):
    return None if x is None or y is None else x+y


def _binary_logs(yes,no):
    """Normalize both sides without subtracting a rounded probability from one."""
    if yes is None or no is None:
        return (None if yes is None else 0.,None if no is None else 0.)
    high=max(yes,no)
    norm=math.log1p(math.exp(min(yes,no)-high))
    return (yes-high)-norm,(no-high)-norm


def _probability_difference(x,y):
    return paired._difference(_log_product(x[0],y[1]),_log_product(x[1],y[0]))


def _energy_mix(items):
    """Pool conditional means and variances, keeping the variance within each component."""
    active=[(z,values) for z,values in items if z is not None]
    if not active:
        return None
    logs=_normalize_group([z for z,_ in active])
    weights=[math.exp(z) for z in logs]
    result={}
    for key in ENERGIES:
        terms=[values[key] for _,values in active]
        base=min(x for x,_ in terms)
        mean=base+math.fsum(p*(x-base) for p,(x,_) in zip(weights,terms,strict=True))
        var=math.fsum(p*(v+(x-mean)**2) for p,(x,v) in zip(weights,terms,strict=True))
        result[key]=mean,var
    return result


def _terminal_shares(term,read):
    """Use the saved physical ledger. Each escape row already includes its energy width."""
    if 'terminal' not in term:
        return {},{},0.
    import numpy as np
    _,factor=read(term['terminal'])
    bind=factor['bindings']
    _,original=read(bind['source'])
    _,physical=read(original['physical'])
    ledger=physical['nodes']
    W.require(physical['bindings']==original['bindings'] and len(ledger)==len(original['rows'])
              and all(all(p[k]==r[k] for k in ('branch','outgoing_keV','width_keV'))
                      for p,r in zip(ledger,original['rows'],strict=True)),
              'Keep the bound physical energy ledger for every original terminal node.')
    values=[dict(incident_keV=(term['incident_keV'],0.),**{key:(p[key],0.) for key in ENERGIES[1:]}) for p in ledger]
    residual=max(abs(p['energy_balance_residual_keV']) for p in ledger)
    with np.load(read(factor['evidence'],binary=True),allow_pickle=False) as packet:
        metadata=json.loads(packet['metadata_utf8'].tobytes())
    nodes=metadata['rows']
    W.require(metadata['bindings']==bind and bind['index']==term['index'] and
              len(nodes)==len(original['rows'])*len(bind['offsets']),
              'The period packet must cover the original terminal nodes and shifts.')
    for row,(node,offset) in zip(nodes,((v,j) for v in original['rows'] for j in bind['offsets']),strict=True):
        W.require(row['shift']==offset and row['pre_available'] and not row['numerator_unknown']
                  and not row['selection_unknown'] and row['branch'] in TERMINALS
                  and all(row[k]==node[k] for k in ('branch','outgoing_keV','width_keV','declared_draws')),
                  'Keep absorption and every escape energy on their own clocks and integration measure.')
    result={}
    energy={}
    for lane in ('numerator','selection'):
        name='log_'+lane
        high=max((r[name][0] for r in nodes if r[name][0] is not None),default=None)
        if high is None:
            continue
        parts=dict.fromkeys(TERMINALS)
        for r in nodes:
            value=r[name][0]
            if value is not None:
                parts[r['branch']]=paired._logadd(parts[r['branch']],value-high)
        # Both branches share the period divisor and outer weight. Restore
        # the saved path total after normalizing their relative shares.
        result[lane]=dict(zip(TERMINALS,_binary_logs(*parts.values()),strict=True))
        # The saved rows are node-major. Period shifts have identical
        # physics but can have different readout and acceptance weights.
        energy[lane]=_energy_mix((r[name][0],values[i//len(bind['offsets'])]) for i,r in enumerate(nodes))
    return result,energy,residual


def _route_partition(masses):
    """Unnormalized mass and its complement, including tiny or absent classes."""
    right=None
    tails={}
    for key in reversed(masses):
        tails[key]=right
        right=paired._logadd(right,masses[key])
    left=None
    for key,value in masses.items():
        yield key,value,paired._logadd(left,tails[key])
        left=paired._logadd(left,value)


def _route_partitions(masses,lines):
    families,terminals,cells=map(dict.fromkeys,(INCIDENCE,TERMINALS,CELLS))
    energy=dict.fromkeys(lines)
    for (line,f,b),v in masses.items():
        families[f]=paired._logadd(families[f],v)
        terminals[b]=paired._logadd(terminals[b],v)
        cells[f,b]=paired._logadd(cells[f,b],v)
        energy[line]=paired._logadd(energy[line],v)
    for partition in (families,terminals,cells):
        yield from _route_partition(partition)
    if len(lines)>1:
        yield from _route_partition(energy)
        yield from _route_partition(masses)


# States 0..3 encode the presence of passive scattering (bit 0) and
# escape (bit 1) on distinct photons. State 4 means that at least one
# photon did both, regardless of any other photon in the group.
GROUP_PATHS=('direct_absorbed','passive_only','escape_only','distinct_photons_only','same_photon')
GROUP_QUERIES={name:(i,) for i,name in enumerate(GROUP_PATHS)}
GROUP_QUERIES.update(any_passive=(1,3,4),any_escape=(2,3,4),both=(3,4))
_EMPTY_GROUP=(0.,None,None,None,None)


def _normalize_group(masses):
    high=max((x for x in masses if x is not None),default=None)
    if high is None:
        return tuple(masses)
    peak=masses.index(high)
    norm=math.log1p(math.fsum(math.exp(x-high) for i,x in enumerate(masses) if i!=peak and x is not None))
    return tuple(None if x is None else (x-high)-norm for x in masses)


def _join_paths(left,right):
    """Combine disjoint trigger lists at one position, retaining a shared-photon occurrence."""
    totals=[None]*len(GROUP_PATHS)
    for i,a in enumerate(left):
        if a is None:
            continue
        for j,b in enumerate(right):
            if b is not None:
                k=4 if i==4 or j==4 else i|j
                totals[k]=paired._logadd(totals[k],a+b)
    return _normalize_group(totals)


def _join_lines(left,right):
    """The last state contains all groups with at least two distinct emission lines."""
    if left is None or right is None:
        return right if left is None else left
    # A mixed left side stays mixed. Otherwise sum the right side
    # outside that one line directly, retaining small complementary mass.
    mixed=left[-1] if any(x is not None for x in right) else None
    same=[]
    for i,match,other in _route_partition(dict(enumerate(right))):
        if i==len(right)-1:
            break
        same.append(_log_product(left[i],match))
        mixed=paired._logadd(mixed,_log_product(left[i],other))
    return _normalize_group([*same,mixed])


def _group_binary(masses,key):
    yes=no=None
    states=(key[1],) if isinstance(key,tuple) else GROUP_QUERIES[key]
    for i,x in enumerate(masses):
        if i in states:
            yes=paired._logadd(yes,x)
        else:
            no=paired._logadd(no,x)
    return _binary_logs(yes,no)


def _group_paths(parts,ids,lane,kind='group'):
    """Replace just one trigger by one of its own draws for each paired influence."""
    join,empty=(_join_lines,None) if kind=='lines' else (_join_paths,_EMPTY_GROUP)
    prefix=[empty]
    for tid in ids:
        prefix.append(join(prefix[-1],parts[tid][lane,kind][0]))
    suffix=empty
    varied={}
    for i in reversed(range(len(ids))):
        tid=ids[i]
        mean,draws=parts[tid].pop((lane,kind))
        other=join(prefix[i],suffix)
        varied[tid]=[join(other,row) for row in draws]
        suffix=join(mean,suffix)
    return prefix[-1],varied


def _incidence_fractions(phase,source,moment,lines,read,*,group_lines=False):
    """Keep each weighted line and every terminal outcome inside its spatial draw."""
    tid=moment['original_trigger_id']
    triples=[(line,f,b) for line in lines for f,b in CELLS]
    parts={}
    groups={lane:([None]*len(GROUP_PATHS),[]) for lane in ('numerator','selection')}
    energy={lane:[] for lane in groups}
    closure=0.
    for t,outer in enumerate(moment['outer_terms']):
        masses={lane:dict.fromkeys(triples) for lane in ('numerator','selection')}
        terms={lane:[] for lane in groups}
        for index in outer['term_indices']:
            row=phase[index]
            W.require((row['index'],row['source_id'],row['original_trigger_id'],row['sample_index'])==(index,source,tid,t),
                      'Keep the period-summed route with its original source, trigger and draw.')
            shares,ledger,residual=_terminal_shares(row,read)
            closure=max(closure,residual)
            for lane,cells in masses.items():
                value=row['log_'+lane][0]
                if value is None:
                    continue
                # log_outer_weight in this term already includes the emitted line mass.
                shifted=value-moment['log_offsets'][lane]
                terms[lane].append((shifted,ledger[lane]))
                for branch,share in shares[lane].items():
                    cell=row['incident_keV'],row['family'],branch
                    cells[cell]=paired._logadd(cells[cell],_log_product(shifted,share))
        for lane,cells in masses.items():
            energy[lane].append(_energy_mix(terms[lane]))
            total,draws=groups[lane]
            joint=[None]*len(GROUP_PATHS)
            for (_,family,branch),value in cells.items():
                if value is None:
                    continue
                # No single trigger can supply the distinct-photons state.
                state=(0 if branch=='absorption' else 2) if family=='direct' else (1 if branch=='absorption' else 4)
                joint[state]=paired._logadd(joint[state],value)
                total[state]=paired._logadd(total[state],value)
            draws.append(_normalize_group(joint))
            for query,u,v in _route_partitions(cells,lines):
                parts.setdefault((lane,query),[]).append((u,v))
    result={(lane,'group'):(_normalize_group(total),draws) for lane,(total,draws) in groups.items()}
    result['energy_closure_keV']=closure
    for lane,draws in energy.items():
        field='ln_normalized_numerator' if lane=='numerator' else 'ln_normalized_denominator'
        records=list(zip(moment['rows'],draws,strict=True))
        mean=_energy_mix((r[field],d) for r,d in records)
        for key,(x,v) in mean.items():
            column=[]
            for r,d in records:
                delta=d[key][0]-x if r[field] is not None else 0.
                column.append((1 if delta>0 else -1,r[field]+math.log(abs(delta))) if delta else (0,None))
            result[lane,key]=(x,v,column)
    if group_lines:
        for lane in groups:
            by_line=[parts[lane,e] for e in lines]
            totals=[None]*len(lines)
            draws=[]
            for row in zip(*by_line,strict=True):
                for i,(v,_) in enumerate(row):
                    totals[i]=paired._logadd(totals[i],v)
                draws.append(_normalize_group([*(v for v,_ in row),None]))
            result[lane,'lines']=(_normalize_group([*totals,None]),draws)
    for key,pieces in parts.items():
        normalized='ln_normalized_numerator' if key[0]=='numerator' else 'ln_normalized_denominator'
        yes=no=None
        for u,v in pieces:
            yes,no=paired._logadd(yes,u),paired._logadd(no,v)
        fraction=_binary_logs(yes,no)
        influence=[]
        for pair,r in zip(pieces,moment['rows'],strict=True):
            draw=_binary_logs(*pair)
            sign,z=_probability_difference(draw,fraction)
            influence.append((sign,z+r[normalized]) if sign and r[normalized] is not None else (0,None))
        result[key]=(fraction,influence)
    return result


def _route_target(parts,moments,ids,selected,family,lane):
    if selected is not None:
        mass,column=parts[selected][lane,family]
        return mass,{selected:column}
    joint,draws=parts[None][(lane,'lines') if isinstance(family,tuple) else lane]
    fraction=_group_binary(joint,family)
    normalized='ln_normalized_numerator' if lane=='numerator' else 'ln_normalized_denominator'
    effects={}
    for tid in ids:
        column=[]
        for states,r in zip(draws[tid],moments[tid]['rows'],strict=True):
            sign,z=_probability_difference(_group_binary(states,family),fraction)
            column.append((sign,z+r[normalized]) if sign and r[normalized] is not None else (0,None))
        effects[tid]=column
    return fraction,effects


def _paired_changes(variances,left,right,scale):
    for k,(a,z) in enumerate((left,right,_signed_difference(left,right))):
        if a:
            variances[k]=paired._logadd(variances[k],2.*z-scale)


def _route_error(variance):
    status,se,z=_mean_error(False,variance)
    return dict(status=status,standard_error=se,ln_standard_error=z)


def _photon_pair_share(points,ids,n,partition,lane):
    """Given both processes, compare a shared photon with distinct photons only."""
    names=('same_photon','distinct_photons_only')
    states=[partition[key][lane] for key in names]
    missing=[sid for sid,*_ in points if any(sid in r['one_sided_position_ids'] for r in states)]
    if missing:
        return dict(status='one_sided_numerical_support',one_sided_position_ids=missing)
    stages=('readout','selection')
    totals=[[r[stage+'_log_masses'][0] for r in states] for stage in stages]
    logs=[_binary_logs(*pair) for pair in totals]
    odds=[math.fsum((a,-b)) for a,b in totals]
    log_vars=[None]*3
    prob_vars=[None]*3
    scale=math.log(n)+math.log(n-1)
    for tid in ids:
        for t in range(n):
            post=[]
            base=[]
            for _,weight,prior,moments,parts in points:
                q,qd=parts[None]['numerator']
                b,bd=parts[None]['selection']
                row=moments[tid]['rows'][t]
                x,y=row['ln_normalized_numerator'],row['ln_normalized_denominator']
                for j,(k,sign) in enumerate(((4,1),(3,-1))):
                    # In posterior odds the common spatial normalizer cancels.
                    # Keep each position's own selection factor in both terms.
                    u=qd[tid][t][k]
                    if x is not None and u is not None:
                        post.append((sign,math.fsum((weight,x,u,-totals[0][j]))))
                    if y is not None:
                        post.append((-sign,math.fsum((weight,y,q[k],-totals[0][j]))))
                        # The selected position prior is fixed. Only the
                        # conditional path share changes in this lane.
                        direction,z=paired._difference(bd[tid][t][k],b[k])
                        if direction:
                            base.append((sign*direction,math.fsum((prior,y,z,-totals[1][j]))))
            effects=[paired._signed_sum(column) for column in (post,base)]
            _paired_changes(log_vars,*effects,scale)
            slopes=[(a,math.fsum((z,*pair))) if a else (0,None)
                    for (a,z),pair in zip(effects,logs,strict=True)]
            _paired_changes(prob_vars,*slopes,scale)
    out=dict(status='conditional_empirical_only')
    for i,stage in enumerate(stages):
        out[stage]=dict(log_probability=logs[i][0],probability=math.exp(logs[i][0]) or None,
                        probability_error=_route_error(prob_vars[i]),log_odds=odds[i],odds_error=_route_error(log_vars[i]))
    a,z=_probability_difference(*logs)
    out['change']=dict(probability=(a*math.exp(z) or None) if a else 0.,probability_error=_route_error(prob_vars[2]),
                       log_odds=odds[0]-odds[1],odds_error=_route_error(log_vars[2]))
    return out


def _compare_photon_share(results):
    first,second=results['primary'],results['independent_check']
    if any(r['status']!='conditional_empirical_only' for r in (first,second)):
        results['status']='one_sided_numerical_support'
        return
    comparisons={}
    for stage in ('readout','selection','change'):
        x,y=first[stage],second[stage]
        comparisons[stage]=_comparison(x['log_odds'],y['log_odds'],
                                      x['odds_error']['standard_error'],y['odds_error']['standard_error'])
    results.update(comparisons=comparisons,status='conditional_empirical_only' if all(
        c['within_two_mcse'] and c['mcse_at_most_one'] for c in comparisons.values()) else 'numerically_unresolved')


def _route_estimate(points,ids,n,selected,family):
    """Propagate selection, path fraction and common position effects on each original draw."""
    groups=[]
    observed=[None,None]
    accepted=[None,None]
    one_sided=[]
    for sid,weight,prior,moments,parts in points:
        q,dq=_route_target(parts,moments,ids,selected,family,'numerator')
        b,db=_route_target(parts,moments,ids,selected,family,'selection')
        if None in q or None in b:
            one_sided.append(sid)
        for i in range(2):
            observed[i]=paired._logadd(observed[i],_log_product(weight,q[i]))
            accepted[i]=paired._logadd(accepted[i],_log_product(prior,b[i]))
        groups.append((weight,prior,moments,q,dq,db))
    observed=_binary_logs(*observed)
    accepted=_binary_logs(*accepted)
    variances=_route_variances(groups,ids,n,observed,_probability_difference)
    def probability(mass):
        return 0. if mass[0] is None else math.exp(mass[0]) or None
    sign,z=_probability_difference(observed,accepted)
    return dict(after_readout=probability(observed),after_selection=probability(accepted),
                readout_log_masses=observed,selection_log_masses=accepted,
                change=(sign*math.exp(z) or None) if sign else 0.,change_sign=sign,ln_abs_change=z,
                readout_error=_route_error(variances[0]),selection_error=_route_error(variances[1]),change_error=_route_error(variances[2]),
                one_sided_position_ids=one_sided)


def _route_variances(groups,ids,n,observed,difference):
    """Join local and common-position effects before squaring each original draw."""
    variances=[None]*3
    scale=math.log(n)+math.log(n-1)
    for tid in ids:
        # A different trigger affects this route through the common position.
        columns=[]
        for weight,prior,moments,q,dq,db in groups:
            sign,z=difference(q,observed)
            columns.append((weight,prior,moments[tid]['rows'],sign,z,dq.get(tid),db.get(tid)))
        for t in range(n):
            post=[]
            base=[]
            for weight,prior,rows,sign,z,x,y in columns:
                r=rows[t]
                if sign and r['influence_sign']:
                    post.append((sign*r['influence_sign'],weight+z+r['ln_absolute_influence']))
                if x and x[t][0]:
                    post.append((x[t][0],weight+x[t][1]))
                if y and y[t][0]:
                    base.append((y[t][0],prior+y[t][1]))
            _paired_changes(variances,paired._signed_sum(post),paired._signed_sum(base),scale)
    return variances


def _energy_estimate(points,ids,n,selected,fixed_line):
    """Sum photon energies at fixed position before mixing common positions."""
    events=ids if selected is None else [selected]
    lanes={'numerator':[],'selection':[]}
    groups={key:[] for key in ENERGIES}
    residual=0.
    for _,weight,prior,moments,parts in points:
        residual=max(residual,*(parts[t]['energy_closure_keV'] for t in events))
        for lane,logp in (('numerator',weight),('selection',prior)):
            # Independence is conditional on the shared source. The
            # between-position contribution enters once in _energy_mix.
            stats={k:tuple(math.fsum(parts[t][lane,k][i] for t in events) for i in (0,1)) for k in ENERGIES}
            lanes[lane].append((logp,stats))
        for key in ENERGIES:
            columns=[{t:parts[t][lane,key][2] for t in events} for lane in lanes]
            groups[key].append((weight,prior,moments,lanes['numerator'][-1][1][key][0],*columns))
    observed,accepted=(_energy_mix(items) for items in lanes.values())
    def difference(x,y):
        return (1 if x>y else -1,math.log(abs(x-y))) if x!=y else (0,None)
    estimates={}
    for key in ENERGIES:
        mean,var=observed[key]
        baseline,basevar=accepted[key]
        errors=_route_variances(groups[key],ids,n,mean,difference)
        entry=dict(after_readout=mean,after_selection=baseline,change=mean-baseline,
                   readout_sd=math.sqrt(var),selection_sd=math.sqrt(basevar))
        for label,v in zip(('readout_error','selection_error','change_error'),errors,strict=True):
            status,se,z=_mean_error(fixed_line and key=='incident_keV',v)
            entry[label]=dict(status=status,standard_error=se,ln_standard_error=z)
        estimates[key]=entry
    return dict(components=estimates,max_abs_node_residual_keV=residual)


def _spatial_states(masses,key):
    if key=='photon_pair':
        # These are joint masses, not probabilities normalized within
        # each position. The chance of both processes depends on position.
        return masses[3],masses[4]
    yes,no=_group_binary(masses,key)
    return no,yes


def _path_position_inputs(points,key):
    columns=[]
    for _,weight,_,moments,parts in points:
        group,draws=parts[None][('numerator','lines') if isinstance(key,tuple) else 'numerator']
        columns.append((weight,_spatial_states(group,key),key,moments,draws))
    return columns


def _spatial_gradients(location,field):
    """Differentiate both conditional means, their shift and the original region masses."""
    models=[location['absent'],location['present']]
    sites=models[0]['positions']
    size=len(sites)
    axes=list(models[0]['means'])
    values=[[*r['source_mm'],r['distance_mm']] for r in sites]
    gradients=[]
    fixed=[]
    outputs=[]
    shifts={name:{} for name in axes}
    refs=[]
    for state,model in enumerate(models):
        logs=[p[field] for p in model['positions']]
        refs.append(max(range(size),key=logs.__getitem__))
        def add(target,constant,gradient):
            column={i+size*state:v for i,v in enumerate(gradient) if v[0]}
            outputs.append(target)
            fixed.append(constant)
            gradients.append(column)
            return column
        for name,coords in zip(axes,zip(*values,strict=True),strict=True):
            terms=add(model['means'][name],len(set(coords))==1,_mean_gradient(coords,logs))
            shifts[name].update({i:(a if state else -a,z) for i,(a,z) in terms.items()})
        regions=model['uncertainty']
        for name,mask in _spatial_masks(sites,regions).items():
            add(regions[name],all(mask),_mass_gradient(mask,logs))
    for name,terms in shifts.items():
        outputs.append(location['present_minus_absent'][name])
        fixed.append(not terms)
        gradients.append(terms)
    return outputs,fixed,gradients,refs


def _path_position_errors(location,columns,ids,field,destination):
    """Project each paired original photon draw onto both states."""
    outputs,fixed,gradients,refs=_spatial_gradients(location,field)
    variances=[None]*len(outputs)
    for tid in ids:
        n=len(columns[0][3][tid]['rows'])
        scale=math.log(n)+math.log(n-1)
        for t in range(n):
            effects=[[],[]]
            for _,total,key,moments,draws in columns:
                r=moments[tid]['rows'][t]
                conditional=_spatial_states(draws[tid][t],key)
                for state in (0,1):
                    # Reweight the observed numerator only. Both physical
                    # alternatives retain the original selection denominator.
                    x=_log_product(r['ln_normalized_numerator'],conditional[state])
                    y=r['ln_normalized_denominator']
                    effects[state].append(paired._difference(None if x is None else x-total[state],y))
            centered=[_signed_difference(x,column[ref]) for column,ref in zip(effects,refs,strict=True) for x in column]
            _accumulate_variance(variances,gradients,centered,None,scale)
    for target,constant,var in zip(outputs,fixed,variances,strict=True):
        status,se,z=_mean_error(constant,var)
        target[destination]=dict(status=status,standard_error=se,ln_standard_error=z)


def _conditional_positions(rows,lanes,level,status,kind):
    """Each column carries the marginal log weight and its two local log masses."""
    if status!='conditional_empirical_only':
        return dict(status=status)
    models=[]
    for state in (0,1):
        sites=[dict(id=p['id'],source_mm=p['source_mm'],distance_mm=p['distance_mm']) for p in rows]
        for field,columns in lanes.items():
            parts=[c[1][state] for c in columns]
            if None in parts:
                return dict(status='one_sided_numerical_support')
            # The common-source probability already contains the position prior.
            offset=max(parts)
            logs=_log_probabilities([(z-offset)+c[0] for z,c in zip(parts,columns,strict=True)],[1.]*len(sites))
            for site,x in zip(sites,logs,strict=True):
                if not math.exp(x):
                    return dict(status='conditional_mass_underflow')
                site[field]=x
        models.append(_spatial_slice(sites,level))
    return _spatial_pair(*models,kind)


def _path_positions(rows,ids,lanes,level,status):
    location=_conditional_positions(rows,lanes,level,status,'conditional_on_group_path')
    if 'present_minus_absent' not in location:
        return location
    for field,destination in (('log_probability','numerical_integration'),('independent_log_probability','independent_error')):
        _path_position_errors(location,lanes[field],ids,field,destination)
    return location


def _incident_paths(rows,primary,second,read,level):
    ids=primary['inputs']['selected_original_trigger_ids']
    _,plan=read(primary['inputs']['plan'])
    spec=plan['configuration']
    lines=spec['incident_lines_keV']
    emitted=[dict(incident_keV=e,mass=m) for e,m in zip(lines,spec['line_masses'],strict=True)]
    events=[]
    partition={k:{} for k in GROUP_PATHS if len(ids)>1 or k!='distinct_photons_only'}
    group,escape,both={},{},{}
    contrasts={'any_passive':group,'any_escape':escape,'both':both}
    group_lines=None
    energy={}
    if len(lines)>1 and len(ids)>1:
        uniform=[dict(incident_keV=e,estimate={}) for e in lines]
        group_lines=dict(uniform=uniform,mixed={})
        contrasts['lines',len(lines)]=group_lines['mixed']
    location_inputs={k:{} for k in contrasts}
    if len(ids)>1:
        location_inputs['photon_pair']={}
        both['same_given_both']={}
    outputs=[(None,key,item) for key,item in {**contrasts,**partition}.items()]
    if group_lines:
        outputs.extend((None,('lines',i),entry['estimate']) for i,entry in enumerate(uniform))
    for tid in ids:
        paths={k:{} for k in INCIDENCE}
        terminals={k:{} for k in TERMINALS}
        joint=[dict(family=f,terminal=b,estimate={}) for f,b in CELLS]
        mixture=[]
        if len(lines)>1:
            for energy in lines:
                cells=[dict(family=f,terminal=b,estimate={}) for f,b in CELLS]
                estimate={}
                mixture.append(dict(incident_keV=energy,estimate=estimate,joint=cells))
                outputs.append((tid,energy,estimate))
                outputs.extend((tid,(energy,c['family'],c['terminal']),c['estimate']) for c in cells)
        events.append(dict(original_trigger_id=tid,paths=paths,terminals=terminals,joint=joint,lines=mixture))
        outputs.extend((tid,k,item) for k,item in (*paths.items(),*terminals.items()))
        outputs.extend((tid,(c['family'],c['terminal']),c['estimate']) for c in joint)
    for lane,run,field in (('primary',primary,'log_probability'),('independent_check',second,'independent_log_probability')):
        _,phase=read(run['inputs']['phase_result'])
        n=run['inputs']['original_draws_per_event']
        points=[]
        for point,h in zip(rows,run['hypotheses'],strict=True):
            sid=point['id']
            moments={r['original_trigger_id']:r for r in h['period_sum']['paired_errors']}
            parts={tid:_incidence_fractions(phase['rows'],sid,moments[tid],lines,read,group_lines=bool(group_lines))
                   for tid in ids}
            parts[None]={k:_group_paths(parts,ids,k) for k in ('numerator','selection')}
            if group_lines:
                for k in ('numerator','selection'):
                    parts[None][k,'lines']=_group_paths(parts,ids,k,'lines')
            points.append((sid,point[field],math.log(point['prior_mass']),moments,parts))
        for selected,key,item in outputs:
            item[lane]=_route_estimate(points,ids,n,selected,key)
        for event in events:
            event.setdefault('energy',{})[lane]=_energy_estimate(points,ids,n,event['original_trigger_id'],len(lines)==1)
        if len(ids)>1:
            energy[lane]=_energy_estimate(points,ids,n,None,len(lines)==1)
        if len(ids)>1:
            both['same_given_both'][lane]=_photon_pair_share(points,ids,n,partition,lane)
        for key,lanes in location_inputs.items():
            lanes[field]=_path_position_inputs(points,key)
    for _,_,item in outputs:
        first,check=item['primary'],item['independent_check']
        item['status']='conditional_empirical_only'
        if first['one_sided_position_ids'] or check['one_sided_position_ids']:
            item['status']='one_sided_numerical_support'
            continue
        for name,error in (('after_readout','readout_error'),('after_selection','selection_error'),('change','change_error')):
            u,v=first[error]['standard_error'],check[error]['standard_error']
            if None in (u,v,first[name],check[name]):
                item['status']='unavailable_numerical_precision'
                break
            if abs(first[name]-check[name])>2.*math.hypot(u,v):
                item['status']='numerical_disagreement'
                break
    for key,item in contrasts.items():
        item['locations']=_path_positions(rows,ids,location_inputs[key],level,item['status'])
    if len(ids)>1:
        _compare_photon_share(both['same_given_both'])
        relevant=(both,partition['distinct_photons_only'],partition['same_photon'])
        status=next((v['status'] for v in relevant if v['status']!='conditional_empirical_only'),both['status'])
        both['photon_locations']=_path_positions(rows,ids,location_inputs['photon_pair'],level,status)
    return dict(events=events,emitted_lines=emitted,group_lines=group_lines,group_energy=energy,
                at_least_one_passive=group,at_least_one_escape=escape,
                group_paths=partition,passive_and_escape=both,
                scope='Isolated photons at one common position, conditional on pre frames and selection. '
                      'The recorded codes update both the path fractions and the position weights. '
                      'Errors exclude shared quadrature bias. One-sided samples cannot establish physical certainty.')


def summarize(root,declaration,read):
    _,spec=read(declaration)
    W.require(spec['kind']==KIND+'_declaration' and set(spec)=={'kind','primary','independent_check','conditioned_prior'},
              'Bind one primary common-source result, an independent check and the selected-group prior.')
    def load(item):
        W.require(set(item)=={'ref','sha256'} and item['sha256'],'Bind a saved common-source result by SHA256.')
        _,result=read(item)
        W.require(result['kind']==studies.INCIDENT_SOURCE
                  and studies._incident_source_identity(root,None,result,read)=='bound',
                  'Use a complete common-source result with its original and period-summed evidence.')
        return result
    a=load(spec['primary'])
    b=None if spec['independent_check'] is None else load(spec['independent_check'])
    inputs=a['inputs']
    points=inputs['source_points']
    masses=_prior(spec['conditioned_prior'],points)
    checks,reasons=_eligibility(a,b,read)
    if masses is None:
        reasons.append('missing_explicit_conditioned_prior')
    if len(points)<2 or len({tuple(p['source_mm']) for p in points})!=len(points):
        reasons.append('insufficient_distinct_source_positions')
    summary=dict(original_ids=inputs['selected_original_trigger_ids'],source_position_mm=None,source_distance_mm=None,
                 quadrature_bias='unassessed_fixed_rule',calibrated_coverage=False,
                 uncertainty=None,uncertainty_status='unavailable',distance_distribution=None,ranked=False,
                 unresolved_pairs=[c['source_ids'] for c in checks['contrasts'] if not c['separated']])
    rows=[]
    if not reasons:
        rows,estimate=_centered_posterior(a['hypotheses'],checks,masses,spec['conditioned_prior']['credible_mass'])
        if estimate is None:
            reasons.append('posterior_linear_mass_underflow')
        else:
            estimate['position_comparison']=studies.position_comparison(rows,checks['contrasts'])
            estimate['incident_paths']=_incident_paths(rows,a,b,read,spec['conditioned_prior']['credible_mass'])
            def groups(run):
                for i,tid in enumerate(inputs['selected_original_trigger_ids']):
                    moments={h['source']['id']:h['period_sum']['paired_errors'][i] for h in run['hypotheses']}
                    W.require(all(m['original_trigger_id']==tid for m in moments.values()),
                              'Keep each original spatial draw paired across positions within its own trigger.')
                    yield tid,moments
            estimate['uncertainty']['numerical_integration']=_mean_integration_error(
                rows,groups(a),coupling='shared_positions_within_original_trigger',
                regions=estimate['uncertainty'],independent=groups(b))
            summary.update(estimate)
    summary.update(status='unavailable_finite_source' if reasons else 'conditional_finite_source_only',
                   reasons=list(dict.fromkeys(reasons)))
    return dict(kind=KIND,status=summary['status'],declaration=declaration,primary=spec['primary'],
                independent_check=spec['independent_check'],inputs=inputs,checks=checks,positions=rows,summary=summary,
                source_sha256=W.sha(__file__),new_native=0,new_transport=0,new_adc=0,new_draws=0,new_selection=0,scope=SCOPE)


def run(root,declaration,output):
    root=Path(root).resolve()
    output=Path(output).resolve()
    W.require(output.is_relative_to(root/'.local') and output.suffix=='.json','Use a project-local JSON result.')
    read=studies._reader(root)
    if output.exists():
        result=W.read(output)
        W.require(result['kind']==KIND and result['declaration']==declaration,'Preserve the existing analysis.')
        studies._finite_source_identity(root,None,result,read)
    else:
        result=summarize(root,declaration,read)
        W.write(output,result,fresh=True)
    return dict(ref=output.relative_to(root).as_posix(),sha256=W.sha(output))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    path=args.declaration.resolve()
    W.require(path.is_relative_to(W.ROOT),'Use an explicit declaration within this project.')
    item=dict(ref=path.relative_to(W.ROOT).as_posix(),sha256=W.sha(path))
    print(json.dumps(run(W.ROOT,item,args.output),allow_nan=False))
