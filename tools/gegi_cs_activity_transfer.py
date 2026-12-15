"""Conditional Co and secular-equilibrium Cs transfer on whole common-readout schedules."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import gegi_cs_family_timeline as joint
from gegi_spatial_inputs import W,bind,read,save

transfer = joint.times.transfer
KIND = 'gegi_cs_activity_transfer_v1'


def pool(bank,view,library):
    """Adapt the original two-rate transfer to the equivalent Cs arrival process.

    At equilibrium, changing Cs by a factor t multiplies BOTH the initial
    inventory and the new family intensities by t. The log weight depends on
    their sum in parent counts, even for a family with several current groups.
    The old background channel here refers to that pooled process.
    """
    rows = [dict(row,ba=row['ba']+n) for row,n in zip(bank['rows'],library['new_families'],strict=True)]
    return dict(rows=rows),dict(cobalt=view['cobalt'],background=library['pooled'])


def weights(library,bank,view,points,co,cs):
    rows,law = pool(bank,view,library)
    support = dict(ba_counts=library['arrival_counts'],cells=library['cells'])
    def estimate(rate):
        return transfer.estimate(rows,law,points,support,rate,cs)
    blank = estimate(0.)[points[0]]
    mixed = estimate(co) if co else {}
    return [blank]+[mixed[p] for p in points if co]


def section(model,cs):
    """Common support of the conditional arrival means, not an interval estimate of activity."""
    W.require(0<=cs<math.inf,'Supply the Cs activity in Bq.')
    limits = model['cs_Bq_support']
    inside = limits[0]<=cs<=limits[1]
    intervals = {}
    for point in model['points']:
        bounds = []
        for library in model['banks'].values():
            cell = library['cells'][point]
            mu = cs/model['cs_Bq']*library['pooled']['known']
            pair = transfer.section(cell['hull'],mu) if inside else None
            bounds.append([x*model['co_Bq']/cell['co_known'] for x in pair] if pair else None)
        intervals[point] = transfer.intersection(bounds)
    return dict(cs_Bq=limits,zero_co_supported=inside,positive_co_Bq=intervals)


def build(declaration):
    cfg = read(declaration)
    model = read(cfg['common'])
    result = read(model['common'])
    origin = read(result['declaration'])
    family = read(origin['families'])
    law = read(family['declaration'])
    paired = read(cfg['paired'])
    rates = read(cfg['transfer'])
    clock = read(paired['clock'])
    cs,co = model['cs_Bq'],model['co_Bq']
    W.require(cfg['kind']==KIND+'_declaration' and cfg['producer']==bind(Path(__file__))
              and model['producer']==bind(Path(joint.__file__)) and model['delays']==law['response']
              and read(read(model['timeline'])['declaration'])['transfer']==cfg['transfer']
              and rates['producer']==bind(Path(transfer.__file__))
              and read(rates['declaration'])['paired']==origin['paired']==law['paired']==cfg['paired']
              and [co,model['ba_initial_per_s']]==paired['rates_per_s'] and cs==law['cs_Bq']>0,
              'Require the original training clocks, source activities and conditional model.')
    points = paired['points']
    arrivals = {row['schedule']['sha256']:row for row in family['schedules']}
    banks = {}
    for key,bank in paired['banks'].items():
        view = clock['views'][key]
        bg = view['background']
        pose = bank['pose']
        new = family['laws'][pose]
        numbers = []
        for row,observed in zip(bank['rows'],result['banks'][key]['rows'],strict=True):
            added = arrivals.pop(row['schedule']['sha256'])
            n = len(added['families'])
            W.require(row['schedule']==observed['schedule']==added['schedule'] and added['view']==key
                      and added['pose']==pose and n==observed['families']
                      and all(v['groups'] for v in added['families']),'Count whole families on each paired clock.')
            numbers.append(n)
        pooled = dict(rate_per_s=cs,known=bg['known']+new['mean_known'],
                      unavailable=bg['unavailable']+new['mean_unknown'])
        W.require(bg['rate_per_s']==model['ba_initial_per_s'] and new['no_unknown']==model['no_unknown'][pose]
                  and all(v['rate_per_s']==co for v in view['cobalt'].values()),
                  'Match the original per-view source laws.')
        entry = dict(pose=pose,new_families=numbers,pooled=pooled)
        rows,law_view = pool(bank,view,entry)
        domain = transfer.domain(rows,law_view,points)
        entry.update(arrival_counts=domain['ba_counts'],cs_Bq_support=domain['ba_initial_per_s'],
                     cells={p:dict(hull=c['hull'],co_known=view['cobalt'][p]['known'])
                            for p,c in domain['cells'].items()})
        # At the original rates the extra count factor is exactly one.
        for i,w in enumerate(weights(entry,bank,view,points,co,cs)):
            old = rates['banks'][key]['nominal' if i else 'background'][points[max(i-1,0)]]
            W.require(all(w[k]==old[k] for k in ('background_weights','mixed_weights'))
                      and math.isclose(w['no_unknown_probability'],old['no_unknown_probability']*new['no_unknown'],
                                       rel_tol=1e-14),'Preserve nominal weights and missing-current probabilities.')
        banks[key] = entry
    W.require(not arrivals and sum(len(v['new_families']) for v in banks.values())==len(family['schedules']),
              'Use the complete training set exactly once.')
    limits = transfer.intersection([v['cs_Bq_support'] for v in banks.values()])
    return dict(kind=KIND,producer=cfg['producer'],declaration=declaration,common=cfg['common'],paired=cfg['paired'],
                transfer=cfg['transfer'],cs_Bq=cs,co_Bq=co,banks=banks,points=points,cs_Bq_support=limits)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep the sealed training law.')
    result = build(bind(path))
    save(target,result)
    print(section(result,result['cs_Bq']))
