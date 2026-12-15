"""Calibrate a common measured response against joint Co-60 geometric offsets."""
import argparse
import math
from pathlib import Path

import numpy as np
from scipy.optimize import brentq, linprog
from scipy.stats import binom

import gegi_parent_response_sets as outer
from gegi_guided_cobalt import W, bind, bound, save

matrix = outer.matrix
LABELS = matrix.CATEGORIES
KIND = 'gegi_pooled_pose_response_v1'


def scale_limits(blocks, counts, unknown, tail):
    """Invert the lower tail of the sum of blocks with unequal success probabilities."""
    cap = max(p for _,p in blocks)
    def cdf(t, k):
        # t is the success probability at the largest offset.
        mass = np.ones(1)
        for n,p in blocks:
            pmf = binom.pmf(np.arange(min(n,k)+1),n,t*(p/cap))
            mass = np.convolve(mass,pmf)[:k+1]
        return float(mass.sum())
    def root(k,target):
        if cdf(1.,k)>=target:
            return 1./cap
        return brentq(lambda t:cdf(t,k)-target,0.,1.)/cap
    lower = root(counts-1,1-tail) if counts else 0.
    upper = root(counts+unknown,tail)
    return [lower,upper]


def calibrate(m, offsets, tail):
    training = m['calibration']
    blocks = [(v['n'],offsets[k]) for k,v in training.items()]
    exposure = math.fsum(n*p for n,p in blocks)
    unknown = sum(v['unknown'] for v in training.values())
    counts = [matrix.indicators(v['marks']) for v in training.values()]
    estimates,limits = {},{}
    for name in matrix.INDICATORS:
        k = sum(c[name] for c in counts)
        estimates[name] = k/exposure
        limits[name] = scale_limits(blocks,k,unknown,tail)
    W.require(max(offsets.values())*estimates['trigger']<=1.,'Pooled scale exceeds the quiet-parent budget.')
    reserved = {}
    for key,column in m['reserved'].items():
        predicted = {k:column['n']*offsets[key]*v for k,v in estimates.items()}
        reserved[key] = dict(expected=predicted,actual=matrix.indicators(column['marks']),
                             unknown=column['unknown'],n=column['n'])
    return dict(scales=estimates,limits=limits,reserved=reserved,weighted_parents=exposure,
                unknown=unknown,parents=sum(n for n,_ in blocks))


def marked(row):
    counts = matrix.indicators(row['marks'])
    return np.array([counts[k] for k in LABELS],float)


def known_only(case, p, calibration, seconds):
    """Profile the two rates using known outcomes and original parent denominators."""
    y = np.concatenate([marked(r) for r in case['observation']])
    co = np.outer(p,[calibration['scales'][k] for k in LABELS]).ravel()
    ba = np.concatenate([marked(r)/r['n'] for r in case['background']])
    if not y.sum() or not co.sum() or not ba.sum():
        return dict(status='unidentified')
    seen = y>0.
    if np.any((co+ba)[seen]==0):
        return dict(status='unsupported_observation')
    a,b,z = co[seen]/co.sum(),ba[seen]/ba.sum(),y[seen]
    if np.array_equal(a,b):
        return dict(status='unidentified')
    def derivative(f):
        values = f*a+(1-f)*b
        if np.any(values==0):
            return math.inf if f==0 else -math.inf
        return float(z@((a-b)/values))
    if derivative(0.)<=0:
        f = 0.
    elif derivative(1.)>=0:
        f = 1.
    else:
        f = brentq(derivative,0.,1.)
    return dict(status='estimated',conditional_log_likelihood=float(z@np.log(f*a+(1-f)*b)),
                co_trigger_fraction=f,cobalt_Bq=float(f*y.sum()/(seconds*co.sum())),
                initial_barium_mean_rate_per_s=float((1-f)*y.sum()/(seconds*ba.sum())))


def project(case, p, calibration, seconds, tail):
    # One nonnegative intensity coefficient per Co class, shared over views.
    # Each independent Ba pose keeps its own calibrated class probabilities.
    n = len(LABELS)
    basis = np.eye(2+n*(1+len(p)))
    co,ba = basis[2:2+n],basis[2+n:].reshape(len(p),n,-1)
    lhs,rhs = [],[]
    def constrain(row, interval, rate=None):
        low,high = interval
        if rate is None:
            lhs.extend((-row,row))
            rhs.extend((-low,high))
        else:
            lhs.extend((low*rate-row,row-high*rate))
            rhs.extend((0.,0.))
    def classes(rows,limits,rate=None):
        for key,row in zip(LABELS,rows,strict=True):
            constrain(row,limits[key],rate)
        constrain(rows.sum(axis=0),limits['trigger'],rate)
    classes(co,calibration['limits'],basis[0])
    for prob,background,obs,donor in zip(p,ba,case['observation'],case['background'],strict=True):
        classes(background,matrix.limits(donor,tail),basis[1])
        classes(prob*co+background,outer.count_limits(obs,tail))
    def solve(objective):
        return linprog(objective,A_ub=lhs,b_ub=rhs,bounds=(0,None),method='highs')
    joint = solve(np.zeros(len(basis)))
    if joint.status==2:
        return dict(status='excluded')
    if not joint.success:
        return dict(status='undecided',reason=joint.message)
    answer = dict(status='feasible',witness=joint.x.tolist())
    for key,rate in zip(('cobalt_Bq','initial_barium_mean_rate_per_s'),basis[:2]):
        bounds = []
        for sign in (1,-1):
            fit = solve(sign*rate)
            if sign==-1 and fit.status==3:
                bounds.append(None)
            elif fit.success:
                bounds.append(float(sign*fit.fun/seconds))
            else:
                return dict(status='undecided',reason=fit.message)
        answer[key] = bounds
    return answer


def infer(case, roster, offsets, calibration, seconds, tail):
    fits = {}
    for key,poses in roster.items():
        p = [offsets[k] for k in poses]
        fits[key] = dict(known=known_only(case,p,calibration,seconds),
                         region=project(case,p,calibration,seconds,tail))
    known = {k:r['known'] for k,r in fits.items()}
    highest = []
    if all(r['status']=='estimated' for r in known.values()):
        best = max(r['conditional_log_likelihood'] for r in known.values())
        highest = [k for k,r in known.items() if r['conditional_log_likelihood']==best]
    return dict(case_id=case['case_id'],fits=fits,highest=highest,
                retained=[k for k,r in fits.items() if r['region']['status']!='excluded'],
                unknown=[r['unknown'] for r in case['observation']])


def run(declaration,folder):
    cfg = W.read(bound(declaration))
    direct = W.read(bound(cfg['direct']))
    m = W.read(bound(cfg['matrix']))
    for ref in cfg['inputs']:
        bound(ref)
    W.require(cfg['kind']==KIND+'_declaration' and direct['matrix']==cfg['matrix']
              and m['confidence']==cfg['confidence'] and direct['summary'].keys()==m['calibration'].keys()
              and all(set(case['views']).isdisjoint(set().union(*case['donors'])) for case in m['cases']),
              'Use the original direct offsets, training halves and disjoint barium donors.')
    # One Co calibration plus a Ba calibration and a Poisson vector at each pose.
    tail = (1-m['confidence'])/(2*len(matrix.INDICATORS)*(1+2*len(m['poses'])))
    offsets = {k:v['any'] for k,v in direct['summary'].items()}
    calibration = calibrate(m,offsets,tail)
    rows = [infer(case,m['roster'],offsets,calibration,m['exposure_seconds'],tail) for case in m['cases']]
    prior = W.read(bound(cfg['regions']))
    W.require(prior['matrix']==cfg['matrix'],'Keep the unrestricted response regions.')
    grid = m['positions_mm']
    for row,old in zip(rows,prior['cases'],strict=True):
        W.require(row['case_id']==old['case_id'],'Keep each observation separate.')
        example = old['example']
        row.update(example=example,original_retained=old['retained'],
                   errors_mm=[math.dist(grid[k],grid[example]) for k in row['highest']],
                   distances_mm=sorted({math.hypot(*grid[k]) for k in row['retained']}),
                   contains_reference=example in row['retained'])
        print(row['case_id'],row['highest'],row['retained'])
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='conditional_pooled_response',
         declaration=declaration,producer=bind(Path(__file__)),matrix=cfg['matrix'],direct=cfg['direct'],
         regions=cfg['regions'],positions_mm=direct['positions_mm'],confidence=m['confidence'],
         exposure_seconds=m['exposure_seconds'],labels=list(LABELS),offsets=offsets,tail=tail,
         calibration=calibration,cases=rows,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    run(bind(args.declaration.resolve()),args.output.resolve())
