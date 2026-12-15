"""Profile the common activity of a steady source on the isolated three-pose grid."""
from __future__ import annotations

import argparse
from itertools import product
import json
import math
from pathlib import Path

from scipy.optimize import brentq
from scipy.special import betaincinv, gammaincinv

import gegi_equal_time_location as equal

W,read,save,bind=equal.W,equal.read,equal.save,equal.bind
KIND='gegi_marked_pose_likelihood_v1'


def _term(x,m):
    return x*math.log(x/m) if x else 0.


def _loss(success,n,p):
    return _term(success,n*p)+_term(n-success,n*(1-p))


def profile(data,calibration,seconds):
    """Maximize joint likelihood relative to a common saturated model.

    Each tuple is (calibration trials, triggered, marked, observed triggers,
    observed marked). Every unused calibration block retains its saturated
    MLE. This keeps the reference constant when the position changes.
    """
    rows=[(c['n'],c['triggered'],c['marked'],y,z)
          for c,(y,z) in zip(calibration,data,strict=True)]
    ysum=sum(y for _,_,_,y,_ in rows)
    ksum=sum(k for _,k,_,_,_ in rows)
    W.require(ksum>0 and all(c['unknown']==0 for c in calibration),
              'The response scale requires a known calibration with positive total efficiency.')

    def efficiency(n,k,y,mu):
        # Smaller root of mu*p² - (n+y+mu)*p + (k+y) = 0.
        return 2*(k+y)/(n+y+mu+math.hypot(n+y-mu,2*math.sqrt(mu*(n-k))))

    def score(mu):
        return mu*sum(efficiency(n,k,y,mu) for n,k,_,y,_ in rows)-ysum

    # mu*p is nondecreasing from zero to k+y. Bounding the denominator
    # in p=(k+y)/(n+y+mu*(1-p)) gives a finite root bracket.
    high=1+ysum*max(n+y for n,_,_,y,_ in rows)/ksum
    mu=float(brentq(score,0.,high)) if ysum else 0.
    loss=0.
    estimates=[]
    for n,k,h,y,z in rows:
        p=efficiency(n,k,y,mu)
        q=(h+z)/(k+y) if k+y else None
        loss+=_loss(k,n,p)+_term(y,mu*p)+mu*p-y
        if q is not None:
            loss+=_loss(h,k,q)+_loss(z,y,q)
        estimates.append(dict(efficiency=p,mark_given_trigger=q,expected_triggers=mu*p))
    return dict(activity_Bq=mu/seconds,mean_parents_per_view=mu,views=estimates,
                log_likelihood_vs_saturated=-loss,score_balance=score(mu))


def interval(total,calibration,seconds,confidence):
    """Bound total trigger rate / summed efficiencies at one possible true point."""
    tail=(1-confidence)/(2*(len(calibration)+1))
    low=high=0.
    for c in calibration:
        k,n=c['triggered'],c['n']
        low+=float(betaincinv(k,n-k+1,tail)) if k else 0.
        high+=float(betaincinv(k+1,n-k,1-tail)) if k<n else 1.
    lower=float(gammaincinv(total,tail)) if total else 0.
    upper=float(gammaincinv(total+1,1-tail))
    return [lower/(seconds*high),upper/(seconds*low) if low else None]


def infer(fixed,data,seconds):
    W.require(fixed['kind']==equal.views.KIND and math.isfinite(seconds) and seconds>0 and len(data)==3
              and all(type(y) is int and type(z) is int and 0<=z<=y for y,z in data),
              'Use three (triggered, marked) parent pairs at the same positive duration.')
    points={}
    for key,ids in fixed['roster'].items():
        cal=[fixed['calibration'][i] for i in ids]
        fit=profile(data,cal,seconds)
        fit['activity_interval_Bq']=interval(sum(y for y,_ in data),cal,seconds,fixed['confidence'])
        points[key]=fit
    top=max(p['log_likelihood_vs_saturated'] for p in points.values())
    for p in points.values():
        p['relative_likelihood']=math.exp(p['log_likelihood_vs_saturated']-top)
    return dict(triggered_and_marked=data,profiles=points,
                maximizing_points=[k for k,p in points.items() if p['log_likelihood_vs_saturated']==top])


def completions(census,marked):
    k=census['triggered']
    for added in range(census['unknown']+1):
        for m in range(added+1):
            yield k+added,marked+m


def summarize(fits):
    out={}
    for key in fits[0]['profiles']:
        rows=[r['profiles'][key] for r in fits]
        def span(k):
            values=[r[k] for r in rows]
            return [min(values),max(values)]
        bounds=[r['activity_interval_Bq'] for r in rows]
        out[key]=dict(activity_Bq=span('activity_Bq'),relative_likelihood=span('relative_likelihood'),
                      activity_interval_Bq=[min(x for x,_ in bounds),
                          None if any(y is None for _,y in bounds) else max(y for _,y in bounds)])
    lower,upper=zip(*(v['activity_interval_Bq'] for v in out.values()))
    return dict(by_position=out,activity_envelope_Bq=[min(lower),None if None in upper else max(upper)],
                maximizers=sorted({key for f in fits for key in f['maximizing_points']}))


def run(declaration,folder):
    cfg=read(declaration)
    old=read(cfg['reference'])
    fixed=read(cfg['fixed'])
    for item in cfg['inputs']:
        equal.source.decay.lines.bound(item)
    W.require(cfg['kind']==KIND+'_declaration' and old['kind']==equal.KIND and old['fixed']==cfg['fixed']
              and cfg['mark']==equal.source.counts.MARK==read(fixed['declaration'])['mark']
              and cfg['confidence']==old['confidence']==fixed['confidence']
              and not (folder/'COMPLETE.json').exists(),'Retain original calibration, paired views and strip mark.')
    marked={key:0 for key in old['census']}
    triggered={key:0 for key in marked}
    for r in read(old['readout'])['rows']:
        if r['triggered']:
            triggered[r['block']]+=1
            marked[r['block']]+=int(any(1<=cid<=8 for cid in r['first_step_contacts']))
    W.require(all(triggered[k]==v['triggered'] for k,v in old['census'].items()),
              'Every known triggered parent must have its recorded first step.')
    cases=[]
    for case in old['cases']:
        ids=case['views']
        outcomes=[completions(old['census'][key],marked[key]) for key in ids]
        fits=[infer(fixed,data,old['exposure_seconds']) for data in product(*outcomes)]
        cases.append(dict(case_id=case['case_id'],example=case['example'],views=ids,
                          order_set=case['retained'],fits=fits,**summarize(fits)))
    folder.mkdir(parents=True,exist_ok=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,
         positions_mm=fixed['positions_mm'],exposure_seconds=old['exposure_seconds'],cases=cases,
         confidence=cfg['confidence'],scope=cfg['scope'],status='isolated_marked_poisson_profile'))
    for c in cases:
        print(c['case_id'],len(c['fits']),c['maximizers'],c['activity_envelope_Bq'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    study=sub.add_parser('study')
    study.add_argument('--declaration',type=Path,required=True)
    study.add_argument('--output',type=Path,required=True)
    locate=sub.add_parser('infer',help='Isolated Co60 counts and X1–8 marks at three equal-time poses')
    locate.add_argument('--calibration',type=Path,required=True)
    locate.add_argument('--seconds',type=float,required=True)
    locate.add_argument('--counts',type=int,nargs=6,required=True,metavar=('A','MA','BM','MBM','BP','MBP'))
    args=parser.parse_args()
    if args.action=='study':
        folder=args.output.resolve()
        W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep source estimates under .local.')
        run(bind(args.declaration),folder)
    else:
        base=W.read(args.calibration)
        estimate=infer(base,list(zip(args.counts[::2],args.counts[1::2])),args.seconds)
        print(json.dumps(dict(estimate,positions_mm=base['positions_mm'],confidence=base['confidence'],
                              **summarize([estimate]))))
