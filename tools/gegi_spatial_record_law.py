"""Finite whole-record law of measured five-category counts on paired training schedules."""
from __future__ import annotations

import argparse
from collections import defaultdict
import math
from pathlib import Path

from gegi_continuous_source_clock import W,bind,bound,read,save
import gegi_spatial_clock_patterns as times

KIND = 'gegi_spatial_record_law_v1'


def distribution(base,mixed,weights):
    """Collapse identical vectors, retaining each distinct schedule once per outcome."""
    if weights['mean'] is None:
        return None
    table = defaultdict(dict)
    for i,(a,b,x,y) in enumerate(zip(base,mixed,weights['background_weights'],weights['mixed_weights'],strict=True)):
        for values,w in ((a,x),(b,y)):
            if w:
                row = table[tuple(map(int,values))]
                row[i] = row.get(i,0.)+w
    cells = [dict(values=list(v),mass=math.fsum(group.values()),schedules=len(group))
             for v,group in sorted(table.items())]
    W.require(math.isclose(math.fsum(c['mass'] for c in cells),1.,rel_tol=1e-12)
              and all(math.isclose(math.fsum(c['values'][k]*c['mass'] for c in cells),mean,
                                   rel_tol=1e-12,abs_tol=1e-12) for k,mean in enumerate(weights['mean'])),
              'Preserve the full mass and every predicted class mean.')
    return dict(cells=cells,one_schedule_mass=math.fsum(c['mass'] for c in cells if c['schedules']==1))


def match(base,mixed,weights,observed):
    """An absent vector or a sole donor cannot establish a physical likelihood."""
    law = distribution(base,mixed,weights)
    if law is None:
        return dict(status=weights['status'])
    hit = next((c for c in law['cells'] if c['values']==list(observed)),None)
    n = hit['schedules'] if hit else 0
    status = 'unseen' if not n else 'one_schedule' if n==1 else 'repeated'
    return dict(status=status,schedules=n,empirical_mass=hit['mass'] if hit else 0.,
                one_schedule_mass=law['one_schedule_mass'],interpolated=weights['supported'])


def build(declaration):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    index = read(cfg['timeline'])
    rates = read(read(index['declaration'])['transfer'])
    W.require(cfg['kind']==KIND+'_declaration' and index['kind']==times.KIND
              and index['producer']==bind(Path(times.__file__)) and rates['labels']==index['labels'],
              'Use the original measured categories and paired training histories.')
    stop = times.horizon(index['live_ns'])
    def totals(uid):
        return times.counts(index['records'][uid]['entries'],stop)
    banks = {}
    for key,rows in index['banks'].items():
        rate = rates['banks'][key]
        base = [totals(r['background']) for r in rows]
        zero = rate['background'][rates['points'][0]]
        laws = dict(initial_ba=distribution(base,base,zero))
        for j,point in enumerate(rates['points']):
            mixed = [totals(r['mixed'][j]) for r in rows]
            laws[point] = distribution(base,mixed,rate['nominal'][point])
        banks[key] = laws
    return dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),labels=index['labels'],
                banks=banks,rates_per_s=rates['rates_per_s'],scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Preserve complete training laws.')
    result = build(bind(path))
    save(dest,result)
    for key,laws in result['banks'].items():
        print(key,[round(v['one_schedule_mass'],6) for v in laws.values()])
