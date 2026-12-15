"""Simultaneous outer regions for isolated, marked three-pose measurements."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import brentq, linprog
from scipy.special import betaln, gammaln, logsumexp

import gegi_parent_response_sets as outer
import gegi_position_mark_range as estimator
from gegi_pose_range_response import W, bind, read, save

KIND = 'gegi_position_region_v1'
LABELS = outer.matrix.CATEGORIES
INDICATORS = outer.matrix.INDICATORS


def lower_mean(x,n,tail,complement=False):
    """Invert a one-sided mixture of nonnegative bets on the bounded mean.

    At the true mean p, each factor is (1-v)+v*X/p. For independent
    parents the expected product is at most one by AM-GM, including
    unequal means in the two fixed guide strata. Integrate analytically
    against Beta(1/2,1/2). Missing zero terms still count towards n.
    """
    values = np.asarray(x,float)
    W.require(len(values)<=n and n>0 and np.all((values>=0)&(values<=1)),
              'Keep bounded weights and the original denominator.')
    ones = n-len(values) if complement else 0
    if complement:
        values = 1-values
    # log elementary symmetric polynomials of all nonzero values.
    k = np.arange(ones+1)
    terms = gammaln(ones+1)-gammaln(k+1)-gammaln(ones-k+1)
    for v in values[values>0]:
        terms = np.logaddexp(np.r_[terms,-np.inf],np.r_[-np.inf,terms+math.log(v)])
    if len(terms)==1:
        return 0.
    k = np.arange(len(terms))
    terms += betaln(k+.5,n-k+.5)-math.log(math.pi)
    def test(logp):
        return float(logsumexp(terms-k*logp))+math.log(tail)
    tiny = math.log(np.finfo(float).tiny)
    if test(tiny)<=0:
        return 0.
    return math.exp(brentq(test,tiny,0.))


def weighted_limits(weights,n,missing,cap,tail):
    # Concentrating the unknown weight in as few parents as possible
    # minimizes the complement product at every v, giving an outer bound.
    values = np.array(weights)*n/cap
    extra = missing*n/cap
    filled = np.r_[values,np.ones(math.floor(extra))]
    if extra%1:
        filled = np.r_[filled,extra%1]
    low = cap*lower_mean(values,n,tail)
    high = cap*(1-lower_mean(filled,n,tail,complement=True))
    return [low,min(1.,high)]


def category(mark,window):
    if mark['guard']:
        return 'guard'
    e = mark['energy_keV']
    if e is None:
        return 'missing'
    return 'below' if e<window[0] else 'line' if e<window[1] else 'above'


def counts(marks,unknown,window):
    tally = Counter(category(m,window) for m in marks)
    return dict(marks={k:tally[k] for k in LABELS},unknown=unknown)


def calibrate(source,geometry,guide):
    cal,geo,proposal = map(read,(source,geometry,guide))
    aligned = read(cal['aligned'])
    plan = read(read(aligned['native'])['plan'])
    transport = read(read(plan['library'])['transport'])
    W.require(read(transport['prepared'])['declaration']==guide and cal['kind']==estimator.KIND+'_calibration' and cal['roster']==geo['roster']
              and cal['donors']==geo['donors'] and cal['producer']==bind(Path(estimator.__file__))
              and aligned['geometry']==geometry and proposal['calibration']==cal['matched']
              and proposal['orientation']=='balanced_offaxis' and proposal['parents']%2==0,
              'Use the frozen, coupled angular response and original geometry.')
    window = geo['window_keV']
    confidence = geo['confidence']
    # One simultaneous event covers every later segment and rate projection.
    # A union bound permits arbitrary dependence across detector columns.
    tail = (1-confidence)/(2*len(INDICATORS)*(len(cal['columns'])+len(cal['donors'])+3))
    cap = 1/proposal['isotropic_fraction']
    bounds = {}
    for name,c in cal['columns'].items():
        n = c['n']
        if c['source']=='archive':
            unresolved = round(c['missing']*n)
            W.require(math.isclose(c['missing'],unresolved/n),'Use the whole archive denominator.')
            bounds[name] = outer.matrix.limits(dict(counts(c['marks'],unresolved,window),n=n),tail)
        else:
            W.require(c['source']=='guided' and n==proposal['parents'] and len(set(c['ids']))==len(c['marks']),
                      'Keep one weighted outcome per guided decay.')
            groups = {k:[] for k in INDICATORS}
            for m,w in zip(c['marks'],c['weights'],strict=True):
                groups['trigger'].append(w)
                groups[category(m,window)].append(w)
            bounds[name] = {k:weighted_limits(v,n,c['missing'],cap,tail) for k,v in groups.items()}
    for j,donors in enumerate(cal['donors']):
        blocks = [cal['ba'][k] for k in donors]
        row = counts([m for b in blocks for m in b['marks']],sum(b['unknown'] for b in blocks),window)
        row['n'] = sum(b['n'] for b in blocks)
        W.require(row=={k:geo['background'][j][k] for k in row},'Restore the complete Ba category counts.')
        bounds['ba'+str(j)] = outer.matrix.limits(row,tail)
    return dict(kind=KIND+'_calibration',producer=bind(Path(__file__)),source=source,geometry=geometry,
                guide=guide,confidence=confidence,tail=tail,importance_cap=cap,window_keV=window,
                roster=cal['roster'],profiles=cal['profiles'],limits=bounds,
                scope='Simultaneous marginal limits over five exclusive measured categories and total triggers. '
                      'Independent parents within each calibration location. Paired locations may be dependent.')


def constraints(cal,observed,profile,a,b):
    """Retain shared columns across poses. Relax equality across endpoint amplitudes."""
    names = list(cal['limits'])
    designs = [estimator.basis(cal,dict(names=names),profile,node) for node in (a,b)]
    designs.append(np.array([[float(k=='ba'+str(j)) for k in names] for j in range(3)]))
    active = [(i,j) for i,d in enumerate(designs) for j in range(len(names)) if np.any(d[:,j])]
    n = len(LABELS)
    basis = np.eye(3+n*len(active))
    forecast = np.zeros((3,n,len(basis)))
    lhs,rhs = [],[]
    def restrict(rows,limits,amp=None):
        for label,row in zip((*LABELS,'trigger'),[*rows,rows.sum(axis=0)],strict=True):
            lo,hi = limits[label]
            if amp is None:
                lhs.extend([-row,row])
                rhs.extend([-lo,hi])
            else:
                lhs.extend([lo*amp-row,row-hi*amp])
                rhs.extend([0.,0.])
    for (i,j),block in zip(active,basis[3:].reshape(-1,n,len(basis)),strict=True):
        restrict(block,cal['limits'][names[j]],basis[i])
        forecast += designs[i][:,j,None,None]*block
    for rows,limits in zip(forecast,observed,strict=True):
        restrict(rows,limits)
    return np.array(lhs),np.array(rhs)


def segment(lhs,rhs,a,b,seconds):
    """Project rate totals directly and the continuous distance by a linear fraction."""
    co1,co2,ba = np.eye(3,lhs.shape[1])
    co = co1+co2
    def solve(c):
        return linprog(c,A_ub=lhs,b_ub=rhs,bounds=(0,None),method='highs')
    row = dict(segment_mm=[a['distance_mm'],b['distance_mm']])
    for name,objective in [('co_Bq',co),('mean_ba_per_s',ba)]:
        interval = []
        for sign in (1,-1):
            fit = solve(sign*objective)
            if fit.status==2 and name=='co_Bq' and sign==1:
                return dict(row,status='excluded')
            if fit.status==3 and sign==-1:
                interval.append(None)
            elif fit.success:
                interval.append(max(0.,float(sign*fit.fun/seconds)))
            else:
                return dict(row,status='undecided',reason=fit.message)
        row[name] = interval
    if row['co_Bq'][0]==0:
        return dict(row,status='background_permitted',distance_mm=row['segment_mm'])
    # Divide all variables by total Co. The last coordinate is its reciprocal.
    ends = []
    for sign in (1,-1):
        result = linprog(np.r_[sign*co2,0.],A_ub=np.column_stack((lhs,-rhs)),b_ub=np.zeros(len(rhs)),
                         A_eq=[np.r_[co,0.]],b_eq=[1.],bounds=(0,None),method='highs')
        if not result.success:
            return dict(row,status='undecided',reason=result.message)
        u = float(result.x[1])
        ends.append((1-u)*a['distance_mm']+u*b['distance_mm'])
    return dict(row,status='outer_interval',distance_mm=ends)


def project(cal,observations,seconds):
    limits = [outer.count_limits(row,cal['tail']) for row in observations]
    rays = {}
    for side,p in cal['profiles'].items():
        nodes = p['nodes']
        rays[side] = [segment(*constraints(cal,limits,p,a,b),a,b,seconds) for a,b in zip(nodes,nodes[1:])]
    outcomes = {r['status'] for rows in rays.values() for r in rows}
    status = ('undecided' if 'undecided' in outcomes else 'background_permitted' if 'background_permitted' in outcomes
              else 'excluded' if outcomes=={'excluded'} else 'outer_projection')
    return dict(status=status,confidence=cal['confidence'],regions=rays,observation_limits=limits,
                scope='Outer region conditional on independent Poisson exposures and the fixed two-ray '
                      'interpolation model. Missing outcomes are included. Endpoint calibration may vary '
                      'between amplitudes. No assumption of independence between calibration positions. '
                      'No off-ray, continuous-readout or empirical coverage claim.')


def infer(cal,raw):
    W.require(cal['kind']==KIND+'_calibration','Use the simultaneous calibration.')
    views = estimator.measured.observation(raw)
    observations = [counts(v['marks'],v['unknown'],cal['window_keV']) for v in views]
    return dict(kind=KIND,producer=bind(Path(__file__)),seconds=raw['seconds'],observations=observations,
                **project(cal,observations,raw['seconds']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest='mode',required=True)
    prepare = cmd.add_parser('export')
    for key in ['source','geometry','guide','output']:
        prepare.add_argument('--'+key,type=Path,required=True)
    locate = cmd.add_parser('infer')
    locate.add_argument('--calibration',type=Path,required=True)
    locate.add_argument('--observation',type=Path,required=True)
    locate.add_argument('--output',type=Path)
    args = parser.parse_args()
    if args.mode=='export':
        result = calibrate(bind(args.source),bind(args.geometry),bind(args.guide))
    else:
        result = infer(W.read(args.calibration),W.read(args.observation))
        result.update(calibration_sha256=W.sha(args.calibration),observation_sha256=W.sha(args.observation))
    if args.output:
        W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep science files local.')
        save(args.output,result)
    else:
        print(json.dumps(result,indent=2,allow_nan=False))
