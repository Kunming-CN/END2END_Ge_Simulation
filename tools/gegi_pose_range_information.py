"""Distance information in three isolated trigger totals at unknown source strengths.

Let p(r) be the three direct offsets and b the Ba trigger efficiencies.
The expected count rates are a*p(r) + h*b. With both amplitudes unknown,
the only local distance contrast is w = p cross b. Its derivative is
a*w.p'. Divide the projected Poisson and independent calibration variances
by that squared derivative for the local information bound. No measured
source counts or event labels enter this design calculation.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
from itertools import product
import math
from pathlib import Path

import numpy as np

from gegi_guided_cobalt import W, bind, bound, save
from gegi_pose_range_response import read

KIND = 'gegi_pose_range_information_v1'


def determinant(x,y,z):
    return sum(x[i]*(y[(i+1)%3]*z[(i+2)%3]-y[(i+2)%3]*z[(i+1)%3]) for i in range(3))


def components(profiles):
    for side,row in profiles.items():
        nodes = row['nodes']
        for i,(first,last) in enumerate(zip(nodes,nodes[1:])):
            yield (side,i),dict(bounds=[first['distance_mm'],last['distance_mm']],
                first=list(map(Fraction,first['offsets'])),last=list(map(Fraction,last['offsets'])))


def alternatives(segments, original, point, ba, ratio):
    """Solve each nonnegative cone exactly for the supplied finite coefficients."""
    rates = [p+ratio*b for p,b in zip(point,ba,strict=True)]
    matches,unresolved = [],[]
    for key,s in segments.items():
        left,right = s['first'],s['last']
        determinant0 = determinant(left,right,ba)
        if not determinant0:
            unresolved.append(key)
            continue
        x = determinant(rates,right,ba)/determinant0
        y = determinant(left,rates,ba)/determinant0
        z = determinant(left,right,rates)/determinant0
        if key==original:
            W.require(x==y==Fraction(1,2) and z==ratio,'Preserve the declared midpoint rates.')
            continue
        if min(x,y,z)<0:
            continue
        u = float(y/(x+y)) if x+y else None
        low,high = s['bounds']
        matches.append(dict(side=key[0],segment=key[1],distance_mm=low+u*(high-low) if u is not None else None,
                            co_relative=float(x+y),ba_relative=float(z/ratio)))
    return matches,unresolved


def information(segments,key,ba,n,a,h,seconds):
    segment = segments[key]
    width = segment['bounds'][1]-segment['bounds'][0]
    midpoint = [(x+y)/2 for x,y in zip(segment['first'],segment['last'],strict=True)]
    matches,unresolved = alternatives(segments,key,midpoint,ba,Fraction(h)/Fraction(a))
    p = np.array(midpoint,float)
    b = np.array(ba,float)
    rates = a*p+h*b
    result = dict(expected_counts=(rates*seconds).tolist(),alternatives=matches,unresolved=unresolved)
    if key in unresolved:
        return dict(result,status='singular')
    # Use exact products until after projection. The inverse distance
    # derivative includes the physical width of the affine interval.
    w = np.array([float(midpoint[i-2]*ba[i-1]-midpoint[i-1]*ba[i-2]) for i in range(3)])
    slope = -a*float(determinant(segment['first'],segment['last'],ba))/width
    counts = float((w*w)@rates)/(seconds*slope*slope)
    calibration = float((w*w)@(b*(1-b)/n))*h*h/(slope*slope)
    return dict(result,status='local_information',count_variance_mm2=counts,
                calibration_variance_mm2=calibration,sd_bound_mm=math.sqrt(counts+calibration),
                calibration_limit_mm=math.sqrt(calibration),
                equal_contribution_exposures=counts/calibration if calibration else None)


def run(declaration,folder):
    cfg = read(declaration)
    for item in cfg['inputs']:
        bound(item)
    cal = read(cfg['calibration'])
    response = read(cfg['response'])
    pooled = read(cal['pooled'])
    clock = read(cfg['clock_declaration'])
    W.require(cfg['kind']==KIND+'_declaration' and response['matrix']==cal['matrix']==clock['matrix']
              and response['direct']==pooled['direct'] and len(cal['background'])==3
              and cal['calibration']['scales']==pooled['calibration']['scales'],
              'Bind the original independent calibration, pose coordinates and intensity scales.')
    seconds = pooled['exposure_seconds']
    a = clock['co_Bq']*cal['calibration']['scales']['trigger']
    decay = clock['lambda_per_ns']*seconds*1e9
    h = clock['ba_initial_per_s']*(-math.expm1(-decay)/decay if decay else 1.)
    columns = cal['background']
    n = [r['n'] for r in columns]
    triggered = [sum(r['marks'].values()) for r in columns]
    W.require(a>0 and h>0 and seconds>0 and all(k>0 and k+r['unknown']<r['n']
              for k,r in zip(triggered,columns,strict=True)), 'Use positive interior planning rates.')
    segments = dict(components(response['profiles']))
    results = []
    for key,s in segments.items():
        rows = []
        for extra in product(*(range(r['unknown']+1) for r in columns)):
            ba = [Fraction(k+j,total) for k,j,total in zip(triggered,extra,n,strict=True)]
            rows.append(dict(extra=extra,**information(segments,key,ba,n,a,h,seconds)))
        regular = [r for r in rows if r['status']=='local_information']
        summary = {}
        if len(regular)==len(rows):
            for name in ('sd_bound_mm','calibration_limit_mm','equal_contribution_exposures'):
                values = [r[name] for r in regular]
                if None not in values:
                    summary[name] = [min(values),max(values)]
        results.append(dict(side=key[0],segment=key[1],distance_mm=sum(s['bounds'])/2,
            summary=summary,completions=rows,alternative_cases=sum(bool(r['alternatives']) for r in rows),
            unresolved_cases=sum(bool(r['unresolved']) for r in rows)))
    folder.mkdir(parents=True,exist_ok=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='conditional_total_count_design',declaration=declaration,
         producer=bind(Path(__file__)),response=cfg['response'],calibration=cfg['calibration'],pooled=cal['pooled'],
         co_Bq=clock['co_Bq'],effective_co_rate=a,mean_ba_rate=h,seconds=seconds,results=results,
         ba_trials=n,ba_known_triggers=triggered,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    run(bind(args.declaration),args.output.resolve())
