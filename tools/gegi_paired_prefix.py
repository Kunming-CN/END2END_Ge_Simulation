"""Compare committed trigger cards at the same unfinalized input horizon."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import math
from pathlib import Path

import numpy as np

import gegi_continuous_pose_reference as reference
import gegi_continuous_source_clock as clocks
import gegi_stream_mark_range as fit
from gegi_paired_interior import W, bind, bound, read, save

KIND = 'gegi_paired_prefix_v1'


def observation(case, cal_ref, horizon):
    full = read(case['continuous_fit'])
    recording = read(full['recording'])
    schedule = read(recording['schedule'])
    cfg = read(read(read(schedule['declaration'])['transport'])['declaration'])
    W.require(full['status']=='open_observation' and full['calibration']==cal_ref
              and not full['best'], 'Keep the original unavailable full-window result.')
    views = []
    for j,view in enumerate(cfg['views']):
        key = view['id']
        part = read(recording['recordings'][key]['record'])
        r = part['recording']
        W.require(part['view']==key and part['schedule']==recording['schedule']
                  and r['committed']==len(r['cards'])==r['readout']['accepted_trigger_count']
                  and r['readout']['producer_sha256']==clocks.stream.PRODUCER_SHA256,
                  'Keep the original measured cards and electronics.')
        if j==0:
            state = r['checkpoint']
            W.require(r['count'] is None and r['status']=='open' and not state['finalized']
                      and min(m['onset_ns'] for m in r['missing'])==state['input_watermark_ns']==horizon['watermark_ns']
                      and state['next_sample_index']==r['readout']['sample_frames_processed']==horizon['frames'],
                      'Require the common first missing onset and original open state.')
        else:
            W.require(r['count']==r['committed'] and not r['missing'] and r['status']=='completed',
                      'Both displaced observations must be complete.')
        views.append(r)
    return views


def calibrate_a(cal, horizon, declaration, folder):
    """Replay the existing A schedules with advance(end), without finalization."""
    clock = read(cal['clock'])
    law = read(clock['declaration'])
    pose = cal['poses'][0]
    end = horizon['watermark_ns']
    exposure = clock['exposure_ns']
    W.require(0<end<exposure and horizon['frames']==math.ceil(end/clocks.stream.legacy.SAMPLE_PERIOD_NS),
              'Match the right-open sample clock before the missing input.')
    donors = pose['background']['donors']
    bank = dict(n=sum(clock['ba'][k]['n'] for k in donors),
                marks=[m for k in donors for m in clock['ba'][k]['marks']])
    ba = clocks.schedule(bank,exposure,end,law['ba_initial_per_s'],law['lambda_per_ns'])
    pose['background'].update(known=ba['known'],unavailable=ba['unavailable'])
    for point,endpoint in pose['endpoint'].items():
        co = clocks.schedule(clock['co'][point],exposure,end,law['co_Bq'],0.)
        endpoint.update(known=co['known'],unavailable=co['unavailable'])

    design = []
    support = {s:[] for s in pose['signs']}
    prefix_refs = []
    folder.mkdir(exist_ok=True,parents=True)
    with ExitStack() as stack:
        library = reference.Library(stack,clock)
        for row in pose['rows']:
            key,point = row['view'],row['point']
            view = clock['views'][key]
            sched = read(row['schedule'])
            complete = read(row['record'])
            W.require(view['pose']==0 and not view['observation']['open']
                      and view['cobalt'][point]['bank']==point and 'added' not in complete
                      and sched['view']==key and sched['replicate']==row['replicate']
                      and complete['schedule']==row['schedule'] and complete['point'] in (point,None),
                      'Use the original unweighted A inputs only.')
            background = [r for r in sched['background'] if r['onset_ns']<end]
            pulses = [r for r in sched['cobalt'][point] if r['onset_ns']<end]
            identity = dict(declaration=declaration,schedule=row['schedule'],point=point if pulses else None)
            tag = str(sorted(sched['cobalt']).index(point)) if pulses else 'background'
            path = folder/(row['schedule']['sha256']+'-'+tag+'.json')
            if not path.exists():
                trace = reference.acquire(background+pulses,library,horizon,sched['noise_seed'])
                save(path,dict(**identity,**trace))
            trace = W.read(path)
            cards = trace['cards']
            W.require(all(trace[k]==v for k,v in identity.items()) and trace['readout']['status']=='open'
                      and cards==complete['cards'][:len(cards)], 'Committed cards must match the original trace.')
            prefix_refs.append(bind(path))
            row.update(marks=fit.calibration.marks(cards),co=len(pulses),ba=len(background))
            sign = pose['endpoint'][point]['side']
            design.append([1,row['ba'],*[row['co'] if s==sign else 0 for s in pose['signs']]])
            support[sign].append([row['co'],row['ba']])
    x = np.asarray(design,float)
    W.require(np.linalg.matrix_rank(x)==x.shape[1], 'The prefix does not identify the input slopes.')
    pose.update(design=design,inverse=np.linalg.pinv(x).tolist(),support=support)
    return dict(records=prefix_refs,background=pose['background'],endpoint=pose['endpoint'],
                design=design,cards=sum(len(r['marks']) for r in pose['rows']))


def run(declaration, folder):
    cfg = read(declaration)
    for ref in cfg['inputs']:
        bound(ref)
    pair = read(cfg['comparison'])
    cal = read(cfg['calibration'])
    horizon = cfg['horizon']
    W.require(cfg['kind']==KIND+'_declaration' and horizon['open'] and pair['status']=='matched_source_pair'
              and cal['kind']==fit.calibration.KIND and not (folder/'COMPLETE.json').exists(),
              'Use the declared pair and its sealed calibration once.')
    samples = {side:observation(pair[side],cfg['calibration'],horizon) for side in ('left','right')}
    prefix = calibrate_a(cal,horizon,declaration,folder/'references')
    geometry = read(cal['response'])
    results = {}
    for side,views in samples.items():
        # This statistic counts emitted cards at the watermark. The eventual
        # count of the open observation stays unknown in the saved report.
        inputs = [dict(cards=v['cards'],count=len(v['cards']),committed=v['committed'],missing=v['missing'])
                  for v in views]
        report = fit.estimate(cal,geometry,inputs)
        for item,original in zip(report['views'],views,strict=True):
            item['count'] = original['count']
        truth = pair[side]['truth_mm']
        errors = [dict(position_mm=math.dist(m['source_mm'],truth),
                       radial_mm=m['distance_mm']-math.hypot(*truth),
                       co_Bq=m['co_Bq']-pair[side]['activity_Bq']) if 'source_mm' in m else None
                  for m in report['best']]
        results[side] = dict(report,errors=errors,truth_mm=truth,original=pair[side]['continuous_fit'])
        print(side,report['status'],errors,flush=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='conditional_open_prefix',producer=bind(Path(__file__)),
         declaration=declaration,comparison=cfg['comparison'],calibration=cfg['calibration'],
         horizon=horizon,prefix=prefix,results=results,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep response records local.')
    run(bind(args.declaration),args.output.resolve())
