"""Estimate a source from three independent continuous trigger records without truth labels."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import gegi_stream_mark_range as fit
from gegi_pose_range_response import W, bind, read, save

KIND = 'gegi_observed_stream_range_v1'
NAMES = ('a','b_minus','b_plus')


def template(prepared):
    data = read(prepared)
    clock = read(data['clock'])
    matrix = read(clock['matrix'])
    W.require(data['kind']==fit.calibration.KIND+'_prepared','Use the continuous response preparation.')
    return dict(kind=KIND+'_input',calibration_input_sha256=prepared['sha256'],
                exposure_ns=clock['exposure_ns'],live_time_ns=clock['live_ns'],
                poses_mm=matrix['poses'],rotation_y_deg=matrix['rotation'],
                initial_ba_mm=matrix['background_mm'],
                views={k:dict(status='unfilled',cards=[],missing=[]) for k in NAMES})


def view(data, live):
    """Keep every accepted card, including the guard and missing-energy outcomes."""
    opened = data['status']=='open'
    missing = data['missing']
    W.require(data['status'] in ('open','completed') and isinstance(missing,list) and bool(missing)==opened,
              'Mark each view completed or open and preserve the missing input times.')
    W.require(all(math.isfinite(t) and 0<=t<live for t in missing),'Use missing onset times in ns.')
    end = min(missing,default=live)
    previous = -1.
    seen = set()
    cards = []
    keys = ('id','trigger_time_ns','energy_keV','event_energy_flags','guard_contact_ids',
            'x_collecting_strips','y_collecting_strips')
    for source in data['cards']:
        card = {k:source[k] for k in keys}
        t = card['trigger_time_ns']
        energy = card['energy_keV']
        ids = card['guard_contact_ids']+card['x_collecting_strips']+card['y_collecting_strips']
        W.require(card['id'] not in seen and 0<=t<end and t>=previous
                  and (energy is None or math.isfinite(energy)) and isinstance(card['event_energy_flags'],list)
                  and all(type(c) is int and 1<=c<=34 for c in ids),
                  'Use ordered accepted trigger IDs, times, measured energies and original contact numbers.')
        seen.add(card['id'])
        previous = t
        cards.append(card)
    return dict(committed=len(cards),count=None if opened else len(cards),cards=cards,
                missing=[dict(onset_ns=t) for t in missing])


def infer(calibration, path):
    cal = read(calibration)
    expected = template(cal['prepared'])
    raw = W.read(path)
    W.require(cal['kind']==fit.calibration.KIND and set(raw['views'])==set(NAMES)
              and all(raw[k]==v for k,v in expected.items() if k!='views')
              and cal['live_ns']==raw['live_time_ns'] and cal['exposure_ns']==raw['exposure_ns'],
              'Preserve the duration, poses, inventory position and calibration of the template.')
    views = [view(raw['views'][k],cal['live_ns']) for k in NAMES]
    result = fit.estimate(cal,read(cal['response']),views)
    return dict(result,kind=KIND,calibration=calibration,observation_sha256=W.sha(path),
                producer=bind(Path(__file__)),solver=bind(Path(fit.__file__)),
                scope='Three continuous views under the calibrated simulation protocol. '
                      'Keep extrapolation and open observations explicit. '
                      'Paired score errors describe reference fluctuations only. '
                      'No independent hardware validation or distance interval coverage.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--prepared',type=Path,help='Export the observation template.')
    group.add_argument('--calibration',type=Path,help='Use the complete reference response.')
    parser.add_argument('--observation',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    target = args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local'),'Keep measurements and fitted results local.')
    if args.prepared:
        value = template(bind(args.prepared))
    else:
        W.require(args.observation,'Supply an independent three-view record.')
        value = infer(bind(args.calibration),args.observation)
    target.parent.mkdir(parents=True,exist_ok=True)
    save(target,value)
