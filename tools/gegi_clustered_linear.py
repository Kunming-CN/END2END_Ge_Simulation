"""Use a stopped measured fit's signed residual in the local cone response.

The orthogonal projection splits the analog error in one fixed tangent
space. A constraint on each measured cone consumes one direction of
that space. No nonlinear detector response is evaluated at a shifted point.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

import gegi_clustered_sensitivity as local

W=local.W
read=local.read
bind=local.bind
KIND='gegi_clustered_linear_response_v1'


def _constraint_change(x,event,branch,metric):
    i,j=branch['order']
    a,da,E,dE=local._centroid(event,event['clusters'][i],metric)
    b,db,_,_=local._centroid(event,event['clusters'][j],metric)
    u=x-a
    v=a-b
    r,d=np.linalg.norm(u),np.linalg.norm(v)
    u,v=u/r,v/d
    cosine=float(u@v)
    axis=(u-cosine*v)@(da-db)/d
    incoming=-(v-cosine*u)@da/r
    return axis+incoming+local.ELECTRON_REST_KEV*dE/(branch['incident_keV']-E)**2


def _event(event,metric,points):
    tid=event['original_trigger_id']
    fit=read(event['profile'])
    plan=read(fit['plan'])
    state=read(fit['result'])['result']
    out=dict(original_trigger_id=tid,profile=event['profile'],fit_status=metric['fit_status'],
             original_rms=metric['nominal_residual_rms'],curves=[])
    W.require(metric['original_trigger_id']==tid==fit['original_trigger_id'] and metric['fit_plan']==fit['plan']
              and metric['energy_face']==fit['energy_face'],'Bind the original measured state and active face.')
    if metric['status']!='local_metric_available':
        return dict(out,status=metric['status'])
    with np.load(local.fit.bound(W.ROOT,metric['derivatives']),allow_pickle=False) as data:
        A=data['design']
    with np.load(local.fit.bound(W.ROOT,fit['artifacts']['accepted-arrays']),allow_pickle=False) as data:
        r=data['residual']
    W.require(local.measured.chain._hash_array(r)==state['current_arrays_sha256']['residual']
              and A.shape==(r.size,metric['rank']) and metric['free_indices'][-1]==9,
              'Use the saved signed prediction minus observation and joint full-rank design.')
    free=metric['free_indices']
    n=len(free)
    active=metric['active']
    # One decomposition, ordered to isolate the energy and clock subspaces.
    perm=list(range(n,A.shape[1]))+[n-1]+list(range(n-1))
    Q,R=np.linalg.qr(A[:,perm],mode='reduced')
    scores=Q.T@r
    delta=np.empty(A.shape[1])
    delta[perm]=np.linalg.solve(R,-scores)
    orthogonal=r-Q@scores
    sse=float(orthogonal@orthogonal)
    unit=math.sqrt(r.size)
    def rms_after(k):
        return float(np.linalg.norm(r-Q[:,:k]@scores[:k])/unit)
    coords=np.asarray(state['accepted_free_vector'])[free]
    energies=np.asarray(event['energies_keV'])[active]
    bounds=np.asarray(plan['configuration']['free_bounds'])[:,free]
    scale=np.asarray(plan['configuration']['parameter_scales'])[free]

    def support(step):
        positions=coords+step[:n]
        return dict(inside_box=bool(np.all(positions>=bounds[0]) and np.all(positions<=bounds[1])),
                    positive_face=bool(np.all(energies+step[n:]>0.)),
                    scaled_displacement=float(np.linalg.norm(step[:n]/scale)))

    covariance=np.array(metric['covariance'])
    out.update(status='linear_decomposition',sample_count=int(r.size),parameters=metric['parameters'],
        rank=metric['rank'],energy_rms=rms_after(len(active)),energy_and_onset_rms=rms_after(len(active)+1),
        orthogonal_rms=math.sqrt(sse)/unit,unbounded_delta=delta.tolist(),support=support(delta),
        saved_step_scale=plan['config']['max_scaled_step_norm'],derivatives=metric['derivatives'])
    for p in points:
        x=np.array(p['position_mm'])
        for f in p['factors']:
            if f['original_trigger_id']!=tid:
                continue
            k=f['branch_index']
            row=dict(point_index=p['point_index'],branch_index=k)
            out['curves'].append(row)
            if f.get('local_cosine_variance') is None:
                row.update(status='unavailable_constraint')
                continue
            # Conditional minimum of ||r+A dz||² under g+G dz=0.
            # The saved local guide had variance G C G^T but assumed
            # G delta=0. The accepted profile need not be stationary.
            G=_constraint_change(x,event,event['branches'][k],metric)
            variance=f['local_cosine_variance']
            CG=covariance@G
            W.require(math.isclose(float(G@CG),variance,rel_tol=1.e-9) and variance>0.,
                      'Use the saved cosine convention and full covariance.')
            shift=float(G@delta)
            offset=f['cosine_residual']+shift
            penalty=offset**2/variance
            conditional=delta-CG*(offset/variance)
            row.update(status='conditional_linear_minimum',support=support(conditional),
                signed_cosine_shift=shift,shift_in_noise_units=shift/math.sqrt(variance),
                projected_cosine_residual=offset,additional_sse=penalty,
                conditional_rms=math.sqrt((sse+penalty)/r.size))
    return out


def run(declaration,folder):
    cfg=read(declaration)
    signal=read(cfg['response'])
    metric=read(cfg['sensitivity'])
    geometry=read(metric['geometry'])
    shared=read(cfg['history'])
    W.require(cfg['kind']==KIND+'_declaration' and cfg['sensitivity']==signal['sensitivity']
              and signal['geometry']==metric['geometry'] and metric['kind']==local.KIND
              and shared['selected_original_trigger_ids']==cfg['selected_original_trigger_ids']==metric['selected_original_trigger_ids']
              and read(shared['readout'])['response']==cfg['response']
              and shared['summary']['earlier_support_windows']==0
              and not any(l['other_driven_samples'] for l in shared['layout'])
              and not (folder/'COMPLETE.json').exists(),
              'Use this per-window projection only after the saved homogeneous-tail closure.')
    folder.mkdir(parents=True,exist_ok=True)
    cases=[]
    paths=[]
    for e,m in zip(geometry['events'],metric['metrics'],strict=True):
        file=folder/('case-'+str(e['original_trigger_id'])+'.json')
        if not file.exists():
            local.fit.save(file,dict(declaration=declaration,result=_event(e,m,signal['points'])))
        case=W.read(file)
        W.require(case['declaration']==declaration,'Preserve the original local response inputs.')
        cases.append(case['result'])
        paths.append(bind(file))
    curves=[r for c in cases for r in c['curves'] if r['status']=='conditional_linear_minimum']
    summary=dict(events=len(cases),available=len(curves),expected=signal['summary']['factors'],
        within_box_and_positive=sum(r['support']['inside_box'] and r['support']['positive_face'] for r in curves))
    local.fit.save(folder/'COMPLETE.json',dict(kind=KIND,status='conditional_tangent_only',declaration=declaration,
         archive=geometry['archive'],selected_original_trigger_ids=cfg['selected_original_trigger_ids'],
         summary=summary,cases=paths,scope=cfg['scope'],producer=bind(Path(__file__)),new_fits=0,new_native=0,
         new_transport=0,new_noise=0,source_position_mm=None,source_distance_mm=None,confidence_interval_mm=None))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    target=args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local'),'Use the local scientific tree.')
    run(bind(args.declaration),target)
