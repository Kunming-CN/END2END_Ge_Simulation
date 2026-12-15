"""Anonymous continuous cone-pattern observations for the three-view Control workflow."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import gegi_observed_stream_range as stream
from gegi_observation_control import W,asset,preserve

KIND = 'gegi_spatial_stream_prediction_v1'
LABELS = ('neither','left','right','both','other')


def template(files):
    params = W.read(asset(W.ROOT,files['prediction']))
    cal = W.read(asset(W.ROOT,files['calibration']))
    W.require(params['kind']==KIND and params['producer']==stream.bind(W.ROOT/'tools/gegi_spatial_stream_prediction.py')
              and params['calibration']==files['calibration'] and params['geometry']==cal['response']
              and params['labels']==list(LABELS),'Match the continuous angular model and geometry.')
    base = stream.template(cal['prepared'])
    base.update(kind=KIND+'_input',prediction_sha256=files['prediction']['sha256'],labels=list(LABELS))
    return base


def clean(raw,expected):
    """Keep a measured label per accepted trigger, including all other marks."""
    W.require(isinstance(raw,dict) and isinstance(raw.get('views'),dict) and set(raw['views'])==set(stream.NAMES)
              and all(raw.get(k)==v for k,v in expected.items() if k!='views'),
              'Use the matching calibrated angles, detector poses and clocks.')
    views = {}
    for name in stream.NAMES:
        view = raw['views'][name]
        W.require(isinstance(view,dict) and view.get('status') in ('completed','open')
                  and isinstance(view.get('missing'),list) and isinstance(view.get('cards'),list),
                  'Provide the clock status, missing onset times and accepted cards for every pose.')
        missing = view['missing']
        live = expected['live_time_ns']
        W.require(bool(missing)==(view['status']=='open')
                  and all(type(t) in (int,float) and 0<=t<live for t in missing),
                  'Keep missing inputs in ns and leave incomplete views open.')
        stop = min(missing,default=live)
        cards = []
        previous,time = 0,-1
        for card in view['cards']:
            W.require(isinstance(card,dict) and type(card.get('id')) is int and card['id']>previous
                      and type(card.get('trigger_time_ns')) in (float,int) and time<card['trigger_time_ns']<stop
                      and card['trigger_time_ns']>=0 and card.get('pattern') in LABELS,
                      'Use increasing trigger IDs and times before the input limit, with one measured pattern per card.')
            previous,time = card['id'],card['trigger_time_ns']
            cards.append(dict(id=previous,trigger_time_ns=time,pattern=card['pattern']))
        views[name] = dict(status=view['status'],missing=missing,cards=cards)
    return dict(expected,views=views)


def export(files,source,*,include_intersections=False):
    """Use only measured window fits and the two declared segments. Do not score the source here."""
    expected = template(files)
    model = stream.read(files['prediction'])
    segments = stream.read(model['segments'])['segments']
    data = stream.read(source)
    cfg = stream.read(data['declaration'])
    raw = stream.read(cfg['samples'])
    W.require(data['settings']==model['settings'] and cfg['center']==model['center'],
              'Use the original position calibration and angular settings.')
    return measured_cards(expected,segments,data,raw,include_intersections=include_intersections)


def measured_cards(expected,segments,data,raw,*,include_intersections):
    """Keep every accepted trigger aligned with its measured position alternatives."""
    import gegi_spatial_stream_angles as angles
    import gegi_spatial_samples as samples
    samples.check_geometry(raw,expected)
    W.require(data['kind']==angles.positions.KIND and data['producer']==stream.bind(Path(angles.positions.__file__))
              and raw['live_time_ns']==expected['live_time_ns'] and raw['exposure_ns']==expected['exposure_ns'],
              'Use the matching anonymous position result and electronics exposure.')
    views = {}
    for i,name in enumerate(stream.NAMES):
        view = data['views'][name]
        measured = raw['views'][name]
        cards = []
        for event,row in zip(measured['events'],view['rows'],strict=True):
            W.require(event['id']==row['id'] and event['window_span']==row['window_span'],
                      'Keep the original measured trigger order.')
            if event['rejection'] is None:
                label,hits = angles.pattern(row,data['settings']['incident_energies_keV'],segments[i])
                cards.append(dict(id=row['id'],trigger_time_ns=event['trigger_time_ns'],pattern=label))
                if include_intersections:
                    cards[-1]['intersections'] = hits
        W.require(len(cards)==measured['committed']==view['committed'] and view['status']==measured['status']
                  and view['input_watermark_ns']==measured['input_watermark_ns'],'Keep every accepted trigger.')
        missing = [view['input_watermark_ns']] if view['status']=='open' else []
        views[name] = dict(status=view['status'],cards=cards,missing=missing)
    result = clean(dict(expected,views=views),expected)
    if include_intersections:
        for name,view in views.items():
            for card,raw_card in zip(result['views'][name]['cards'],view['cards'],strict=True):
                card['intersections'] = raw_card['intersections']
    return result


def infer(files,path):
    import numpy as np
    import gegi_stream_prediction_region as region
    data = clean(W.read(path),template(files))
    model = stream.read(files['prediction'])
    cal = stream.read(files['calibration'])
    views,centers,details,complete = [],[],[],[]
    for i,name in enumerate(stream.NAMES):
        view = data['views'][name]
        params = model['poses'][i]
        counts = Counter(card['pattern'] for card in view['cards'])
        values = [counts[k] for k in LABELS]
        total = len(view['cards'])
        missing = [dict(onset_ns=t) for t in view['missing']]
        views.append(dict(committed=total,count=None if missing else total,missing=missing,patterns=values))
        if missing:
            centers.append(None)
            details.append(None)
            continue
        complete.append(i)
        center = np.asarray(values)@params['basis']-params['offset']
        centers.append(center)
        details.append(dict(projected=center.tolist(),**{k:params[k] for k in
                            ('coordinates','observation_sd','calibration_sd','scale','outside','schedules')}))
    report = dict(kind=KIND+'_control',producer=stream.bind(Path(__file__)),observation_sha256=W.sha(path),
                  **files,views=views,labels=list(LABELS),rank=model['rank'],blocks=len(model['scores']),
                  threshold=model['threshold'],reference_level=model['confidence'],scope=model['scope'])
    if not complete:
        return dict(report,status='open_observation')
    geometry = stream.read(model['geometry'])
    bounds = region.invert(cal,model,geometry,centers)
    profiles = {k:[dict(distance_mm=n['distance_mm']) for n in v['nodes']] for k,v in geometry['profiles'].items()}
    if len(complete)<3:
        return dict(report,status='open_observation',completion_envelope=dict(bounds,complete_views=complete,
                    profiles=profiles,projections=details))
    return dict(report,profiles=profiles,projections=details,**bounds)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prediction',type=Path,required=True)
    parser.add_argument('--positions',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    target = args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local') and not target.exists(),'Use a fresh local observation path.')
    link = stream.bind(args.prediction.resolve())
    preserve(target,export(dict(prediction=link,calibration=stream.read(link)['calibration']),
                           stream.bind(args.positions.resolve())))
