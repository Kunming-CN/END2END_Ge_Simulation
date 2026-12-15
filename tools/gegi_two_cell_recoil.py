"""First-recoil energy response on the saved finite and parallel rays."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

import gegi_empirical_compton_joint as joint
import gegi_two_cell_predictions as rays

W,read,bind=rays.W,rays.read,rays.bind
KIND='gegi_two_cell_recoil_v1'


def _density(kernel,model,line,order,p):
    if p['status']!='conditional_voltage_profile':
        return dict(status=p['status'])
    cos=p['cosine']
    nodes=joint.joint_nodes(kernel,line,cos,model)
    result=dict(cosine=cos,angular_density_per_sr=nodes['angular_density_per_sr'],
                empirical_status=nodes['status'])
    if nodes['weights'] is None:
        return dict(result,status='zero_angular_mass' if nodes['angular_density_per_sr']==0. else 'unknown_support')
    weights=nodes['weights']
    energies=line-nodes['outgoing_energies_keV']
    W.require(np.isfinite(weights).all() and np.all(weights>=0.) and np.all((energies>=0.) & (energies<line))
              and math.isclose(math.fsum(weights),1.,rel_tol=0.,abs_tol=8*np.finfo(float).eps),
              'Keep every angular bin and the original conditional mass.')
    # The second coefficient is free. Integrating it gives the marginal
    # variance C11 of the joint quadratic, not the conditional 1/H11.
    variance=order['energy_covariance_keV2'][0][0]
    centre=order['deposits_keV'][0]
    norm=-.5*math.log(2.*math.pi*variance)
    stationary=-.5*(p['first_keV']-centre)**2/variance
    terms=-.5*(energies-centre)**2/variance+np.log(weights,where=weights>0.,out=np.full_like(weights,-np.inf))
    peak=float(np.max(terms))
    relative=peak+math.log(float(np.exp(terms-peak).sum()))
    return dict(result,status='conditional_energy_only',atoms=len(weights),centre_keV=centre,
                sigma_keV=math.sqrt(variance),log_empirical_per_keV=norm+relative,
                log_stationary_per_keV=norm+stationary,log_density_change=relative-stationary,
                conditional_bin_weights=[[int(i),float(w)] for i,w in nodes['angular_bin_weights']])


def _point(kernel,models,row,point):
    branches=[]
    for p in point['branches']:
        line=p['line_keV']
        order=next(o for o in row['modes'][p['mode']]['orders'] if o['order']==p['order'])
        if line not in models:
            models[line]=joint.angular_model(kernel,line)
        branches.append(dict(mode=p['mode'],order=p['order'],line_keV=line,**{
            k:_density(kernel,models[line],line,order,p[k]) for k in ('finite','parallel')}))
    # Separate best envelopes, never sum alternatives as event probabilities.
    scores={}
    for model in ('stationary','empirical'):
        scores[model]=[max((p[k]['log_'+model+'_per_keV'] for p in branches
                            if p[k]['status']=='conditional_energy_only'),default=None) for k in ('finite','parallel')]
    return dict(point_index=point['point_index'],branches=branches,best_log_per_keV=scores)


def run(declaration,folder):
    cfg=read(declaration)
    base=read(cfg['predictions'])
    kernel=read(cfg['kernel'])
    W.require(base['kind']==rays.KIND and cfg['kind']==KIND+'_declaration'
              and cfg['selected_original_trigger_ids']==base['selected_original_trigger_ids']
              and not (folder/'COMPLETE.json').exists(),'Use the sealed original locations and other observations.')
    folder.mkdir(parents=True,exist_ok=True)
    records=[]
    models={}
    for record in base['records']:
        tid=record['original_trigger_id']
        file=folder/f'original-{tid}.json'
        if not file.exists():
            row=read(record['result'])
            points=[_point(kernel,models,row,p) for p in row['points']]
            rays.shared.cells.fit.save(file,dict(declaration=declaration,prediction=record['result'],
                original_trigger_id=tid,points=points,producer=bind(Path(__file__))))
        saved=W.read(file)
        W.require(saved['declaration']==declaration and saved['prediction']==record['result'],'Keep each saved prediction.')
        points=saved['points']
        terms=[b[k] for p in points for b in p['branches'] for k in ('finite','parallel')]
        def wins(model):
            values=[p['best_log_per_keV'][model] for p in points]
            return [sum(a>b for a,b in values if None not in (a,b)),sum(b>a for a,b in values if None not in (a,b))]
        records.append(dict(original_trigger_id=tid,result=bind(file),fit_status=record['fit_status'],
            atoms=sum(t.get('atoms',0) for t in terms),known=sum(t['status']=='conditional_energy_only' for t in terms),
            zero=sum(t['status']=='zero_angular_mass' for t in terms),terms=len(terms),
            stationary=wins('stationary'),empirical=wins('empirical')))
    summary={key:sum(r[key] for r in records) for key in ('atoms','known','zero','terms')}
    summary['unknown']=summary['terms']-summary['known']-summary['zero']
    rays.shared.cells.fit.save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,
        archive=base['archive'],selected_original_trigger_ids=base['selected_original_trigger_ids'],
        all_original_trigger_ids=base['all_original_trigger_ids'],records=records,summary=summary,scope=cfg['scope'],
        status='conditional_recoil_only',producer=bind(Path(__file__)),dependencies=[bind(Path(m.__file__)) for m in (joint,joint.energy)],
        new_noise=0,new_native=0,new_transport=0,source_position_mm=None,source_distance_mm=None,confidence_interval_mm=None))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    target=args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local'),'Keep the declared calculation under .local.')
    run(bind(args.declaration),target)
