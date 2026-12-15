"""Compare positions of one family on a complete, shared population readout.

Each alternative has its own actual forward library. The observation includes
all pre frames and all original anchors. A second numerical integration at each
position checks precision conditional on the same empirical mark libraries.
"""
from __future__ import annotations

import argparse
from itertools import combinations
import json
import math
from pathlib import Path

import gegi_cascade_physics_identity as cascade
import gegi_incident_finite_source as finite
import gegi_population_activity_profile as rates
import gegi_population_deposits as deposits
import gegi_population_library_error as library
import gegi_study_artifacts as studies
import scenario_workflow as W

KIND=studies.POPULATION_POSITION
PRIOR='exhaustive_positions_given_joint_anchor_selection'
LANES=('primary','independent_check')
SCOPE=('One designated source position in a shared finite population. All original pre frames enter the '
       'ADC union as observations. The prior conditions on joint fixed-anchor acceptance. The independent '
       'integration checks sampling error on the same empirical libraries. Library uncertainty requires '
       'a separate explicit sampling law. Model discrepancy and experimental coverage remain unassessed. '
       'No continuous spatial estimate.')
FIXED_SCOPE=('The designated coordinates are known inputs in world mm. The complete readout shares '
             'one rate model. Any rate prior precedes anchor selection. '
             'The second integration uses the same data and empirical libraries. '
             'No location estimate or experimental coverage is inferred.')


def _without(record,*keys):
    return {k:v for k,v in record.items() if k not in keys}


def _readout(result):
    # Keep the selector, clocks, observation, quiet initial state, noise,
    # ADC scales, native operator and producer identity. Only the physical
    # target reference is replaced by the explicit family comparison below.
    return W.digest(_without(result['common_measure'],'physical_target_population'))


def _physical_design(root,read,group,result,estimate,libraries,cache):
    _,target=read(result['target_population'])
    _,parent=read(target['parent_population'])
    W.require(target['clock']==parent['clock']=='acquisition_absolute_ns',
              'Use one absolute acquisition clock for all decays, emissions and inventory.')
    sources={s['id']:s for s in parent['sources']}
    W.require(len(sources)==len(parent['sources']) and sources.keys()>=group.keys(),
              'Bind each moving parent to the original source population.')
    laws=[]
    moving=[]
    issues=[]
    family_positions=[]
    native=result['common_measure']['population_operator']['native_response_identity']
    for f,lib in zip(result['source_families'],libraries,strict=True):
        spec=f['specification']
        stock=f['family_kind']=='initial_inventory'
        owner=spec['associated_cs_source_id'] if stock else spec['id']
        varies=owner in group
        source=lib['source_contract']
        pose=lib['coordinate_transform']
        model=lib['model_contract']
        bounds=model['bounds_mm']
        W.require(model['coordinate_transform']==pose and model['coordinate_system']=='cartesian'
                  and len(bounds)==6 and all(bounds[i]<0. and bounds[i]==-bounds[i+1] for i in (0,2,4))
                  and pose['translation_global_mm']==[0,0,0] and lib['units']['deposits']['length']=='mm'
                  and lib['native_response_identity']==native,'Bind the same world-mm crystal centre and native response.')
        if stock:
            initial=lib['inventory_contract']
            W.require(owner in sources and source['id']=='ba137m_initial_inventory_v1'
                      and initial['source_id']=='cs137_point_decay_v1' and initial['cs137_activity_Bq']==sources[owner]['activity_Bq']
                      and initial['position_global_mm']==source['position_global_mm']
                      and W.digest(initial)==lib['inventory_contract_sha256']
                      and any(e['family_kind']=='new_parent' and e['family_id']==owner and e['source_id']==initial['source_id']
                              and e['source_position_global_mm']==initial['position_global_mm'] for e in result['source_families']),
                      'Bind the original Ba stock to its actual Cs source, rate and position.')
        else:
            unit='emitted_photons_per_second' if source['id']=='gegi_mono_gamma_v1' else 'activity_Bq'
            W.require(unit in spec and len(set(spec)&{'activity_Bq','emitted_photons_per_second'})==1
                      and finite._finite(spec[unit]) and spec[unit]>=0.,'Keep the declared rate in its physical unit.')
            if varies and spec[unit]==0.:
                issues.append('zero_rate_designated_source')
            family_positions.append(dict(id=owner,source_id=source['id'],source_mm=source['position_global_mm'],
                                         unit=unit,baseline_rate=spec[unit]))
        if not varies:
            laws.append(dict(family_id=f['family_id'],fixed_specification=spec))
            continue
        provenance=lib['provenance']
        inputs=provenance['transport_inputs']
        if f['library']['sha256'] not in cache:
            for file in ('geometry.gdml','truth.lh5'):
                read(inputs[file],binary=True)
            cache[f['library']['sha256']]=cascade.from_library(root,lib)
        physics=cache[f['library']['sha256']]
        if physics['status']!='known':
            issues.append('unknown_cascade_settings')
        moving.append(dict(family_id=f['family_id'],family_kind=f['family_kind'],library=f['library'],
                           records=lib['records'],truth=inputs['truth.lh5'],position_mm=source['position_global_mm'],
                           initial_mark_count=lib['initial_parent_count'],cascade_status=physics['status']))
        # Original isotope metadata, actual rates, original family labels,
        # active detector geometry, transport law and all competing sources
        # stay fixed. Only the declared group and its associated inventories move.
        laws.append(dict(family_id=f['family_id'],family_kind=f['family_kind'],specification=_without(spec,'library'),
                         source=_without(source,'position_global_mm'),units=lib['units'],transform=pose,detector=model,
                         temporal_contract=lib.get('temporal_contract'),geometry_sha256=inputs['geometry.gdml']['sha256'],
                         materials=provenance['material_tables'],physics=provenance['physics'],
                         runtime=provenance['runtime']['packages'],cascade=physics.get('comparison_identity'),
                         inventory=_without(initial,'position_global_mm') if stock else None))
    rates=None
    if 'joint_rate_prior' in estimate:
        rates=dict(joint_rate_prior=estimate['joint_rate_prior'])
    elif estimate is not result:
        rates=dict(nuclei=estimate['source_activities_Bq'],photons=estimate.get('photon_rates'))
        if 'component_ids' in estimate:
            rates['external_prior']=result['background_marginal']['prior']
    # The all-one point is the unmodified population law. A separately
    # integrated background or joint grid is never an all-one point.
    unchanged=(estimate.get('is_baseline') is True and 'component_ids' not in estimate
               and all(r['scale']==1. for r in estimate['source_activity_scales']+estimate.get('photon_rate_scales',[])))
    signature=dict(readout=_readout(result),clock=target['clock'],laws=laws,rates=None if unchanged else rates)
    return dict(design_sha256=W.digest(signature),readout_sha256=signature['readout'],moving_libraries=moving,
                physical_sources=family_positions,rates=rates,issues=issues)


def _evidence(root,read,declared,group,evidence,cache):
    if evidence is None:
        return dict(status='missing',binding=declared,issues=['missing_result'],log_ratio=None,mcse=None)
    result,data,error,streams,libraries=evidence
    design=_physical_design(root,read,group,result,data,libraries,cache)
    issues=design['issues']
    for row in data.get('inactive_support',[]):
        if not row['positive_numerator_rows'] or not row['positive_selection_rows']:
            issues.append('missing_sample_support_for_inactive_source')
            break
    rows=streams['rows']
    seeds=[r['population_seed'] for r in rows]+[r['new_noise_seed'] if 'new_noise_seed' in r else r['noise_seed'] for r in rows]
    rosters=[r['population_roster']['sha256'] for r in rows]
    if len(set(seeds))!=len(seeds) or len(set(rosters))!=len(rows):
        issues.append('reused_population_or_noise_stream')
    diagnostic=data['conditional_diagnostic']
    ratio=diagnostic['log_ratio_known_part']
    ln,ls=(data[k]['log_known_estimate'] for k in ('numerator','selection'))
    W.require(ratio==(None if ln is None or ls is None else ln-ls),
              'The saved conditional log ratio must agree with both original lane means.')
    upper=diagnostic['log_unknown_envelope_upper']
    lower=diagnostic['log_unknown_envelope_lower']
    if any(data[k]['unknown_population_ids'] for k in ('numerator','selection')) or diagnostic['unknown_contributions_present']:
        issues.append('unknown_population_contributions')
    if not finite._finite(ratio):
        issues.append('missing_known_ratio')
    elif ratio>0.:
        issues.append('estimated_cell_exceeds_joint_selection')
    if data['population_count']<2:
        issues.append('single_population')
    # Preserve any reported old uncertainty. Require the stable signed-log
    # estimate and both concentration records before numerical promotion.
    error=error or {}
    se=error.get('first_order_log_ratio_mcse')
    if (error.get('status')!='available_first_order_empirical_log_moment'
        or error.get('population_count')!=len(rows) or error.get('unknown_population_ids')
        or not finite._finite(se) or not 0.<se<=1.):
        issues.append('unresolved_paired_numerical_error')
    ess={}
    for k in ('numerator','selection'):
        ess[k]=data.get('concentration',{}).get(k,{}).get('effective_sample_size')
        if not finite._finite(ess[k]) or ess[k]<=1.:
            issues.append(k+'_concentration_unresolved')
    terms=None if issues else studies.population_ratio_terms(result,data,error)
    if terms and math.fsum(terms)>0.:
        issues.append('estimated_cell_exceeds_joint_selection')
    return dict(design,status='unresolved' if issues else 'finite_library_numerical_evidence',binding=declared,
                kind=result['kind'],target_population=result['target_population'],population_count=len(rows),
                noise_draws_per_population=result['noise_draws_per_population'],population_ids=[r['id'] for r in rows],
                seeds=seeds,roster_sha256=rosters,numerator=data['numerator'],selection=data['selection'],
                log_ratio=ratio,log_ratio_terms=terms,unknown_completion_bounds=[lower,upper],mcse=se,
                numerical_error=studies._pick(error,('status','reason','ln_empirical_first_order_log_ratio_mcse',
                    'linear_mcse_underflow','empirical_variance_is_zero','empirical_first_order_log_ratio_mcse')),
                effective_sample_size=ess)


def _distinct(a,b):
    return (set(a['seeds']).isdisjoint(b['seeds']) and set(a['roster_sha256']).isdisjoint(b['roster_sha256']))


def _compare(rows,admission,evidence,coupling):
    present=[(h['source']['id'],k,h[k]) for h in rows for k in LANES if h[k]['status']!='missing']
    reasons=[]
    same_design=len({e['design_sha256'] for _,_,e in present})==1
    if not same_design:
        reasons.append('missing_or_different_physical_design')
    admitted=(admission is not None and admission['observed_cell_admission']['observed_union_selected_at_all_original_anchors'] is True
              and all(_readout(admission)==v['readout_sha256'] for _,_,v in present))
    if not admitted:
        reasons.append('missing_or_incompatible_joint_anchor_admission')
    shared=[]
    pairing_issues=[]
    paired=coupling=='paired_by_population'
    moments={(h['source']['id'],k):record[k][2] for h,record in zip(rows,evidence,strict=True)
             for k in LANES if record[k] is not None}
    for (a,la,x),(b,lb,y) in combinations(present,2):
        if paired and la==lb:
            if (x['population_ids']!=y['population_ids'] or x['seeds']!=y['seeds']
                or x['noise_draws_per_population']!=y['noise_draws_per_population']
                or not set(x['roster_sha256']).isdisjoint(y['roster_sha256'])):
                pairing_issues.append([[a,la],[b,lb]])
        elif not _distinct(x,y):
            shared.append([[a,la],[b,lb]])
        if a==b:
            if x['moving_libraries']!=y['moving_libraries']:
                reasons.append('independent_check_changed_empirical_libraries')
        else:
            for field in ('library','records','truth'):
                if {m[field]['sha256'] for m in x['moving_libraries']} & {m[field]['sha256'] for m in y['moving_libraries']}:
                    reasons.append('reused_forward_history_at_different_positions')
    if shared:
        reasons.append('overlapping_numerical_streams')
    if pairing_issues:
        reasons.append('incompatible_population_pairing')
    comparisons=[]
    for h in rows:
        a,b=h['primary'],h['independent_check']
        for lane in LANES:
            reasons.extend(h[lane]['issues'])
        valid=not a['issues'] and not b['issues'] and _distinct(a,b) and a['moving_libraries']==b['moving_libraries'] and same_design
        delta=math.fsum(finite._subtract_terms(b['log_ratio_terms'],a['log_ratio_terms'])) if valid else None
        row=(finite._comparison(a['log_ratio'],b['log_ratio'],a['mcse'],b['mcse'],centered_delta=delta)
             if valid else finite._comparison(None,None,None,None))
        comparisons.append(dict(row,source_id=h['source']['id']))
        if not row['within_two_mcse'] or not row['mcse_at_most_one']:
            reasons.append('position_numerical_agreement_unresolved')
    contrasts=[]
    for a,b in combinations(rows,2):
        ids=[a['source']['id'],b['source']['id']]
        usable=not shared and not pairing_issues and same_design and admitted and all(not h[k]['issues'] for h in (a,b) for k in LANES)
        values=[]
        paired_errors={}
        for lane in LANES:
            x,y=a[lane],b[lane]
            if not usable:
                values.append((None,None))
                continue
            if paired:
                error=rates.paired_contrast_error(moments[ids[0],lane],moments[ids[1],lane],x['population_count'])
                paired_errors[lane]=error
                se=error['first_order_log_contrast_mcse']
            else:
                se=math.hypot(x['mcse'],y['mcse'])
            values.append((finite._subtract_terms(x['log_ratio_terms'],y['log_ratio_terms']),se))
        (left,eu),(right,ev)=values
        u,v=(math.fsum(left),math.fsum(right)) if usable else (None,None)
        delta=math.fsum(finite._subtract_terms(right,left)) if usable else None
        test=finite._comparison(u,v,eu,ev,centered_delta=delta)
        passed=test['within_two_mcse'] and test['mcse_at_most_one']
        separated=passed and abs(u)>2.*eu and abs(v)>2.*ev and (u>0.)==(v>0.)
        contrasts.append(dict(test,source_ids=ids,primary_log_difference=u,check_log_difference=v,separated=separated,
                              paired_errors=paired_errors))
        if not passed:
            reasons.append('position_contrast_unresolved')
    return dict(same_design=same_design,anchor_admitted=admitted,overlapping_streams=shared,
                numerical_coupling=coupling,incompatible_pairs=pairing_issues,
                joint=comparisons,contrasts=contrasts),reasons


def _inactive_points(profile,prior,baseline,read):
    """Take the exact Poisson zero-rate limit on the saved population measure."""
    extra=prior['components'][len(profile['points']):]
    if not extra:
        return profile,[]
    saved=read(profile['rate_profile'])[1] if profile['kind']==studies.POPULATION_RATE_SELECTION else profile
    zero=saved.get('zero_marginalization')
    families=(zero or saved['activity_measure'])['families']
    count='nonzero_deposit_count' if zero else 'complete_count'
    intensity='baseline_nonzero_integrated_intensity' if zero else 'baseline_integrated_intensity'
    grid=list(profile['points'])
    original={p['id']:p for p in grid}
    support=[]
    # The same roster occurs at every rate. A linked initial Ba death and
    # a new Cs parent both rule out zero activity for their shared owner.
    occupied=[frozenset(f['scale_source_id'] for f in r['family_counts'] if f[count])
              for r in baseline['population_rows']]
    high=max((r['log_weighted_selection'] for r in baseline['rows']
              if r['log_weighted_selection'] is not None),default=None)
    for component in extra:
        before=original[component['base_rate_id']]
        scales=rates._scales(before)
        off=studies.inactive_sources(component)
        # Initial inventory follows its Cs source but has its own count and
        # exposure. A stock death never becomes a second new-parent birth.
        affected=[f for f in families if f['scale_source_id'] in off]
        change=math.fsum(f[intensity]*scales[f['scale_source_id']] for f in affected)
        exposure=math.fsum(f[intensity] for f in affected)
        entries=[]
        kept=[]
        selection=[]
        n=0
        for row,census,active in zip(baseline['rows'],before['population_rows'],occupied,strict=True):
            # Positive count -> zero density. For zero count the old empty
            # process factor exp(-Lambda) drops out of both lanes.
            log_rn=None
            if active.isdisjoint(off):
                # Replace the affected terms directly. Adding a very large
                # exposure back to a rounded total could erase the rest.
                terms=[]
                for f in census['family_terms']:
                    if f['scale_source_id'] not in off:
                        terms.extend((f['count_log_scale'],-f['compensator_change']))
                log_rn=math.fsum([exposure,*terms])
                kept.append(census['id'])
                n+=row['log_weighted_numerator'] is not None
                if row['log_weighted_selection'] is not None:
                    # A common exposure cancels from concentration only.
                    selection.append(math.fsum([row['log_weighted_selection'],-high,*terms]))
            entries.append(dict(id=census['id'],log_radon_nikodym=log_rn))
        support.append(dict(id=component['id'],base_rate_id=before['id'],inactive_sources=off,
                            count_basis=count,removed_integrated_intensity=change,
                            supported_population_ids=kept,positive_numerator_rows=n,positive_selection_rows=len(selection)))
        selected=rates._concentration(selection,len(entries))
        grid.append(dict(id=component['id'],inactive_sources=off,population_rows=entries,
                         concentration=dict(selection=selected),
                         source_activity_scales=[dict(r,scale=0.) if r['source_id'] in off else r
                                                 for r in before['source_activity_scales']],
                         photon_rate_scales=[dict(r,scale=0.) if r['source_id'] in off else r
                                             for r in before.get('photon_rate_scales',[])]))
    return dict(profile,points=grid),support


def _integrate_rates(evidence,prior,read):
    """Marginalize one unknown shared rate vector before conditioning on the anchors."""
    weights=[math.log(r['mass']) for r in prior['components']]
    cache={}
    for lanes in evidence:
        for key in LANES:
            if lanes[key] is None:
                continue
            profile,baseline,_,streams,libraries=lanes[key]
            identifier=id(profile)
            if identifier not in cache:
                profile,support=_inactive_points(profile,prior,baseline,read)
                mixture=rates._rate_mixture(profile['points'],weights,baseline)
                mixture.update(id='integrated-joint-rates',joint_rate_prior=prior)
                if support:
                    mixture['inactive_support']=support
                mixture['numerical_error']=rates._grid_moment(mixture,baseline)
                cache[identifier]=profile,mixture
            profile,mixture=cache[identifier]
            lanes[key]=(profile,mixture,mixture['numerical_error'],streams,libraries)


def _rate_column(raw,counts,key='log_radon_nikodym'):
    """Center the saved weight and its rate correction together before rounding."""
    shifts=[c[key] for c in counts]
    # Absolute offsets cancel in the normalized influence. Keep both
    # parts of the offset for the later comparison across rate vectors.
    supported=(i for i,(x,z) in enumerate(zip(raw,shifts,strict=True)) if x is not None and z is not None)
    peak=max(supported,key=lambda i:raw[i]+shifts[i])
    base,change=raw[peak],shifts[peak]
    values=[None if x is None or z is None else math.fsum((x,-base,z,-change))
            for x,z in zip(raw,shifts,strict=True)]
    return values,(base,change)


def _rate_probabilities(totals,masses):
    # Use a complete vector as the reference, never a separately
    # maximized activity for each source. Include the prior just once.
    ref=max(totals,key=math.fsum)
    logs=[math.fsum(finite._subtract_terms(row,ref)) for row in totals]
    return finite._log_probabilities(logs,masses)


def _conditional_rates(evidence):
    """P(rate | position, observed codes). Admission is implied by those codes.

    The position factor has already conditioned on the mixed selection.
    A second division by each rate's selection would change the prior.
    """
    profile,mixed,_,_,_=evidence
    n=mixed['population_count']
    original=profile['points'][profile['baseline_grid_index']]
    known=[r['log_weighted_numerator'] for r in original['rows']]
    combined,_=_rate_column(known,mixed['population_rows'],'log_mixture_density_ratio')
    result=[]
    totals=[]
    components=mixed['joint_rate_prior']['components']
    for component,point in zip(components,profile['points'],strict=True):
        W.require(point['id']==component['id'] and not mixed['numerator']['unknown_population_ids']
                  and not mixed['selection']['unknown_population_ids'],
                  'Conditional strength needs the entire declared rate grid without unknown contributions.')
        values,offset=_rate_column(known,point['population_rows'])
        error=rates.paired.paired_log_moments(values,combined,count=n,unknown_population_ids=[])
        totals.append((*offset,rates.integral._logsum(values)))
        result.append(dict(id=point['id'],error=error,ess=rates._concentration(values,n)['effective_sample_size']))
    for r,z in zip(result,_rate_probabilities(totals,[c['mass'] for c in components]),strict=True):
        r['log_probability']=z
    return result


def _strength_checks(record):
    first,second=(_conditional_rates(record[k]) for k in LANES)
    checks=[]
    for a,b in zip(first,second,strict=True):
        W.require(a['id']==b['id'],'Use the same rate vector in both integrations.')
        a['independent_log_probability']=b['log_probability']
        match=finite._comparison(a['log_probability'],b['log_probability'],
                                 a['error']['first_order_log_ratio_mcse'],b['error']['first_order_log_ratio_mcse'])
        checks.append(dict(match,rate_id=a['id'],primary_ess=a['ess'],check_ess=b['ess'],
                           qualified=bool(min(a['ess'],b['ess'])>1. and match['mcse_at_most_one'] and match['within_two_mcse'])))
    contrasts=[]
    for i,j in combinations(range(len(first)),2):
        def contrast(rows):
            left,right=rows[i],rows[j]
            error=rates.paired_contrast_error(left['error'],right['error'],left['error']['population_count'])
            return left['log_probability']-right['log_probability'],error['first_order_log_contrast_mcse']
        u,eu=contrast(first)
        v,ev=contrast(second)
        match=finite._comparison(u,v,eu,ev)
        contrasts.append(dict(match,rate_ids=[first[i]['id'],first[j]['id']],
                              qualified=bool(match['mcse_at_most_one'] and match['within_two_mcse'])))
    return (first,second),dict(components=checks,contrasts=contrasts,qualified=all(r['qualified'] for r in checks+contrasts))


SPATIAL_ACTIVITY_SETS=(('position_set','position_id'),('distance_set_mm','distance_mm'))


def _choices(vectors):
    """Compare the primary mode with every other declared alternative."""
    ref=max(range(len(vectors)),key=lambda i:vectors[i]['probability'])
    top=vectors[ref]
    pairs=[]
    for i,v in enumerate(vectors):
        if i==ref:
            continue
        primary=math.log(top['probability'])-math.log(v['probability'])
        second=top['independent_log_probability']-v['independent_log_probability']
        pair=dict(alternative_index=i,primary_log_odds=primary,check_log_odds=second)
        if 'prior_mass' in top:
            prior=math.log(top['prior_mass'])-math.log(v['prior_mass'])
            pair.update(prior_log_odds=prior,change_from_prior=primary-prior)
        pairs.append(pair)
    return dict(vectors=vectors,reference_index=ref,contrasts=pairs)


def _spatial_activity_sets(model,joint,level,available):
    """Sum external photon rates within the same location and activity vector."""
    vectors={k:r['value'] for r in model['distribution'] for k in r['component_ids']}
    for name,field in SPATIAL_ACTIVITY_SETS:
        if len({r[field] for r in joint})==1:
            continue
        groups=studies.spatial_activity_cells(joint,vectors,field)
        primary=[dict(value=key,probability=math.fsum(c['probability'] for c in group))
                 for key,group in groups.items()]
        second=([dict(value=key,probability=math.fsum(math.exp(c['independent_log_probability']) for c in group))
                 for key,group in groups.items()] if available else [])
        region=finite._credible(primary,'value',level)
        probabilities={r['value']:r['probability'] for r in primary}
        region['member_probabilities']=[probabilities[v] for v in region['values']]
        region['independent_integration']=finite._region_comparison(region,second,'value',level)
        # Rank actual combinations. A pair of marginal modes can have
        # little joint mass. The rate law precedes selection whereas the
        # site prior follows it, so their product is not a joint prior.
        region['choice']=_choices([dict(row,independent_log_probability=rates.integral._logsum(
            [c['independent_log_probability'] for c in groups[row['value']]])) for row in primary])
        model[name]=region


def _strength_summary(axes,marginal,joint,level,families):
    summary=[]
    shares=[]
    totals=[]
    centered=[]
    alternate={r['id']:[] for r in marginal}
    for cell in joint:
        alternate[cell['rate_id']].append(math.exp(cell['independent_log_probability']))
    available=all(all(terms) for terms in alternate.values())
    other={key:math.fsum(terms) for key,terms in alternate.items()}
    for meta,values in axes:
        by_id={p['id']:x for p,x in zip(marginal,values,strict=True)}
        groups={}
        for r in marginal:
            groups.setdefault(by_id[r['id']],[]).append(r)
        distribution=[dict(value=x,probability=math.fsum(p['probability'] for p in entries))
                      for x,entries in sorted(groups.items())]
        # Physical rates and shares are nonnegative. Starting from the
        # minimum keeps small positive means when the off state dominates.
        reference=min(values)
        mean=reference+math.fsum(p['probability']*(by_id[p['id']]-reference) for p in marginal)
        offsets=[math.sqrt(p['probability'])*(by_id[p['id']]-mean) for p in marginal]
        record=dict(meta,distribution=distribution,
                    credible_set=finite._credible(distribution,'value',level) if len(distribution)>1 else None,
                    mean=mean,sd=math.hypot(*offsets),covariance_with_distance_in_rate_unit_mm=None)
        record['independent_mean']=(reference+math.fsum(other[k]*(x-reference) for k,x in by_id.items())
                                    if available else None)
        if record['credible_set']:
            second=([dict(value=x,probability=math.fsum(other[p['id']] for p in entries))
                    for x,entries in sorted(groups.items())] if available else [])
            region=record['credible_set']
            region['independent_integration']=finite._region_comparison(region,second,'value',level)
        if meta.get('aggregate'):
            totals.append(record)
        elif meta['unit']=='parent_activity_fraction':
            shares.append(record)
        else:
            summary.append(record)
            centered.append(offsets)
    pairs=[]
    for i,j in combinations(range(len(summary)),2):
        left,right=summary[i],summary[j]
        a,b=left['sd'],right['sd']
        pairs.append(dict(source_ids=[left['source_id'],right['source_id']],units=[left['unit'],right['unit']],
                          covariance=math.fsum(x*y for x,y in zip(centered[i],centered[j],strict=True)),
                          correlation=math.fsum((x/a)*(y/b) for x,y in zip(centered[i],centered[j],strict=True))
                          if a and b else None))
    # Collapse only the external photon nuisance. The joint nuclear support
    # need not be the Cartesian product of the individual activity sets.
    composition=studies.parent_activity_grid([(a,v) for a,v in axes if not a.get('aggregate')],marginal,families)
    if composition:
        vectors=composition['distribution']
        composition['credible_set']=None
        if len(vectors)>1 and len(composition['family_ids'])>1:
            primary=[dict(value=tuple(v['value']),probability=v['probability']) for v in vectors]
            region=finite._credible(primary,'value',level)
            second=([dict(value=tuple(v['value']),probability=math.fsum(other[k] for k in v['component_ids']))
                     for v in vectors] if available else [])
            region['independent_integration']=finite._region_comparison(region,second,'value',level)
            composition['credible_set']=region
        if len(vectors)>1:
            _spatial_activity_sets(composition,joint,level,available)
    return summary,pairs,shares,composition,totals


def _joint_influences(moment,conditional):
    """d log(N_r/S_mix) = d log(N_mix/S_mix) + d log(N_r/N_mix)."""
    result={}
    for rate in conditional:
        error=rate['error']
        W.require(error['population_count']==moment['population_count'] and not error['unknown_population_ids'],
                  'Use the same complete populations for position and conditional strength.')
        column=[]
        for t,(u,v) in enumerate(zip(moment['rows'],error['rows'],strict=True)):
            W.require(t==u['row_ordinal']==v['row_ordinal'],'Keep the original rate and selection pairing.')
            column.append(rates.paired._signed_sum((r['influence_sign'],r['ln_absolute_influence']) for r in (u,v)))
        result[rate['id']]=column
    return result


def _activity_errors(projection,streams,field):
    """Pair selection and observation on the same population or library mark."""
    ids,gradients,refs,*joint=projection
    variances=[None]*len(gradients)
    indices={key:i for i,key in enumerate(ids)}
    for columns in streams:
        n=len(next(iter(columns.values())))
        scale=math.log(n)+math.log(n-1)
        # Disjoint positions and partial libraries have no influence outside
        # this stream. Center across positions only for a complete stream.
        active=[indices[k] for k in columns]
        offsets={i:j for j,i in enumerate(active)}
        centers=[offsets[refs[i]] if len(active)==len(ids) or i>=len(ids)//2 else None for i in active]
        derivatives=[]
        for _,g in gradients:
            if isinstance(g,dict):
                # Each joint cell uses a local derivative minus the same
                # global log normalizer, evaluated once per draw.
                terms={offsets[i]:v for i,v in g.items() if i in offsets}
                terms[len(active)]=(-1,0.)
            else:
                terms={j:g[i] for j,i in enumerate(active) if g[i][0]}
            derivatives.append(terms)
        if joint:
            weight={j:joint[0][i] for j,i in enumerate(active) if i<len(joint[0])}
        for row in zip(*columns.values(),strict=True):
            centered=[finite._signed_difference(x,row[j]) if j is not None else x
                      for x,j in zip(row,centers,strict=True)]
            if joint:
                centered.append(rates.paired._signed_sum((centered[j][0],centered[j][1]+v)
                                                         for j,v in weight.items() if centered[j][0]))
            finite._accumulate_variance(variances,derivatives,centered,None,scale)
    for (entry,_),variance in zip(gradients,variances,strict=True):
        status,se,z=finite._mean_error(False,variance)
        entry[field]=dict(status=status,standard_error=se,ln_standard_error=z)


def _activity_changes(evidence,conditional,columns,composition):
    """At one position, pool external photon rates inside each nuclear vector."""
    profile,mixed,_,_,_=evidence
    grid=profile['grid_pair_covariance']
    ids=[r['id'] for r in conditional]
    W.require(ids==grid['grid_ids']+[r['id'] for r in mixed.get('inactive_support',[])]
              and grid['population_ids']==[r['id'] for r in mixed['rows']],
              'Use the original paired populations for every activity and selection term.')
    masses=[r['mass'] for r in mixed['joint_rate_prior']['components']]
    original=profile['points'][profile['baseline_grid_index']]
    raw=[r['log_weighted_selection'] for r in original['rows']]
    combined=None
    log_selection=[]
    for i,point in enumerate(profile['points']):
        key=point['id']
        terms,offset=_rate_column(raw,point['population_rows'])
        log_selection.append((*offset,rates.integral._logsum(terms)))
        if 'inactive_sources' in point:
            # Old moments do not include the zero-rate limit. Use each
            # original population in its contrast with the same mixture.
            if combined is None:
                combined,_=_rate_column(raw,mixed['population_rows'],'log_mixture_density_ratio')
            delta=rates.paired.paired_log_moments(terms,combined,count=len(raw))
            columns['selection',key]=[(r['influence_sign'],r['ln_absolute_influence']) for r in delta['rows']]
            continue
        moment=grid['paired_moments'][i]
        W.require(key==moment['grid_id'] and not moment['unknown_population_ids'],
                  'An activity update requires a complete paired rate point.')
        # d log(S_r/S_mix) = d log(N_r/S_mix) - d log(N_r/S_r).
        # The second influence is already saved on the same populations.
        columns['selection',key]=[finite._signed_difference(u,(v['influence_sign'],v['ln_absolute_influence']))
                                  for u,v in zip(columns[key],moment['rows'],strict=True)]
    selected=_rate_probabilities(log_selection,masses)
    observed=[r['log_probability'] for r in conditional]
    gradients=[]
    rows=[]
    for vector in composition['distribution']:
        members=set(vector['component_ids'])
        mask=[k in members for k in ids]
        prior=math.fsum(p for p,included in zip(masses,mask,strict=True) if included)
        s,ds=_activity_group(selected,mask)
        u,du=_activity_group(observed,mask)
        rows.append(_activity_row(vector,prior,s,u,ds,du,gradients))
    refs=[observed.index(max(observed))]*len(ids)+[len(ids)+selected.index(max(selected))]*len(ids)
    projection=(ids+[('selection',k) for k in ids],gradients,refs)
    _activity_errors(projection,[columns],'numerical_integration')
    return rows,projection


def _activity_group(logs,mask):
    """Log mass and gradient with respect to the unnormalized log weights."""
    z=rates.integral._logsum([x for x,inside in zip(logs,mask,strict=True) if inside])
    outside=rates.integral._logsum([x for x,inside in zip(logs,mask,strict=True) if not inside])
    return z,[(1,(x-z)+outside) if inside else (-1,x) for x,inside in zip(logs,mask,strict=True)]


def _activity_row(vector,prior,s,u,ds,du,gradients):
    selection=dict(log_change=s-math.log(prior))
    readout=dict(log_change=u-s)
    gradients.extend([(selection,[(0,None)]*len(du)+ds),(readout,du+[(-a,z) for a,z in ds])])
    return dict(value=vector['value'],prior_mass=prior,selected_log_probability=s,
                posterior_log_probability=u,selection=selection,readout=readout)


def _activity_stream(groups):
    return {(sid,key):column for sid,columns in groups.items() for key,column in columns.items()}


def _mix_activity_updates(posterior,conditional,sites,composition,lane):
    """The position law after anchor acceptance differs from that after readout."""
    field='log_probability' if lane==0 else 'independent_log_probability'
    observed=[]
    keys=[]
    ref=[]
    for p,group,(_,(_,_,local_refs)) in zip(posterior,conditional,sites,strict=True):
        start=len(keys)
        for r in group[lane]:
            keys.append((p['id'],r['id']))
            observed.append(p[field]+r['log_probability'])
        # The selected mixture is normalized *within* each position.
        n=len(keys)-start
        ref.extend(start+i-n for i in local_refs[n:])
    size=len(keys)
    rate_count=size//len(posterior)
    gradients=[]
    rows=[]
    partitions={}
    for name,field_name in SPATIAL_ACTIVITY_SETS:
        if name in composition:
            groups={}
            for i,p in enumerate(posterior):
                groups.setdefault(p['id' if field_name=='position_id' else field_name],[]).append(i)
            partitions[name]=groups
    for j,vector in enumerate(composition['distribution']):
        members=set(vector['component_ids'])
        u,du=_activity_group(observed,[k in members for _,k in keys])
        terms=[math.log(p['prior_mass'])+site[j]['selected_log_probability']
               for p,(site,_) in zip(posterior,sites,strict=True)]
        s=rates.integral._logsum(terms)
        ds=[]
        selected_columns=[]
        for term,(_,(_,local,_)) in zip(terms,sites,strict=True):
            # Chain the fixed-position log selection derivative through
            # the accepted position law. Only the selection half enters.
            column=local[2*j][1][rate_count:]
            selected_columns.append(column)
            ds.extend((a,z+(term-s)) for a,z in column)
        prior=sites[0][0][j]['prior_mass']
        rows.append(_activity_row(vector,prior,s,u,ds,du,gradients))
        # The joint reference combines the selected location law with
        # the selected activity distribution inside each location.
        within=[i for i,(_,rid) in enumerate(keys[:rate_count]) if rid in members]
        for name,groups in partitions.items():
            joint=[]
            for coordinate,indices in groups.items():
                after=rates.integral._logsum([terms[i] for i in indices])
                chosen=[i*rate_count+k for i in indices for k in within]
                post=rates.integral._logsum([observed[t] for t in chosen])
                change=dict(log_change=post-after)
                gradient={t:(1,observed[t]-post) for t in chosen}
                for i in indices:
                    for k,(a,z) in enumerate(selected_columns[i]):
                        if a:
                            gradient[size+i*rate_count+k]=(-a,z+(terms[i]-after))
                gradients.append((change,gradient))
                joint.append(dict(coordinate=coordinate,selected_log_probability=after,
                                  posterior_log_probability=post,readout=change))
            rows[-1][name]=joint
    refs=[observed.index(max(observed))]*size+[size+i for i in ref]
    return rows,(keys+[(sid,('selection',k)) for sid,k in keys],gradients,refs,observed)


def _compare_activity_update(v,w,minimum):
    v['independent_selected_log_probability']=w['selected_log_probability']
    v['independent_posterior_log_probability']=w['posterior_log_probability']
    for key in ('selection','readout'):
        if key not in v:
            continue
        x,y=v[key],w[key]
        check=finite._comparison(x['log_change'],y['log_change'],x['numerical_integration']['standard_error'],
                                 y['numerical_integration']['standard_error'])
        x.update(independent_log_change=y['log_change'],independent_error=y['numerical_integration'],
                 comparison=check,qualified=minimum>1. and check['mcse_at_most_one'] and check['within_two_mcse'])


def _activity_updates(posterior,evidence,conditional,composition,by_lane,streams):
    minima=[]
    runs=[]
    ids=[p['id'] for p in posterior]
    if len(ids)>1:
        ids.append(None)
    for i,lane in enumerate(LANES):
        columns=by_lane[lane]
        sites=[_activity_changes(e[lane],c[i],columns[p['id']],composition)
               for p,e,c in zip(posterior,evidence,conditional,strict=True)]
        sizes=[min(p['concentration']['selection']['effective_sample_size'] for p in e[lane][0]['points'])
               for e in evidence]
        if len(posterior)>1:
            combined,projection=_mix_activity_updates(posterior,conditional,sites,composition,i)
            _activity_errors(projection,(_activity_stream({sid:columns[sid] for sid in stream['source_ids']})
                                         for stream in streams),'numerical_integration')
            sites.append((combined,projection))
            sizes.append(min(sizes))
        runs.append(sites)
        minima.append(sizes)

    updates={}
    composition['updates_by_position']=[]
    for sid,(primary,projection),(second,_),a,b in zip(ids,*runs,*minima,strict=True):
        for v,w in zip(primary,second,strict=True):
            _compare_activity_update(v,w,min(a,b))
            for name,_ in SPATIAL_ACTIVITY_SETS:
                for left,right in zip(v.get(name,[]),w.get(name,[]),strict=True):
                    _compare_activity_update(left,right,min(a,b))
        qualified=all(v[k]['qualified'] for v in primary for k in ('selection','readout'))
        item=dict(position_id=sid,primary_min_selection_ess=a,check_min_selection_ess=b,qualified=qualified,vectors=primary)
        if sid is None:
            composition['position_marginal_update']=item
        else:
            composition['updates_by_position'].append(item)
        updates[sid]=projection
    return updates


def _background_positions(vectors,joint,posterior,level):
    """Condition the fitted joint model once on each state of a fixed background."""
    models=[]
    for vector in vectors:
        members=set(vector['component_ids'])
        groups={r['id']:[] for r in posterior}
        for cell in joint:
            if cell['rate_id'] in members:
                groups[cell['position_id']].append(cell)
        rows=[dict(id=p['id'],source_mm=p['source_mm'],distance_mm=p['distance_mm']) for p in posterior]
        for field in ('log_probability','independent_log_probability'):
            logs=[rates.integral._logsum([c[field] for c in group]) for group in groups.values()]
            total=rates.integral._logsum(logs)
            for row,x in zip(rows,logs,strict=True):
                row[field]=x-total
                if not math.exp(row[field]):
                    return dict(status='conditional_mass_underflow')
        models.append(finite._spatial_slice(rows,level))
    return finite._spatial_pair(*models,'conditional_on_background_activity')


def _rate_choices(marginal,joint,composition,level,posterior,components):
    """Compare only declared vectors. Pool nuisance photon rates before comparing parents."""
    by_id={r['id']:r for r in marginal}
    ids=list(by_id)
    groups=studies.rate_blocks(marginal,composition,components)
    other={rid:[] for rid in ids}
    for cell in joint:
        other[cell['rate_id']].append(cell['independent_log_probability'])
    models={}
    for kind,blocks in groups.items():
        vectors=[]
        for keys in blocks:
            prior=math.fsum(by_id[k]['prior_mass'] for k in keys)
            p=math.fsum(by_id[k]['probability'] for k in keys)
            check=rates.integral._logsum([z for k in keys for z in other[k]])
            vectors.append(dict(component_ids=keys,prior_mass=prior,probability=p,independent_log_probability=check))
        models[kind]=_choices(vectors)
        if kind.startswith(('presence_','emission_','family_presence_')):
            if kind.startswith('presence_'):
                models[kind]['isotope_id']=kind.removeprefix('presence_')
            elif kind.startswith('family_presence_'):
                fid=kind.removeprefix('family_presence_')
                isotope=composition['isotope_ids'][composition['family_ids'].index(fid)]
                models[kind].update(parent_family_id=fid,parent_isotope=isotope)
            else:
                fid=kind.removeprefix('emission_')
                photon=next(s for s in components[0]['photon_rates'] if s['source_id']==fid)
                models[kind].update(photon_family_id=fid,energy_keV=photon['energy_keV'])
            if len(posterior)>1:
                models[kind]['locations']=_background_positions(vectors,joint,posterior,level)
    full=models['complete_rates']
    region=finite._credible(marginal,'id',level)
    second=[dict(id=r['component_ids'][0],probability=math.exp(r['independent_log_probability']))
            for r in full['vectors']]
    region['independent_integration']=finite._region_comparison(
        region,second if all(p['probability'] for p in second) else [],'id',level)
    full['credible_set']=region
    return models


def _compare_rate_choices(strength):
    """Keep any alternative not separated in both integrations."""
    composition=strength['joint_parent_activities_Bq'] or {}
    models=list(strength['rate_choices'].values())
    models.extend(composition[name]['choice'] for name,_ in SPATIAL_ACTIVITY_SETS if name in composition)
    for model in models:
        unresolved=[]
        for pair in model['contrasts']:
            a,b=pair['primary_log_odds'],pair['check_log_odds']
            u,v=pair['numerical_integration']['standard_error'],pair['independent_error']['standard_error']
            check=finite._comparison(a,b,u,v)
            separated=check['within_two_mcse'] and check['mcse_at_most_one'] and a>2.*u and b>2.*v
            pair.update(comparison=check,separated=separated)
            if not separated:
                unresolved.append(pair['alternative_index'])
        model.update(status='undecided' if unresolved else 'separated_on_fixed_libraries',
                     competing_indices=unresolved)


def _background_gradients(model,cells,field,gradients):
    """Within a state only its own rate cells change the conditional position."""
    location=model['locations']
    if 'present_minus_absent' not in location:
        return
    shifts={name:{} for name in location['present_minus_absent']}
    for state,sign,vector in zip(('absent','present'),(-1,1),model['vectors'],strict=True):
        rows=location[state]['positions']
        members=set(vector['component_ids'])
        by_site={p['id']:[] for p in rows}
        for c in cells:
            if c['rate_id'] in members:
                by_site[c['position_id']].append(c)
        logs=[p[field] for p in rows]
        # Differentiate log(sum of joint masses at this site) with respect
        # to the log mass of each contained rate cell. The state normalizer
        # cancels in the mean. Both states use the same underlying streams.
        weights=[]
        for group in by_site.values():
            total=rates.integral._logsum([c[field] for c in group])
            weights.append([(c['position_id'],c['rate_id'],c[field]-total) for c in group])
        def expand(terms):
            return {(sid,key):(a,z+p) for (a,z),group in zip(terms,weights,strict=True) if a for sid,key,p in group}
        for i,(name,dst) in enumerate(location[state]['means'].items()):
            values=[p['distance_mm'] if name=='distance' else p['source_mm'][i] for p in rows]
            g=expand(finite._mean_gradient(values,logs))
            gradients.append((dst,len(set(values))==1,g))
            shifts[name].update({key:(sign*a,z) for key,(a,z) in g.items()})
        regions=location[state]['uncertainty']
        for name,mask in finite._spatial_masks(rows,regions).items():
            gradients.append((regions[name],all(mask),expand(finite._mass_gradient(mask,logs))))
    for name,g in shifts.items():
        gradients.append((location['present_minus_absent'][name],not g,g))


def _activity_spread(model,sites,keys,weights,spatial,lane,project):
    """Split spatial variance by complete nuclear vector, pooling external photon settings."""
    if not model or len(model['distribution'])<2:
        return
    grid=model['distribution']
    spread=model.setdefault('spatial_spread',dict(position={},distance={},
                            conditional=[dict(value=r['value']) for r in grid]))
    owner={key:i for i,v in enumerate(grid) for key in v['component_ids']}
    groups=[[] for _ in grid]
    for i,(_,key) in enumerate(keys):
        groups[owner[key]].append(i)
    axes=('x','y','z','distance')
    offsets=[spatial[k][0] for k in axes]
    centres=[[0.]*len(keys) for _ in axes]
    for row,indices in zip(spread['conditional'],groups,strict=True):
        mass=math.fsum(weights[i] for i in indices)
        anchor=max(indices,key=weights.__getitem__)
        means=[]
        for j,(values,target) in enumerate(zip(offsets,centres,strict=True)):
            shift=math.fsum((weights[i]/mass)*(values[i]-values[anchor]) for i in indices)
            means.append(sites[keys[anchor][0]][j]+shift)
            for i in indices:
                target[i]=values[anchor]+shift
        row[lane]=dict(probability=mass,source_position_mm=means[:3],source_distance_mm=means[3])
    for name,indices in (('position',range(3)),('distance',(3,))):
        within=[]
        between=[]
        derivative=[]
        for i in range(len(keys)):
            residual=[offsets[j][i]-centres[j][i] for j in indices]
            delta=[centres[j][i] for j in indices]
            within.append(math.fsum(d*d for d in residual))
            between.append(math.fsum(d*d for d in delta))
            # The within-vector centre terms cancel. Between-vector variation
            # also depends on how each conditional centre moves with the weights.
            derivative.append(between[-1]+2*math.fsum(x*y for x,y in zip(residual,delta,strict=True)))
        for row,group in zip(spread['conditional'],groups,strict=True):
            record=row[lane]
            record[name+'_variance_mm2']=math.fsum((weights[i]/record['probability'])*within[i] for i in group)
        fixed=all(not any(offsets[j]) for j in indices)
        for part,values,influence in (('within',within,within),('between',between,derivative)):
            output=spread[name].setdefault(part,{})
            output[lane+'_mm2']=math.fsum(w*v for w,v in zip(weights,values,strict=True))
            project(output,fixed,influence)


def _spatial_rate_moments(strength,axes,posterior,field,gradients):
    """Cross moments of the same joint cells, before pooling rates or positions."""
    if len(posterior)==1:
        return
    cells=strength['joint']
    primary=field=='log_probability'
    weights=[math.exp(c[field]) for c in cells]
    if not all(weights):
        return  # No linear second-integration summary on truncated support.
    pivot=max(range(len(cells)),key=weights.__getitem__)
    keys=[(c['position_id'],c['rate_id']) for c in cells]
    sites={p['id']:(*p['source_mm'],p['distance_mm']) for p in posterior}
    def centered(values):
        anchor=values[pivot]
        delta=[v-anchor for v in values]
        shift=math.fsum(p*d for p,d in zip(weights,delta,strict=True))
        return [d-shift for d in delta]
    def moments(values):
        offsets=centered(values)
        weighted=[math.sqrt(p)*x for p,x in zip(weights,offsets,strict=True)]
        return offsets,weighted,math.hypot(*weighted)
    spatial={name:moments([sites[sid][i] for sid,_ in keys])
             for i,name in enumerate(('x','y','z','distance'))}
    def project(output,fixed,values):
        gradient={key:(1 if d>0. else -1,c[field]+math.log(abs(d)))
                  for key,c,d in zip(keys,cells,centered(values),strict=True) if d}
        gradients.append((output,fixed,gradient))
    _activity_spread(strength['joint_parent_activities_Bq'],sites,keys,weights,spatial,
                     'primary' if primary else 'independent_check',project)
    for (_,values),source in zip(axes,studies.rate_outputs(strength),strict=True):
        if len(source['distribution'])==1:
            source['covariance_with_distance_in_rate_unit_mm']=0.
            continue
        rates_by_id={r['id']:v for r,v in zip(strength['marginal'],values,strict=True)}
        a,u,sa=moments([rates_by_id[k] for _,k in keys])
        outputs=source.setdefault('spatial_covariance',{})
        for name,(x,v,sx) in spatial.items():
            output=outputs.setdefault(name,{})
            cov=math.fsum(b*d for b,d in zip(u,v,strict=True))
            corr=math.fsum((b/sa)*(d/sx) for b,d in zip(u,v,strict=True)) if sa and sx else None
            output['primary' if primary else 'independent_check']=dict(covariance=cov,correlation=corr)
            if primary and name=='distance':
                source['covariance_with_distance_in_rate_unit_mm']=cov
            # d Cov(X,A) / d log w_i = p_i ((x_i-E[X])(a_i-E[A]) - Cov(X,A)).
            # The two derivatives of the centres cancel in expectation.
            project(output,not any(x),[b*d for b,d in zip(a,x,strict=True)])


def _rate_gradients(strength,axes,posterior,probability):
    """Expand rate-marginal gradients by conditional position probabilities."""
    cells=strength['joint']
    ids=[r['id'] for r in strength['marginal']]
    # Summing on the log scale retains the small probabilities at each position.
    columns={key:[] for key in ids}
    for cell in cells:
        columns[cell['rate_id']].append(cell)
    logs={key:rates.integral._logsum([c[probability] for c in column]) for key,column in columns.items()}
    gradients=[]
    def expand(destination,fixed,marginal_gradient):
        by_rate=(marginal_gradient.items() if isinstance(marginal_gradient,dict)
                 else zip(ids,marginal_gradient,strict=True))
        gradient={(cell['position_id'],key):(sign,math.fsum([z,cell[probability],-logs[key]]))
                  for key,(sign,z) in by_rate if sign for cell in columns[key]}
        gradients.append((destination,fixed,gradient))
    for (_,values),source in zip(axes,studies.rate_outputs(strength),strict=True):
        expand(source,len(source['distribution'])==1,finite._mean_gradient(values,list(logs.values())))
        region=source['credible_set']
        if region is not None:
            selected=set(region['values'])
            mask=[v in selected for v in values]
            expand(region,all(mask),finite._mass_gradient(mask,list(logs.values())))
    composition=strength['joint_parent_activities_Bq']
    if composition:
        vectors={k:r['value'] for r in composition['distribution'] for k in r['component_ids']}
        region=composition['credible_set']
        if region:
            selected=set(region['values'])
            mask=[tuple(vectors[key]) in selected for key in ids]
            expand(region,all(mask),finite._mass_gradient(mask,list(logs.values())))
        # A spatial region can select the same activity at one position and
        # exclude it at another. Apply its mask before marginalizing positions.
        for name,field in SPATIAL_ACTIVITY_SETS:
            region=composition.get(name)
            if not region:
                continue
            selected=set(region['values'])
            mask=[(c[field],*vectors[c['rate_id']]) in selected for c in cells]
            derivatives=finite._mass_gradient(mask,[c[probability] for c in cells])
            gradient={(c['position_id'],c['rate_id']):g for c,g in zip(cells,derivatives,strict=True)}
            gradients.append((region,all(mask),gradient))
            choice=region['choice']
            groups=list(studies.spatial_activity_cells(cells,vectors,field).values())
            totals=[rates.integral._logsum([c[probability] for c in group]) for group in groups]
            for pair in choice['contrasts']:
                # The log normalizer cancels. Only the two alternatives
                # contribute, with their own conditional photon weights.
                gradient={(c['position_id'],c['rate_id']):(sign,c[probability]-totals[j])
                          for j,sign in ((choice['reference_index'],1),(pair['alternative_index'],-1))
                          for c in groups[j]}
                gradients.append((pair,False,gradient))
    for model in strength['rate_choices'].values():
        vectors=model['vectors']
        if 'isotope_id' in model or 'photon_family_id' in model or 'parent_family_id' in model:
            active=set(vectors[1]['component_ids'])
            expand(vectors[1],False,finite._mass_gradient([key in active for key in ids],list(logs.values())))
            if 'locations' in model:
                _background_gradients(model,cells,probability,gradients)
        totals=[rates.integral._logsum([logs[key] for key in v['component_ids']]) for v in vectors]
        ref=model['reference_index']
        for pair in model['contrasts']:
            # A log-odds derivative uses probabilities conditional on
            # membership of each of the two vectors. Other cells cancel.
            derivative={key:(sign,logs[key]-totals[index])
                        for index,sign in ((ref,1),(pair['alternative_index'],-1))
                        for key in vectors[index]['component_ids']}
            expand(pair,False,derivative)
        if 'credible_set' in model:
            region=model['credible_set']
            members=set(region['values'])
            mask=[key in members for key in ids]
            expand(region,all(mask),finite._mass_gradient(mask,list(logs.values())))
    _spatial_rate_moments(strength,axes,posterior,probability,gradients)
    return gradients


def _rate_errors(strength,gradients,streams,field):
    """Positions and rates on a stream share its original sampling units."""
    variances=[None]*len(gradients)
    cells=strength['joint']
    weight='independent_log_probability' if field=='independent_error' else 'log_probability'
    best=max(cells,key=lambda c:c[weight])
    reference=(best['position_id'],best['rate_id'])
    for group in streams:
        keys=[(sid,r['id']) for sid in group for r in strength['marginal']]
        n=len(group[keys[0][0]][keys[0][1]])
        # For a partial group all omitted cells have zero influence. Otherwise
        # subtract the same reference from every cell before multiplying.
        ref=keys.index(reference) if len(keys)==len(cells) else None
        indices={key:i for i,key in enumerate(keys)}
        derivatives=[{indices[k]:v for k,v in gradient.items() if k in indices and v[0]}
                     for _,_,gradient in gradients]
        scale=math.log(n)+math.log(n-1)
        for row in zip(*(group[sid][rid] for sid,rid in keys),strict=True):
            finite._accumulate_variance(variances,derivatives,row,ref,scale)
    for (destination,fixed,_),var in zip(gradients,variances,strict=True):
        status,se,ln_se=finite._mean_error(fixed,var)
        destination[field]=dict(status=status,standard_error=se,ln_standard_error=ln_se)


def _joint_strength(posterior,evidence,prior,summary,level,streams):
    out=dict(status='unavailable_joint_rates',checks=[],reason='unavailable_position',joint=[],marginal=[],sources=[],
             scope='One rate vector for the entire readout. Initial daughters follow their parent activity. '
                   'No per-trigger source labels, continuous rate law or isotope abundance conversion.')
    if summary['status']==studies.MISSING_SITE:
        return dict(out,reason='unresolved_known_position_evidence'),None
    if summary['status'] not in ('conditional_joint_population_position_only',studies.KNOWN_SITE):
        return out,None
    conditional=[]
    for position,record in zip(posterior,evidence,strict=True):
        estimates,checks=_strength_checks(record)
        out['checks'].append(dict(checks,position_id=position['id']))
        conditional.append(estimates)
    if not all(r['qualified'] for r in out['checks']):
        return dict(out,reason='unresolved_strength_numerics'),None
    joint=[]
    for position,group in zip(posterior,conditional,strict=True):
        for rate in group[0]:
            logp=position['log_probability']+rate['log_probability']
            probability=math.exp(logp)
            if not probability:
                return dict(out,reason='joint_probability_underflow'),None
            joint.append(dict(position_id=position['id'],rate_id=rate['id'],distance_mm=position['distance_mm'],
                              independent_log_probability=position['independent_log_probability']+rate['independent_log_probability'],
                              probability=probability,log_probability=logp,conditional_on_position=math.exp(rate['log_probability'])))
    marginal=studies.rate_marginal(prior['components'],joint)
    families=evidence[0]['primary'][0]['source_families']
    axes,share_status=studies.rate_coordinates(prior['components'],families)
    owners={f['family_id']:f['source_id'] for f in families if f['family_kind']=='new_parent'}
    axes.extend(studies.pooled_activity_axes(prior['components'],owners))
    sources,pairs,shares,composition,totals=_strength_summary(axes,marginal,joint,level,families)
    status=studies.KNOWN_RATES if summary['status']==studies.KNOWN_SITE else 'conditional_discrete_position_and_rates_only'
    out.update(status=status,credible_mass=level,reason=None,joint=joint,marginal=marginal,
               sources=sources,rate_pairs=pairs,isotope_shares=shares,share_status=share_status,activity_totals=totals,
               joint_parent_activities_Bq=composition)
    out['rate_choices']=_rate_choices(marginal,joint,composition,level,posterior,prior['components'])
    by_lane={lane:{p['id']:_joint_influences(e[lane][2],c[i])
                   for p,e,c in zip(posterior,evidence,conditional,strict=True)}
             for i,lane in enumerate(LANES)}
    updates={}
    if composition and len(composition['distribution'])>1 and all(
            e[lane][0]['grid_pair_covariance'].get('paired_moments') for e in evidence for lane in LANES):
        updates=_activity_updates(posterior,evidence,conditional,composition,by_lane,streams)
    def propagate(lane,weight,field):
        gradients=_rate_gradients(out,axes,posterior,weight)
        columns=by_lane[lane]
        _rate_errors(out,gradients,({sid:columns[sid] for sid in s['source_ids']} for s in streams),field)
        return gradients
    propagate('independent_check','independent_log_probability','independent_error')
    gradients=propagate('primary','log_probability','numerical_integration')
    _compare_rate_choices(out)
    return out,(by_lane['primary'],gradients,updates)


def summarize(root,declaration):
    read=studies._reader(root)
    spec,obs,points,admission,evidence=studies.population_position_inputs(root,None,declaration,read)
    site=spec.get('known_position')
    masses=finite._prior(spec['conditioned_prior'],points,kind=PRIOR)
    inputs=dict(archive=obs['archive'],observation=spec['observation'],anchor_admission=spec['anchor_admission'],
                selected_original_trigger_ids=obs['selected_original_trigger_ids'],family_id=spec['family_id'],
                coordinate_frame='canonical_transport_world_mm',crystal_center_mm=[0,0,0],source_points=points,
                source_model=studies.POPULATION_POSITION_MODEL)
    group=studies.moving_families(spec['family_id'],spec.get('co_located_sources',[]))
    if len(group)>1:
        inputs['co_located_sources']=spec['co_located_sources']
    prior=spec.get('joint_rate_prior')
    if prior is not None:
        _integrate_rates(evidence,prior,read)
        inputs['joint_rate_prior']=prior
    cache={}
    rows=[]
    for p,slot,lanes in zip(points,spec['positions'],evidence,strict=True):
        row=dict(source=p,distance_from_crystal_center_mm=math.dist(p['source_mm'],inputs['crystal_center_mm']))
        for k in LANES:
            row[k]=_evidence(root,read,slot[k],group,lanes[k],cache)
            if prior is not None and lanes[k] is not None:
                row[k]['rate_marginal']=lanes[k][1]
        rows.append(row)
    checks,reasons=_compare(rows,admission,evidence,spec.get('numerical_coupling','disjoint'))
    if site:
        inputs['known_position']=site
    elif len(rows)<2:
        reasons.append('insufficient_distinct_positions')
    if not site and masses is None:
        reasons.append('missing_joint_selection_prior')
    posterior=[]
    summary=dict(original_ids=inputs['selected_original_trigger_ids'],family_id=spec['family_id'],
                 source_position_mm=None,source_distance_mm=None,distance_distribution=None,uncertainty=None,
                 uncertainty_status='unavailable',ranked=False,calibrated_coverage=False,
                 unresolved_pairs=[x['source_ids'] for x in checks['contrasts'] if not x['separated']])
    streams=[]
    if site:
        # A single supplied location carries the full rate law. Do not
        # construct a spatial posterior or propagate any coordinate errors.
        summary['uncertainty_status']='known_coordinate_input'
        if not reasons:
            posterior=[dict(id=site['position_id'],distance_mm=rows[0]['distance_from_crystal_center_mm'],
                            log_probability=0.,independent_log_probability=0.)]
            streams=[dict(source_ids=[site['position_id']])]
        status=studies.MISSING_SITE if reasons else studies.KNOWN_SITE
    elif not reasons:
        posterior,estimate=finite._centered_posterior(rows,checks,masses,spec['conditioned_prior']['credible_mass'])
        if estimate is None:
            reasons.append('posterior_linear_mass_underflow')
        else:
            estimate['position_comparison']=studies.position_comparison(posterior,checks['contrasts'])
            coupling=checks['numerical_coupling']
            def groups(lane):
                moments={p['id']:e[lane][2] for p,e in zip(points,evidence,strict=True)}
                return ([('joint_population',moments)] if coupling=='paired_by_population' else
                        [(sid,{sid:m}) for sid,m in moments.items()])
            estimate['uncertainty']['numerical_integration']=finite._mean_integration_error(
                posterior,groups('primary'),coupling=coupling,regions=estimate['uncertainty'],
                independent=groups('independent_check'))
            summary.update(estimate)
            streams=summary['uncertainty']['numerical_integration']['streams']
    if not site:
        status='unavailable_joint_position' if reasons else 'conditional_joint_population_position_only'
    summary.update(status=status,reasons=list(dict.fromkeys(reasons)))
    effects=None
    if prior is not None:
        level=(site or spec['conditioned_prior'] or {}).get('credible_mass')
        strength,projection=_joint_strength(posterior,evidence,prior,summary,level,streams)
        if projection is not None:
            effects,gradients,updates=projection
        summary['joint_strength']=strength
    projections={}
    use_library=spec.get('library_sampling_law')==library.LAW
    deposits_requested=spec.get('deposit_coincidences',False)
    timing_requested=spec.get('readout_timing',False)
    if deposits_requested or timing_requested:
        inputs.update(deposit_coincidences=deposits_requested,readout_timing=timing_requested)
        summary['deposit_coincidences']=deposits.summarize(
            obs,posterior if not reasons else [],evidence,read,checks['numerical_coupling'],
            projections if use_library else None,include_deposits=deposits_requested,readout_timing=timing_requested,
            rate_choices=summary.get('joint_strength',{}).get('rate_choices'),
            designated=group,level=(spec['conditioned_prior'] or {}).get('credible_mass'))
        if site and reasons:
            histories=summary['deposit_coincidences']
            histories['status']='unavailable_population_evidence'
            if timing_requested:
                histories['readout_timing']['status']=histories['status']
    if use_library:
        inputs['library_sampling_law']=library.LAW
        error,mark_streams=library.project(posterior if not reasons else [],evidence,read,effects,
                                           summary['uncertainty'],projections)
        summary['forward_library_error']=error
        if site and reasons:
            error['reason']='unavailable_population_evidence'
        if error['status']=='unavailable':
            for destination,_ in projections.values():
                destination['forward_library_error']=dict(status='unavailable',reason=error['reason'],
                                                          standard_error=None,ln_standard_error=None)
        if effects is not None:
            if mark_streams:
                _rate_errors(strength,gradients,mark_streams,'forward_library_error')
                for sid,projection in updates.items():
                    columns=(_activity_stream(g) for g in mark_streams) if sid is None else (g[sid] for g in mark_streams if sid in g)
                    _activity_errors(projection,columns,'forward_library_error')
            else:
                outputs=[dst for dst,_,_ in gradients]
                outputs.extend(dst for projection in updates.values() for dst,_ in projection[1])
                for destination in outputs:
                    destination['forward_library_error']=dict(status='unavailable',reason=error['reason'],
                                                              standard_error=None,ln_standard_error=None)
    return dict(kind=KIND,status=summary['status'],declaration=declaration,inputs=inputs,hypotheses=rows,
                checks=checks,summary=summary,positions=[] if site else posterior,scope=FIXED_SCOPE if site else SCOPE,
                new_population_draws=0,new_noise=0,new_native=0,new_transport=0,new_scores=0,new_selector_evaluations=0,
                source_sha256={Path(path).name:W.sha(path) for path in
                               (__file__,finite.__file__,studies.__file__,cascade.__file__,rates.__file__,rates.paired.__file__,
                                library.__file__,deposits.__file__,deposits.empirical.__file__)})


def run(root,declaration,output,*,study=None,title=None,parent=None):
    root=Path(root).resolve()
    output=Path(output).resolve()
    W.require(output.is_relative_to(root/'.local') and output.suffix=='.json','Use a separate local result file.')
    if output.exists():
        result=W.read(output)
        W.require(result['kind']==KIND and result['declaration']==declaration,'Preserve the existing joint position study.')
        studies._identity(root,None,result,output,studies._reader(root))
    else:
        result=summarize(root,declaration)
        W.write(output,result,fresh=True)
    binding=dict(ref=output.relative_to(root).as_posix(),sha256=W.sha(output))
    if study is not None:
        target=Path(study).resolve()
        W.require(target.is_relative_to(root/'.local') and target.suffix=='.json' and target!=output,
                  'Use a separate local study manifest.')
        inputs=result['inputs']
        group=', '.join(studies.moving_families(inputs['family_id'],inputs.get('co_located_sources',[])))
        label='Readout at known position of ' if 'known_position' in inputs else 'Population position of '
        manifest=dict(kind=studies.KIND,title=title or label+group,
            acquisition=dict(candidate_archive=inputs['archive'],selected_original_trigger_ids=inputs['selected_original_trigger_ids']),
            source_model=studies.POPULATION_POSITION_MODEL,source_points=inputs['source_points'],stages=[],
            artifacts=[dict(key='joint-position',role='joint_population_source_position',kind=KIND,
                            title=label+group+' on one shared readout',**binding)])
        if parent is not None:
            manifest['derived_from']=parent
        if target.exists():
            W.require(W.read(target)==manifest,'Use a separate name for a different joint position study.')
        else:
            W.write(target,manifest,fresh=True)
    return binding


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--study',type=Path,help='Optional new saved-study manifest for Control')
    args=parser.parse_args()
    path=args.declaration.resolve()
    W.require(path.is_relative_to(W.ROOT),'Keep the declaration inside this project.')
    binding=dict(ref=path.relative_to(W.ROOT).as_posix(),sha256=W.sha(path))
    print(json.dumps(run(W.ROOT,binding,args.output,study=args.study),allow_nan=False))
