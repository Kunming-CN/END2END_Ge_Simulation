"""Local Co and equilibrium Cs fits on the common continuous training readout."""
from __future__ import annotations

from bisect import bisect_right
import math
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

import gegi_cs_activity_transfer as activity
from gegi_spatial_inputs import W,bind,read

KIND = 'gegi_cs_activity_fit_v1'
TOL = 1e-6
transfer = activity.transfer


def inputs(model,index,paired,clock,library,views,column):
    """One shared activity pair across views. Keep all training banks for each pose."""
    blocks = []
    limits = []
    point = paired['points'][column-1] if column else None
    for key,bank in paired['banks'].items():
        pose = bank['pose']
        observed = views[pose]
        stop = math.ceil(observed['stop_ns']/index['sample_period_ns'])
        def counts(uid):
            if 'steps' in index:
                return [bisect_right(curve,stop) for curve in index['steps'][uid]]
            trace = model['updated'].get(uid,index['records'][uid])
            return activity.joint.times.counts(trace['entries'],stop)
        ids = index['banks'][key]
        base = np.asarray([counts(r['background']) for r in ids])
        support = library['banks'][key]
        pool = support['pooled']
        arrivals = np.asarray([r['ba']+n for r,n in zip(bank['rows'],support['new_families'],strict=True)])
        entry = dict(key=key,pose=pose,observed=np.asarray(observed['patterns']),base=base,arrivals=arrivals,
                     background=pool['known'],missing=pool['unavailable'])
        if column:
            cell = support['cells'][point]
            rate = cell['co_known']
            co = np.asarray([r['co'][column-1] for r in bank['rows']])
            positive = co>0
            endpoints = [co[positive].min(),co.max()]
            limits.append([transfer.inverse_mean(float(x))/rate for x in endpoints])
            mixed = np.asarray([counts(r['mixed'][column-1]) for r in ids])
            entry.update(co=co[positive],cs=arrivals[positive],mixed=mixed[positive],rate=rate,
                         co_missing=clock['views'][key]['cobalt'][point]['unavailable'],hull=np.asarray(cell['hull']))
        blocks.append(entry)
    bounds = [tuple(x/library['cs_Bq'] for x in library['cs_Bq_support'])]
    if column:
        bounds.append(transfer.intersection(limits))
    return blocks,bounds


def predict(blocks,ratios):
    cs = ratios[0]
    predictions,slacks = [],[]
    for b in blocks:
        weights = transfer.normalize(transfer.weights(b['arrivals'],cs))
        value = weights@b['base']
        if len(ratios)==2:
            co = ratios[1]
            mu = co*b['rate']
            pos = transfer.normalize(transfer.weights(b['cs'],cs)+transfer.weights(b['co'],co))
            value = math.exp(-mu)*value-math.expm1(-mu)*(pos@b['mixed'])
            slacks.extend(-b['hull']@np.array([transfer.positive_mean(mu),cs*b['background'],1.]))
        predictions.append(value)
    return np.asarray(predictions),np.asarray(slacks)


def solve(blocks,bounds,point,library):
    """Use an epigraph so every absolute residual enters the same smooth constrained problem."""
    measured = np.array([b['observed'] for b in blocks])
    initial = np.ones(len(bounds))
    if any(not b or not 0<b[0]<=1<=b[1] for b in bounds):
        return dict(point=point,status='no_reference_support')
    start,limits = predict(blocks,initial)
    if np.any(limits<0):
        return dict(point=point,status='no_reference_support')
    initial_error = float(np.max(np.abs(start-measured)))
    def constraints(x):
        means,slack = predict(blocks,x[:-1])
        diff = (means-measured).ravel()
        return np.concatenate((slack,x[-1]-diff,x[-1]+diff))
    result = minimize(lambda x:x[-1],np.r_[initial,initial_error],method='SLSQP',
                      bounds=[*bounds,(0.,None)],constraints={'type':'ineq','fun':constraints})
    report = dict(point=point,initial_maximum=initial_error,iterations=int(result.nit),
                  solver_status=int(result.status),message=str(result.message))
    if not np.all(np.isfinite(result.x)):
        return dict(report,status='solver_failed')
    ratios = result.x[:-1]
    means,slack = predict(blocks,ratios)
    maximum = float(np.max(np.abs(means-measured)))
    gaps = [min(x-lo,hi-x) for x,(lo,hi) in zip(ratios,bounds,strict=True)]
    margin = float(min([*gaps,*slack]))
    report.update(support_margin=margin,epigraph_gap=float(result.x[-1])-maximum,
                  attempted_cs_Bq=float(ratios[0])*library['cs_Bq'],
                  attempted_co_Bq=float(ratios[1])*library['co_Bq'] if point else 0.)
    if not result.success or margin < -TOL or abs(report['epigraph_gap'])>TOL or maximum>initial_error+TOL:
        return dict(report,status='solver_failed')
    rows = []
    for b,mean in zip(blocks,means,strict=True):
        missing = ratios[0]*b['missing']+(ratios[1]*b['co_missing'] if point else 0.)
        rows.append(dict(key=b['key'],pose=b['pose'],mean=mean.tolist(),no_unknown=math.exp(-missing),
                         residual=(b['observed']-mean).tolist()))
    co,cs = report.pop('attempted_co_Bq'),report.pop('attempted_cs_Bq')
    return dict(report,status='boundary' if margin<=TOL else 'interior',maximum=maximum,banks=rows,
                co_Bq=co,cs_Bq=cs)


def training(files):
    library = read(files['cs_activity'])
    model = read(files['cs_common'])
    W.require(library['producer']==bind(Path(activity.__file__)) and library['kind']==activity.KIND
              and model['producer']==bind(Path(activity.joint.__file__)) and model['timeline']==files['timeline']
              and model['delays']==files['cs_delays'] and library['paired']==files['paired']
              and library['common']==files['cs_common'] and library['transfer']==files['transfer'],
              'Use the original common timelines and paired training response.')
    return library,model


def fit(files,index,paired,clock,views):
    library,model = training(files)
    return solve_views(library,model,index,paired,clock,views)


def solve_views(library,model,index,paired,clock,views):
    missing = [j for j,v in enumerate(views) if v['stop_ns']<=0]
    report = dict(kind=KIND,producer=bind(Path(__file__)),missing_views=missing,solutions=[],
                  initial_co_Bq=library['co_Bq'],initial_cs_Bq=library['cs_Bq'],numerical_tolerance=TOL)
    if missing:
        return dict(report,status='no_settled_support')
    for j,point in enumerate([None,*paired['points']]):
        blocks,bounds = inputs(model,index,paired,clock,library,views,j)
        report['solutions'].append(solve(blocks,bounds,point,library))
    found = sum('maximum' in row for row in report['solutions'])
    return dict(report,status='local_fits' if found==len(report['solutions']) else 'partial' if found else 'unavailable')
