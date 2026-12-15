"""Whole-record radial count curves retaining every measured cone alternative."""
from __future__ import annotations

import argparse
from collections import defaultdict
import math
from pathlib import Path

import gegi_spatial_clock_patterns as times
import gegi_spatial_radial_records as radial
from gegi_continuous_source_clock import W,bind,bound,read,save

KIND = 'gegi_spatial_radial_response_v1'


def steps(events,stop):
    """Each trigger enters at its first radius and becomes contained at its last if single-sided."""
    for event in events:
        if event['tick']>=stop:
            break
        intervals = list(radial.supports(event['intersections']))
        sides = {side for side,_,_ in intervals}
        for side in sorted(sides):
            yield side,min(a for s,a,_ in intervals if s==side),'intersects'
            if len(sides)==1:
                yield side,max(b for _,_,b in intervals),'contained'


def curves(records,rows,j,weights,stop):
    """Full schedule probabilities, evaluated only on the requested time support."""
    increments = defaultdict(list)
    for row,b,m in zip(rows,weights['background_weights'],weights['mixed_weights'],strict=True):
        for uid,w in ((row['background'],b),(row['mixed'][j],m)):
            if w:
                for key in steps(records[uid],stop):
                    increments[key].append(w)
    result = {'left':[],'right':[]}
    for side in result:
        contained,intersects = 0.,0.
        for radius in sorted({r for s,r,_ in increments if s==side}):
            contained += math.fsum(increments.get((side,radius,'contained'),()))
            intersects += math.fsum(increments.get((side,radius,'intersects'),()))
            result[side].append(dict(radius_mm=radius,contained=contained,intersects=intersects))
    return result


def build(declaration):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    data = read(cfg['radial'])
    index = read(data['timeline'])
    rates = read(read(index['declaration'])['transfer'])
    W.require(cfg['kind']==KIND+'_declaration' and data['kind']==radial.KIND
              and data['producer']==bind(Path(radial.__file__)) and index['producer']==bind(Path(times.__file__)),
              'Require the sealed measured roots and original paired clocks.')
    stop = times.horizon(index['live_ns'])
    labels = index['labels']
    banks = {}
    for key,rows in index['banks'].items():
        bank = rates['banks'][key]
        laws = [('initial_ba',0,bank['background'][rates['points'][0]])]
        laws.extend((p,j,bank['nominal'][p]) for j,p in enumerate(rates['points']))
        banks[key] = {}
        for point,j,w in laws:
            result = curves(data['records'],rows,j,w,stop)
            for side,profile in result.items():
                last = profile[-1] if profile else dict(contained=0.,intersects=0.)
                exclusive = w['mean'][labels.index(side)]
                inclusive = exclusive+w['mean'][labels.index('both')]
                W.require(math.isclose(exclusive,last['contained'],rel_tol=1e-12,abs_tol=1e-12)
                          and math.isclose(inclusive,last['intersects'],rel_tol=1e-12,abs_tol=1e-12),
                          'Recover the same five-class forward means at the ends of both rays.')
            banks[key][point] = result
    return dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),radial=cfg['radial'],
                rates_per_s=rates['rates_per_s'],banks=banks,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Keep completed radial responses.')
    result = build(bind(path))
    save(dest,result)
    print(len(result['banks']),'paired training banks')
