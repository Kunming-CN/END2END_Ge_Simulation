"""Directional trigger differences for coupled guided Co parents."""
from __future__ import annotations

import argparse
from fractions import Fraction
from itertools import permutations
import math
from pathlib import Path

from gegi_observation_control import preserve
from scenario_workflow import ROOT, read, require, sha

KIND = 'gegi_paired_trigger_difference_v1'


def weighted(column,cap):
    n = column['n']
    values = [Fraction(0)]*n
    ids = column['ids']
    require(len(ids)==len(set(ids)) and n>0 and n%2==0,'Use unique original guided parent ordinals.')
    for i,w in zip(ids,column['weights'],strict=True):
        require(0<=i<n and 0<=n*Fraction(w)<=cap,'Use the original capped parent weights.')
        values[i] = n*Fraction(w)
    return values,n*Fraction(column['missing'])


def lower(a,b,cap,tail):
    """Bound E[X-Y]. The n independent pairs may have different means."""
    x,_ = a
    y,negative = b
    factors = [cap+u-v for u,v in zip(x,y,strict=True)]
    # Ignoring missing positive mass lowers the statistic. For missing
    # negative mass m_i, product(1-m_i/f_i) >= 1-sum(m_i)/min(f).
    smallest = min(factors)
    if smallest<=negative:
        return -float(cap)
    product = math.prod(factors)*(1-negative/smallest)
    # E[product] <= (cap+average mean difference)^n by independence
    # and AM-GM. Round the inverted root down against the exact product.
    limit = tail*product
    n = len(x)
    root = math.exp((math.log(limit.numerator)-math.log(limit.denominator))/n)
    while (cap+Fraction(root-float(cap)))**n>limit:
        root = math.nextafter(root,0.)
    return root-float(cap)


def calculate(source,limits):
    cal,region = map(read,(source,limits))
    require(region['kind']=='gegi_position_region_v1_calibration' and
            region['source']['sha256']==sha(source) and 'aligned' in cal,
            'Use the original aligned calibration and its simultaneous region.')
    cap = Fraction(region['importance_cap'])
    data = {name:weighted(c,cap) for name,c in cal['columns'].items() if c['source']=='guided'}
    require(len(data)==7 and len({len(x) for x,y in data.values()})==1,
            'Use all seven matched guided columns with a common parent denominator.')
    pairs = list(permutations(sorted(data),2))
    # The three observation poses and each calibration column have two
    # tails per indicator, including the total mass of a known trigger.
    original = 2*(len(region['limits'])+3)*len(region['limits']['ba0'])
    tail = (1-Fraction(str(region['confidence'])))/(original+len(pairs))
    bounds = {k:{} for k in data}
    for a,b in pairs:
        bounds[a][b] = lower(data[a],data[b],cap,tail)
    return dict(kind=KIND,source_sha256=sha(source),limits_sha256=sha(limits),
                producer_sha256=sha(__file__),confidence=region['confidence'],cap=float(cap),
                parents=len(next(iter(data.values()))[0]),marginal_tails=original,
                contrast_tails=len(pairs),tail=str(tail),lower=bounds,
                scope='Trigger probability of the row minus that of the column. '
                      'Independent paired decay ordinals with two alternating guide strata. '
                      'Reallocate the marginal tails before joint use. No held-out observations.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('source','limits','output'):
        parser.add_argument('--'+key,required=True,type=Path)
    args = parser.parse_args()
    require(args.output.resolve().is_relative_to(ROOT/'.local'),'Keep the response data in .local.')
    preserve(args.output,calculate(args.source,args.limits))
