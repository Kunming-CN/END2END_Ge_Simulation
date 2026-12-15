"""Three-site Compton energy profiles on sealed measured coordinates and original clocks.

The recorded onset and geometry are conditional inputs. A held position is
explicitly a numerical centre. A common source fixes the first angle. The
relaxations instead admit every incoming direction, with zero or one upstream
Compton loss. A separate transfer operation integrates upstream azimuth
at fixed energies. No likelihood, selection or extra native work.
"""
from __future__ import annotations

import argparse
import json
import math
from itertools import permutations, product
from pathlib import Path

import numpy as np
from numpy.polynomial import Polynomial

import gegi_incident_terminal as site
import gegi_full_context_proposal as projection
import gegi_photon_chain_fit as fit
import gegi_native_forward_refinement as native
import gegi_passive_photon_chain as photon
import gegi_study_artifacts as studies

W=site.W
KIND='gegi_measured_incident_energy_profile_v1'
REST=photon.photon.ELECTRON_REST_KEV
B=2./REST
SCOPE=('Conditional on the specified site coordinates and first arrival. A held site is a hypothetical '
       'centre. Compare projected voltage residuals with the same 34 channels and two poles. '
       'Free angles relax the source geometry and passive material paths. Numerical minima are '
       'not likelihoods, assignments, physical zeros or calibrated source estimates.')


def _metric(A,y,energy,line,outgoing,upstream=0.):
    residual=A@energy-y
    return dict(rms=float(np.linalg.norm(residual)/math.sqrt(y.size)),
                deposits_keV=list(map(float,energy)),upstream_loss_keV=float(upstream),
                outgoing_keV=float(outgoing),
                balance_residual_keV=math.fsum([line,-upstream,-outgoing,*(-x for x in energy)]))


def _direct(A,y,source,xyz,line,second_cos):
    first=photon.kinematics.first_compton_state(source,*xyz[:2],line)
    v=first['intermediate_keV']
    w=v/(1.+v*(1.-second_cos)/REST)
    prefix=[first['expected_first_deposit_keV'],v-w]
    edge=w-w/(1.+B*w)
    # At fixed angles the final recoil is the only freely varying deposit.
    column=A[:,2]
    q=float(column@(y-A[:,:2]@prefix)/(column@column))
    recoil=min(edge,max(0.,q))
    return dict(first_cosine=first['first_scatter_cosine'],terminal_incoming_keV=w,
                source_to_first_ns=math.dist(source,xyz[0])/photon.bridge.C_MM_PER_NS,
                absorption=_metric(A,y,[*prefix,w],line,0.),
                escape=_metric(A,y,[*prefix,recoil],line,w-recoil))


def _stationary(cost,denom):
    """Interior stationary points of cost(t)/denom(t)^2, in a unit interval."""
    derivative=cost.deriv()*denom-2.*cost*denom.deriv()
    for root in derivative.roots():
        if np.isreal(root) and 0.<root.real<1.:
            yield float(root.real)


def _relaxed(A,y,line,second_cos,passive,escape):
    """Minimize over incoming energies without a direction or energy grid.

    Let v enter the second site, w=v/(1+a*v) enter the last. For one
    upstream scatter the energy entering Ge lies in [L/(1+2L/m), L].
    The inverse Compton edge adds I <= v/(1-2v/m) on the lower segment.
    First and last deposits are then independent box coordinates at fixed
    v. Each free face is a linear least-squares problem with a rational
    dependence on v. Search all faces, stationary points and endpoints.
    """
    a=(1.-second_cos)/REST
    edge=line/(1.+B*line)
    intervals=[(edge,line,False)]
    if passive:
        intervals.append((line/(1.+2.*B*line),edge,True))
    best=None
    one=Polynomial([1.])
    zero=Polynomial([0.])
    # Project once onto the column space, preserving the full residual
    # for final scoring. The discarded squared residual is constant.
    Q,R=np.linalg.qr(A,mode='reduced')
    target=Q.T@y
    for left,right,low in intervals:
        v=Polynomial([left,right-left])
        p=one+a*v
        tail=one+(a+B)*v if escape else one
        inv=one-B*v if low else one
        den=p*tail*inv
        second=a*v*v*tail*inv
        last=B*v*v*inv if escape else v*tail*inv
        if low:
            lower=(edge-v)*den
            upper=B*v*v*p*tail
        else:
            lower=zero
            upper=(line-v)*den
        first_options=(lower,upper,None) if passive else (upper,)
        last_options=(zero,last,None) if escape else (last,)
        for first,final in product(first_options,last_options):
            energy=[first,second,final]
            free=[j for j,x in enumerate(energy) if x is None]
            rhs=[target[i]*den-sum((R[i,j]*x for j,x in enumerate(energy) if x is not None),zero)
                 for i in range(3)]
            if free:
                solver=np.linalg.lstsq(R[:,free],np.eye(3),rcond=None)[0]
                for j,row in zip(free,solver,strict=True):
                    energy[j]=sum((b*x for b,x in zip(row,rhs,strict=True)),zero)
            residual=[sum((R[i,j]*energy[j] for j in free),zero)-rhs[i] for i in range(3)]
            cost=sum((x*x for x in residual),zero)
            for t in (0.,1.,*_stationary(cost,den)):
                scale=den(t)
                if first is None and not lower(t)<=energy[0](t)<=upper(t):
                    continue
                if final is None and not 0.<=energy[2](t)<=last(t):
                    continue
                middle=float(v(t)) if t<1. else right
                before=line
                if first is lower:
                    before=edge if low else middle
                elif first is None:
                    before=middle+energy[0](t)/scale
                elif low and t<1.:
                    before=middle/(1.-B*middle)
                w=middle/(1.+a*middle)
                recoil=energy[2](t)/scale if escape else w
                deposits=[before-middle,middle-w,recoil]
                score=_metric(A,y,deposits,line,w-recoil,line-before)
                if best is None or score['rms']<best['rms']:
                    best=dict(score,first_cosine=1.-REST*(1./middle-1./before),
                              upstream_cosine=1.-REST*(1./before-1./line) if passive else None)
    return best


def _pulses(read,complete,profile,xyz):
    saved=complete['artifacts']
    folder=read(saved['native.sqlite'],binary=True).parent
    _,progress=read(saved['forward-progress.json'])
    _,ready=read(saved['native-ready.json'])
    channels=profile['native_channels']
    W.require(ready['channels']==channels and ready['new_field_solve'] is False
              and ready['request_sha256']==profile['native_request']['sha256']
              and profile['injection_energy_keV']==native.native.ENERGY_KEV,
              'Keep the same detector, amplitude scale and native channel order.')
    groups={(tuple(r['position_mm']),tuple(r['cell'])):r for r in progress['groups']}
    store=native.native.open_store(folder)
    pulses,ids=[],[]
    try:
        W.require(store.db.execute('SELECT 1 FROM completion').fetchone() is not None,'Require sealed native nodes.')
        for position,cell in zip(xyz,profile['configuration']['cells'],strict=True):
            row=groups.get((tuple(position),tuple(cell)))
            if not row or not row['qualified']:
                return None,ids
            entry,signals=store.read(row['event_id'],row['group_id'],with_signals=True)
            group=entry['input_group']
            step,=group['steps']
            W.require(entry['input_event_sha256']==row['input_sha256']==native.storage.sha(native.storage.encoded(group))
                      and step['time_ns']==0. and step['position_mm']==position and group['cell']==cell
                      and step['energy_keV']==profile['injection_energy_keV'],
                      'Match the exact saved cell, position, origin and injected energy.')
            ids.append(row['event_id'])
            pulses.append(native.pulse.prepare_native(signals,channels,terminal_complete=True))
    finally:
        store.close()
    return pulses,ids


def _event(read,context,event,guide,lines,sources):
    tid=event['original_trigger_id']
    receipt=guide['profile']
    _,complete=read(receipt['completion'])
    _,plan=read(complete['plan'])
    _,doc=read(complete['result'])
    arrival=doc['accepted_first_interaction_onset_relative_ns']
    obs,meta,times=context
    xyz=guide['positions_mm']
    held=receipt.get('center_only_slots',[])
    result=dict(original_trigger_id=tid,completion=receipt['completion'],center_only_slots=held,
                first_active_ns=arrival,positions_mm=xyz,full_shape=obs['full_shape'],
                measured_free_rms=doc['result']['native_weighted_residual_rms'],orders=[])
    W.require(complete['original_trigger_id']==tid and obs==plan['observation_identity']
              and plan['sigma_V']==fit.SIGMA_V and plan['rail_codes']==0 and
              plan['native_response_identity']['diffusion'] is False and
              plan['native_response_identity']['self_repulsion'] is False,
              'Use the same original unclipped ADCs, clock and linear detector response.')
    pulses,nodes=_pulses(read,complete,plan,xyz)
    result['native_ids']=nodes
    if pulses is None:
        return dict(result,status='unavailable_exact_site')
    codes=np.asarray(meta['adc_codes'])
    W.require(np.all((codes>native.digital._ADC_MIN)&(codes<native.digital._ADC_MAX)) and
              meta['volts_per_code']==native.digital._LSB_V,'Use unrailed original codes.')
    y=projection.project_two(codes*meta['volts_per_code'],times).ravel()/fit.SIGMA_V
    for order in permutations(range(3)):
        points=[xyz[j] for j in order]
        row=dict(order=list(order),lines=[])
        result['orders'].append(row)
        legs=[math.dist(x,y) for x,y in zip(points,points[1:])]
        if min(legs)<=0.:
            row['status']='undefined_direction'
            continue
        offsets=[0.,legs[0]/photon.bridge.C_MM_PER_NS,math.fsum(legs)/photon.bridge.C_MM_PER_NS]
        values=np.zeros((*codes.shape,3))
        for i,j in enumerate(order):
            elapsed=times-(arrival+offsets[i])
            use=elapsed>=0.
            values[:,use,i]=native.pulse._sample_pulse(pulses[j],elapsed[use])/plan['injection_energy_keV']
        A=projection.project_two(values,times).reshape(-1,3)/fit.SIGMA_V
        if np.linalg.matrix_rank(A)<3:
            row['status']='rank_deficient_energy_design'
            continue
        second=photon.kinematics.first_compton_state(*points,lines[0])['first_scatter_cosine']
        row.update(status='conditional_kinematics',second_cosine=second,offsets_ns=offsets)
        for line in lines:
            direct=[dict(source_id=p['id'],**_direct(A,y,p['source_mm'],points,line,second)) for p in sources]
            relaxations={name:{end:_relaxed(A,y,line,second,passive,escape)
                               for end,escape in (('absorption',False),('escape',True))}
                         for name,passive in (('any_direct_direction',False),('one_upstream_scatter',True))}
            row['lines'].append(dict(incident_keV=line,direct=direct,**relaxations))
    return dict(result,status='conditional_kinematics' if all(row['lines'] for row in result['orders'])
                else 'unavailable_order')


def _summary(events,points,disjoint):
    out=[]
    for event in events:
        row=studies._pick(event,('original_trigger_id','status','measured_free_rms','center_only_slots',
                                 'first_active_ns','native_ids','full_shape'))
        out.append(row)
        if event['status']!='conditional_kinematics':
            continue
        lines=[r for order in event['orders'] for r in order['lines']]
        def best(terms):
            terms=list(terms)
            return {k:min(row[k]['rms'] for row in terms) for k in ('absorption','escape')}
        row['direct']=[dict(source_id=p['id'],**best(r['direct'][i] for r in lines)) for i,p in enumerate(points)]
        for name in ('any_direct_direction','one_upstream_scatter'):
            row[name]=best(r[name] for r in lines)
    joint=[]
    if disjoint and all(r['status']=='conditional_kinematics' for r in out):
        counts=[math.prod(r['full_shape']) for r in out]
        for i,p in enumerate(points):
            vals=[min(r['direct'][i][k] for k in ('absorption','escape')) for r in out]
            joint.append(dict(source_id=p['id'],distance_mm=math.hypot(*p['source_mm']),
                              rms=math.sqrt(math.fsum(n*v*v for n,v in zip(counts,vals,strict=True))/sum(counts))))
    return dict(events=out,common_direct=joint,disjoint_adc_windows=disjoint,ranked=False,
                source_position_mm=None,source_distance_mm=None,uncertainty=None)


def run(declaration,output):
    read=studies._reader(W.ROOT)
    _,cfg=read(declaration)
    roster,spec,choices=studies.incident_profile_inputs(W.ROOT,read,cfg)
    contexts=site._observations(dict(archive=roster[0]['archive'],events=roster))
    lines=spec['incident_lines_keV']
    sources=spec['source_points']
    spans=sorted((e['trigger_time_ns']+e['sample_times_from_reference_ns'][0],
                  e['trigger_time_ns']+e['sample_times_from_reference_ns'][-1]) for e in roster)
    disjoint=all(a[1]<b[0] for a,b in zip(spans,spans[1:]))
    events=[_event(read,contexts[e['original_trigger_id']],e,g,lines,sources)
            for e,g in zip(roster,choices,strict=True)]
    summary=_summary(events,sources,disjoint)
    result=dict(kind=KIND,declaration=declaration,status='conditional_kinematics_only',scope=SCOPE,
                events=events,summary=summary,incident_lines_keV=lines,source_points=sources,
                canonical_electron_rest_keV=REST,source_sha256={Path(p).name:W.sha(p) for p in
                    (__file__,site.__file__,studies.__file__,native.pulse.__file__,photon.kinematics.__file__)},
                numpy_version=np.__version__,new_native=0,new_adc_scores=0,new_noise=0,new_draws=0)
    site.shared.save(output,result)
    return summary


WITNESS_KIND='gegi_incident_passive_witness_v1'
WITNESS_SCOPE=('One upstream scatter at the saved energy extrema. Each witness uses the actual '
               'source, Ge geometry and Al or air. A missing witness leaves other energies and '
               'azimuths open. Geometric existence supplies no angular integral, rates or source odds.')


def _transverse(axis):
    v=np.cross(axis,np.eye(3)[np.argmin(np.abs(axis))])
    return v/np.linalg.norm(v)


def _material_arcs(geometry,x,w,u0,uc,us,cot):
    """Interior candidates from material boundary crossings, without a direction grid.

    With t=tan(azimuth/2), u=U/q, m=w.U and h²=|w|²q²-m², the passive
    point is (x*q²-m*U+cot(alpha)*U*h)/q². Squaring each surface
    equation may add splits. Only the unsquared geometry accepts a point.
    """
    q=Polynomial([1.,0.,1.])
    U=[Polynomial([a+b,2.*c,a-b]) for a,b,c in zip(u0,uc,us,strict=True)]
    m=sum((v*float(w[j]) for j,v in enumerate(U)),Polynomial([0.]))
    h2=q*q*float(w@w)-m*m
    D=[q*q*float(x[j])-m*v for j,v in enumerate(U)]
    R=[v*cot for v in U]
    cuts={-math.pi,0.,math.pi}
    def split(equation):
        for t in equation.roots():
            if np.isreal(t):
                cuts.add(2.*math.atan(t.real))
    split(m*m-h2*cot*cot)
    cylinders=[geometry._envelope(),*geometry.layout['parts']]
    planes={(j,sign*geometry.world_half_width_mm) for j in range(3) for sign in (-1,1)}
    planes.update((2,t[k]) for t in cylinders for k in ('zmin_mm','zmax_mm'))
    for j,level in planes:
        d=D[j]-q*q*level
        split(d*d-R[j]*R[j]*h2)
    f=D[0]**2+D[1]**2+(R[0]**2+R[1]**2)*h2
    g=2.*(D[0]*R[0]+D[1]*R[1])
    for radius in {part[key] for part in cylinders for key in ('rmin_mm','rmax_mm') if part[key]>0.}:
        split((f-q**4*radius**2)**2-h2*g*g)
    cuts=sorted(cuts)
    return list(zip(cuts,cuts[1:]))


def _cone(w,axis,c1):
    e=w-(w@axis)*axis
    e=e/np.linalg.norm(e) if np.linalg.norm(e)>0. else _transverse(axis)
    s1=math.sqrt(1.-c1*c1)
    return c1*axis,s1*e,s1*np.cross(axis,e)


def _witness(geometry,source,points,line,score,branch):
    """Invert the first two scatter angles to construct a passive vertex."""
    c0=score['upstream_cosine']
    c1=score['first_cosine']
    if min(score['deposits_keV'])<=0. or score['upstream_loss_keV']<=0.:
        return dict(status='zero_recoil_at_profile_limit')
    if not (-1.<c0<1. and -1.<c1<1.):
        return dict(status='angular_endpoint_or_unresolved')
    x,y,z=np.asarray(points)
    w=x-source
    axis=(y-x)/np.linalg.norm(y-x)
    u0,uc,us=_cone(w,axis,c1)
    cot=c0/math.sqrt(1.-c0*c0)
    # r>0 iff the angle between w and u is smaller than the upstream
    # scatter angle. The source-facing meridian maximizes w.u.
    margin=float(w@(u0+uc)/np.linalg.norm(w)-c0)
    if margin<=0.:
        return dict(status='no_positive_leg_at_profile_angles',cosine_margin=margin)
    exit_info=None
    if branch=='escape':
        incoming=(z-y)/np.linalg.norm(z-y)
        outgoing=score['outgoing_keV']
        cosine=1.-REST*(1./outgoing-1./(outgoing+score['deposits_keV'][2]))
        if not -1.<=cosine<=1.:
            return dict(status='unresolved_exit_angle')
        ray=cosine*incoming+math.sqrt(1.-cosine*cosine)*_transverse(incoming)
        exit_info=geometry.world_exit(z,ray)
        if exit_info['status']!='known':
            return dict(status='unknown_exit_path',exit=exit_info)
    candidates={}
    failures=[]
    arcs=_material_arcs(geometry,x,w,u0,uc,us,cot)
    for a,b in sorted(arcs,key=lambda s:s[0]-s[1]):
        angle=.5*(a+b)
        u=u0+math.cos(angle)*uc+math.sin(angle)*us
        r=float(w@u-np.linalg.norm(np.cross(w,u))*cot)
        if r<=0.:
            continue
        point=x-r*u
        material=geometry.material_at(point)
        if material not in ('G4_Al','G4_AIR') or material in candidates:
            continue
        path=[source,point,*points]
        segments=[geometry.segment(p,q) for p,q in zip(path,path[1:])]
        if not all(k['status']=='known' for k in segments):
            failures.append(dict(point_mm=point.tolist(),segments=[k for k in segments if k['status']!='known']))
            continue
        # Reconstruct all recoil energies from the actual vertices. The
        # terminal exit test is a single witness, without survival weights.
        energy=line
        losses=[]
        if exit_info:
            path.append(exit_info['end_mm'])
        for a,b,c in zip(path,path[1:],path[2:]):
            state=photon.kinematics.first_compton_state(a,b,c,energy)
            losses.append(state['expected_first_deposit_keV'])
            energy=state['intermediate_keV']
        if not exit_info:
            losses.append(energy)
            energy=0.
        saved=[score['upstream_loss_keV'],*score['deposits_keV'],score['outgoing_keV']]
        change=max(abs(l-s) for l,s in zip([*losses,energy],saved,strict=True))
        if change>1.e-9:  # round-trip arithmetic in keV, independent of detector resolution
            failures.append(dict(point_mm=point.tolist(),energy_roundtrip_error_keV=change))
            continue
        clock=photon._clock([k['length_mm'] for k in segments])
        candidates[material]=dict(point_mm=point.tolist(),azimuth_rad=angle,
            paths_mm=[k['paths_mm'] for k in segments],clock=clock,
            energy_roundtrip_error_keV=change,upstream_loss_keV=losses[0],deposits_keV=losses[1:],
            outgoing_keV=energy,exit=exit_info)
        if len(candidates)==2:
            break
    return dict(status='material_witness' if candidates else 'no_verified_material_witness',
                cosine_margin=margin,materials=candidates,unresolved=failures)


def witnesses(declaration,output):
    from collections import Counter
    from gegi_passive_chain_geometry import CanonicalMaterialPaths
    read=studies._reader(W.ROOT)
    _,cfg=read(declaration)
    _,profile=read(cfg['energy_profile'])
    _,origin=read(profile['declaration'])
    events,spec,_=studies.incident_profile_inputs(W.ROOT,read,origin)
    _,experiment=read(spec['physical_context_experiment'])
    W.require(cfg['kind']==WITNESS_KIND+'_declaration' and profile['kind']==KIND and
              cfg['geometry']==experiment['physical_inputs']['geometry'] and
              spec['source_points']==profile['source_points'] and
              cfg['selected_original_trigger_ids']==[e['original_trigger_id'] for e in events],
              'Retain all original profiles and the canonical detector.')
    geometry=CanonicalMaterialPaths(W.ROOT,cfg['geometry'])
    results=[]
    summaries=[]
    for source in profile['source_points']:
        point=source['source_mm']
        W.require(geometry.source_admissible(point),'Keep the source inside the original measurement domain.')
        group=[]
        for event in profile['events']:
            xyz=event['positions_mm']
            W.require(all(geometry.material_at(p)=='G4_Ge' for p in xyz),'All active coordinates must be inside Ge.')
            rows=[]
            for order in event['orders']:
                for record in order['lines']:
                    ordered=[xyz[j] for j in order['order']]
                    for end,score in record['one_upstream_scatter'].items():
                        witness=_witness(geometry,np.array(point),ordered,record['incident_keV'],score,end)
                        rows.append(dict(order=order['order'],incident_keV=record['incident_keV'],terminal=end,
                                         rms=score['rms'],**witness))
            valid=[r for r in rows if r['status']=='material_witness']
            event_summary=dict(original_trigger_id=event['original_trigger_id'],center_only_slots=event['center_only_slots'],
                               order_count=len(event['orders']),profiles=len(rows),witnessed=len(valid),
                               statuses=dict(Counter(row['status'] for row in rows)))
            for material in ('G4_Al','G4_AIR'):
                best=min((r for r in valid if material in r['materials']),key=lambda r:r['rms'],default=None)
                event_summary[material]=None if best is None else dict(
                    order=best['order'],incident_keV=best['incident_keV'],terminal=best['terminal'],rms=best['rms'],
                    point_mm=best['materials'][material]['point_mm'])
            group.append(event_summary)
            results.append(dict(source_id=source['id'],original_trigger_id=event['original_trigger_id'],rows=rows))
        summaries.append(dict(source_id=source['id'],events=group,all_ids_witnessed=all(r['witnessed'] for r in group)))
    value=dict(kind=WITNESS_KIND,declaration=declaration,energy_profile=cfg['energy_profile'],
               geometry=geometry.identity,status='conditional_geometry_only',scope=WITNESS_SCOPE,
               results=results,summary=summaries,source_points=profile['source_points'],
               new_native=0,new_adc_scores=0,new_draws=0,new_noise=0,
               source_sha256={Path(p).name:W.sha(p) for p in (__file__,photon.__file__,photon.kinematics.__file__)})
    site.shared.save(output,value)
    return summaries


TRANSFER_KIND='gegi_measured_passive_transfer_v1'
TRANSFER_SCOPE=('Conditional per emitted line, first Ge volume, two energy differentials and outgoing '
                'solid angle from that site. Fixed angular quadrature. Downstream interactions, '
                'waveform likelihood, energy volumes and selection are absent. No source odds.')


def _partition_leg(geometry,leg):
    """Measure disjoint chord intervals directly after a failed length subtraction."""
    if leg['status']!='unknown_material_length_balance':
        return leg
    start=np.asarray(leg['start_mm'])
    delta=np.asarray(leg['end_mm'])-start
    cuts={0.,1.,*(leg['ge_segment_parameter_interval'] or [])}
    tubes=[geometry._envelope(),*geometry.layout['parts']]
    if delta[2]!=0.:
        for z in {t[k] for t in tubes for k in ('zmin_mm','zmax_mm')}:
            cuts.add(float((z-start[2])/delta[2]))
    a=float(delta[:2]@delta[:2])
    if a>0.:
        b=float(start[:2]@delta[:2])
        for radius in {t[k] for t in tubes for k in ('rmin_mm','rmax_mm') if t[k]>0.}:
            c=float(start[:2]@start[:2])-radius**2
            disc=b*b-a*c
            if disc>=0.:
                cuts.update(((-b-math.sqrt(disc))/a,(-b+math.sqrt(disc))/a))
    cuts=sorted(t for t in cuts if 0.<=t<=1.)
    parts={name:[] for name in leg['paths_mm']}
    for lo,hi in zip(cuts,cuts[1:]):
        name=geometry.material_at(start+(.5*(lo+hi))*delta)
        if name not in parts:
            return leg
        parts[name].append((hi-lo)*leg['length_mm'])
    paths={k:math.fsum(v) for k,v in parts.items()}
    if abs(math.fsum(paths.values())-leg['length_mm'])>leg['summation_roundoff_bound_mm']:
        return leg
    return dict(status='known',paths_mm=paths,partition=dict(original=leg,cuts=cuts,lengths_mm=parts))


def _transfer(geometry,rates,source,points,line,score,count):
    """Integrate the passive point at fixed first Ge vertex and outgoing axis.

    With u pointing into X, P=X-r*u, h=|(X-S) cross u|, L=|P-S|,
    L=h/sin(alpha), r=(X-S).u-h*cot(alpha). The r² volume cancels the
    second inverse square. |dr/dcos(alpha)|/L²=1/(h sin(alpha)).
    The two Compton changes of variable have triangular Jacobian
    m²/(I² v²) for energies entering and leaving the first Ge vertex.
    """
    x,y=points[:2]
    w=x-source
    axis=(y-x)/np.linalg.norm(y-x)
    c0,c1=score['upstream_cosine'],score['first_cosine']
    sine=math.sqrt(1.-c0*c0)
    cot=c0/sine
    u0,uc,us=_cone(w,axis,c1)
    if 'incoming_keV' in score:
        incoming,middle=score['incoming_keV'],score['middle_keV']
    else:
        incoming=line-score['upstream_loss_keV']
        middle=incoming-score['deposits_keV'][0]
    if float(w@axis)/np.linalg.norm(w)==c1:
        return dict(status='unknown_collinear_source')
    def point(t):
        u=u0+math.cos(t)*uc+math.sin(t)*us
        h=float(np.linalg.norm(np.cross(w,u)))
        r=float(w@u-h*cot)
        return x-r*u,r,h
    arcs={'G4_Al':[],'G4_AIR':[]}
    for a,b in _material_arcs(geometry,x,w,u0,uc,us,cot):
        p,r,h=point((a+b)*.5)
        if r<=0. or np.max(np.abs(p))>geometry.world_half_width_mm:
            continue
        material=geometry.material_at(p)
        if material is None:
            return dict(status='unknown_material_interval',interval_rad=[a,b],point_mm=p.tolist())
        if material in arcs:
            arcs[material].append((a,b))
    ge=rates.rate_at('G4_Ge',incoming)
    if ge is None:
        return dict(status='unknown_ge_rate',energy_keV=incoming)
    kn=photon.photon.solid_angle_density_per_sr
    common=(kn(line,c0)*ge.compton_per_mm*kn(incoming,c1)
            *(REST/(incoming*middle))**2/(4.*math.pi))
    terms={}
    for material,intervals in arcs.items():
        if not intervals:
            continue
        width=math.fsum(b-a for a,b in intervals)
        step=width/count
        passive=rates.rate_at(material,line)
        if passive is None:
            return dict(status='unknown_passive_rate',material=material,energy_keV=line)
        nodes=[]
        # Midpoints on angular length within the material. Algebraic
        # splits do not add nodes or alter the normalization.
        for j in range(count):
            offset=(j+.5)*step
            for a,b in intervals:
                if offset<b-a:
                    break
                offset-=b-a
            angle=a+offset
            p,r,h=point(angle)
            if r<=0. or h<=0. or geometry.material_at(p)!=material:
                return dict(status='unknown_quadrature_point',azimuth_rad=angle,point_mm=p.tolist())
            paths=[]
            for left,right,energy in ((source,p,line),(p,x,incoming)):
                leg=_partition_leg(geometry,geometry.segment(left,right))
                if leg['status']!='known':
                    return dict(status='unknown_leg',leg=leg,point_mm=p.tolist(),azimuth_rad=angle)
                depth=[]
                for mat,length in leg['paths_mm'].items():
                    if mat=='vacuum' or length==0.:
                        continue
                    rate=rates.rate_at(mat,energy)
                    if rate is None:
                        return dict(status='unknown_attenuation',material=mat,energy_keV=energy)
                    depth.append(length*rate.total_per_mm)
                paths.append(dict(paths_mm=leg['paths_mm'],energy_keV=energy,optical_depth=math.fsum(depth)))
                if 'partition' in leg:
                    paths[-1]['partition']=leg['partition']
            tau=math.fsum(path['optical_depth'] for path in paths)
            weight=step*common*passive.compton_per_mm*math.exp(-tau)/(h*sine)
            nodes.append(dict(azimuth_rad=angle,point_mm=p.tolist(),paths=paths,h_mm=h,weight=weight))
        terms[material]=dict(width_rad=width,arcs_rad=intervals,nodes=nodes,
                             density=math.fsum(n['weight'] for n in nodes))
    if not terms:
        if score.get('status')=='energy_pair':
            # The integration rule found no material interval for this
            # node. A saved extremum with a witness must stay unresolved.
            return dict(status='empty_material_rule',weight=0.)
        return dict(status='unknown_missing_witness_arc')
    return dict(status='conditional_quadrature',materials=terms,incoming_keV=incoming,
                middle_keV=middle,density=math.fsum(t['density'] for t in terms.values()))


def incident_energy_pair(line,unit_pair):
    """Map a unit square to both physical Compton intervals, before material lookup."""
    W.require(math.isfinite(line) and line>0. and len(unit_pair)==2 and all(0.<u<1. for u in unit_pair),
              'Use an explicit positive line in keV and two interior unit coordinates.')
    energy=float(line)
    energies=[]
    logq=0.
    cosines=[]
    for u in unit_pair:
        edge=energy/(1.+B*energy)
        width=energy-edge
        outgoing=edge+float(u)*width
        if not edge<outgoing<energy:
            return dict(status='unknown_energy_endpoint')
        cosines.append(1.-REST*(1./outgoing-1./energy))
        energies.append(outgoing)
        logq-=math.log(width)
        energy=outgoing
    return dict(status='energy_pair',incident_keV=float(line),unit_pair=list(map(float,unit_pair)),
                incoming_keV=energies[0],middle_keV=energies[1],log_q_per_keV2=logq,
                upstream_cosine=cosines[0],first_cosine=cosines[1])


def weighted_incidence(geometry,rates,source,points,pair,count):
    """Physical weight per first-site volume and outgoing sr under the unit-square map.

    Apply an outer cubature weight or draw denominator separately. Later
    propagation from the first site still needs its inverse square.
    """
    if pair['status']!='energy_pair':
        return dict(status=pair['status'])
    points=np.asarray(points,float)
    source=np.asarray(source,float)
    W.require(geometry.source_admissible(source) and geometry.identity['geometry']==rates.identity['geometry']
              and type(count) is int and count>0,'Use the same detector, physical source and declared angular order.')
    if not all(geometry.material_at(p)=='G4_Ge' for p in points):
        return dict(status='unknown_active_support')
    w=points[0]-source
    axis=points[1]-points[0]
    if not np.linalg.norm(axis)>0. or not all(-1.<pair[k]<1. for k in ('upstream_cosine','first_cosine')):
        return dict(status='unknown_scattering_axis_or_endpoint')
    u0,uc,_=_cone(w,axis/np.linalg.norm(axis),pair['first_cosine'])
    if float(w@(u0+uc))/np.linalg.norm(w)<=pair['upstream_cosine']:
        return dict(status='no_positive_leg_at_pair',weight=0.)
    result=_transfer(geometry,rates,source,points,pair['incident_keV'],pair,count)
    if 'density' in result:
        if result['density']==0.:
            return dict(status='unknown_density_underflow',transfer=result)
        result['weight']=result['density']*math.exp(-pair['log_q_per_keV2'])
    return result


def transfer(declaration,output):
    from collections import Counter
    from gegi_passive_chain_geometry import CanonicalMaterialPaths
    from gegi_passive_chain_rates import ExactMaterialRates
    read=studies._reader(W.ROOT)
    _,cfg=read(declaration)
    _,witness=read(cfg['vertices'])
    _,profile=read(witness['energy_profile'])
    _,origin=read(profile['declaration'])
    _,spec,_=studies.incident_profile_inputs(W.ROOT,read,origin)
    _,experiment=read(spec['physical_context_experiment'])
    _,rule=read(cfg['angular_rule'])
    inputs=experiment['physical_inputs']
    count=rule['azimuth_points']
    previous={}
    if cfg.get('resume'):
        _,old=read(cfg['resume'])
        _,prior=read(old['declaration'])
        W.require(old['kind']==TRANSFER_KIND and all(prior[k]==cfg[k] for k in
                  ('vertices','geometry','passive_rates','angular_rule','points_per_material','selected_original_trigger_ids')),
                  'Resume the same angular and material inputs.')
        previous={e['original_trigger_id']:e['rows'] for e in old['results']}
    W.require(cfg['kind']==TRANSFER_KIND+'_declaration' and witness['kind']==WITNESS_KIND
              and profile['kind']==KIND and cfg['selected_original_trigger_ids']==spec['selected_original_trigger_ids']
              and witness['source_points']==profile['source_points']==spec['source_points']
              and cfg['geometry']==inputs['geometry']==witness['geometry']['geometry']
              and count==cfg['points_per_material'] and type(count) is int and count>0,
              'Keep the original measured profiles, geometry and declared angular rule.')
    geometry=CanonicalMaterialPaths(W.ROOT,cfg['geometry'])
    rates=ExactMaterialRates(W.ROOT,geometry_binding=cfg['geometry'],
                             passive_receipts=cfg['passive_rates'],ge_table_bindings=inputs['rate_tables'])
    results=[]
    summary=[]
    for event in profile['events']:
        tid=event['original_trigger_id']
        alternatives=[(o['order'],r['incident_keV'],end,score) for o in event['orders']
                      for r in o['lines'] for end,score in r['one_upstream_scatter'].items()]
        rows=[dict(order=o,incident_keV=line,terminal=end,rms=score['rms'],sources={})
              for o,line,end,score in alternatives]
        for source in witness['source_points']:
            sid=source['id']
            group=next(g for g in witness['results'] if g['original_trigger_id']==tid and g['source_id']==sid)
            for j,(row,saved,(_,line,end,score)) in enumerate(zip(rows,group['rows'],alternatives,strict=True)):
                W.require(all(row[k]==saved[k] for k in ('order','incident_keV','terminal','rms')),
                          'Use the matching extremum at each source.')
                term=dict(status=saved['status'])
                if saved['status']=='material_witness':
                    old_term=previous[tid][j]['sources'][sid] if previous else None
                    if old_term and old_term['status']!='unknown_leg':
                        term=old_term
                    else:
                        xyz=np.array([event['positions_mm'][i] for i in row['order']])
                        term=_transfer(geometry,rates,np.asarray(source['source_mm']),xyz,line,score,count)
                row['sources'][sid]=term
        results.append(dict(original_trigger_id=tid,rows=rows))
        paired=[dict(order=r['order'],incident_keV=r['incident_keV'],terminal=r['terminal'],rms=r['rms'],
                     densities={sid:v['density'] for sid,v in r['sources'].items()})
                for r in rows if all('density' in t for t in r['sources'].values())]
        statuses=Counter(t['status'] for r in rows for t in r['sources'].values())
        summary.append(dict(original_trigger_id=tid,center_only_slots=event['center_only_slots'],
                            statuses=dict(statuses),paired=paired))
    value=dict(kind=TRANSFER_KIND,declaration=declaration,vertices=cfg['vertices'],
               source_points=witness['source_points'],geometry=geometry.identity,rate_identity=rates.identity,
               density_units='mm^-3 keV^-2 sr^-1',points_per_material=count,results=results,summary=summary,
               resumed_from=cfg.get('resume'),
               status='conditional_transfer_only',scope=TRANSFER_SCOPE,new_draws=0,new_native=0,new_adc_scores=0,
               source_sha256={Path(p).name:W.sha(p) for p in (__file__,photon.photon.__file__)})
    site.shared.save(output,value)
    return [s['statuses'] for s in summary]


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--passive-vertices',action='store_true')
    mode.add_argument('--passive-transfer',action='store_true')
    args=parser.parse_args()
    output=args.output.resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and not output.exists(),'Use a fresh local result.')
    operation=transfer if args.passive_transfer else witnesses if args.passive_vertices else run
    print(json.dumps(operation(site.shared.binding(W.ROOT,args.declaration.resolve()),output),allow_nan=False))
