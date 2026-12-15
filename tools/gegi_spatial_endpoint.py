"""Joint isolated Co position and background inference using measured angular patterns."""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
import math
from pathlib import Path

import numpy as np
from scipy.optimize import brentq, linprog
from scipy.special import gammaincinv, kl_div

import gegi_spatial_crossings as response
from gegi_spatial_inputs import W, bind, bound, read, save

KIND = 'gegi_spatial_endpoint_v1'
LABELS = response.LABELS
MODELS = response.angular.MODELS


def columns(cal,model,name):
    ids = cal['endpoints'][name]['keys']
    return [(view[key],view[bg]) for view,key,bg in zip(cal['models'][model],ids,cal['background'],strict=True)]


def design(pairs):
    return np.array([[[col['mass'][k] for k in LABELS] for col in pair] for pair in pairs])


def profile(counts,pairs,seconds):
    """Profile two nonnegative Poisson intensities including both boundary solutions."""
    n = float(counts.sum())
    if not n:
        return dict(status='empty',co_Bq=0.,mean_ba_per_s=0.,loss=0.)
    x = design(pairs)
    sums = x.sum(axis=(0,2))
    W.require(min(sums)>0,'Both components need a calibrated trigger scale.')
    p,q = (x/sums[None,:,None]).transpose(1,0,2)
    unseen = (counts>0)&(p+q==0)
    if unseen.any():
        return dict(status='zero_nominal_support',cells=np.argwhere(unseen).tolist(),loss=None)
    live = counts>0
    a,b = p[live],q[live]
    y = counts[live]
    if np.array_equal(a,b):
        return dict(status='undetermined_fraction',loss=float(kl_div(counts,n*q).sum()),
                    co_Bq_interval=[0.,float(n/(seconds*sums[0]))],
                    mean_ba_per_s_interval=[0.,float(n/(seconds*sums[1]))])
    def score(f):
        if f==0 and np.any(b==0):
            return math.inf
        if f==1 and np.any(a==0):
            return -math.inf
        return float(np.dot(y,(a-b)/(f*a+(1-f)*b)))
    f = 0. if score(0)<=0 else 1. if score(1)>=0 else brentq(score,0.,1.)
    mu = n*(f*p+(1-f)*q)
    return dict(status='nominal_known_only',loss=float(kl_div(counts,mu).sum()),trigger_co_fraction=f,
                co_Bq=float(n*f/(seconds*sums[0])),mean_ba_per_s=float(n*(1-f)/(seconds*sums[1])))


def intervals(counts,missing,tail):
    """Each unclassified current could add at most one isolated first trigger."""
    indicators = np.column_stack((counts,counts.sum(axis=1)))
    if tail is None:
        return np.stack((indicators,indicators),axis=2)
    low = np.where(indicators>0,gammaincinv(np.maximum(indicators,1),tail),0.)
    high = gammaincinv(indicators+np.asarray(missing)[:,None]+1,1-tail)
    return np.stack((low,high),axis=2)


def region(observed,pairs,seconds):
    """Project simultaneous cell and trigger constraints onto common expected parent counts."""
    m = len(LABELS)
    basis = np.eye(2+len(pairs)*2*m)
    cells = basis[2:].reshape(len(pairs),2,m,-1)
    lhs,rhs = [],[]
    def constrain(rows,bands,scale=None):
        for row,(lo,hi) in zip([*rows,rows.sum(axis=0)],bands,strict=True):
            if scale is None:
                lhs.extend([-row,row])
                rhs.extend([-lo,hi])
            else:
                lhs.extend([lo*scale-row,row-hi*scale])
                rhs.extend([0.,0.])
    for view,(pair,limits) in enumerate(zip(pairs,observed,strict=True)):
        for i,col in enumerate(pair):
            constrain(cells[view,i],[col['limits'][k] for k in (*LABELS,'trigger')],basis[i])
        constrain(cells[view].sum(axis=0),limits)
    def fit(c):
        return linprog(c,A_ub=lhs,b_ub=rhs,bounds=(0,None),method='highs')
    out = {}
    for i,key in enumerate(('co_Bq','mean_ba_per_s')):
        bounds = []
        for sign in (1,-1):
            result = fit(sign*basis[i])
            if result.status==2 and i==0 and sign==1:
                return dict(status='excluded')
            if result.status==3 and sign==-1:
                bounds.append(None)
                continue
            if not result.success:
                return dict(status='undecided',reason=result.message)
            if not i and sign==1:
                out['witness'] = dict(expected_parents=result.x[:2].tolist(),
                    expected_cells=result.x[2:].reshape(len(pairs),2,m).tolist())
            bounds.append(max(0.,float(sign*result.fun/seconds)))
        out[key] = bounds
    return dict(out,status='background_permitted' if out['co_Bq'][0]==0 else 'retained')


def evaluate(cal,model,counts,seconds,missing=None):
    """None denotes an exact response center, never a measured observation."""
    tail = None if missing is None else float(Fraction(cal['tail']))
    limits = intervals(counts,missing,tail)
    fits,regions = {},{}
    for key in cal['endpoints']:
        pairs = columns(cal,model,key)
        fits[key] = profile(counts,pairs,seconds)
        regions[key] = region(limits,pairs,seconds)
    best = min((fit['loss'] for fit in fits.values() if fit['loss'] is not None),default=None)
    maxima = []
    if best is not None:
        for key,row in fits.items():
            loss = row['loss']
            row['relative_likelihood'] = math.exp(best-loss) if loss is not None else 0.
            if loss==best:
                maxima.append(key)
    admitted = [k for k,r in regions.items() if r['status']!='excluded']
    return dict(values=counts.tolist(),missing=missing,limits=limits.tolist(),known_only=fits,
                nominal_maxima=maxima,regions=regions,not_excluded=admitted,
                zero_co_permitted=any(v['status']=='background_permitted' for v in regions.values()),
                undecided=any(v['status']=='undecided' for v in regions.values()))

def patterns(cal,pose,mark):
    """Encode a single measured first trigger, including one without angular information."""
    return {model:response.classify(mark,model,cal['segments'][pose])[0] for model in MODELS}


def infer(cal,raw):
    """Use paired pattern labels only. No parent, spectrum, isotope or position input."""
    seconds = raw['seconds']
    W.require(raw['kind']==KIND+'_observation' and math.isfinite(seconds) and seconds>0
              and len(raw['views'])==3,'Use three independent equal-duration isolated views in pose order.')
    counts = {model:[] for model in MODELS}
    missing = []
    for view in raw['views']:
        absent = view['unknown']
        W.require(type(absent) is int and absent>=0 and all(set(r)==set(MODELS) and
                  all(v in LABELS for v in r.values()) for r in view['patterns']),
                  'Keep a pair of pattern labels per known trigger and all unresolved currents.')
        missing.append(absent)
        for model in MODELS:
            tally = Counter(item[model] for item in view['patterns'])
            counts[model].append([tally[k] for k in LABELS])
    return dict(seconds=seconds,models={m:evaluate(cal,m,np.array(values),seconds,missing)
                                       for m,values in counts.items()})


def centers(cal,clock):
    """Reference intensities only. The observation vectors are noiseless nominal means."""
    duration = read(clock['matrix'])['exposure_seconds']
    decay = clock['lambda_per_ns']*duration*1.e9
    mean = clock['ba_initial_per_s']*(-math.expm1(-decay)/decay if decay else 1.)
    parents = duration*np.array([clock['co_Bq'],mean])
    result = {}
    for m in MODELS:
        by_point = {}
        for name in cal['endpoints']:
            x = design(columns(cal,m,name))
            counts = np.einsum('ijk,j->ik',x,parents)
            check = evaluate(cal,m,counts,duration)
            here = check['known_only'][name]
            W.require(math.isclose(here['co_Bq'],clock['co_Bq']) and math.isclose(here['mean_ba_per_s'],mean)
                      and name in check['not_excluded'],'Recover the generating rates at every nominal endpoint.')
            by_point[name] = check
        result[m] = by_point
    return dict(seconds=duration,co_Bq=clock['co_Bq'],mean_ba_per_s=mean,models=result)


def build(declaration):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    cal = read(cfg['calibration'])
    W.require(cfg['kind']==KIND+'_declaration' and cal['producer']==bind(Path(response.__file__))
              and cal['kind']==response.KIND and cal['labels']==list(LABELS)
              and ('observation' in cfg)!=('clock' in cfg),'Keep response centers and observations separate.')
    if 'clock' in cfg:
        purpose = 'nominal_centers'
        result = centers(cal,read(cfg['clock']))
    else:
        purpose = 'isolated_observation'
        raw = read(cfg['observation'])
        W.require(raw['calibration_sha256']==cfg['calibration']['sha256'],'Use the same paired angular calibration.')
        result = infer(cal,raw)
    return dict(result,kind=KIND,purpose=purpose,confidence=cal['confidence'],labels=LABELS,
                declaration=declaration,producer=bind(Path(__file__)),endpoints=cal['endpoints'],scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep the original analyses.')
    out = build(bind(path))
    save(target,out)
    for model,records in out['models'].items():
        if out['purpose']=='isolated_observation':
            records = {'measured':records}
        for key,r in records.items():
            print(model,key,r['nominal_maxima'],len(r['not_excluded']),r['zero_co_permitted'],r['undecided'])
