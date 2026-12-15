"""Conditional common-source intersections from three saved measured profiles.

The two cell centroids define a new geometrical hypothesis. The original
profiles, the old two-site results and all unresolved slots remain separate.
"""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import product
import math
from pathlib import Path

import numpy as np

import gegi_common_source_range as ranges
import gegi_incident_geometry as incident
import scenario_workflow as W

KIND='gegi_measured_cluster_cones_v1'


def _binding(path):
    return dict(ref=path.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(path))


def _read(item):
    path=W.safe_path(W.ROOT,item['ref'])
    W.require(W.sha(path)==item['sha256'],'Retain the exact measured input '+item['ref'])
    return W.read(path)


def _save(path,document):
    with path.open('xb') as out:
        out.write(W.encoded(document)+b'\n')


def profile(binding,tid,cfg):
    done=_read(binding)
    plan=_read(done['plan'])
    obs=plan['observation_identity']
    fit=_read(done['result'])['result']
    cells=plan['configuration']['cells']
    values=fit['accepted_free_vector']
    energies=fit['accepted_energies_keV']
    n=len(cells)
    W.require(done['kind']=='gegi_measured_position_onset_fit_v1'
              and tid==done['original_trigger_id']==obs['original_trigger_id']
              and cfg['selected_original_trigger_ids']==obs['selected_original_trigger_ids']
              and obs['archive']==cfg['archive'] and fit['accepted_response_status']=='available'
              and n==len(energies)==done['vertex_count'] and len(values)==3*n+1
              and fit['parameter_order']==[f'site_{i}_{axis}_mm' for i in range(n) for axis in 'xyz']+['first_active_ns']
              and all(math.isfinite(x) and x>=0 for x in energies) and all(map(math.isfinite,values)),
              'Keep measured slot order, original acquisition, positive energies and clock.')
    groups={}
    for i,cell in enumerate(cells):
        groups.setdefault(tuple(cell),[]).append(i)
    merged=[]
    for cell,indices in groups.items():
        total=math.fsum(energies[i] for i in indices)
        center=[math.fsum(energies[i]*values[3*i+j] for i in indices)/total for j in range(3)] if total else None
        merged.append(dict(cell=list(cell),slots=indices,energy_keV=total,position_mm=center))
    event=dict(original_trigger_id=tid,profile=binding,trigger_time_ns=obs['trigger_time_ns'],
               archive_adc_sha256=obs['original_archive_adc_sha256'],archive_record_sha256=obs['original_archive_record_sha256'],
               fit_status=fit['optimization_status'],energy_face=fit['energy_face'],energies_keV=energies,
               slots_mm=[values[3*i:3*i+3] for i in range(n)],clusters=merged,branches=[],
               status='unknown',unknown_node_mass=0.,available_branches=0,unavailable_branches=0)
    if len(merged)!=2 or any(c['position_mm'] is None for c in merged):
        return event
    evaluated=incident.escape_geometry([c['energy_keV'] for c in merged],cfg['model']['incident_energies_keV'],
                                       [c['position_mm'] for c in merged])
    for line in evaluated['incident_line_hypotheses']:
        for order in line['two_resolved_scatter_escape_orders']:
            event['branches'].append(dict(incident_keV=line['incident_energy_keV'],order=order['site_index_order'],
                escape_keV=line['escape_photon_energy_keV'],status=order['geometry_status'],cone=order['cone']))
    event['available_branches']=sum(b['cone'] is not None for b in event['branches'])
    event['unavailable_branches']=sum(b['status']=='coincident_fitted_positions' for b in event['branches'])
    if not event['unavailable_branches']:
        event['status']='represented' if event['available_branches'] else 'no_admissible_branch'
    return event


# Degree four Macaulay relations. Three generic quadrics in three variables
# have eight complex intersections, including the reversed cone sheets.
MONOMIALS=sorted((e for e in product(range(5),repeat=3) if sum(e)<=4),key=sum)
INDEX={m:i for i,m in enumerate(MONOMIALS)}
UNITS=np.eye(3,dtype=int)


def _roots(position,axis,cosines):
    # Each cone has polynomial (a.r)^2 - cos(theta)^2 (r.r), r=x-v.
    rows=[]
    for v,a,c in zip(position,axis,cosines,strict=True):
        A=np.outer(a,a)-c*c*np.eye(3)
        for m in MONOMIALS[:10]:  # multipliers of degrees 0, 1 and 2
            row=np.zeros(len(MONOMIALS))
            row[INDEX[m]]=v@A@v
            for i,e in enumerate(UNITS):
                row[INDEX[tuple(m+e)]]=-2*(A@v)[i]
                for j,f in enumerate(UNITS):
                    row[INDEX[tuple(m+e+f)]]+=A[i,j]
            rows.append(row)
    matrix=np.array(rows)
    _,s,Vt=np.linalg.svd(matrix,full_matrices=True)
    rank=int(np.count_nonzero(s>max(matrix.shape)*np.finfo(float).eps*s[0]))
    if rank!=27:
        return None,dict(rank=rank)
    null=Vt[rank:].T
    # Multiplication by each coordinate takes rows of degree <=3 to <=4.
    # The commuting maps have common eigenvectors at the finite roots.
    low=null[:20]
    maps=[]
    for e in UNITS:
        upper=null[[INDEX[tuple(m+e)] for m in MONOMIALS[:20]]]
        action,_,dimension,_=np.linalg.lstsq(low,upper,rcond=None)
        if dimension!=8:
            return None,dict(rank=rank,finite_basis_rank=int(dimension))
        maps.append(action)
    _,eigenvectors=np.linalg.eig(maps[0]+math.sqrt(2)*maps[1]+math.sqrt(3)*maps[2])
    # Recover all three coordinates and check the simultaneous eigenproblem.
    candidates=[]
    for b in eigenvectors.T:
        point=np.array([b.conj()@A@b/(b.conj()@b) for A in maps])
        error=max(float(np.linalg.norm(A@b-y*b)) for A,y in zip(maps,point,strict=True))
        candidates.append((point,error))
    return candidates,dict(rank=rank,finite_basis_rank=8,condition=float(np.linalg.cond(low)))


def _candidate(z,error,scale,vertices,axes,theta,domain):
    # Roundoff screen is distinct from the declared angular shell width.
    eps=math.sqrt(np.finfo(float).eps)
    norm=max(1.,float(np.linalg.norm(z)))
    row=dict(real_mm=(z.real*scale).tolist(),imaginary_mm=(z.imag*scale).tolist(),
             eigen_residual=error,status='unresolved')
    if error>eps*norm:
        return row
    if np.linalg.norm(z.imag)>eps*norm:
        return dict(row,status='complex')
    x=z.real*scale
    r=x-vertices
    lengths=np.linalg.norm(r,axis=1)
    if min(lengths)<=eps*scale:
        return row
    u=r/lengths[:,None]
    c=np.sum(u*axes,axis=1)
    sine=np.linalg.norm(np.cross(u,axes),axis=1)
    angles=np.arctan2(sine,c)
    residual=angles-theta
    row.update(residual_deg=np.degrees(residual).tolist())
    if np.max(np.abs(residual))>eps:
        # Squaring introduced the opposite sheet. Only reject when the
        # alternative angle itself matches to numerical precision.
        nearest=np.minimum(np.abs(residual),np.abs(angles+theta-math.pi))
        return dict(row,status='opposite_sheet') if max(nearest)<=eps else row
    zmin,zmax=domain['vacuum_z_bounds_mm']
    outside=(math.hypot(x[0],x[1])>domain['vacuum_radius_mm']+1e-6 or x[2]>zmax+1e-6 or x[2]<zmin-1e-6)
    if not outside or max(abs(x))>=domain['world_half_width_mm']-1:
        return dict(row,status='outside_source_domain')
    radius=math.hypot(*x)
    row.update(status='external_intersection',distance_mm=radius,radial_derivative_mm_per_degree=None)
    if min(sine)>eps:
        jacobian=(c[:,None]*u-axes)/(lengths*sine)[:,None]
        if np.linalg.cond(jacobian)<1/eps:
            row['radial_derivative_mm_per_degree']=(np.linalg.solve(jacobian.T,x/radius)*math.pi/180).tolist()
    return row


def intersections(events,domain):
    triples=[]
    possible=[]
    counts=Counter()
    for e in events:
        possible.append([i for i,b in enumerate(e['branches']) if b['cone'] is not None])
    for keys in product(*possible):
        cones=[e['branches'][k]['cone'] for e,k in zip(events,keys,strict=True)]
        v=np.array([c['vertex_mm'] for c in cones])
        axis=np.array([c['axis'] for c in cones])
        theta=np.radians([c['half_angle_deg'] for c in cones])
        scale=domain['vacuum_radius_mm']
        try:
            roots,diagnostic=_roots(v/scale,axis,np.cos(theta))
            rows=[] if roots is None else [_candidate(z,err,scale,v,axis,theta,domain) for z,err in roots]
        except np.linalg.LinAlgError as error:
            rows,diagnostic=[],dict(error=str(error))
        counts.update(r['status'] for r in rows)
        triples.append(dict(branch_indices=list(keys),diagnostic=diagnostic,roots=rows,
                            unresolved=len(rows)!=8 or any(r['status']=='unresolved' for r in rows)))
    return dict(triples=triples,root_counts=dict(counts),unresolved_triples=sum(t['unresolved'] for t in triples))


def run(binding,output):
    cfg=_read(binding)
    prior=_read(cfg['prior_range'])
    ids=cfg['selected_original_trigger_ids']
    W.require(cfg['kind']==KIND+'_declaration' and len(ids)==len(set(ids))==3
              and prior['geometry']['selected_original_trigger_ids']==ids and cfg['model']==prior['model']
              and cfg['model']['hypothesis']==ranges.ESCAPE and cfg['domain']==prior['domain']
              and cfg['archive']['sha256']==prior['input_bindings']['candidate_store']
              and W.sha(W.safe_path(W.ROOT,cfg['archive']['ref']))==cfg['archive']['sha256'],
              'Use the same original group, detector domain, lines and shell convention.')
    output.mkdir(parents=True,exist_ok=True)
    checkpoint=output/'intersections.json'
    if not checkpoint.exists():
        events=[profile(item,tid,cfg) for item,tid in zip(cfg['profiles'],ids,strict=True)]
        algebra=intersections(events,cfg['domain'])
        _save(checkpoint,dict(declaration=binding,events=events,algebra=algebra,producer=_binding(Path(__file__))))
    saved=W.read(checkpoint)
    W.require(saved['declaration']==binding,'Keep the original intersection inputs.')
    events=saved['events']
    algebra=saved['algebra']
    points=[dict(branch_indices=t['branch_indices'],**row) for t in algebra['triples'] for row in t['roots']
            if row['status']=='external_intersection']
    geometry=ranges.summarize(events,cfg['model'],cfg['domain'])
    doc=dict(kind=KIND,selected_original_trigger_ids=ids,archive=cfg['archive'],declaration=binding,
             checkpoint=_binding(checkpoint),model=cfg['model'],domain=cfg['domain'],profiles=cfg['profiles'],
             prior_range=cfg['prior_range'],events=events,points=points,geometry=geometry,
             nominal_triples=len(algebra['triples']),root_counts=algebra['root_counts'],
             unresolved_triples=algebra['unresolved_triples'],status='conditional_geometry_only',
             source_sha256=ranges.sources()|{Path(__file__).name:W.sha(__file__)},
             scope='Conditional two-cell escape construction from measured charge centroids. '
                   'Points are numerical unsquared cone intersections. Branches are not ranked. '
                   'The radial derivatives are local changes for one degree in each opening angle. '
                   'The bands use a separate geometric tolerance. No event multiplicity, calibrated '
                   'uncertainty, assignment to a source or physical likelihood follows.')
    _save(output/'COMPLETE.json',doc)
    print(doc['nominal_triples'],doc['root_counts'],doc['unresolved_triples'],geometry['radial_summary'],
          geometry['far_field']['status'] if geometry['far_field'] else None)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    target=args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local') and not (target/'COMPLETE.json').exists(),
              'Keep the completed local geometry result.')
    run(_binding(args.declaration),target)
