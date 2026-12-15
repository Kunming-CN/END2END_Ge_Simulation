"""Extended likelihood for isolated known triggers with finite mark calibration."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from scipy.optimize import brentq

import gegi_single_parent_matrix as matrix

W,read,bind,save=matrix.W,matrix.read,matrix.bind,matrix.save
KIND='gegi_parent_mark_likelihood_v1'


def loss(count,expected):
    return count*math.log(count/expected) if count else 0.


def component(calibration,allocated,seconds):
    """Exact conditional M-step for one source across the exposure poses.

    Given assigned counts z, the mark distribution is proportional to x+z.
    The efficiency e solves mu e² - (n+sum(z)+mu)e + k+sum(z) = 0.
    The profiled common parent mean solves sum(mu e) = sum(z).
    """
    rows=[(r['n'],sum(r['marks'].values()),math.fsum(z.values())) for r,z in zip(calibration,allocated,strict=True)]
    total=math.fsum(z for n,k,z in rows)
    hits=sum(k for n,k,z in rows)
    if not hits or any(n<=k for n,k,z in rows):
        raise ValueError('Response scale or nontriggering calibration mass unavailable.')

    def scale(n,k,z,mu):
        return 2./(n+z+mu+math.hypot(n+z-mu,2*math.sqrt(mu*(n-k))))

    def balance(mu):
        return math.fsum(mu*(k+z)*scale(n,k,z,mu) for n,k,z in rows)-total

    hi=1.+total*max(n+z for n,k,z in rows)/hits
    mu=float(brentq(balance,0.,hi)) if total else 0.
    views=[]
    for original,values,(n,k,z) in zip(calibration,allocated,rows,strict=True):
        mul=scale(n,k,z,mu)
        counts=original['marks']
        probabilities={name:(counts.get(name,0)+values.get(name,0))*mul
                       for name in sorted(counts.keys()|values.keys())}
        efficiency=(k+z)*mul
        # Unknown responses stay a separate category in the calibration.
        other=(1-efficiency)/(n-k)
        quiet=original['quiet']*other
        unknown=original['unknown']*other
        W.require(math.isclose(math.fsum(probabilities.values())+quiet+unknown,1.,rel_tol=1.e-13),
                  'Close the complete calibration measure.')
        dev=math.fsum([loss(original['quiet'],n*quiet),loss(original['unknown'],n*unknown)]+
                      [loss(x,n*probabilities[key]) for key,x in counts.items()])
        views.append(dict(probability=probabilities,efficiency=efficiency,quiet=quiet,unknown=unknown,
                          calibration_loss=dev,assigned=z))
    return dict(mean_parents=mu,rate_per_s=mu/seconds,balance=balance(mu),views=views)


def expectation(data,models):
    """The exposure term includes every calibrated mark, even those with no observation."""
    allocated=[[],[]]
    terms=[]
    for i,obs in enumerate(data):
        for out in allocated:
            out.append({})
        for model in models:
            view=model['views'][i]
            terms.extend([view['calibration_loss'],model['mean_parents']*view['efficiency']])
        for name,k in obs['marks'].items():
            means=[m['mean_parents']*m['views'][i]['probability'][name] for m in models]
            total=math.fsum(means)
            if total<=0.:
                raise ValueError('Observed mark has no positive modeled intensity.')
            terms.append(loss(k,total)-k)
            for j,mean in enumerate(means):
                allocated[j][i][name]=k*(mean/total)
    return -math.fsum(terms),allocated


def fit(data,co,ba,seconds,cfg):
    """One deterministic start. A small objective change is only a numerical stop."""
    fraction=cfg['initial_known_trigger_cobalt_fraction']
    allocated=[[{k:f*n for k,n in r['marks'].items()} for r in data] for f in (fraction,1.-fraction)]
    unseen=[{k:n for k,n in r['marks'].items() if k not in x['marks'] and k not in y['marks']}
            for r,x,y in zip(data,co,ba,strict=True)]
    trace=[]
    result=dict(unseen=unseen,unseen_triggers=sum(sum(v.values()) for v in unseen),objective_history=trace)
    if not any(r['marks'] for r in data):
        return dict(result,status='empty_observation_no_location')
    status='iteration_budget'
    for step in range(cfg['iterations']+1):
        try:
            models=[component(rows,z,seconds) for rows,z in zip((co,ba),allocated)]
            objective,updated=expectation(data,models)
        except (ValueError,ArithmeticError,RuntimeError) as error:
            return dict(result,status='unavailable',reason=str(error),step=step)
        trace.append(objective)
        if step:
            change=objective-trace[-2]
            if change<0:
                status='objective_decrease'
                break
            if change<=cfg['relative_objective_tolerance']*max(1.,abs(trace[-2])):
                status='small_objective_change'
                break
        allocated=updated
    # Unused calibration blocks stay at their saturated likelihood at every grid point.
    return dict(result,status=status,updates=step,log_relative=objective,
                cobalt_Bq=models[0]['rate_per_s'],initial_barium_mean_rate_per_s=models[1]['rate_per_s'],
                response=models,conditional_allocations=updated)


def infer(c,m,cfg):
    obs=c['observation']
    fits={k:fit(obs,[m['calibration'][v] for v in views],c['background'],m['exposure_seconds'],cfg)
          for k,views in m['roster'].items()}
    available=all(r['status'] in ('iteration_budget','small_objective_change') for r in fits.values())
    best=max(v['log_relative'] for v in fits.values()) if available else None
    return dict(case_id=c['case_id'],known_triggers=sum(sum(r['marks'].values()) for r in obs),
                unresolved_by_view=[r['unknown'] for r in obs],
                calibration_unknown_by_view=[r['unknown'] for r in c['background']],fits=fits,
                highest=[k for k,v in fits.items() if available and v['log_relative']==best],
                all_small_changes=all(r['status']=='small_objective_change' for r in fits.values()))


def run(declaration,folder):
    cfg=read(declaration)
    m=read(cfg['matrix'])
    for ref in cfg['inputs']:
        matrix.bound(ref)
    W.require(cfg['kind']==KIND+'_declaration' and m['kind']==matrix.KIND
              and all(len(set(ids))==len(ids) for ids in m['roster'].values())
              and 0<cfg['initial_known_trigger_cobalt_fraction']<1
              and not (folder/'COMPLETE.json').exists(),'Use the declared isolated response columns once.')
    rows=[infer(c,m,cfg) for c in m['cases']]
    # Reference coordinates are used only after all candidate fits and choices.
    regions=read(cfg['regions'])
    grid=m['positions_mm']
    W.require(regions['matrix']==cfg['matrix'],'Retain the original all-completion regions.')
    for row,previous in zip(rows,regions['cases'],strict=True):
        W.require(row['case_id']==previous['case_id'],'Use the same independent measurements.')
        point=grid[previous['example']]
        errors=[dict(point=k,position_mm=math.dist(grid[k],point),
                     signed_range_mm=math.hypot(*grid[k])-math.hypot(*point)) for k in row['highest']]
        row.update(example=previous['example'],errors=errors,retained=previous['retained'])
        print(row['case_id'],row['highest'],row['all_small_changes'],
              [(v['status'],v.get('updates'),v['unseen_triggers']) for v in row['fits'].values()])
    folder.mkdir(parents=True,exist_ok=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,
         matrix=cfg['matrix'],regions=cfg['regions'],positions_mm=grid,cases=rows,scope=cfg['scope'],
         exposure_seconds=m['exposure_seconds'],status='isolated_known_mark_iterates'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep the conditional mark fits under .local.')
    run(bind(args.declaration),folder)
