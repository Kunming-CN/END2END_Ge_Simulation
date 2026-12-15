"""Outer confidence sets for isolated marked Poisson source observations."""
from __future__ import annotations

import argparse
from itertools import combinations
import math
from pathlib import Path

import numpy as np
from scipy.optimize import linprog
from scipy.special import gammaincinv

import gegi_single_parent_matrix as matrix

W,read,bind,save=matrix.W,matrix.read,matrix.bind,matrix.save
KIND='gegi_parent_response_sets_v1'
LABELS=matrix.CATEGORIES


def count_limits(row,tail):
    result={}
    for key,k in matrix.indicators(row['marks']).items():
        result[key]=[float(gammaincinv(k,tail)) if k else 0.,
                     float(gammaincinv(k+row['unknown']+1,1-tail))]
    return result


def project(observation,co,ba,seconds,tail):
    """Variables are two expected parent totals and both components of each observed cell."""
    n=len(LABELS)
    width=2+len(observation)*2*n
    basis=np.eye(width)
    rates=basis[:2]
    cells=basis[2:].reshape(len(observation),2,n,width)
    lhs,rhs=[],[]

    def bound(row,limits,parent=None):
        lo,hi=limits
        if parent is None:
            lhs.extend([-row,row])
            rhs.extend([-lo,hi])
        else:
            lhs.extend([lo*parent-row,row-hi*parent])
            rhs.extend([0.,0.])

    for block,measured,cobalt,barium in zip(cells,observation,co,ba,strict=True):
        for i,component in enumerate((cobalt,barium)):
            envelope=matrix.limits(component,tail)
            for name,row in zip(LABELS,block[i]):
                bound(row,envelope[name],rates[i])
            # A single complementary probability remains for silent parents.
            bound(block[i].sum(axis=0),envelope['trigger'],rates[i])
        obs=count_limits(measured,tail)
        for name,row in zip(LABELS,block.sum(axis=0)):
            bound(row,obs[name])
        bound(block.sum(axis=(0,1)),obs['trigger'])

    def solve(objective):
        return linprog(objective,A_ub=lhs,b_ub=rhs,bounds=(0,None),method='highs')

    joint=solve(np.zeros(width))
    if joint.status==2:
        return dict(status='excluded')
    if not joint.success:
        return dict(status='undecided',reason=joint.message)
    values=joint.x[2:].reshape(len(observation),2,n)
    witness=dict(expected_parents=joint.x[:2].tolist(),trigger_intensities=values.tolist(),
                 silent_intensities=(joint.x[:2]-values.sum(axis=2)).tolist())
    bounds={}
    for name,row in zip(('cobalt_Bq','initial_barium_mean_rate_per_s'),rates):
        interval=[]
        for sign in (1,-1):
            fit=solve(sign*row)
            if sign==-1 and fit.status==3:
                interval.append(None)
            elif fit.success:
                interval.append(float(sign*fit.fun/seconds))
            else:
                return dict(status='undecided',reason=fit.message,witness=witness)
        bounds[name]=interval
    return dict(status='feasible',witness=witness,**bounds)


def overlap(blocks,limits):
    """Exhibit one common categorical vector inside every listed response box."""
    lower=[max(limits[k][name][0] for k in blocks) for name in LABELS]
    upper=[min(limits[k][name][1] for k in blocks) for name in LABELS]
    lo=max(math.fsum(lower),max(limits[k]['trigger'][0] for k in blocks))
    hi=min(math.fsum(upper),min(limits[k]['trigger'][1] for k in blocks))
    if lo>hi or any(a>b for a,b in zip(lower,upper)):
        return None
    value=lower.copy()
    for i,ceiling in enumerate(upper):
        value[i]+=min(ceiling-value[i],max(0.,(lo+hi)/2-math.fsum(value)))
    return dict(blocks=sorted(blocks),probabilities=dict(zip(LABELS,value)),quiet=1-math.fsum(value))


def aliases(roster,limits):
    results=[]
    for left,right in combinations(roster,2):
        groups=[]
        for x,y in zip(roster[left],roster[right],strict=True):
            current={x,y}
            for g in groups[:]:
                if current.intersection(g):
                    current.update(g)
                    groups.remove(g)
            groups.append(current)
        same=[overlap(g,limits) for g in groups]
        results.append(dict(points=[left,right],equal_response=all(same),witness=same if all(same) else None))
    return results


def infer(case,m,tail):
    grid=m['positions_mm']
    fits={key:project(case['observation'],[m['calibration'][block] for block in ids],
                      case['background'],m['exposure_seconds'],tail) for key,ids in m['roster'].items()}
    # Numerical unknowns remain in the outer set.
    retained=[k for k,r in fits.items() if r['status']!='excluded']
    undecided=[k for k in retained if fits[k]['status']=='undecided']
    radii=sorted({math.hypot(*grid[k]) for k in retained})
    return dict(case_id=case['case_id'],fits=fits,retained=retained,undecided=undecided,
                distances_mm=radii,unique_position=retained[0] if len(retained)==1 and not undecided else None)


def run(declaration,folder):
    cfg=read(declaration)
    m=read(cfg['matrix'])
    for item in cfg['inputs']:
        matrix.bound(item)
    W.require(cfg['kind']==KIND+'_declaration' and m['kind']==matrix.KIND
              and m['confidence']==cfg['confidence'] and not (folder/'COMPLETE.json').exists(),
              'Use the original isolated matrix and declared confidence.')
    comparisons=aliases(m['roster'],m['limits'])
    tail=(1.-cfg['confidence'])/(2*len(m['poses'])*len(matrix.INDICATORS)*3)
    rows=[infer(c,m,tail) for c in m['cases']]
    prior=read(m['inventory_location'])
    grid=m['positions_mm']
    for row,old in zip(rows,prior['cases'],strict=True):
        W.require(row['case_id']==old['case_id'],'Keep the original held-out observation.')
        key=old['example']
        position=grid[key]
        row.update(example=key,contains_reference=key in row['retained'],
                   errors=[dict(point=k,position_mm=math.dist(grid[k],position),
                                signed_range_mm=math.hypot(*grid[k])-math.hypot(*position)) for k in row['retained']])
        print(row['case_id'],len(row['retained']),row['distances_mm'],row['undecided'])
    print('Equal categorical responses possible within calibration bands',sum(r['equal_response'] for r in comparisons))
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,
        matrix=cfg['matrix'],positions_mm=grid,exposure_seconds=m['exposure_seconds'],categories=LABELS,
        simultaneous_tail=tail,confidence=cfg['confidence'],cases=rows,aliases=comparisons,
        scope=cfg['scope'],status='isolated_joint_response_regions'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep results under .local.')
    run(bind(args.declaration),folder)
