"""Per-photon material transfer and the local source volume element.

The determinant maps the three first-recoil energies to a continuous
source volume, conditional on a chosen set of lines and orders. It does
not turn individual intersections into probability masses.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

import gegi_clustered_response as transfer

W=transfer.W
read=transfer.read
bind=transfer.bind
save=transfer.save
KIND='gegi_two_cell_transfer_v1'


def _events(union):
    return [dict(original_trigger_id=e['original_trigger_id'],branches=e['branches'],
                 clusters=[dict(position_mm=x) for x in e['positions_mm']]) for e in union['events']]


def prepare(declaration,path):
    cfg=read(declaration)
    union=read(cfg['union'])
    adc=read(cfg['adc'])
    physical=read(cfg['physical_context_experiment'])['physical_inputs']
    W.require(cfg['kind']==KIND+'_prepare' and read(adc['declaration'])['union']==cfg['union']
              and cfg['geometry']==physical['geometry'],'Keep the same peak positions, ADC templates and detector.')
    rates=transfer._rates(cfg,physical,cfg['passive_rates'])
    rows=[]
    required={}
    for n,e in enumerate(union['events']):
        for k in sorted({p['branch_indices'][n] for p in union['points']}):
            b=e['branches'][k]
            order=e['orders'][b['order_index']]
            energies=[order['deposits_keV'][b['order'].index(i)] for i in range(2)]
            line,out=b['incident_keV'],b['escape_keV']
            pair=transfer.hypotheses.two_scatter_escape(energies,b['order'],line,out)
            W.require(pair['nominally_admissible'] and b['cone'] is not None,'Use the actual cone-generating branches.')
            rows.append(dict(original_trigger_id=e['original_trigger_id'],event_index=n,branch_index=k,
                             status='prepared',**pair))
            for energy in (line,out):
                required.setdefault(energy,set()).update(('G4_Ge','G4_Al','G4_AIR'))
            required.setdefault(pair['scatters'][0]['outgoing_photon_keV'],set()).add('G4_Ge')
    missing=sorted(e for e,mats in required.items() if any(rates.rate_at(m,e) is None for m in mats))
    save(path,dict(kind=KIND+'_inputs',declaration=declaration,branches=rows,
                   missing_energies_keV=missing,producer=bind(Path(__file__))))
    print('branches',len(rows),'distinct energies',len(required),'missing',len(missing))


def volume_element(x,events,branches):
    """G = d cos(theta)/dx, D = diag(m / E_after_first^2).

    The magnitude of dx/d(first deposits) is det(D)/abs(det(G)).
    Integrating a cosine delta over source volume instead uses only
    1/abs(det(G)) because the archived coefficient already contains D.
    """
    gradients=[]
    jac=[]
    for event,branch in zip(events,branches,strict=True):
        cone=event['branches'][branch['branch_index']]['cone']
        vector=np.asarray(x)-cone['vertex_mm']
        r=math.hypot(*vector)
        u=vector/r
        axis=np.asarray(cone['axis'])
        gradients.append((axis-(axis@u)*u)/r)
        jac.append(transfer.REST/branch['scatters'][0]['outgoing_photon_keV']**2)
    G=np.stack(gradients)
    sign,logdet=np.linalg.slogdet(G)
    if not sign or np.linalg.cond(G)>=1/math.sqrt(np.finfo(float).eps):
        return dict(status='unresolved_source_derivative',cosine_gradient_per_mm=G.tolist())
    return dict(status='local_regular',cosine_gradient_per_mm=G.tolist(),
                log_inverse_cosine_determinant_mm3=-float(logdet),
                log_volume_mm3_per_keV3=math.fsum(math.log(x) for x in jac)-float(logdet),
                source_derivative_mm_per_keV=np.linalg.solve(G,-np.diag(jac)).tolist())


def run(declaration,path):
    cfg=read(declaration)
    data=read(cfg['inputs'])
    prep=read(data['declaration'])
    union=read(prep['union'])
    adc=read(prep['adc'])
    physical=read(prep['physical_context_experiment'])['physical_inputs']
    W.require(cfg['kind']==KIND+'_declaration' and data['kind']==KIND+'_inputs'
              and cfg['passive_rates'][:len(prep['passive_rates'])]==prep['passive_rates']
              and not (path/'COMPLETE.json').exists(),'Preserve the declared coefficient receipts and completed paths.')
    geometry=transfer.site.escape.geometry.CanonicalMaterialPaths(W.ROOT,prep['geometry'])
    rates=transfer._rates(prep,physical,cfg['passive_rates'])
    events=_events(union)
    path.mkdir(parents=True,exist_ok=True)
    checkpoint=path/'internal.json'
    if not checkpoint.exists():
        internal=[transfer._internal(events[row['event_index']],row,geometry,rates,prep['azimuth_points'])
                  for row in data['branches']]
        save(checkpoint,dict(declaration=declaration,branches=internal,producer=bind(Path(__file__))))
    cache=W.read(checkpoint)
    W.require(cache['declaration']==declaration,'Retain each exact internal chord and exit sum.')
    index={(r['event_index'],r['branch_index']):r for r in cache['branches']}
    groups={p:i for i,g in enumerate(adc['groups']) for p in g['point_indices']}
    points=[]
    for i,p in enumerate(union['points']):
        active=[index[(n,k)] for n,k in enumerate(p['branch_indices'])]
        row=transfer.response_at(p['position_mm'],events,[dict(status='fixed_sites') for e in events],
                                 active,geometry,rates)
        points.append(dict(row,point_index=i,template_index=groups[i],branch_indices=p['branch_indices'],
                           volume_element=volume_element(p['position_mm'],events,active)))
    factors=[f for p in points for f in p['factors']]
    summary=dict(points=len(points),internal=len(index),known=sum(f['status']=='known' for f in factors),
                 unknown=sum(f['status'] not in ('known','physical_zero') for f in factors),
                 physical_zero=sum(f['status']=='physical_zero' for f in factors),
                 regular=sum(p['volume_element']['status']=='local_regular' for p in points),
                 unresolved_original_trigger_ids=union['summary']['unresolved_original_trigger_ids'])
    save(path/'COMPLETE.json',dict(kind=KIND,status='conditional_differential_transfer_only',summary=summary,
        declaration=declaration,internal=bind(checkpoint),union=prep['union'],adc=prep['adc'],points=points,
        selected_original_trigger_ids=union['selected_original_trigger_ids'],archive=union['archive'],
        scope=prep['scope'],source_position_mm=None,source_distance_mm=None,confidence_interval_mm=None,
        producer=bind(Path(__file__)),dependencies=[bind(Path(m.__file__)) for m in (transfer,transfer.site,
            transfer.site.escape,transfer.site.escape.geometry,transfer.site.escape.rates,transfer.site.photon)]))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','run'])
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    path=args.output.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local'),'Use the local scientific tree.')
    (prepare if args.action=='prepare' else run)(bind(args.declaration),path)
