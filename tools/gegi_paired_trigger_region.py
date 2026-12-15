"""Simultaneous isolated-position bands with paired guided trigger constraints."""
from __future__ import annotations

import argparse
from fractions import Fraction
from pathlib import Path

import numpy as np

import gegi_position_region as base
import gegi_paired_trigger_difference as paired
from gegi_joint_position import decision

W = base.W
KIND = 'gegi_paired_trigger_region_v1'


def calibrate(source,limits,differences):
    cal,old,pairs = map(W.read,(source,limits,differences))
    W.require(pairs['kind']==paired.KIND and old['source']['sha256']==pairs['source_sha256']==W.sha(source)
              and old['producer']==base.bind(Path(base.__file__)) and pairs['limits_sha256']==W.sha(limits)
              and pairs['producer_sha256']==W.sha(paired.__file__),
              'Use matching aligned responses, simultaneous limits and paired differences.')
    tail = float(Fraction(pairs['tail']))
    window = old['window_keV']
    bounds = {}
    def ordinary(marks,missing,n):
        row = base.counts(marks,missing,window)
        return base.outer.matrix.limits(dict(row,n=n),tail)
    for name,c in cal['columns'].items():
        n = c['n']
        if c['source']=='archive':
            bounds[name] = ordinary(c['marks'],round(n*c['missing']),n)
        else:
            groups = {k:[] for k in base.INDICATORS}
            for mark,w in zip(c['marks'],c['weights'],strict=True):
                groups['trigger'].append(w)
                groups[base.category(mark,window)].append(w)
            bounds[name] = {k:base.weighted_limits(w,n,c['missing'],old['importance_cap'],tail)
                            for k,w in groups.items()}
    for j,keys in enumerate(cal['donors']):
        donors = [cal['ba'][k] for k in keys]
        bounds['ba'+str(j)] = ordinary([m for d in donors for m in d['marks']],
                                       sum(d['unknown'] for d in donors),sum(d['n'] for d in donors))
    W.require(set(bounds)==set(old['limits']) and 2*(len(bounds)+3)*len(base.INDICATORS)==pairs['marginal_tails']
              and Fraction(pairs['tail'])*(pairs['marginal_tails']+pairs['contrast_tails'])==
              1-Fraction(str(old['confidence'])),'Share the original error budget across every tail.')
    return dict(old,kind=KIND+'_calibration',producer=base.bind(Path(__file__)),tail=tail,limits=bounds,
                original_sha256=W.sha(limits),differences_sha256=W.sha(differences),lower=pairs['lower'],
                scope='Marginal and paired trigger bounds share a single simultaneous error budget.')


def constraints(cal,observed,profile,a,b):
    lhs,rhs = base.constraints(cal,observed,profile,a,b)
    names = list(cal['limits'])
    basis = np.eye(lhs.shape[1])
    extra = []
    i = 0
    for amp,node in enumerate((a,b)):
        design = base.estimator.basis(cal,dict(names=names),profile,node)
        totals = {}
        for j,name in enumerate(names):
            if not np.any(design[:,j]):
                continue
            # Read the existing upper trigger row, removing its amplitude term.
            # Each block has five exclusive rows and one total, each with two signs.
            width = len(base.LABELS)
            row = lhs[2*(i+1)*(width+1)-1]+cal['limits'][name]['trigger'][1]*basis[amp]
            start = 3+i*width
            W.require(np.array_equal(row,basis[start:start+width].sum(axis=0)),
                      'The base projection changed its column order.')
            totals[name] = row
            i += 1
        for x,limits in cal['lower'].items():
            if x in totals:
                for y,bound in limits.items():
                    if y in totals:
                        extra.append(bound*basis[amp]-totals[x]+totals[y])
    if not extra:
        return lhs,rhs
    return np.vstack((lhs,extra)),np.r_[rhs,np.zeros(len(extra))]


def infer(cal,raw):
    W.require(cal['kind']==KIND+'_calibration' and cal['producer']==base.bind(Path(__file__)),
              'Use the paired region calibration.')
    views = base.estimator.measured.observation(raw)
    counts = [base.counts(v['marks'],v['unknown'],cal['window_keV']) for v in views]
    limits = [base.outer.count_limits(r,cal['tail']) for r in counts]
    regions = {}
    for side,p in cal['profiles'].items():
        regions[side] = [base.segment(*constraints(cal,limits,p,a,b),a,b,raw['seconds'])
                         for a,b in zip(p['nodes'],p['nodes'][1:])]
    statuses = {r['status'] for rows in regions.values() for r in rows}
    status = ('undecided' if 'undecided' in statuses else 'background_permitted' if 'background_permitted' in statuses
              else 'excluded' if statuses=={'excluded'} else 'outer_projection')
    result = dict(kind=KIND,status=status,regions=regions,confidence=cal['confidence'],observations=counts,
                  observation_limits=limits,seconds=raw['seconds'],producer=cal['producer'],
                  scope='Isolated Poisson first triggers on the two calibrated rays. Pair constraints apply '
                        'within each endpoint amplitude to co-occurring guided columns. Response equality '
                        'between amplitudes remains relaxed. No empirical coverage estimate.')
    return dict(result,decision=decision(result))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest='mode',required=True)
    for name,keys in [('export',('source','limits','differences')),('infer',('calibration','observation'))]:
        cmd = cmds.add_parser(name)
        for key in (*keys,'output'):
            cmd.add_argument('--'+key,type=Path,required=True)
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep measurement files in .local.')
    if args.mode=='export':
        result = calibrate(args.source,args.limits,args.differences)
    else:
        result = dict(infer(W.read(args.calibration),W.read(args.observation)),
                      calibration_sha256=W.sha(args.calibration),observation_sha256=W.sha(args.observation))
    paired.preserve(args.output,result)
