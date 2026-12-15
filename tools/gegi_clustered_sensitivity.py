"""Local voltage-noise sensitivity of saved two-cell cone intersections.

Keep the measured active face and all accepted parameters fixed. Only the
missing first derivatives are requested. This is a linearized instrument
metric at the saved points, not covariance of a converged nonlinear fit.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import time

import numpy as np

import gegi_clustered_source as clusters
import gegi_photon_chain_fit_runner as fit
import gegi_measured_position_onset as measured
import gegi_photon_chain_integral_runner as files
from gegi_incident_hypotheses import ELECTRON_REST_KEV

W=fit.W
F=fit.F
bind=clusters._binding
read=clusters._read
KIND='gegi_clustered_source_sensitivity_v1'


def _inputs(cfg,geometry):
    observation=read(cfg['observation'])
    W.require(geometry['kind']==clusters.KIND and cfg['profiles']==geometry['profiles']
              and observation['archive']==geometry['archive']
              and observation['selected_original_trigger_ids']==geometry['selected_original_trigger_ids'],
              'Use the original measured windows and their complete geometry.')
    used=set()
    sources=[]
    cases=[]
    for item,obs,event in zip(cfg['profiles'],observation['events'],geometry['events'],strict=True):
        done=read(item)
        plan=read(done['plan'])
        result=read(done['result'])['result']
        root=fit.bound(W.ROOT,item).parent
        cols=set(obs['union_columns'])
        W.require(done['kind']==measured.KIND and plan['native_request']==cfg['native_request']
                  and plan['numpy_version']==np.__version__ and plan['rail_codes']==0
                  and result['linearization_pending'] and result['energy_face']==event['energy_face']
                  and result['accepted_energies_keV']==event['energies_keV']
                  and result['accepted_free_vector'][:9]==sum(event['slots_mm'],[])
                  and done['original_trigger_id']==obs['original_trigger_id']==event['original_trigger_id']
                  and obs['original_archive_adc_sha256']==event['archive_adc_sha256']
                  and not used.intersection(cols) and len(cols)==len(plan['sample_times_ns'])
                  and plan['sigma_V']==measured.chain.SIGMA_V and not plan['saved_native_sources'],
                  'Require the disjoint original measured records, pending derivatives and original face.')
        used.update(cols)
        if cases:
            first=cases[0][1]
            W.require(fit._session_signature(first)==fit._session_signature(plan)
                      and first['sample_times_ns']==plan['sample_times_ns'],
                      'One shared response cache requires identical native settings and relative clocks.')
        for artifact in done['artifacts'].values():
            fit.bound(W.ROOT,artifact)
        groups=fit._sealed_case_groups(W.ROOT,root,done['plan'],plan,done['artifacts'])
        ready=fit._Worker(W.ROOT,root,plan,None).ready
        sources.append(dict(source=root,groups=groups,channels=ready['channels'],
                            injection_energy_keV=plan['injection_energy_keV']))
        cases.append((done,plan,result))
    return cases,sources


def _linearize(case,response,folder,receipt):
    done,plan,result=case
    tid=done['original_trigger_id']
    face=done['energy_face']
    meta=dict(plan=receipt,original_trigger_id=tid,fit_plan=done['plan'],energy_face=face,
              fit_status=result['optimization_status'],nominal_residual_rms=result['native_weighted_residual_rms'])
    output=folder/f'linear-{tid}.json'
    if output.exists():
        saved=W.read(output)
        W.require(all(saved[k]==v for k,v in meta.items()),'Keep the original terminal sensitivity checkpoint.')
        return saved
    with np.load(fit.bound(W.ROOT,done['artifacts']['accepted-arrays']),allow_pickle=False) as pack:
        arrays={k:pack[k] if k in pack else None for k in measured.ARRAY_KEYS}
    hashes={k:None if a is None else measured.chain._hash_array(a) for k,a in arrays.items()}
    W.require(hashes==result['current_arrays_sha256'] and arrays['projected_jacobian'] is None,
              'Use the actual terminal columns and preserve all previous fit stops.')
    active=face['positive_sites']
    free=[3*i+j for i in active for j in range(3)]+[9]
    bounds=np.asarray(plan['configuration']['free_bounds'])
    x=arrays['free_vector']
    if face['status']!='regular_energy_face' or not np.all((x[free]>bounds[0,free]) & (x[free]<bounds[1,free])):
        meta.update(status='unavailable_face_or_boundary')
    else:
        path=folder/f'derivatives-{tid}.npz'
        try:
            if not path.exists():
                measured.linearize(arrays,face,plan['configuration']['cells'],np.array(plan['sample_times_ns']),
                                   response,plan['config'])
                # Recover the derivative at fixed energy by undoing only the
                # profile term. Include all active energies as joint variables.
                fixed=arrays['projected_jacobian']-arrays['design']@arrays['energy_jacobian']
                design=np.column_stack((fixed[:,free],arrays['design'][:,active]))
                files.save_npz(path,meta,design=design,projected_jacobian=arrays['projected_jacobian'],
                               energy_jacobian=arrays['energy_jacobian'])
            with np.load(path,allow_pickle=False) as pack:
                W.require(json.loads(pack['metadata_utf8'].tobytes())==meta,'Retain the sealed derivative identity.')
                design=pack['design']
            _,singular,vt=np.linalg.svd(design,full_matrices=False)
            rank=int(np.count_nonzero(singular>singular[0]*max(design.shape)*np.finfo(float).eps))
            meta.update(free_indices=free,active=active,rank=rank,singular_values=singular.tolist(),
                        parameters=[result['parameter_order'][k] for k in free]+[f'site_{i}_keV' for i in active],
                        derivatives=bind(path))
            if rank==design.shape[1]:
                inverse=vt.T/singular
                meta.update(status='local_metric_available',covariance=(inverse@inverse.T).tolist())
            else:
                meta.update(status='rank_deficient')
        except F.NativePointUnavailable as exc:
            meta.update(status='unknown_native_derivative',failure=exc.record)
    fit.save(output,meta)
    return meta


def _centroid(event,cluster,metric):
    center=np.asarray(cluster['position_mm'])
    E=cluster['energy_keV']
    n=len(metric['parameters'])
    dpos=np.zeros((3,n))
    denergy=np.zeros(n)
    for i in cluster['slots']:
        if i not in metric['active']:
            continue
        energy_col=len(metric['free_indices'])+metric['active'].index(i)
        for a in range(3):
            dpos[a,metric['free_indices'].index(3*i+a)]=event['energies_keV'][i]/E
        dpos[:,energy_col]=(np.asarray(event['slots_mm'][i])-center)/E
        denergy[energy_col]=1.
    return center,dpos,E,denergy


def _constraint(x,event,branch,metric):
    # g = unit(x-a).unit(a-b) - cos(theta(Ea)).
    i,j=branch['order']
    a,da,E,dE=_centroid(event,event['clusters'][i],metric)
    b,db,_,_=_centroid(event,event['clusters'][j],metric)
    distance=np.linalg.norm(x-a)
    separation=np.linalg.norm(a-b)
    u=(x-a)/distance
    axis=(a-b)/separation
    c=axis@u
    gx=(axis-c*u)/distance
    gaxis=(u-c*axis)/separation
    gparameters=gaxis@(da-db)-gx@da+ELECTRON_REST_KEV*dE/(branch['incident_keV']-E)**2
    variance=float(gparameters@np.asarray(metric['covariance'])@gparameters)
    W.require(math.isfinite(variance) and variance>=0.,'Unresolved local cone variance.')
    return gx,variance


def propagate(point,events,metrics):
    record=dict(branch_indices=point['branch_indices'],position_mm=point['real_mm'],distance_mm=point['distance_mm'])
    if any(m['status']!='local_metric_available' for m in metrics):
        return dict(record,status='unknown_profile_metric')
    x=np.array(point['real_mm'])
    data=[_constraint(x,e,e['branches'][k],m)
          for e,k,m in zip(events,point['branch_indices'],metrics,strict=True)]
    J=np.vstack([g for g,v in data])
    if np.linalg.cond(J)>=1/math.sqrt(np.finfo(float).eps):
        return dict(record,status='unresolved_intersection_derivative')
    # Only the electronic perturbations of disjoint samples are independent.
    # Each block already retains all energy, position and onset correlations.
    effects=np.linalg.solve(J,-np.diag([math.sqrt(v) for g,v in data]))
    covariance=effects@effects.T
    radial=x/np.linalg.norm(x)@effects
    return dict(record,status='local_noise_only',covariance_mm2=covariance.tolist(),
                radial_variance_by_trigger_mm2=(radial**2).tolist(),
                radial_noise_scale_mm=float(np.linalg.norm(radial)))


def run(declaration,folder):
    cfg=read(declaration)
    geometry=read(cfg['geometry'])
    W.require(cfg['kind']==KIND+'_declaration' and not (folder/'COMPLETE.json').exists(),
              'Use one declared derivative operation and preserve its output.')
    cases,sources=_inputs(cfg,geometry)
    first=cases[0][1]
    folder.mkdir(parents=True,exist_ok=True)
    fit.save(folder/'plan.json',dict(declaration=declaration,sources=[bind(Path(m.__file__)) for m in
             (fit,measured,clusters,F,measured.projection,files)]+[bind(Path(__file__))]))
    receipt=bind(folder/'plan.json')
    monitor=F.Monitor(folder)
    monitor.data['available_memory_before_worker_bytes']=F.available_memory()
    worker=fit._Worker(W.ROOT,folder,first,monitor)
    start=time.monotonic()
    path=folder/'native.sqlite'
    store=F.storage.Store(path,dict(plan_sha256=receipt['sha256'],request_sha256=first['native_request']['sha256']),
                          create=not path.exists())
    metrics=[]
    try:
        with monitor:
            response=fit.SourceNativeResponses(worker,store,first['native_channels'],folder,monitor,
                                               first['sample_times_ns'],old_sources=sources)
            for case in cases:
                metric=_linearize(case,response,folder,receipt)
                metrics.append(metric)
                print(metric['original_trigger_id'],metric['status'],metric.get('rank'),len(response.records),flush=True)
            keys=list(store.keys())
            W.require(keys==[(item['event_id'],0) for item in response.records],'Keep all derivative failures.')
            if store.db.execute('SELECT 1 FROM completion').fetchone() is None:
                store.seal(dict(plan=receipt,native_group_keys=keys))
    except BaseException as error:
        with (folder/'failures.jsonl').open('a') as log:
            print(json.dumps(dict(error=repr(error),plan=receipt)),file=log)
        raise
    finally:
        store.close()
        worker.close()
    estimates=[propagate(point,geometry['events'],metrics) for point in geometry['points']]
    result=dict(kind=KIND,plan=receipt,declaration=declaration,geometry=cfg['geometry'],archive=geometry['archive'],
                selected_original_trigger_ids=geometry['selected_original_trigger_ids'],metrics=metrics,points=estimates,
                status='conditional_linearized_noise_only',scope=cfg['scope'],native_reuse=response.receipt(),
                artifacts={k:bind(folder/k) for k in ('native.sqlite','forward-progress.json','native-ready.json')
                           if (folder/k).exists()},elapsed_seconds=time.monotonic()-start,
                new_fits=0,new_noise=0,new_field_solves=0,new_transport=0,source_position_mm=None,
                source_distance_mm=None,confidence_interval_mm=None)
    fit.save(folder/'COMPLETE.json',result)
    print('points',len(estimates),'available',sum(e['status']=='local_noise_only' for e in estimates))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    location=args.output.resolve()
    W.require(location.is_relative_to(W.ROOT/'.local'),'Keep the new store inside the local scientific tree.')
    with W.execution_lease(W.ROOT):
        run(bind(args.declaration),location)
