"""Align continuous three-view calibration to a measured open input clock."""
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

KIND = 'gegi_stream_prefix_v1'


def expected(bank,exposure,end,rate):
    """Integrate each Co mark's original probability up to its last possible birth."""
    if 'weights' not in bank:
        law = clocks.schedule(bank,exposure,end,rate,0.)
        return {k:law[k] for k in ('known','unavailable')}
    means = [(m['mass']*rate*min(exposure,max(0.,end-m['delay_ns']))*1e-9,m['qualified'])
             for m in bank['marks']]
    return dict(known=math.fsum(v for v,q in means if q),unavailable=math.fsum(v for v,q in means if not q))


def calibrate(cal,clock,j,horizon,folder):
    """Use exactly the same schedules and noise, stopping before the unprocessed sample."""
    pose = cal['poses'][j]
    end = horizon['watermark_ns']
    exposure = clock['exposure_ns']
    W.require(horizon['open'] and 0<end<=clock['live_ns'] and
              horizon['frames']==math.ceil(end/clocks.stream.legacy.SAMPLE_PERIOD_NS),
              'Use the measured right-open horizon without finalization.')
    law = read(clock['declaration'])
    donors = [clock['ba'][k] for k in pose['background']['donors']]
    bank = dict(n=sum(d['n'] for d in donors),marks=[m for d in donors for m in d['marks']])
    ba = clocks.schedule(bank,exposure,end,law['ba_initial_per_s'],law['lambda_per_ns'])
    pose['background'].update(known=ba['known'],unavailable=ba['unavailable'])
    matrix = read(clock['matrix'])
    for point,endpoint in pose['endpoint'].items():
        bank = clock['co'][matrix['roster'][point][j]]
        previous = expected(bank,exposure,clock['live_ns'],law['co_Bq'])
        W.require(all(math.isclose(endpoint[k],v,rel_tol=1e-12) for k,v in previous.items()),
                  'The original full-clock response and parent weights must agree.')
        endpoint.update(expected(bank,exposure,end,law['co_Bq']))

    design,refs = [],[]
    support = {s:[] for s in pose['signs']}
    folder.mkdir(parents=True,exist_ok=True)
    with ExitStack() as stack:
        library = reference.Library(stack,clock)
        for row in pose['rows']:
            schedule,full = read(row['schedule']),read(row['record'])
            view,point = clock['views'][row['view']],row['point']
            W.require(row['pose']==view['pose']==j and not view['observation']['open']
                      and view['cobalt'][point]['bank']==matrix['roster'][point][j]
                      and full['schedule']==row['schedule'] and full['point'] in (point,None)
                      and schedule['view']==row['view'] and schedule['replicate']==row['replicate'],
                      'Keep the calibrated view, paired schedule and source column.')
            original = full['added'] if 'added' in full else schedule['cobalt'][point]
            W.require(row['co']==len(original) and row['ba']==len(schedule['background']),
                      'Include every original weighted or direct signal.')
            co = [m for m in original if m['onset_ns']<end]
            bg = [m for m in schedule['background'] if m['onset_ns']<end]
            # Identical schedules before the watermark share the same background trace.
            identity = dict(schedule=row['schedule'],horizon=horizon,point=point if co else None)
            path = folder/(W.digest(identity)+'.json')
            if not path.exists():
                trace = reference.acquire(bg+co,library,horizon,schedule['noise_seed'])
                save(path,dict(identity=identity,**trace))
            trace = W.read(path)
            cards = trace['cards']
            W.require(trace['identity']==identity and trace['readout']['status']=='open'
                      and trace['readout']['sample_frames_processed']==horizon['frames']
                      and cards==full['cards'][:len(cards)],
                      'Committed cards must match the beginning of the original stream.')
            refs.append(bind(path))
            row.update(co=len(co),ba=len(bg),marks=fit.calibration.marks(cards))
            sign = pose['endpoint'][point]['side']
            design.append([1,len(bg),*[len(co) if s==sign else 0 for s in pose['signs']]])
            support[sign].append([len(co),len(bg)])
    x = np.asarray(design,float)
    identified = np.linalg.matrix_rank(x)==x.shape[1]
    if identified:
        pose.update(design=design,inverse=np.linalg.pinv(x).tolist(),support=support)
    return dict(horizon=horizon,records=refs,design=design,identified=bool(identified),
                endpoint=pose['endpoint'],background=pose['background'],
                cards=sum(len(r['marks']) for r in pose['rows']))


def run(declaration,folder):
    cfg = read(declaration)
    for item in cfg['inputs']:
        bound(item)
    full = read(cfg['full'])
    cal = read(cfg['calibration'])
    recorded = read(cfg['recording'])
    clock = read(cal['clock'])
    W.require(cfg['kind']==KIND+'_declaration' and full['status']=='open_observation' and not full['best']
              and full['recording']==cfg['recording'] and full['calibration']==cfg['calibration']
              and cal['producer']==bind(Path(fit.calibration.__file__)) and full['producer']==bind(Path(fit.__file__))
              and recorded['live_time_ns']==cal['live_ns']==clock['live_ns'],
              'Keep the full-window failure and the same frozen calibration.')
    schedule = read(recorded['schedule'])
    protocol = read(schedule['declaration'])
    items = read(read(protocol['transport'])['co_schedule'])['exposures']
    views,opened = [],{}
    for j,item in enumerate(items):
        key = item['id']
        piece = read(recorded['recordings'][key]['record'])
        row = piece['recording']
        W.require(piece['schedule']==recorded['schedule'] and piece['native']==recorded['native']
                  and piece['view']==key and row['readout']['producer_sha256']==clocks.stream.PRODUCER_SHA256
                  and row['committed']==len(row['cards'])==row['readout']['accepted_trigger_count']
                  and full['views'][j]=={k:row[k] for k in ('missing','count','committed')},
                  'Retain the original counts, cards, native inputs and failure times.')
        if row['missing']:
            state = row['checkpoint']
            end = min(m['onset_ns'] for m in row['missing'])
            W.require(row['count'] is None and not state['finalized'] and state['input_watermark_ns']==end
                      and state['next_sample_index']==row['readout']['sample_frames_processed'],
                      'The first unresolved onset fixes the sample horizon.')
            opened[str(j)] = dict(open=True,watermark_ns=end,frames=state['next_sample_index'])
        else:
            W.require(row['count']==row['committed'] and row['status']=='completed','Keep all closed views.')
        views.append(dict(cards=row['cards'],count=row['committed'],committed=row['committed'],missing=row['missing']))
    W.require(opened and opened==cfg['horizons'],'Use every measured open horizon exactly once.')
    prefixes = {j:calibrate(cal,clock,int(j),h,folder/('view-'+j)) for j,h in opened.items()}
    if all(r['identified'] for r in prefixes.values()):
        estimate = fit.estimate(cal,read(cal['response']),views)
    else:
        estimate = dict(status='unidentified_prefix',best=[])
    estimate['views'] = full['views']
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,
         status='conditional_open_prefix',prefixes=prefixes,estimate=estimate,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('declaration','output'):
        parser.add_argument('--'+key,type=Path,required=True)
    args = parser.parse_args()
    folder = args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep continuous records local.')
    run(bind(args.declaration),folder)
