"""Order two candidate radii using isolated Co-60 counts at matched exposures."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from scipy.special import bdtr
from scipy.stats import fisher_exact

import gegi_decay_position_readout as source

W,bind,read,save=source.W,source.bind,source.read,source.save
KIND='gegi_two_pose_distance_v1'
TURN=[[-1,0,0],[0,1,0],[0,0,-1]]


def order(a,b,alpha,*,calibration_n=None):
    """Two-sided conditional order test, retaining all unknown completions.

    For matched unknown N and total m, the equality-null law is
    Hypergeom(2N,N,m). The ratio of its mass to Binom(m,1/2) changes
    by (N-k)/(N-m+k+1) from k to k+1, so the symmetric outer tails
    are bounded by the binomial tails. Unequal odds tilt the conditional
    masses monotonically. No exposure estimate enters the observation.
    """
    W.require(all(type(v) is int and v>=0 for v in (*a,*b)) and a[0]<=a[1] and b[0]<=b[1]
              and (calibration_n is None or max(a[1],b[1])<=calibration_n),
              'Use bounds on whole-parent trigger counts for equal exposures.')
    if a[0]>b[1]:
        high,low,sign=a[0],b[1],1
    elif b[0]>a[1]:
        high,low,sign=b[0],a[1],-1
    else:
        return dict(first=a,second=b,p_upper=1.,order=0)
    # Least separation maximizes the tail among all admitted counts.
    if calibration_n is None:
        p=min(1.,2*float(bdtr(low,low+high,.5)))
    else:
        p=float(fisher_exact([[high,calibration_n-high],[low,calibration_n-low]])[1])
    return dict(first=a,second=b,p_upper=p,order=sign if p<=alpha else 0)


def locate(calibration,near,far,first,second,confidence):
    observed=order(first,second,(1-confidence)/2)
    sign=observed['order']*calibration['order']
    return dict(observation=observed,retained=[near] if sign>0 else [far] if sign<0 else [near,far])


def interval(row):
    n=row['triggered']
    return [n,n+row['unknown']]


def run(declaration,folder):
    cfg=read(declaration)
    co=read(cfg['cobalt'])
    mixed=read(cfg['mixed'])
    grid=co['positions_mm']
    confidence=cfg['confidence']
    W.require(cfg['kind']==KIND+'_declaration' and cfg['test']=='equal_exposure_order_with_simultaneous_signs'
              and cfg['rotation_to_second']==TURN and 0<confidence<1
              and co['kind']==source.decay.KIND and read(mixed['declaration'])['cobalt']==cfg['cobalt']
              and sorted(k for p in cfg['poses'] for k in (p['near'],p['far']))==sorted(grid)
              and not (folder/'COMPLETE.json').exists(),'Use the original disjoint positions and calibration split.')
    cases=[]
    for pose in cfg['poses']:
        near,far=pose['near'],pose['far']
        a,b=pose['example_a'],pose['example_b']
        u,v=grid[near],grid[far]
        centre=pose['centre_b_mm']
        def at_b(point):
            return [sum(r*(x-t) for r,x,t in zip(row,point,centre,strict=True)) for row in TURN]
        W.require({a,b}=={near,far} and at_b(u)==v and at_b(v)==u and 0<math.hypot(*u)<math.hypot(*v)
                  and all(u[i]*v[j]==u[j]*v[i] for i in range(3) for j in range(i))
                  and sum(x*y for x,y in zip(u,v))>0,
                  'Both locations must lie on one known ray and the second pose must exchange them.')
        left,right=co['calibration'][near],co['calibration'][far]
        first,second=co['evaluation'][a],co['evaluation'][b]
        W.require(left['n']==right['n'] and first['n']==second['n'],'Each pair needs equal emission counts.')
        calibration=order(interval(left),interval(right),(1-confidence)/2,calibration_n=left['n'])
        fit=locate(calibration,near,far,interval(first),interval(second),confidence)
        cases.append(dict(near=near,far=far,centre_b_mm=centre,calibration=calibration,**fit,
                          distances_mm=[math.hypot(*grid[k]) for k in fit['retained']],
                          example_a=a,example_b=b,contains_example=a in fit['retained']))
    folder.mkdir(parents=True,exist_ok=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),
         positions_mm=grid,rotation_to_second=TURN,cases=cases,confidence=confidence,
         status='retrospective_two_point_known_ray',scope=cfg['scope']))
    print(cases)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    study=sub.add_parser('study')
    study.add_argument('--declaration',type=Path,required=True)
    study.add_argument('--output',type=Path,required=True)
    infer=sub.add_parser('infer',help='Two isolated parent counts at equal emission exposures')
    infer.add_argument('--result',type=Path,required=True)
    infer.add_argument('--near-id',required=True)
    infer.add_argument('--counts',type=int,nargs=2,required=True,metavar=('A','B'))
    args=parser.parse_args()
    if args.action=='study':
        folder=args.output.resolve()
        W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep the study under .local.')
        run(bind(args.declaration),folder)
    else:
        result=W.read(args.result)
        case=next((c for c in result['cases'] if c['near']==args.near_id),None)
        W.require(result['kind']==KIND and case and result['rotation_to_second']==TURN,
                  'Select the known ray by its near point from a two-pose study.')
        x,y=args.counts
        fit=locate(case['calibration'],case['near'],case['far'],[x,x],[y,y],result['confidence'])
        print(json.dumps(dict(**fit,positions_mm=[result['positions_mm'][k] for k in fit['retained']],
                              centre_b_mm=case['centre_b_mm'],scope=result['scope'])))
