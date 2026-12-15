"""Full-window native response of two measured cells at fixed position and onset.

For each source direction the first energy is fixed by Compton kinematics.
At fixed order the projected voltage residual is exactly quadratic in the
second energy. Store the quadratic over its entire allowed escape interval.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import time

import numpy as np

import gegi_clustered_sensitivity as inputs

fit=inputs.fit
measured=inputs.measured
F=inputs.F
W=inputs.W
bind=inputs.bind
read=inputs.read
REST=inputs.ELECTRON_REST_KEV
KIND='gegi_clustered_readout_v1'


def sites(event):
    # The weighted mean of a single site is exactly the original coordinate.
    # Keep the old multiply/divide roundoff in the geometry ledger only.
    result=[]
    for c in event['clusters']:
        active=[i for i in c['slots'] if event['energies_keV'][i]>0.]
        W.require(active,'Both measured cells need positive support.')
        x=event['slots_mm'][active[0]] if len(active)==1 else c['position_mm']
        result.append(dict(cell=c['cell'],position_mm=x,positive_slots=active,
            geometry_position_mm=c['position_mm'],centroid_roundoff_mm=math.dist(x,c['position_mm'])))
    return result


def energy_curve(source,xyz,line,A,y):
    """Return SSE = minimum_unbounded + curvature*(E2 - centre)^2."""
    incoming=xyz[0]-source
    flight=xyz[1]-xyz[0]
    cosine=float((incoming/np.linalg.norm(incoming))@(flight/np.linalg.norm(flight)))
    if not -1.<=cosine<=1.:
        return dict(status='unknown_cosine',cosine=cosine)
    mid=line/(1.+line*(1.-cosine)/REST)
    first=line-mid
    high=mid*(mid/(mid+REST/2.))
    column=A[:,1]
    curvature=float(column@column)
    if not curvature>0.:
        return dict(status='unavailable_second_response')
    target=y-first*A[:,0]
    centre=float(column@target)/curvature
    residual=target-centre*column
    minimum=float(residual@residual)
    optimum=min(high,max(0.,centre))
    rms=math.sqrt((minimum+curvature*(centre-optimum)**2)/len(y))
    return dict(status='conditional_quadratic',first_cosine=cosine,first_deposit_keV=first,
        second_incoming_keV=mid,second_deposit_support_keV=[0.,high],centre_keV=centre,
        minimum_unbounded_sse=minimum,curvature_per_keV2=curvature,minimum_rms=rms,
        minimum_location='interior' if 0.<centre<high else 'boundary_limit',
        limiting_second_deposit_keV=optimum,outgoing_at_limit_keV=mid-optimum)


def _event(folder,receipt,event,case,points,response):
    done,plan,state=case
    tid=event['original_trigger_id']
    cells=sites(event)
    with np.load(fit.bound(W.ROOT,plan['observation']),allow_pickle=False) as data:
        observed=data['full_adc_codes'].astype(float)*F.digital._LSB_V
        times=data['sample_times_from_trigger_ns'].copy()
    W.require(plan['observed_volts_sha256']==measured.chain._hash_array(observed)
              and times.tolist()==plan['sample_times_ns'] and observed.shape==(34,len(times))
              and plan['configuration']['interaction_order']==[0,1,2],
              'Retain original unrailed voltages, sample clock and ordered measured slots.')
    y=measured.projection.project_two(observed,times).ravel()/plan['sigma_V']
    first_slot=next(i for i,e in enumerate(event['energies_keV']) if e>0.)
    with np.load(fit.bound(W.ROOT,done['artifacts']['accepted-arrays']),allow_pickle=False) as pack:
        arrivals=pack['arrival_ns']
    W.require(measured.chain._hash_array(arrivals)==state['current_arrays_sha256']['arrival_ns'],
              'Use the accepted first positive arrival without an additional source flight.')
    onset=float(arrivals[first_slot])
    result=dict(original_trigger_id=tid,profile=event['profile'],cells=cells,first_positive_slot=first_slot,
        first_positive_ns=onset,original_arrivals_ns=arrivals.tolist(),sample_count=len(y),
        original_three_slot_rms=state['native_weighted_residual_rms'],orders=[])
    for order in dict.fromkeys(tuple(b['order']) for b in event['branches']):
        pair=[cells[k] for k in order]
        xyz=np.asarray([p['position_mm'] for p in pair])
        dt=math.dist(*xyz)/measured.C
        name=f'columns-{tid}-{order[0]}.npz'
        path=folder/name
        meta=dict(plan=receipt,original_trigger_id=tid,order=list(order),arrival_ns=[onset,onset+dt])
        sub=dict(meta,curves=[])
        result['orders'].append(sub)
        try:
            if not path.exists():
                columns=np.stack([measured.chain.forward._response(response,x,c['cell'],t,observed.shape)
                    for c,x,t in zip(pair,xyz,meta['arrival_ns'],strict=True)],axis=2)
                inputs.files.save_npz(path,meta,volts_per_keV=columns)
            with np.load(path,allow_pickle=False) as pack:
                W.require(json.loads(pack['metadata_utf8'].tobytes())==meta,'Preserve original voltage columns.')
                A=measured.projection.project_two(pack['volts_per_keV'],times).reshape(-1,2)/plan['sigma_V']
        except F.NativePointUnavailable as exc:
            sub.update(status='unknown_native',failure=exc.record)
            continue
        free,_,rank,_=np.linalg.lstsq(A,y,rcond=None)
        sub.update(status='available',columns=bind(path),rank=int(rank),
            unrestricted_rms=float(np.linalg.norm(A@free-y)/math.sqrt(len(y))),
            unrestricted_energies_keV=free.tolist())
        for k,b in enumerate(event['branches']):
            if tuple(b['order'])!=order:
                continue
            for i,p in enumerate(points):
                curve=energy_curve(np.array(p['position_mm']),xyz,b['incident_keV'],A,y)
                sub['curves'].append(dict(curve,branch_index=k,point_index=i,incident_keV=b['incident_keV']))
    return result


def run(declaration,folder):
    cfg=read(declaration)
    physical=read(cfg['response'])
    geom=read(physical['geometry'])
    noise=read(physical['sensitivity'])
    original=read(noise['declaration'])
    W.require(cfg['kind']==KIND+'_declaration' and physical['kind']=='gegi_clustered_escape_response_v1'
              and physical['geometry']==noise['geometry'] and noise['kind']==inputs.KIND
              and physical['selected_original_trigger_ids']==cfg['selected_original_trigger_ids']
              and not (folder/'COMPLETE.json').exists(),'Use the sealed measured positions only once.')
    cases,sources=inputs._inputs(original,geom)
    folder.mkdir(parents=True,exist_ok=True)
    fit.save(folder/'plan.json',dict(declaration=declaration,sources=[bind(Path(m.__file__)) for m in
             (fit,measured,inputs,F,measured.projection,inputs.files)]+[bind(Path(__file__))]))
    receipt=bind(folder/'plan.json')
    first=cases[0][1]
    monitor=F.Monitor(folder)
    monitor.data['available_memory_before_worker_bytes']=F.available_memory()
    worker=fit._Worker(W.ROOT,folder,first,monitor)
    start=time.monotonic()
    path=folder/'native.sqlite'
    store=F.storage.Store(path,dict(plan_sha256=receipt['sha256'],request_sha256=first['native_request']['sha256']),
                          create=not path.exists())
    results=[]
    try:
        with monitor:
            response=fit.SourceNativeResponses(worker,store,first['native_channels'],folder,monitor,
                                               first['sample_times_ns'],old_sources=sources)
            for event,case in zip(geom['events'],cases,strict=True):
                result=_event(folder,receipt,event,case,physical['points'],response)
                results.append(result)
                print(result['original_trigger_id'],[x.get('unrestricted_rms') for x in result['orders']],flush=True)
            keys=list(store.keys())
            W.require(keys==[(item['event_id'],0) for item in response.records],'Keep every native group.')
            if store.db.execute('SELECT 1 FROM completion').fetchone() is None:
                store.seal(dict(plan=receipt,native_group_keys=keys))
    except BaseException as error:
        with (folder/'failures.jsonl').open('a') as log:
            print(json.dumps(dict(error=repr(error),plan=receipt)),file=log)
        raise
    finally:
        store.close()
        worker.close()
    curves=[c for e in results for o in e['orders'] for c in o['curves']]
    counts=dict(available=sum(c['status']=='conditional_quadratic' for c in curves),
                expected=physical['summary']['factors'])
    fit.save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,plan=receipt,
            response=cfg['response'],archive=geom['archive'],selected_original_trigger_ids=cfg['selected_original_trigger_ids'],
            events=results,summary=counts,status='conditional_voltage_only',scope=cfg['scope'],
            artifacts={k:bind(folder/k) for k in ('native.sqlite','forward-progress.json','native-ready.json')
                       if (folder/k).exists()},native_reuse=response.receipt(),elapsed_seconds=time.monotonic()-start,
            new_noise=0,new_transport=0,new_field_solves=0,new_exact_adc_scores=0,
            source_position_mm=None,source_distance_mm=None,confidence_interval_mm=None))
    print(counts,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep new native groups in the local scientific tree.')
    with W.execution_lease(W.ROOT):
        run(bind(args.declaration),folder)
