"""Estimate a source from three independent continuous trigger records without truth labels."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from gegi_guided_cobalt import W, bind, bound, save

KIND = 'gegi_observed_stream_range_v1'
NAMES = ('a','b_minus','b_plus')
CALIBRATION = 'gegi_stream_mark_calibration_v1'


def read(ref):
    return W.read(bound(ref))


def template(prepared):
    data = read(prepared)
    clock = read(data['clock'])
    matrix = read(clock['matrix'])
    W.require(data['kind']==CALIBRATION+'_prepared','Use the continuous response preparation.')
    return dict(kind=KIND+'_input',calibration_input_sha256=prepared['sha256'],
                exposure_ns=clock['exposure_ns'],live_time_ns=clock['live_ns'],
                poses_mm=matrix['poses'],rotation_y_deg=matrix['rotation'],
                initial_ba_mm=matrix['background_mm'],
                views={k:dict(status='unfilled',cards=[],missing=[]) for k in NAMES})


def view(data, live):
    """Keep every accepted card, including the guard and missing-energy outcomes."""
    W.require(isinstance(data,dict) and isinstance(data.get('cards'),list),
              'Supply every accepted trigger in the cards list for each view.')
    def finite(x):
        return type(x) in (int,float) and -math.inf<x<math.inf
    opened = data.get('status')=='open'
    missing = data.get('missing')
    W.require(data.get('status') in ('open','completed') and isinstance(missing,list) and bool(missing)==opened,
              'Mark each view completed or open and preserve the missing input times.')
    W.require(all(finite(t) and 0<=t<live for t in missing),'Use missing onset times in ns.')
    end = min(missing,default=live)
    previous = -1.
    seen = set()
    cards = []
    keys = ('id','trigger_time_ns','energy_keV','event_energy_flags','guard_contact_ids',
            'x_collecting_strips','y_collecting_strips')
    for source in data['cards']:
        W.require(isinstance(source,dict) and all(k in source for k in keys),
                  'Supply the trigger ID, time, energy, flags and three contact lists.')
        card = {k:source[k] for k in keys}
        t = card['trigger_time_ns']
        energy = card['energy_keV']
        for key,allowed in (('guard_contact_ids',(17,34)),('x_collecting_strips',range(1,17)),
                            ('y_collecting_strips',range(18,34))):
            ids = card[key]
            W.require(isinstance(ids,list) and all(type(c) is int and c in allowed for c in ids)
                      and len(ids)==len(set(ids)),'Use the original GeGI contacts for '+key+'.')
        W.require(type(card['id']) in (int,str) and card['id'] not in seen and finite(t) and 0<=t<end and t>=previous
                  and (energy is None or finite(energy)) and isinstance(card['event_energy_flags'],list)
                  and all(isinstance(f,str) for f in card['event_energy_flags']),
                  'Use ordered accepted trigger IDs, times, measured energies and original contact numbers.')
        seen.add(card['id'])
        previous = t
        cards.append(card)
    return dict(committed=len(cards),count=None if opened else len(cards),cards=cards,
                missing=[dict(onset_ns=t) for t in missing])


def measurements(raw,expected):
    W.require(isinstance(raw,dict) and isinstance(raw.get('views'),dict) and set(raw['views'])==set(NAMES)
              and all(raw.get(k)==v for k,v in expected.items() if k!='views'),
              'Preserve the duration, poses, inventory position and calibration of the template.')
    return [view(raw['views'][k],expected['live_time_ns']) for k in NAMES]


def clean(raw,expected):
    """Store only the measured fields. Preserve units, missing times and accepted order."""
    views = measurements(raw,expected)
    return dict(expected,views={k:dict(status='open' if v['count'] is None else 'completed',
                                      missing=[r['onset_ns'] for r in v['missing']],cards=v['cards'])
                                for k,v in zip(NAMES,views,strict=True)})


def infer(calibration, path):
    import gegi_stream_mark_range as fit
    cal = read(calibration)
    expected = template(cal['prepared'])
    W.require(cal['kind']==fit.calibration.KIND and cal['live_ns']==expected['live_time_ns']
              and cal['exposure_ns']==expected['exposure_ns'],'Use the calibrated continuous exposure.')
    views = measurements(W.read(path),expected)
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
