"""Separate the Co60 emission rate and pre-existing Ba137m rate across three views."""
from __future__ import annotations

import argparse
from itertools import product
import math
from pathlib import Path

from scipy.optimize import brentq, linprog
from scipy.special import betaincinv, gammaincinv

import gegi_marked_pose_likelihood as marked

W,read,bind,save=marked.W,marked.read,marked.bind,marked.save
KIND='gegi_initial_inventory_location_v1'


def inputs(declaration):
    cfg=read(declaration)
    old=read(cfg['isolated'])
    fixed=read(cfg['fixed'])
    study=read(cfg['inventory'])
    schedule=read(study['schedule'])
    done=read(study['native'])
    template=read(fixed['declaration'])
    for dep in cfg['inputs']:
        marked.equal.source.decay.lines.bound(dep)
    W.require(cfg['kind']==KIND+'_declaration' and cfg['fixed']==old['fixed']
              and read(read(study['prior'])['prior'])['reference']==cfg['isolated']
              and read(study['prior'])['summary']['in_window']==0
              and template['noise_seed'] is None and template['phase_ns']==0
              and template['mark']==marked.equal.source.counts.MARK
              and template['trigger_profile']=='standard' and cfg['confidence']==fixed['confidence']
              and schedule['exposure_ns']==old['exposure_seconds']*1e9
              and done['native_response_identity']==read(old['native'])['native_response_identity']
              and all(v['after_window']==0 for v in done['census'].values()),
              'Match the isolated electronics, parent populations and common source exposure.')
    return cfg,old,fixed,study,schedule,done,template


def readout(declaration,folder):
    _,_,_,study,_,done,template=inputs(declaration)
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/'readout.json'
    W.require(not path.exists(),'Retain completed isolated daughter measurements.')
    rows=marked.equal.source._readout(template,study['native'])
    stage=save(path,dict(declaration=declaration,native=study['native'],rows=rows))
    print(stage,len(rows),sum(r['triggered'] is True for r in rows),sum(r['triggered'] is None for r in rows))


def census(rows,blocks):
    groups={key:{} for key in blocks}
    for row in rows:
        key,i=row['block'],row['id']
        W.require(i not in groups[key] and 0<=i<blocks[key]['n'],'Retain the original family identifiers.')
        groups[key][i]=row
    result={}
    for key,c in blocks.items():
        values=list(groups[key].values())
        hits=[v for v in values if v['triggered']]
        z=sum(any(1<=i<=8 for i in v['first_step_contacts']) for v in hits)
        unknown=sum(v['triggered'] is None for v in values)
        W.require(len(values)==c['positive'] and len(hits)==c.get('triggered',len(hits))
                  and unknown==c.get('unknown',unknown),'Keep every positive, zero and unresolved family.')
        result[key]=dict(n=c['n'],marked=z,unmarked=len(hits)-z,unknown=unknown)
    return result


def pool(rows):
    return {k:sum(r[k] for r in rows) for k in ('n','marked','unmarked','unknown')}


def outcomes(row):
    for count in range(row['unknown']+1):
        for z in range(count+1):
            yield row['marked']+z,row['unmarked']+count-z


def plugin(y,co,ba,seconds):
    """With fixed efficiencies the MLE matches the total. Profile one signal fraction."""
    a,b=sum(co),sum(ba)
    if not a or not b:
        return None
    cells=[(k,x/a,z/b) for k,x,z in zip(y,co,ba,strict=True) if k]
    if any(x==z==0 for _,x,z in cells):
        return None
    def score(f):
        value=0.
        for k,x,z in cells:
            p=f*x+(1-f)*z
            if p==0:
                return math.inf if x>z else -math.inf
            value+=k*(x-z)/p
        return value
    flat=all(x==z for _,x,z in cells)
    f=0. if score(0.)<=0 else 1. if score(1.)>=0 else float(brentq(score,0.,1.))
    total=sum(y)
    return dict(log_shape=sum(k*math.log(f*x+(1-f)*z) for k,x,z in cells),
                cobalt_Bq=None if flat else total*f/(seconds*a),
                initial_barium_mean_rate_per_s=None if flat else total*(1-f)/(seconds*b))


def envelope(obs,co,ba,seconds,confidence):
    """Outer projection of simultaneous Poisson means and binomial efficiencies.

    Six count cells and twelve calibration probabilities at the hypothesized
    true position. Union bounds need no independence between intervals.
    Unknown outcomes widen each marginal to contain every completion.
    """
    tail=(1-confidence)/(2*18)
    def efficiency(row,key):
        n=row['n']
        k=row[key]
        h=k+row['unknown']
        return (float(betaincinv(k,n-k+1,tail)) if k else 0.,
                float(betaincinv(h+1,n-h,1-tail)) if h<n else 1.)
    matrix=[]
    limits=[]
    for y,a,b in zip(obs,co,ba,strict=True):
        for key in ('marked','unmarked'):
            lo=float(gammaincinv(y[key],tail)) if y[key] else 0.
            hi=float(gammaincinv(y[key]+y['unknown']+1,1-tail))
            x0,x1=efficiency(a,key)
            z0,z1=efficiency(b,key)
            matrix.extend([[x0,z0],[-x1,-z1]])
            limits.extend([hi,-lo])
    bounds=[]
    for direction in ([1,0],[-1,0],[0,1],[0,-1]):
        fit=linprog(direction,A_ub=matrix,b_ub=limits,bounds=(0,None),method='highs')
        if fit.status==2:
            return None
        W.require(fit.success or fit.status==3,'Rate projection did not finish.')
        bounds.append(abs(float(fit.fun))/seconds if fit.success else None)
    return dict(cobalt_Bq=bounds[:2],initial_barium_mean_rate_per_s=bounds[2:])


def locate(obs,ba,fixed,seconds):
    """Only the six mixed counts enter as observations. The source point stays unknown."""
    templates={}
    outer={}
    for point,ids in fixed['roster'].items():
        co=[fixed['calibration'][i] for i in ids]
        W.require(all(r['unknown']==0 for r in co),'Use the frozen complete cobalt calibration.')
        co=[dict(r,unmarked=r['triggered']-r['marked']) for r in co]
        templates[point]=[r[k]/r['n'] for r in co for k in ('marked','unmarked')]
        outer[point]=envelope(obs,co,ba,seconds,fixed['confidence'])
    retained=[key for key,v in outer.items() if v is not None]
    distances=sorted({math.hypot(*fixed['positions_mm'][k]) for k in retained})
    fits=[]
    for trial in product(*(outcomes(r) for r in obs+ba)):
        data=[v for pair in trial[:3] for v in pair]
        back=[v/r['n'] for pair,r in zip(trial[3:],ba,strict=True) for v in pair]
        profiles={k:plugin(data,eff,back,seconds) for k,eff in templates.items()}
        peak=max((v['log_shape'] for v in profiles.values() if v is not None),default=None)
        winners=[k for k,v in profiles.items() if v is not None and v['log_shape']==peak]
        fits.append(dict(observed=data,background_efficiencies=back,profiles=profiles,maximizers=winners))
    return dict(observation=obs,calibration=ba,completions=fits,
                maximizers=sorted({key for f in fits for key in f['maximizers']}),
                unavailable=sum(not f['maximizers'] for f in fits),
                retained=retained,distances_mm=distances,outer=outer)


def infer(declaration,folder):
    cfg,old,fixed,study,schedule,done,_=inputs(declaration)
    ref=bind(folder/'readout.json')
    fresh=read(ref)
    W.require(fresh['declaration']==declaration and fresh['native']==study['native']
              and not (folder/'COMPLETE.json').exists(),'Use the declared isolated readout once.')
    co=census(read(old['readout'])['rows'],old['census'])
    blocks={k:dict(n=v['deaths'],positive=v['positive']) for k,v in done['census'].items()}
    daughter=census(fresh['rows'],blocks)
    ba={v['view']:daughter[k] for k,v in schedule['views'].items()}
    views=[case['views'] for case in old['cases']]
    W.require(sorted(k for ids in views for k in ids)==sorted(ba)==sorted(co)
              and all(len(ids)==3 for ids in views),'Keep the original independent exposure partition.')
    cases=[]
    for case in old['cases']:
        ids=case['views']
        donors=[[v[j] for v in views if v!=ids] for j in range(3)]
        bg=[pool([ba[key] for key in keys]) for keys in donors]
        obs=[pool([co[key],ba[key]]) for key in ids]
        for row in obs:
            del row['n']
        result=locate(obs,bg,fixed,old['exposure_seconds'])
        cases.append(dict(case_id=case['case_id'],example=case['example'],views=ids,donors=donors,**result))
        print(case['case_id'],len(result['completions']),result['maximizers'],result['retained'],result['unavailable'])
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,
         readout=ref,inventory=cfg['inventory'],positions_mm=fixed['positions_mm'],cases=cases,
         status='isolated_initial_inventory_projection',confidence=fixed['confidence'],
         exposure_seconds=old['exposure_seconds'],scope=cfg['scope']))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['readout','infer'])
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep scientific records under .local.')
    (readout if args.mode=='readout' else infer)(bind(args.declaration),folder)


if __name__=='__main__':
    main()
