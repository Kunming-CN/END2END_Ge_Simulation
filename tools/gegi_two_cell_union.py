"""Source-dependent full-window response at sealed M1 two-site positions.

Each fixed location and clock gives a two-dimensional quadratic in the
ordered deposits. Its unconstrained centre is a numerical proposal only.
Every original reconstruction status accompanies the response, including
incompatible models with a saved boundary point.
"""
from __future__ import annotations

import argparse
from itertools import permutations
import json
import math
from pathlib import Path

import numpy as np

import gegi_clustered_history as shared
import gegi_clustered_source as geometry
import gegi_full_context_proposal as native

W=shared.W
read=shared.read
bind=shared.bind
REST=shared.cells.REST
KIND='gegi_measured_two_cell_union_v1'


def _library(item,e,plan,times):
    path=shared._path(item)
    doc=W.read(path)
    root=path.parent/'native'
    inputs=native.Inputs(W.ROOT)
    done=inputs.read(root/'COMPLETE.json',doc['bindings']['native_complete_sha256'])
    run=inputs.read(root/'RUN_COMPLETE.json',done['native_run_sha256'])
    original=inputs.read(root/'plan.json',done['plan_sha256'])
    W.require(doc['method']=='native_refined' and len(doc['fit']['alternatives'])==1
              and done['fit_status']==doc['status'] and run['plan_sha256']==done['plan_sha256']
              and item['original_trigger_id']==doc['original_trigger_id']==e['original_trigger_id']==done['original_trigger_id']
              and doc['observation']['archive_adc_sha256']==e['original_archive_adc_sha256']
              and original['native_response_identity']==plan['native_response_identity'],
              'The two-cell input must retain the original measured identity and status.')
    alt=doc['fit']['alternatives'][0]
    nodes=native.SavedResponses(times-e['trigger_time_ns'])
    ready=native._catalog(inputs,nodes,root,run['artifacts'],qualified_only=True)
    W.require(ready['channels']==plan['native_channels'] and len(alt['cells'])==len(alt['positions_mm'])==2,
              'Use the same signed channels and two original cells.')
    nodes.load([dict(cell=c,position_mm=x) for c,x in zip(alt['cells'],alt['positions_mm'],strict=True)])
    return doc,alt,nodes


def _order(A,y):
    Q,R=np.linalg.qr(A,mode='reduced')
    if np.linalg.matrix_rank(R)<2:
        return dict(status='rank_deficient')
    z=Q.T@y
    peak=np.linalg.solve(R,z)
    inv=np.linalg.inv(R)
    residual=y-Q@z
    sse=float(residual@residual)
    return dict(status='quadratic',deposits_keV=peak.tolist(),energy_covariance_keV2=(inv@inv.T).tolist(),
                triangular_per_keV=R.tolist(),unrestricted_sse=sse,unrestricted_rms=math.sqrt(sse/len(y)))


def profile(source_mm,event,branch):
    """Minimize the continuous escape quadratic for one arbitrary source."""
    order=event['orders'][branch['order_index']]
    if order['status']!='quadratic':
        return dict(status=order['status'])
    a,b=(np.asarray(event['positions_mm'][i]) for i in order['order'])
    u=a-np.asarray(source_mm,float)
    v=b-a
    d=math.hypot(*u)
    if not d>0. or not np.isfinite(u).all():
        return dict(status='unknown_source_direction')
    cosine=float((u/d)@(v/math.hypot(*v)))
    return profile_cosine(event,branch,cosine)


def profile_cosine(event,branch,cosine):
    """Apply the same recoil law to finite sources and parallel beams."""
    order=event['orders'][branch['order_index']]
    if order['status']!='quadratic':
        return dict(status=order['status'])
    if not -1.<=cosine<=1.:
        return dict(status='unknown_cosine')
    line=branch['incident_keV']
    mid=line/(1.+line*(1.-cosine)/REST)
    first=line-mid
    limit=mid*(mid/(mid+REST/2.))
    R=np.asarray(order['triangular_per_keV'])
    peak=np.asarray(order['deposits_keV'])
    diff=first-peak[0]
    curvature=float(R[:,1]@R[:,1])
    shift=-diff*float(R[:,0]@R[:,1])/curvature
    centre=peak[1]+shift
    recoil=min(limit,max(0.,centre))
    premium=diff**2/order['energy_covariance_keV2'][0][0]
    sse=order['unrestricted_sse']+premium+curvature*(recoil-centre)**2
    return dict(status='conditional_voltage_profile',first_deposit_keV=first,second_support_keV=[0.,limit],
        second_centre_keV=float(centre),second_curvature_per_keV2=curvature,limiting_recoil_keV=float(recoil),
        interior=bool(0.<centre<limit),outgoing_at_limit_keV=float(mid-recoil),
        conditional_rms=math.sqrt(sse/event['code_count']),minimum_sse=float(sse))


def _basis(cfg,history,prior,output):
    obs=read(history['observation'])
    times,codes,windows=shared._clock(obs,read(history['readout']))
    events=[]
    columns=[]
    for window,item in zip(windows,prior['interaction_result_bindings'],strict=True):
        idx,t,e,_,plan=window
        doc,alt,nodes=_library(item,e,plan,times)
        xyz=alt['positions_mm']
        flight=math.dist(*xyz)/native.C_MM_PER_NS
        onset=alt['onset_relative_to_trigger_ns']
        event=dict(original_trigger_id=doc['original_trigger_id'],reconstruction=item,fit_status=doc['status'],
            optimizer_status=alt['optimization_status'],boundaries=alt['boundaries'],model_compatible=alt['model_compatible'],
            cells=alt['cells'],positions_mm=xyz,first_active_ns=onset,flight_ns=flight,code_count=34*len(t),
            nodes=nodes.receipts,orders=[],branches=[])
        events.append(event)
        target=shared.cells.measured.projection.project_two(codes[:,idx]*shared.digital._LSB_V,t).ravel()/shared.SIGMA
        for n,pair in enumerate(permutations(range(2))):
            basis=[]
            for j,i in enumerate(pair):
                delay=onset+j*flight
                x,c=xyz[i],alt['cells'][i]
                active=nodes.times-delay
                active[idx]=-1.
                outside=active[active>=0.]
                W.require(not outside.size or min(outside)>=nodes.nodes[native.node_key(c,x)].time_ns[-1],
                          'A driven later window requires the joint current model.')
                basis.append(nodes(x,c,delay))
            values=np.stack(basis,axis=2)
            A=shared.cells.measured.projection.project_two(values[:,idx],t).reshape(-1,2)/shared.SIGMA
            row=dict(_order(A,target),order=list(pair),columns=[len(columns),len(columns)+1])
            event['orders'].append(row)
            columns.extend(basis)
            for line in prior['model']['incident_energies_keV']:
                branch=dict(incident_keV=line,order_index=n,order=list(pair),cone=None,status='unknown_response')
                event['branches'].append(branch)
                if row['status']!='quadratic' or min(row['deposits_keV'])<=0.:
                    continue
                res=geometry.incident.escape_geometry(row['deposits_keV'],[line],[xyz[i] for i in pair])
                case=res['incident_line_hypotheses'][0]
                forward=next(o for o in case['two_resolved_scatter_escape_orders'] if tuple(o['site_index_order'])==(0,1))
                branch.update(cone=forward['cone'],status=forward['geometry_status'],escape_keV=case['escape_photon_energy_keV'])
                if forward['cone']:
                    angle=math.radians(forward['cone']['half_angle_deg'])
                    if 0.<angle<math.pi:
                        sigma=math.sqrt(row['energy_covariance_keV2'][0][0])
                        branch['angle_noise_deg']=math.degrees(sigma*REST/(line-row['deposits_keV'][0])**2/math.sin(angle))
    with np.load(shared._path(history['union']),allow_pickle=False) as arrays:
        W.require(np.array_equal(arrays['sample_times_ns'],times),'Use the same absolute sample indices.')
        full=arrays['background_V']
    waveforms=np.stack(columns,axis=2)
    observed=codes*shared.digital._LSB_V
    shared.files.save_npz(output,dict(declaration=cfg,events=events,producer=bind(Path(__file__))),
                          volts_per_keV=waveforms,raw=shared._reduce(waveforms,observed,full),
                          projected=shared._reduce(shared._project(waveforms,windows),
                              shared._project(observed,windows),shared._project(full,windows)))


def run(declaration,folder):
    cfg=read(declaration)
    history=read(cfg['history'])
    prior=read(cfg['measured_range'])
    W.require(cfg['kind']==KIND+'_declaration' and history['kind']==shared.KIND
              and history['selected_original_trigger_ids']==cfg['selected_original_trigger_ids']
              and prior['input_bindings']['candidate_store']==history['archive']['sha256']
              and prior['model']['hypothesis']==geometry.ranges.ESCAPE and history['summary']['earlier_support_windows']==0
              and not (folder/'COMPLETE.json').exists(),'Retain the sealed measured group and earlier-history result.')
    folder.mkdir(parents=True,exist_ok=True)
    basis=folder/'union.npz'
    if not basis.exists():
        _basis(declaration,history,prior,basis)
    with np.load(basis,allow_pickle=False) as pack:
        meta=json.loads(pack['metadata_utf8'].tobytes())
    W.require(meta['declaration']==declaration,'Keep the original signed voltage columns.')
    events=meta['events']
    algebra=folder/'intersections.json'
    if not algebra.exists():
        geometry._save(algebra,dict(declaration=declaration,basis=bind(basis),
                                    **geometry.intersections(events,prior['domain'])))
    roots=W.read(algebra)
    W.require(roots['basis']==bind(basis) and roots['declaration']==declaration,'Use the same peak energies and cells.')
    points=[]
    for triple in roots['triples']:
        indices=triple['branch_indices']
        for p in triple['roots']:
            if p['status']!='external_intersection':
                continue
            factors=[[profile(p['real_mm'],e,b) for b in e['branches']] for e in events]
            s=[e['branches'][i].get('angle_noise_deg') for e,i in zip(events,indices,strict=True)]
            derivative=p['radial_derivative_mm_per_degree']
            scale=None if derivative is None or None in s else math.hypot(*(x*y for x,y in zip(s,derivative,strict=True)))
            points.append(dict(position_mm=p['real_mm'],distance_mm=p['distance_mm'],branch_indices=indices,
                               fixed_position_radial_noise_mm=scale,profiles=factors))
    unknown=[e['original_trigger_id'] for e in events if e['fit_status']!='fitted']
    summary=dict(nominal_points=len(points),triples=len(roots['triples']),unresolved_triples=roots['unresolved_triples'],
                 root_counts=roots['root_counts'],unresolved_original_trigger_ids=unknown)
    shared.cells.fit.save(folder/'COMPLETE.json',dict(kind=KIND,status='conditional_measured_guide_only',
        declaration=declaration,history=cfg['history'],selected_original_trigger_ids=cfg['selected_original_trigger_ids'],
        archive=history['archive'],basis=bind(basis),algebra=bind(algebra),events=events,points=points,summary=summary,
        producer=bind(Path(__file__)),scope=cfg['scope'],source_position_mm=None,source_distance_mm=None,
        confidence_interval_mm=None,new_native=0,new_fits=0,new_noise=0,new_transport=0))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep the conditional guide in the local scientific tree.')
    run(bind(args.declaration),folder)
