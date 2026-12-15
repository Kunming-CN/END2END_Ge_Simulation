"""Conditional continuous response at fixed positions under a change of Co and initial Ba activity."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
from scipy.optimize import brentq
from scipy.spatial import ConvexHull

import gegi_spatial_paired_response as paired
from gegi_continuous_source_clock import W,bind,bound,read,save

KIND = 'gegi_spatial_rate_transfer_v1'


def positive_mean(mu):
    """Conditional mean given at least one qualified Co arrival, including the small-rate limit."""
    return mu/(-math.expm1(-mu)) if mu else 1.


def inverse_mean(x):
    return brentq(lambda mu:positive_mean(mu)-x,0.,x) if x>1 else 0.


def section(equations,background):
    """Exact horizontal slice of the training hull in conditional arrival counts."""
    lo,hi = 1.,math.inf
    for a,b,c in equations:
        d = -(b*background+c)
        if a>0:
            hi = min(hi,d/a)
        elif a<0:
            lo = max(lo,d/a)
        elif d<0:
            return None
    if lo>hi or hi<=1:
        return None
    return [inverse_mean(lo),inverse_mean(hi)]


def domain(bank,view,points):
    """Keep bank-specific support rather than pooling counts across donor populations."""
    rows = bank['rows']
    ba = np.array([r['ba'] for r in rows])
    law = view['background']
    bounds = [float(ba.min()),float(ba.max())]
    cells = {}
    for j,point in enumerate(points):
        co = np.array([r['co'][j] for r in rows])
        positive = np.column_stack([co[co>0],ba[co>0]])
        W.require(len(positive)>2 and np.linalg.matrix_rank(positive-positive[0])==2,
                  'A two-dimensional positive-arrival training hull is unavailable.')
        edges = ConvexHull(positive).equations
        mu = section(edges,law['known'])
        co_law = view['cobalt'][point]
        rates = [x*co_law['rate_per_s']/co_law['known'] for x in mu] if mu else None
        cells[point] = dict(hull=edges.tolist(),positive_schedules=len(positive),
                            positive_co_Bq_at_reference_ba=rates)
    return dict(ba_counts=bounds,ba_initial_per_s=[x*law['rate_per_s']/law['known'] for x in bounds],cells=cells)


def weights(counts,ratio):
    """Conditional self-normalization removes the common exponential and truncation constants."""
    if not ratio:
        return np.where(counts==0,0.,-np.inf)
    return counts*math.log(ratio)


def normalize(logs):
    if not np.any(np.isfinite(logs)):
        return None
    w = np.exp(logs-np.max(logs))
    return w/w.sum()


def estimate(bank,view,points,support,co_Bq,ba_initial_per_s):
    """One finite weighted law over whole records, conditional on no missing arrivals."""
    W.require(all(math.isfinite(x) and x>=0 for x in (co_Bq,ba_initial_per_s)),'Specify two nonnegative rates.')
    blank,_,mixed = paired.vectors(bank['rows'])
    ba = np.asarray([r['ba'] for r in bank['rows']])
    co = np.asarray([r['co'] for r in bank['rows']])
    background = view['background']
    beta = ba_initial_per_s/background['rate_per_s']
    mb = beta*background['known']
    logs = weights(ba,beta)
    wb = normalize(logs)
    inside = support['ba_counts'][0]<=mb<=support['ba_counts'][1]
    results = {}
    for j,point in enumerate(points):
        cobalt = view['cobalt'][point]
        scale = co_Bq/cobalt['rate_per_s']
        mc = scale*cobalt['known']
        p0 = math.exp(-mc)
        p1 = -math.expm1(-mc)
        cell = support['cells'][point]
        edges = np.asarray(cell['hull'])
        supported = inside and (not mc or np.all(edges@[positive_mean(mc),mb,1.]<=0))
        missing = scale*cobalt['unavailable']+beta*background['unavailable']
        result = dict(supported=bool(supported),no_unknown_probability=math.exp(-missing),
                      unknown_probability=-math.expm1(-missing),no_co_probability=p0,
                      qualified_means=[mc,mb],mean=None)
        if wb is None:
            results[point] = dict(result,status='no_background_support')
            continue
        wc = np.zeros(len(ba))
        if mc:
            positive = np.where(co[:,j]>0,logs+weights(co[:,j],scale),-np.inf)
            wc = normalize(positive)
            if wc is None:
                results[point] = dict(result,status='no_positive_support')
                continue
        # The whole paired observation is the unit of uncertainty. Positive
        # histories include the original background and any displaced triggers.
        mean = p0*(wb@blank)+p1*(wc@mixed[:,j])
        result.update(status='interpolated' if supported else 'extrapolated',mean=mean.tolist(),
                      background_weights=(p0*wb).tolist(),mixed_weights=(p1*wc).tolist(),
                      background_effective_schedules=float(1./(wb@wb)),
                      positive_effective_schedules=float(1./(wc@wc)) if mc else None)
        results[point] = result
    return results


def intersection(intervals):
    if any(v is None for v in intervals):
        return None
    lo,hi = max(v[0] for v in intervals),min(v[1] for v in intervals)
    return [lo,hi] if lo<=hi else None


def build(declaration):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    study = read(cfg['paired'])
    clock = read(study['clock'])
    W.require(cfg['kind']==KIND+'_declaration' and study['kind']==paired.KIND
              and study['producer']==bind(Path(paired.__file__)),'Use the original paired training inputs.')
    c,b = study['rates_per_s']
    points = study['points']
    banks = {}
    for key,bank in study['banks'].items():
        view = clock['views'][key]
        support = domain(bank,view,points)
        nominal = estimate(bank,view,points,support,c,b)
        blank = estimate(bank,view,points,support,0.,b)
        for j,point in enumerate(points):
            pred = nominal[point]
            zero = blank[point]
            response,_,mixed = paired.vectors(bank['rows'])
            co = np.array([r['co'][j] for r in bank['rows']])
            p0 = pred['no_co_probability']
            check = p0*response.mean(axis=0)+(1.-p0)*mixed[co>0,j].mean(axis=0)
            W.require(np.allclose(check,pred['mean']) and np.allclose(zero['mean'],response.mean(axis=0))
                      and not any(zero['mixed_weights']) and math.isclose(sum(pred['mixed_weights'])+
                      sum(pred['background_weights']),1.) and math.isclose(pred['no_unknown_probability'],
                      view['background']['no_missing']*view['cobalt'][point]['no_missing']),
                      'Reconstruct both conditional strata, probability masses and the zero-Co limit.')
        banks[key] = dict(support=support,nominal=nominal,background=blank)
    common = {p:intersection([bank['support']['cells'][p]['positive_co_Bq_at_reference_ba']
                              for bank in banks.values()]) for p in points}
    ba = intersection([bank['support']['ba_initial_per_s'] for bank in banks.values()])
    return dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,points=points,labels=study['labels'],
                rates_per_s=study['rates_per_s'],banks=banks,common_positive_co_Bq_at_reference_ba=common,
                common_blank_ba_initial_per_s=ba,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Keep the transfer calculation local.')
    save(dest,build(bind(path)))
