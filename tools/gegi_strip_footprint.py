"""Construct continuous Compton paths within contiguous measured strip footprints."""
from __future__ import annotations

import argparse
from itertools import permutations
import math
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from gegi_imaging import PITCH_MM, PAIR_ABS_KEV, PAIR_REL
from gegi_ordered_line_geometry import C_MM_PER_NS, W, bind, engine, ledger, read, save
from gegi_passive_chain_geometry import BOUNDARY_MM
from gegi_photon_continuation import ge_halfspaces_from_gdml

KIND='gegi_strip_footprint_v1'


def partitions(strips):
    """Only adjacent channels on the same face may be combined."""
    if not strips:
        yield []
        return
    for n in range(1,len(strips)+1):
        if strips[n-1]!=strips[0]+n-1:
            break
        for tail in partitions(strips[n:]):
            yield [strips[:n],*tail]


def groups(event):
    obs=read(event['topology']['observation'])['observation']
    charges={r['contact_id']:r['slow_energy_keV'] for r in obs['measured_collectors']}
    xs,ys=sorted(event['x_strips']),sorted(event['y_strips'])
    W.require(obs['original_trigger_id']==event['id'] and set(xs+ys)==charges.keys()
              and all(1<=i<=16 for i in xs) and all(18<=i<=33 for i in ys)
              and all(v>0 for v in charges.values()),'Require both complete collecting faces.')
    for left in partitions(xs):
        for right in partitions(ys):
            if len(left)!=len(right):
                continue
            for ordered in permutations(right):
                row=[]
                for x,y in zip(left,ordered):
                    a=math.fsum(charges[i] for i in x)
                    b=math.fsum(charges[i] for i in y)
                    limit=max(PAIR_ABS_KEV,PAIR_REL*max(a,b))
                    row.append(dict(x=x,y=y,x_keV=a,y_keV=b,x_minus_y_keV=a-b,
                                    deposit_keV=(a+b)/2,pair_flag=abs(a-b)<=limit))
                W.require(math.isclose(math.fsum(t['deposit_keV'] for t in row),
                                       event['energy_keV'],rel_tol=1.e-14),'Preserve both measured totals.')
                yield row


def footprints(pairs,crystal):
    normals,offsets=crystal
    z=normals[:,2]
    lo=-min(offsets[z==-1])
    hi=min(offsets[z==1])
    lower=np.array([[(p['x'][0]-9)*PITCH_MM,(p['y'][0]-26)*PITCH_MM,lo] for p in pairs])
    upper=np.array([[(p['x'][-1]-8)*PITCH_MM,(p['y'][-1]-25)*PITCH_MM,hi] for p in pairs])
    return (lower+upper)/2,(upper-lower)/2


def solve(center,half,crystal,kin,source,parallel):
    """Minimize maximum displacement measured in half widths. A local solve only guides construction."""
    normals,offsets=crystal
    n=len(center)
    cosines=np.array([v['cosine'] for v in kin['vertices'][:-1]])
    incident=-source/np.linalg.norm(source)
    # t bounds the relative displacement on all three axes of every site.
    # Keep the exact Ge halfspaces, including the diagonal crystal edges.
    axes=np.eye(3*n)
    ge=np.kron(np.eye(n),normals)
    mat=np.vstack([np.c_[ axes,half.ravel()],np.c_[-axes,half.ravel()],
                   np.c_[-ge,np.zeros(len(ge))]])
    base=np.r_[-center.ravel(),center.ravel(),np.tile(offsets,n)]

    def scatter(q):
        sites=q[:-1].reshape(n,3)
        legs=np.diff(sites,axis=0)
        if not parallel:
            legs=np.vstack([sites[0]-source,legs])
        lengths=np.linalg.norm(legs,axis=1)
        if not np.all(lengths>0):
            raise ArithmeticError('Coincident vertices in local search')
        rays=legs/lengths[:,None]
        if parallel:
            rays=np.vstack([incident,rays])
        cos=np.sum(rays[:-1]*rays[1:],axis=1)
        grad=np.zeros((n-1,n,3))
        for j,c in enumerate(cos):
            if j or not parallel:
                a=(rays[j+1]-c*rays[j])/lengths[j-int(parallel)]
                grad[j,j]+=a
                if j:
                    grad[j,j-1]-=a
            b=(rays[j]-c*rays[j+1])/lengths[j+1-int(parallel)]
            grad[j,j+1]+=b
            grad[j,j]-=b
        return cos-cosines,np.c_[grad.reshape(n-1,-1),np.zeros(n-1)]

    objective=np.eye(1,3*n+1,3*n)[0]
    try:
        fit=minimize(lambda q:q[-1],np.r_[center.ravel(),1.],jac=lambda q:objective,method='SLSQP',
            constraints=[dict(type='eq',fun=lambda q:scatter(q)[0],jac=lambda q:scatter(q)[1]),
                         dict(type='ineq',fun=lambda q:mat@q+base,jac=lambda q:mat)])
    except ArithmeticError as exc:
        return dict(status='undecided',reason=str(exc))
    out=dict(status='undecided',success=bool(fit.success),message=fit.message,steps=int(fit.nit))
    if not np.all(np.isfinite(fit.x)):
        return dict(out,reason='nonfinite_local_state')
    sites=fit.x[:-1].reshape(n,3)
    out.update(local_mm=sites.tolist(),local_scale=float(fit.x[-1]))
    # Rebuild a path using its proposed first point, lengths and scattering
    # planes. An optimizer exit code or a small objective never proves support.
    path=[sites[0]]
    if not parallel:
        d=path[0]-source
        if not np.linalg.norm(d)>0:
            return dict(out,reason='coincident_source')
        incident=d/np.linalg.norm(d)
    for leg,c in zip(np.diff(sites,axis=0),cosines):
        normal=np.cross(incident,leg)
        size=np.linalg.norm(normal)
        if size==0:
            return dict(out,reason='undefined_plane')
        transverse=np.cross(normal/size,incident)
        ray=c*incident+math.sqrt((1-c)*(1+c))*transverse
        incident=ray/np.linalg.norm(ray)
        path.append(path[-1]+np.linalg.norm(leg)*incident)
    points=np.array(path)
    margins=half-np.abs(points-center)
    clearance=float(min(np.min(margins),np.min(offsets-points@normals.T)))
    out.update(propagated_mm=points.tolist(),clearance_mm=clearance)
    if not clearance>BOUNDARY_MM:
        return dict(out,reason='outside_or_on_boundary')
    legs=np.diff(points,axis=0)
    lengths=np.linalg.norm(legs,axis=1)
    if not np.all(lengths>BOUNDARY_MM):
        return dict(out,reason='unresolved_leg')
    first=-source if parallel else points[0]-source
    rays=np.vstack([first/np.linalg.norm(first),legs/lengths[:,None]])
    error=np.sum(rays[1:]*rays[:-1],axis=1)-cosines
    return dict(out,status='interior_witness',cosine_roundoff=error.tolist(),
                flight_from_first_ns=(np.r_[0.,np.cumsum(lengths)]/C_MM_PER_NS).tolist(),
                source_to_first_ns=None if parallel else float(np.linalg.norm(first)/C_MM_PER_NS))


def calculate(event,pairs,crystal,views):
    center,half=footprints(pairs,crystal)
    energies=[p['deposit_keV'] for p in pairs]
    orders=[]
    for perm in permutations(range(len(pairs))):
        kin=ledger(energies,perm)
        if kin['unsupported']:
            kin.update(status='unsupported_free_electron_angles')
        elif len(pairs)<2:
            kin.update(status='no_scatter')
        else:
            kin.update(status='constructed_or_undecided',views={
                key:solve(center[list(perm)],half[list(perm)],crystal,kin,np.array(v['source_mm']),v['parallel'])
                for key,v in views.items()})
        orders.append(kin)
    return dict(id=event['id'],pairs=pairs,pair_flag=all(p['pair_flag'] for p in pairs),
                maximum_gap_keV=max(abs(p['x_minus_y_keV']) for p in pairs),
                center_mm=center.tolist(),half_mm=half.tolist(),orders=orders)

def summarize(event,parts,views):
    counts={v:dict(tried=0,interior=0,flagged_tried=0,flagged_interior=0) for v in views}
    norders=unsupported=undirected=0
    matches=[]
    for i,ref in enumerate(parts):
        part=read(ref)
        paired=part['pair_flag']
        if paired:
            matches.append(dict(index=i,pairs=part['pairs'],maximum_gap_keV=part['maximum_gap_keV']))
        for k in part['orders']:
            norders+=1
            unsupported+=bool(k['unsupported'])
            undirected+=k['status']=='no_scatter'
            for key,val in k.get('views',{}).items():
                row=counts[key]
                row['tried']+=1
                row['flagged_tried']+=paired
                if val['status']=='interior_witness':
                    row['interior']+=1
                    row['flagged_interior']+=paired
    return dict(id=event['id'],observation=event['topology']['observation'],parts=parts,assignments=len(parts),
                matches=matches,orders=norders,unsupported=unsupported,undirected=undirected,views=counts)


def run(declaration,folder):
    cfg=read(declaration)
    top=read(cfg['topologies'])
    previous=read(cfg['ordered_geometry'])
    for item in cfg['inputs']:
        engine.bound(W.ROOT,item)
    W.require(cfg['kind']==KIND+'_declaration' and previous['topologies']==cfg['topologies']
              and not (folder/'COMPLETE.json').exists(),'Use the declared measured input once.')
    crystal=ge_halfspaces_from_gdml(engine.bound(W.ROOT,cfg['geometry']))
    views={k:dict(source_mm=v,parallel=False) for k,v in previous['positions_mm'].items()}
    limits={}
    for key,p in previous['positions_mm'].items():
        ray=tuple((np.array(p)/np.linalg.norm(p)).tolist())
        if ray not in limits:
            limits[ray]='parallel_'+str(len(limits))
            views[limits[ray]]=dict(source_mm=p,parallel=True)
        views[key]['parallel_key']=limits[ray]
    identity=dict(producer=bind(Path(__file__)),declaration=declaration)
    folder.mkdir(exist_ok=True,parents=True)
    events=[]
    for event in top['events']:
        if 'topology' not in event:
            continue
        parts=[]
        for i,pairs in enumerate(groups(event)):
            path=folder/f"trigger-{event['id']}-assignment-{i}.json"
            if not path.exists():
                save(path,dict(**identity,**calculate(event,pairs,crystal,views)))
            val=W.read(path)
            W.require(val['pairs']==pairs and all(val[k]==v for k,v in identity.items()),
                      'Resume the same group assignments and source comparison.')
            parts.append(bind(path))
        summary=summarize(event,parts,views)
        events.append(summary)
        print(event['id'],len(parts),summary['orders'],summary['unsupported'],len(summary['matches']),summary['views'],flush=True)
    common={key:all(e['views'][key]['flagged_interior']>0 for e in events) for key in views}
    W.require(events and [e['id'] for e in events]==[e['id'] for e in previous['events']],
              'Retain all original events with measured strip topologies.')
    save(folder/'COMPLETE.json',dict(kind=KIND,**identity,views=views,ordered_geometry=cfg['ordered_geometry'],
         events=events,common=common,scope=cfg['scope'],pitch_mm=PITCH_MM,pair_absolute_keV=PAIR_ABS_KEV,
         pair_relative=PAIR_REL,clearance_mm=BOUNDARY_MM,status='conditional_strip_footprint_geometry'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep measured path records under .local.')
    run(bind(args.declaration),folder)
