"""Prepare the calibrated response outside the direct two-line stratum."""
from __future__ import annotations

import argparse
from fractions import Fraction
from itertools import permutations
import math
from pathlib import Path

import gegi_direct_pair_support as support
import gegi_paired_trigger_difference as contrast
import gegi_position_region as region
from gegi_isolated_line_response import W, bind, read, save
from gegi_pose_leakage_bound import lower, upper

KIND = 'gegi_direct_pair_complement_v1'


def outside(c,ledger,excluded,cap):
    """Keep every ordinal. A masked parent has zero contribution to the complement."""
    n = c['n']
    keep = [r for r in ledger['positive'] if r['parent'] not in excluded]
    weights = {r['parent']:r['mass'] for r in keep if r['outcome']=='triggered'}
    old = dict(zip(c['ids'],c['weights'],strict=True))
    W.require(len(ledger['weights'])==n and all(0<w<=cap for w in ledger['weights'])
              and weights=={i:w for i,w in old.items() if i not in excluded}
              and math.isclose(c['missing'],math.fsum(r['mass'] for r in ledger['positive'] if r['outcome']=='unknown')),
              'Keep the original known and unknown parent weights before partitioning.')
    ids = [i for i in c['ids'] if i in weights]
    marks = [m for i,m in zip(c['ids'],c['marks'],strict=True) if i in weights]
    return dict(n=n,ids=ids,marks=marks,weights=[weights[i] for i in ids],
                missing=math.fsum(r['mass'] for r in keep if r['outcome']=='unknown'))


def run(declaration,folder):
    cfg = read(declaration)
    prior = read(cfg['support'])
    part = read(prior['partition'])
    paired = read(prior['paired'])
    previous = read(prior['declaration'])['region']
    old = read(previous)
    cal = read(old['source'])
    guided = {k:v for k,v in cal['columns'].items() if v['source']=='guided'}
    W.require(cfg['kind']==KIND+'_declaration' and prior['producer']==bind(Path(support.__file__))
              and old['producer']==bind(Path(region.__file__)) and old['source']==read(read(paired['declaration'])['aligned'])['calibration']
              and guided.keys()==prior['columns'].keys()==part['columns'].keys() and len(guided)==7,
              'Keep the original guide, archive, position profiles and Ba pools.')
    # Simultaneous two-sided bounds on each complementary response, archive,
    # Ba pool, observed pose, conditional response and membership probability.
    # All ordered trigger contrasts use the original paired guide ordinals.
    pairs = list(permutations(sorted(guided),2))
    tails = 2*((len(old['limits'])+3+len(guided))*len(region.INDICATORS)+len(guided))+len(pairs)
    alpha = (1-Fraction(str(old['confidence'])))/tails
    tail = float(alpha)
    cap = old['importance_cap']
    window = old['window_keV']
    def ordinary(marks,unknown,n):
        return region.outer.matrix.limits(dict(region.counts(marks,unknown,window),n=n),tail)
    fixed,columns,limits,membership,weighted = {},{},{},{},{}
    for key,c in cal['columns'].items():
        n = c['n']
        if key not in guided:
            missing = round(n*c['missing'])
            W.require(c['source']=='archive' and math.isclose(c['missing'],missing/n),'Keep the complete Co archive.')
            fixed[key] = ordinary(c['marks'],missing,n)
            continue
        col = part['columns'][key]
        K,N = len(col['archive']),part['parents']
        membership[key] = [lower(K,N,tail),upper(K,N,tail)]
        table = outside(c,paired['ledgers'][key],set(col['guided']),cap)
        columns[key] = table
        groups = {k:[] for k in region.INDICATORS}
        for mark,w in zip(table['marks'],table['weights'],strict=True):
            groups['trigger'].append(w)
            groups[region.category(mark,window)].append(w)
        limits[key] = {k:region.weighted_limits(v,n,table['missing'],cap,tail) for k,v in groups.items()}
        weighted[key] = contrast.weighted(table,Fraction(cap))
    for i,keys in enumerate(cal['donors']):
        pools = [cal['ba'][k] for k in keys]
        fixed['ba'+str(i)] = ordinary([m for d in pools for m in d['marks']],
                                    sum(d['unknown'] for d in pools),sum(d['n'] for d in pools))
    differences = {k:{} for k in guided}
    for a,b in pairs:
        differences[a][b] = contrast.lower(weighted[a],weighted[b],Fraction(cap),alpha)
    W.require(set(fixed)|set(columns)==set(old['limits']),'Keep all physical columns.')
    save(folder/'complement.json',dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,
        previous=previous,confidence=old['confidence'],tail=str(alpha),tails=tails,membership=membership,
        columns=columns,limits=limits,fixed=fixed,lower=differences,scope=cfg['scope']))
    print(tails,str(alpha),{k:len(v['ids']) for k,v in columns.items()},flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not (path.parent/'complement.json').exists(),
              'Store only the derived calibration alongside its local declaration.')
    run(bind(path),path.parent)
