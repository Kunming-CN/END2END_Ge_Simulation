"""Can exposure alone distinguish the endpoints with unknown Co and initial Ba?"""
from __future__ import annotations

import argparse
from fractions import Fraction as F
from pathlib import Path

from gegi_category_identifiability import CATEGORIES, preserve
from gegi_guided_cobalt import W, bind, bound

KIND = 'gegi_cascade_endpoint_rates_v1'


def obstruction(cal,near,far):
    """Bound the above-window fraction of the near Co column under equality."""
    # A and one B view swap N and F. If both rates coincide, at every mark
    # N - r F = d B0, F - r N = d Bj. Here r > 0 is the far/near Co
    # activity ratio and d is the signed Ba increment per near Co decay.
    j, = [i for i in (1,2) if (near[i],far[i])==(far[0],near[0])]
    limits = cal['limits']
    n,f = limits[near[0]],limits[far[0]]
    a,b = limits['ba0'],limits['ba'+str(j)]
    gap = max(F(n['trigger'][0])-F(f['trigger'][1]),F(cal['lower'].get(near[0],{}).get(far[0],-1)))
    bg = F(a['trigger'][0])-F(b['trigger'][1])
    if gap<=0 or bg<=0:
        return None
    # Subtract totals to get d>0, then add them to get 0<r<1.
    # Thus N = d (B0 + r Bj)/(1-r^2). Its above fraction must be
    # bounded by the sum of both upper numerators over the first lower total.
    floor = F(n['above'][0])/F(n['trigger'][1])
    ceiling = (F(a['above'][1])+F(b['above'][1]))/F(a['trigger'][0])
    if floor<=ceiling:
        return None
    return dict(status='equal_rates_excluded',swap_pose=j,near_minus_far_min=str(gap),
                background_gap_min=str(bg),near_above_fraction_min=str(floor),
                equal_above_fraction_max=str(ceiling))


def witness(cal,near,far,ratio,cache):
    """Seek one interior solution. Floating point only proposes the certificate."""
    import numpy as np
    from scipy.optimize import linprog

    limits = cal['limits']
    names = sorted(k for k in limits if not k.startswith('ba'))
    width = len(CATEGORIES)
    eye = np.eye(width*len(names)+2)
    t,slack = eye[-2:]
    co = {name:eye[i*width:(i+1)*width] for i,name in enumerate(names)}
    # The Ba variables are eliminated using d B_j = Co_near,j - r Co_far,j.
    responses = dict(co)
    for j,(x,y) in enumerate(zip(near,far,strict=True)):
        responses['ba'+str(j)] = co[x]-float(ratio)*co[y]
    rows = []
    rhs = []
    for name,block in responses.items():
        for label,row in zip((*CATEGORIES,'trigger'),[*block,block.sum(axis=0)],strict=True):
            low,high = limits[name][label]
            if name in co:
                rows.extend([slack-row,slack+row])
                rhs.extend([-low,high])
            else:
                rows.extend([slack+low*t-row,slack+row-high*t])
                rhs.extend([0.,0.])
    for x,others in cal['lower'].items():
        for y,low in others.items():
            rows.append(slack-co[x].sum(axis=0)+co[y].sum(axis=0))
            rhs.append(-low)
    if not cache.exists():
        fit = linprog(-slack,A_ub=rows,b_ub=rhs,method='highs')
        preserve(cache,dict(status=int(fit.status),solution=fit.x.tolist() if fit.success else None))
    candidate = W.read(cache)['solution']
    if not candidate or min(candidate[-2:])<=0:
        return dict(status='undecided')
    d = F(candidate[-2])
    p = {k:[F(v) for v in candidate[i*width:(i+1)*width]] for i,k in enumerate(names)}
    for j,(x,y) in enumerate(zip(near,far,strict=True)):
        p['ba'+str(j)] = [(a-ratio*b)/d for a,b in zip(p[x],p[y],strict=True)]
    check(cal,p)
    rates = []
    for j,(x,y) in enumerate(zip(near,far,strict=True)):
        bg = p['ba'+str(j)]
        a = [u+v for u,v in zip(p[x],bg,strict=True)]
        b = [ratio*u+(1+d)*v for u,v in zip(p[y],bg,strict=True)]
        W.require(a==b and sum(a)>0,'Exact category rates must agree at every pose.')
        rates.append(list(map(str,a)))
    return dict(status='equal_rates_possible',near_intensities=['1','1'],far_intensities=[str(ratio),str(1+d)],
                probabilities={k:list(map(str,v)) for k,v in p.items()},rates=rates)


def check(cal,p):
    """Check every saved bound as its exact binary rational, without tolerance."""
    W.require(p.keys()==cal['limits'].keys(),'Require a common response for every column.')
    for k,values in p.items():
        for name,v in zip((*CATEGORIES,'trigger'),[*values,sum(values)],strict=True):
            lo,hi = cal['limits'][k][name]
            W.require(0<=F(lo)<=v<=F(hi)<=1,'Invalid category probability for '+k+'/'+name)
    for x,others in cal['lower'].items():
        for y,lo in others.items():
            W.require(sum(p[x])-sum(p[y])>=F(lo),'Invalid paired difference for '+x+' and '+y)


def calculate(path):
    cfg = W.read(path)
    cal = W.read(bound(cfg['calibration']))
    W.require(cfg['kind']==KIND+'_declaration' and cal['kind']=='gegi_direct_pair_response_v1_calibration'
              and cal['window_keV']==[660,663] and sum(map(len,cal['lower'].values()))==42
              and (cfg['co_near'],cfg['co_far'],cfg['ba_near'])==('1','1/2','1'),
              'Use the fixed simultaneous direct-pair calibration and declared intensities.')
    identity = dict(producer=bind(Path(__file__)),declaration=bind(path),categories=list(CATEGORIES))
    preserve(path.parent/'inputs.json',identity)
    comparisons = {}
    for side,profile in cal['profiles'].items():
        near,far = (cal['roster'][k] for k in profile['endpoints'])
        W.require([near[0],far[0]]==profile['endpoints'] and len(near)==len(far)==3,
                  'Use the two actual endpoints in each detector pose.')
        response = obstruction(cal,near,far)
        if response is None:
            response = witness(cal,near,far,F(cfg['co_far']),path.parent/(side+'-proposal.json'))
        distances = [profile['nodes'][i]['distance_mm'] for i in (0,-1)]
        lower = (distances[1]-distances[0])/2 if response['status']=='equal_rates_possible' else None
        comparisons[side] = dict(response,distances_mm=distances,worst_case_mae_lower_bound_mm=lower)
        print(side,response['status'],lower,flush=True)
    return dict(identity,kind=KIND,comparisons=comparisons,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep the original rate certificate.')
    preserve(target,calculate(path))
