"""Simultaneous cumulative trigger discrepancy on the original reserved clock groups."""
from __future__ import annotations

import argparse
from collections import defaultdict
from fractions import Fraction
import math
from pathlib import Path

import numpy as np

import gegi_spatial_clock_patterns as times
from gegi_continuous_source_clock import W,bind,bound,read,save

KIND = 'gegi_spatial_prefix_calibration_v1'


def curve(index,key,j,weights):
    """Combine only training clocks. All steps at a given time are simultaneous."""
    steps = defaultdict(list)
    for row,b,m in zip(index['banks'][key],weights['background_weights'],weights['mixed_weights'],strict=True):
        for uid,w in ((row['background'],b),(row['mixed'][j],m)):
            if w:
                for tick,_,label in index['records'][uid]['entries']:
                    steps[tick,label].append(w)
    return [[tick,k,math.fsum(v)] for (tick,k),v in sorted(steps.items())]


def maximum(model,entries,stop):
    """Largest absolute difference of right-continuous counts at ticks strictly before stop."""
    changes = [(t,k,-a) for t,k,a in model if t<stop]
    changes.extend((t,k,1.) for t,_,k in entries if t<stop)
    if not changes:
        return dict(value=0.,tick=None,category=None,signed=0.)
    tick,category,delta = zip(*changes)
    ticks,ids = np.unique(tick,return_inverse=True)
    path = np.zeros((len(ticks),5))
    np.add.at(path,(ids,np.asarray(category)),delta)
    np.cumsum(path,axis=0,out=path)
    i,j = np.unravel_index(np.argmax(np.abs(path)),path.shape)
    return dict(value=float(abs(path[i,j])),tick=int(ticks[i]),category=int(j),signed=float(path[i,j]))


def calibrate(declaration):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    index = read(cfg['timeline'])
    rate = read(read(index['declaration'])['transfer'])
    paired = read(read(rate['declaration'])['paired'])
    activity = read(read(paired['declaration'])['activity'])
    inputs = read(activity['declaration'])
    split,prediction = read(inputs['split']),read(inputs['prediction'])
    angles = read(read(prediction['declaration'])['angles'])
    n = split['replicates']
    rank = math.ceil((n+1)*Fraction(str(split['confidence'])))
    W.require(cfg['kind']==KIND+'_declaration' and index['kind']==times.KIND
              and index['producer']==bind(Path(times.__file__)) and angles['labels']==index['labels']
              and prediction['rank']==rank<=n and len(prediction['scores'])==n,
              'Use the original training clocks, held groups, categories and rank.')
    stop = times.horizon(index['live_ns'])
    curves = {}
    for key in index['banks']:
        curves[key] = {}
        for j,p in enumerate(rate['points']):
            w = rate['banks'][key]['nominal'][p]
            W.require(w['supported'],'Require support at the declared reference rates.')
            steps = curve(index,key,j,w)
            final = [math.fsum(a for _,category,a in steps if category==k) for k in range(5)]
            W.require(np.allclose(final,w['mean'],atol=1e-12,rtol=1e-12),'Reproduce each full-record mean.')
            curves[key][p] = steps
    # No held record is read until the nominal time curves are fixed.
    groups = [[] for _ in range(n)]
    train = {r['schedule']['sha256'] for bank in paired['banks'].values() for r in bank['rows']}
    seen = set()
    for j in range(3):
        key = f"{split['reserved_cohort']}-{j}"
        blocks = angles['parts'][key]
        W.require(key not in curves and len(blocks)==n,'Keep the original held cohort outside training.')
        for rep,ref in enumerate(blocks):
            result = read(ref)
            block = read(result['block'])
            uid = block['schedule']['sha256']
            W.require(block['role']=='reserved' and block['pose']==j and block['replicate']==rep
                      and uid not in train and uid not in seen,'Require distinct held and training schedules.')
            seen.add(uid)
            measured = {}
            for p in rate['points']:
                source = block['recordings'][p]
                key_hash = source['sha256']
                W.require(key_hash not in index['records'],'Keep held histories out of the training averages.')
                if key_hash not in measured:
                    trace = read(source)
                    W.require(trace['schedule']==block['schedule'],'Use the actual held clock.')
                    measured[key_hash] = times.tape(trace,result['records'][key_hash],index['labels'],index['live_ns'])
                for bank,model in curves.items():
                    if paired['banks'][bank]['pose']==j:
                        peak = maximum(model[p],measured[key_hash]['entries'],stop)
                        groups[rep].append(dict(peak,point=p,bank=bank,view=key))
    W.require(all(len(g)==len(curves)*len(rate['points']) for g in groups),'Keep each entire paired replicate.')
    scores = [max(r['value'] for r in g) for g in groups]
    return dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,timeline=cfg['timeline'],
                rates_per_s=rate['rates_per_s'],labels=index['labels'],curves=curves,groups=groups,
                scores=scores,rank=rank,threshold=sorted(scores)[rank-1],scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Preserve reserved results.')
    result = calibrate(bind(path))
    save(target,result)
    print(result['rank'],result['threshold'])
