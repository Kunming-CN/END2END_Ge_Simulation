"""Portable sufficient counts for the common three-view activity solver."""
from __future__ import annotations

import argparse
from pathlib import Path

import gegi_cs_activity_fit as fit
import gegi_observation_control as control
import gegi_spatial_mixed_response as mixed
from gegi_spatial_inputs import W, bind, read


def versions():
    return {m.__name__:W.sha(m.__file__) for m in (fit,fit.transfer,fit.activity.joint.times,mixed)}


def build():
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
    def curve(uid):
        if uid not in ids:
            entries = model['updated'].get(uid,timeline['records'][uid])['entries']
            curves = [[] for _ in template['labels']]
            for tick,_,category in entries:
                curves[category].append(tick+1)
            W.require(all(c==sorted(c) for c in curves),'Keep the original trigger order.')
            ids[uid] = len(steps)
            steps.append(curves)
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
    return dict(data,content_sha256=W.digest(data))


def infer(files,path):
    model = read(files['cs_activity'])
    W.require(model.pop('content_sha256')==W.digest(model) and model['kind']==control.PORTABLE_KIND
              and model['software']==versions(),'Install the matching three-view activity model.')
    data = mixed.clean(W.read(path),model['template'],segments=model['segments'])
    W.require(data.get('fit_activities'),'The compact calibration fits unknown activities only.')
    views = mixed.settled_views(data)
    paired = model['paired']
    result = fit.solve_views(model,None,model['index'],paired,model['clock'],views)
    return mixed.fit_report(dict(files,cs_common=dict(sha256=model['sources']['cs_common'])),
                            path,views,data,paired,result)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Build the separate model under .local.')
    control.preserve(args.output,build())
