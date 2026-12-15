"""Finite forward-library uncertainty conditional on a sealed joint-position fit.

Different occurrences of the same library parent are one empirical atom.
The physical mark law varies, the saved numerical proposal remains fixed.
"""
from collections import Counter
import math

import gegi_incident_finite_source as finite
import gegi_paired_log_moments as paired
import gegi_study_artifacts as studies
import scenario_workflow as W

LAW='independent_uniform_complete_mark_libraries'


def _families(profile,estimate,read):
    original=read(profile['rate_profile'])[1] if profile['kind']==studies.POPULATION_RATE_SELECTION else profile
    proof=original.get('zero_marginalization')
    if not proof:
        return {},{}
    support={(r['family_kind'],r['family_id']):r for r in proof['proof']['library_mark_support']}
    if 'component_ids' not in estimate:
        # The fixed-rate compensator is common to both lanes and cancels.
        return support,{}
    names=estimate['component_ids']
    source=profile['points']
    if 'joint_rate_prior' in estimate:
        prior=estimate['joint_rate_prior']
    else:
        prior=profile['background_marginal']['prior']
    points={p['id']:p for p in source}
    weights=[math.log(r['mass']) for r in prior['components']]
    # With uncertain rates the compensator varies by component. Retain its
    # derivative inside the mixture, removing only one common reference rate.
    shifts={}
    for f in proof['families']:
        key=(f['family_kind'],f['family_id'])
        owner=f['scale_source_id']
        scale=[]
        for name in names:
            p=points[name]
            matches=[r['scale'] for r in p['source_activity_scales']+p.get('photon_rate_scales',[]) if r['source_id']==owner]
            W.require(len(matches)==1,'Every stock or emission follows its original source rate.')
            scale.append(matches[0])
        intensity=f['baseline_integrated_intensity']
        if not intensity or len(set(scale))==1:
            continue
        # Signed log changes relative to one common rate. The same reference
        # cancels between numerator and selection, including initial daughters.
        offsets={}
        for name,a in zip(names,scale,strict=True):
            if a!=scale[0]:
                offsets[name]=(1 if a>scale[0] else -1,math.log(intensity)+math.log(abs(a-scale[0])))
        mixtures=[]
        for i,c in enumerate(estimate['population_rows']):
            mixtures.append(paired._signed_sum(
                (offsets[name][0],math.fsum([w,points[name]['population_rows'][i]['log_radon_nikodym'],
                                            -c['log_mixture_density_ratio'],offsets[name][1]]))
                for name,w in zip(names,weights,strict=True)
                if name in offsets and points[name]['population_rows'][i]['log_radon_nikodym'] is not None))
        shifts[key]=(offsets,mixtures)
    return support,shifts


def _counts(roster,read,family,active,m):
    inventory=family['family_kind']=='initial_inventory'
    if inventory:
        rows=roster['initial_daughters']
        key,mass='inventory_id','library_decay_mark_mass'
        total=roster['counts']['initial_daughter_deaths']
    else:
        _,parents=read(roster['new_parent_roster'])
        rows=parents['parents']
        key,mass='source_id','library_parent_mass'
        total=roster['counts']['new_source_parent_decays']
    W.require(len(rows)==total,'Keep every original parent or initial daughter in its own census.')
    counts=Counter()
    for row in rows:
        if row[key]!=family['family_id']:
            continue
        j=row['library_parent_id']
        W.require(type(j) is int and 0<=j<m and row['library']==family['library'] and row[mass]==1./m,
                  'This estimator requires uniform original marks from the exact declared library.')
        if active is not None:
            W.require((j in active)==(row['deposition_status']!='zero_deposit'),
                      'Only the saved physical-zero proof can remove a count from this derivative.')
            if j not in active:
                continue
        counts[j]+=1
    return counts


def _derivatives(family,rosters,read,moment,support,shifts,effects,features):
    m=family['initial_mark_count']
    key=(family['family_kind'],family['family_id'])
    active=None
    if support:
        proof=support[key]
        active=set(proof['nonzero_original_parent_ids'])
        zeros=set(proof['zero_original_parent_ids'])
        W.require(proof['library']==family['library'] and not active&zeros and active|zeros==set(range(m)),
                  'Bind the complete zero and nonzero empirical support.')
    n=len(rosters)
    W.require(moment['population_count']==n and [r['row_ordinal'] for r in moment['rows']]==list(range(n)),
              'Use the original paired population influences with the complete roster.')
    # A single census feeds the position log score and all joint rate cells.
    counts=[_counts(row,read,family,active,m) for row in rosters]
    totals=[sum(c.values()) for c in counts]
    represented=set().union(*counts)
    log_n=math.log(n)
    position=[(r['influence_sign'],r['ln_absolute_influence']) for r in moment['rows']]
    feature_columns={label:value[0] for label,value in features.items()}
    correction={}
    if key in shifts:
        offsets,mixtures=shifts[key]
        # The marginal mark intensity multiplies both lanes. For fractional
        # states also vary the component weights inside each population.
        # The latter derivative already includes site probability and 1/N.
        for label,column in {None:position,**feature_columns}.items():
            terms=[(a*b,x+y-log_n) for (a,x),(b,y) in zip(column,mixtures,strict=True) if a and b]
            if label is not None:
                _,extra,direction=features[label]
                terms.extend((direction*a*offsets[r][0],x+offsets[r][1]) for r,(a,x) in extra.items()
                             if r in offsets)
            correction[label]=paired._signed_sum(terms)
        if effects:
            # N_r has one compensator. S_mix averages the compensator over
            # each population's rate mixture, weighted by its selection term.
            denom=[r['ln_normalized_denominator'] for r in moment['rows']]
            sign,z=paired._signed_sum((a,x+y-log_n) for (a,x),y in zip(mixtures,denom,strict=True)
                                      if a and y is not None)
            # N_r and S_r have the same rate-specific compensator.
            for column in effects:
                rid=column[1] if isinstance(column,tuple) else column
                correction[column]=paired._signed_sum([offsets.get(rid,(0,None)),(-sign,z)])

    def project(column,shift):
        # The empirical score is M times the parent multiplicity minus the
        # total. Only the zero-marginal law has an exposure derivative.
        def terms(j):
            for (sign,z),c,total in zip(column,counts,totals,strict=True):
                score=m*c[j]-total
                if sign and score:
                    yield sign if score>0 else -sign,math.fsum([z,math.log(abs(score)),-log_n])
            if shift and shift[0]:
                centered=int(j in active)-len(active)/m
                if centered:
                    yield -shift[0] if centered>0 else shift[0],shift[1]+math.log(abs(centered))
        unused={}
        result=[]
        for j in range(m):
            group=active is None or j in active
            if j in represented:
                result.append(paired._signed_sum(terms(j)))
            else:
                if group not in unused:
                    unused[group]=paired._signed_sum(terms(j))
                result.append(unused[group])
        return result

    return {rid:project(column,correction.get(rid)) for rid,column in {None:position,**effects,**feature_columns}.items()}


def _unavailable(reason):
    return dict(kind='finite_library_first_order_mean_error',status='unavailable',reason=reason,
                streams=[],coordinates=None),[]


def project(posterior,evidence,read,effects,regions,projections):
    if not posterior:
        return _unavailable('unavailable_position')
    groups={}
    seen={}
    for point,record in zip(posterior,evidence,strict=True):
        profile,estimate,moment,streams,libs=record['primary']
        support,shifts=_families(profile,estimate,read)
        features={k:columns[point['id']] for k,(_,columns) in projections.items()}
        rosters=[read(row['population_roster'])[1] for row in streams['rows']]
        for f,lib in zip(profile['source_families'],libs,strict=True):
            sha=f['library']['sha256']
            m=f['initial_mark_count']
            if m<2 or type(lib.get('seed')) is not int:
                return _unavailable('missing_independent_complete_history_evidence')
            W.require(lib['parent_id_range']==[0,m-1],'Bind the complete original library parent range.')
            for token in (('seed',lib['seed']),('records',lib['records']['sha256']),
                          ('truth',lib['provenance']['transport_inputs']['truth.lh5']['sha256'])):
                if seen.setdefault(token,sha)!=sha:
                    return _unavailable('distinct_libraries_share_history_or_seed')
            values=_derivatives(f,rosters,read,moment,support,shifts,effects[point['id']] if effects else {},features)
            grouped=groups.setdefault(sha,{})
            # Multiple families can refer to a single empirical library.
            # Combine their score derivatives before taking any variance.
            grouped.setdefault(point['id'],[]).append(values)
    numerical=[]
    rate_streams=[]
    variances=dict.fromkeys(projections)
    for sha,by_position in groups.items():
        moments={}
        group={}
        # Each feature already includes the position weights. A mark shared
        # across positions and families is one sampling unit.
        for key in projections:
            columns=[part.pop(key) for parts in by_position.values() for part in parts]
            m=len(columns[0])
            scale=math.log(m)+math.log(m-1)
            for terms in zip(*columns,strict=True):
                sign,z=paired._signed_sum(terms)
                if sign:
                    variances[key]=paired._logadd(variances[key],2.*z-scale)
        for sid,parts in by_position.items():
            columns=parts[0] if len(parts)==1 else {
                key:[paired._signed_sum(t) for t in zip(*(p[key] for p in parts),strict=True)]
                for key in parts[0]}
            rows=[dict(row_ordinal=j,influence_sign=sign,ln_absolute_influence=z)
                  for j,(sign,z) in enumerate(columns[None])]
            moments[sid]=dict(status='centered_complete_mark_derivative',rows=rows,
                              population_count=len(rows),unknown_population_ids=[])
            if effects:
                group[sid]={key:value for key,value in columns.items() if key is not None}
        numerical.append((sha,moments))
        if effects:
            rate_streams.append(group)
    if regions is None:
        # A supplied location has no fitted coordinates. Keep the same
        # complete mark streams for rate and history uncertainty only.
        streams=[dict(stream=sha,source_ids=list(group),original_count=next(iter(group.values()))['population_count'])
                 for sha,group in numerical]
        result=dict(kind='finite_library_first_order_mean_error',coupling='shared_forward_libraries',
                    streams=streams,coordinates=None,
                    scope='First-order sampling error of the complete mark libraries at the supplied location. '
                          'Rate and history errors are conditional on the saved populations.')
    else:
        result=finite._mean_integration_error(posterior,numerical,coupling='shared_forward_libraries',regions=regions)
    for key,(destination,_) in projections.items():
        status,se,z=finite._mean_error(False,variances[key])
        destination['forward_library_error']=dict(status=status,standard_error=se,ln_standard_error=z)
    result.update(status='conditional_empirical_library_error_only',law=LAW)
    return result,rate_streams
