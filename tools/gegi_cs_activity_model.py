"""Portable sufficient counts for the common three-view activity solver."""
from __future__ import annotations

import argparse
from bisect import bisect_right
import math
from pathlib import Path

import numpy as np

import gegi_cs_activity_fit as fit
import gegi_cs_inventory_clock as inventory
import gegi_observation_control as control
import gegi_spatial_mixed_response as mixed
from gegi_spatial_inputs import W, bind, read


def versions():
    return {m.__name__:W.sha(m.__file__) for m in (fit,fit.transfer,fit.activity.joint.times,mixed)}


def build(with_predictions=False):
    profile = W.read(W.ROOT/control.PROFILES['mixed'])
    files = control.observation_files(W.ROOT,'mixed',profile,dict(fit_activities=True))
    actual,template = mixed.linked(files['timeline'])
    library,model = fit.training(files)
    timeline = read(files['timeline'])
    paired = read(files['paired'])
    clock = read(paired['clock'])
    W.require(actual==profile['files'] and template==profile['template']
              and timeline['producer']==bind(Path(fit.activity.joint.times.__file__))
              and read(files['transfer'])['producer']==bind(Path(fit.transfer.__file__))
              and paired['points']==library['points'],'Use the linked training inputs.')

    # A trigger at tick k first contributes when the exclusive stop is k+1.
    # Keep the same row references when multiple hypotheses share a curve.
    ids,steps = {},[]
    def cumulative(record):
        curves = [[] for _ in template['labels']]
        for tick,_,category in record['entries']:
            curves[category].append(tick+1)
        W.require(all(c==sorted(c) for c in curves),'Keep the original trigger order.')
        return curves

    def curve(uid):
        if uid not in ids:
            ids[uid] = len(steps)
            steps.append(cumulative(model['updated'].get(uid,timeline['records'][uid])))
        return ids[uid]

    banks,columns,views = {},{},{}
    for key,bank in paired['banks'].items():
        banks[key] = [dict(background=curve(row['background']),mixed=list(map(curve,row['mixed'])))
                      for row in timeline['banks'][key]]
        columns[key] = dict(pose=bank['pose'],rows=[dict(ba=r['ba'],co=r['co']) for r in bank['rows']])
        law = clock['views'][key]['cobalt']
        views[key] = dict(cobalt={p:dict(unavailable=law[p]['unavailable']) for p in paired['points']})
    W.require(set(ids)==set(timeline['records']) and set(model['updated'])<=set(ids),
              'Preserve all paired training clocks and their common-readout changes.')
    prediction = read(files['prediction'])
    data = dict(kind=control.PORTABLE_KIND,software=versions(),template=template,
                sources={k:files[k]['sha256'] for k in (*actual,'cs_common','cs_activity','cs_delays')},
                segments=read(prediction['segments'])['segments'],
                index=dict(banks=banks,steps=steps,sample_period_ns=timeline['sample_period_ns']),
                paired=dict(banks=columns,points=paired['points'],positions_mm=paired['positions_mm']),
                clock=dict(views=views),**{k:library[k] for k in ('co_Bq','cs_Bq','cs_Bq_support','banks')})
    if with_predictions:
        nuclear = mixed.equilibrium_budget(clock,template,model['cs_Bq'])
        data['forward'] = dict(counts=model['counts'],feed=nuclear['feed'],lifetime_ns=nuclear['lifetime_ns'],
                               parameters_sha256=nuclear['parameters_sha256'],
                               software={m.__name__:W.sha(m.__file__) for m in (inventory,fit.activity)},
                               initial={str(ids[k]):cumulative(timeline['records'][k]) for k in model['updated']})
    return dict(data,content_sha256=W.digest(data))


def prediction(model,data,views):
    """Apply the same conditional weights to common and initial-inventory counts."""
    info = model['forward']
    W.require(all(info['software'][m.__name__]==W.sha(m.__file__) for m in (inventory,fit.activity)),
              'Use the matching equilibrium clock and activity transfer.')
    cs,co = data['cs_equilibrium_Bq'],data['co_Bq']
    budget = inventory.decay_budget(cs,info['feed'],info['lifetime_ns'],data['exposure_ns'],data['live_time_ns'])
    budget.update(parameters_sha256=info['parameters_sha256'],producer=bind(Path(inventory.__file__)))
    index,paired = model['index'],model['paired']
    points = paired['points']
    banks = []
    for key,bank in paired['banks'].items():
        pose = bank['pose']
        stop = math.ceil(views[pose]['stop_ns']/index['sample_period_ns'])
        if not stop:
            continue
        def counts(uid,initial):
            curves = index['steps'][uid]
            if initial:
                curves = info['initial'].get(str(uid),curves)
            return [bisect_right(c,stop) for c in curves]
        def totals(initial):
            return np.array([[counts(i,initial) for i in [r['background'],*r['mixed']]]
                             for r in index['banks'][key]])
        values = totals(False)
        diff = values-totals(True)
        rows = [dict(r,background=x[0],changes=x[1:]-x[0]) for r,x in zip(bank['rows'],values,strict=True)]
        support = model['banks'][key]
        law = model['clock']['views'][key]['cobalt']
        cobalt = {p:dict(law[p],known=support['cells'][p]['co_known'],rate_per_s=model['co_Bq']) for p in points}
        weights = fit.activity.weights(support,dict(rows=rows),dict(cobalt=cobalt),points,co,cs)
        predictions = []
        for j,w in enumerate(weights):
            row = dict(point=points[j-1] if j else None,status=w['status'],mean=None,delta=None,record_sd=None,
                       background_effective_schedules=w.get('background_effective_schedules'),
                       positive_effective_schedules=w.get('positive_effective_schedules'),
                       no_unknown=w['no_unknown_probability'])
            if w['supported'] and w['mean'] is not None:
                stat,_ = mixed.moments(values[:,0],values[:,j],w)
                delta = np.asarray(w['background_weights'])@diff[:,0]+np.asarray(w['mixed_weights'])@diff[:,j]
                row.update(mean=stat['mean'],record_sd=stat['record_sd'],delta=delta.tolist())
            predictions.append(row)
        banks.append(dict(key=key,pose=pose,predictions=predictions))
    banks.sort(key=lambda bank:bank['pose'])
    nominal = cs==model['cs_Bq'] and co in (0,model['co_Bq'])
    support = fit.activity.section(dict(model,points=points),cs)
    return budget,dict(cs_Bq=cs,co_Bq=co,counts=info['counts'],banks=banks,support=support,
                       status='reference_rates' if nominal else 'transferred_rates')


def infer(files,path):
    model = read(files['cs_activity'])
    W.require(model.pop('content_sha256')==W.digest(model) and model['kind']==control.PORTABLE_KIND
              and model['software']==versions(),'Install the matching three-view activity model.')
    data = mixed.clean(W.read(path),model['template'],segments=model['segments'])
    views = mixed.settled_views(data)
    paired = model['paired']
    if not data.get('fit_activities'):
        W.require('forward' in model and 'cs_equilibrium_Bq' in data,'Use the common equilibrium calibration.')
        budget,response = prediction(model,data,views)
        return dict(kind=mixed.KIND,observation_sha256=W.sha(path),producer=bind(Path(__file__)),**files,
                    views=views,labels=data['labels'],positions_mm=paired['positions_mm'],co_Bq=data['co_Bq'],
                    ba_initial_per_s=budget['initial_rate_per_s'],cs_clock=budget,cs_readout=response,
                    scope='Conditional common-readout predictions at supplied rates. No decision threshold.')
    result = fit.solve_views(model,None,model['index'],paired,model['clock'],views)
    return mixed.fit_report(dict(files,cs_common=dict(sha256=model['sources']['cs_common'])),
                            path,views,data,paired,result)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--with-predictions',action='store_true')
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Build the separate model under .local.')
    control.preserve(args.output,build(args.with_predictions))
