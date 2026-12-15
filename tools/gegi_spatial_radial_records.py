"""Keep the measured radial sets of each trigger on the two original world rays."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from gegi_continuous_source_clock import W,bind,bound,read,save

KIND = 'gegi_spatial_radial_records_v1'
SIDES = {'neither':set(),'other':set(),'left':{'left'},'right':{'right'},'both':{'left','right'}}


def supports(hits):
    """Represent isolated roots as singletons. Keep a coincident segment continuous."""
    for hit in hits:
        if 'interval_mm' in hit:
            yield hit['side'],*hit['interval_mm']
        else:
            for r in hit['roots_mm']:
                yield hit['side'],r,r


def bounds(records,side,lo,hi,stop):
    """Count triggers whose finite solutions are all or partly inside a closed radial interval.

    These are set relations for measured cones, not lower or upper source counts.
    A two-sided trigger may intersect both rays, but cannot lie wholly on either.
    """
    contained = intersects = 0
    for event in records:
        if event['tick']>=stop:
            break
        options = list(supports(event['intersections']))
        contained += all(s==side and lo<=x and y<=hi for s,x,y in options)
        intersects += any(s==side and lo<=y and x<=hi for s,x,y in options)
    return contained,intersects


def attach(entries,result,labels,segments):
    """Entries retain missing geometry separately from a measured cone that misses both rays."""
    measured = {row['id']:row for row in result['rows']}
    rows = []
    for tick,uid,k in entries:
        event = measured.pop(uid,None)
        label = labels[k]
        hits = event['intersections'] if event else []
        W.require((event['pattern'] if event else 'other')==label
                  and {s for s,_,_ in supports(hits)}==SIDES[label],
                  'Preserve the measured trigger category and both ray identities.')
        for hit in hits:
            lo,hi = segments[hit['side']]['radius_mm']
            W.require(all(lo<=a<=b<=hi for _,a,b in supports([hit])),
                      'Use world radii inside the original finite segment in mm.')
        if hits:
            rows.append(dict(tick=tick,id=uid,intersections=hits))
    W.require(not measured,'Account for every measured angle in its original record.')
    return rows


def build(declaration):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    index = read(cfg['timeline'])
    rate = read(read(index['declaration'])['transfer'])
    paired = read(read(rate['declaration'])['paired'])
    setup = read(paired['declaration'])
    background = read(setup['background'])
    activity = read(setup['activity'])
    calibration = read(read(activity['declaration'])['prediction'])
    segments = read(calibration['segments'])['segments']
    W.require(cfg['kind']==KIND+'_declaration' and index['kind']=='gegi_spatial_clock_patterns_v1'
              and index['labels']==background['labels']==calibration['labels'],
              'Use the trained angular model and paired continuous clock.')
    records,summary = {},Counter()
    for key,schedules in index['banks'].items():
        bank = paired['banks'][key]
        pose = segments[bank['pose']]
        for item,ref,row in zip(schedules,background['parts'][key],bank['rows'],strict=True):
            control = read(ref)
            angular = read(control['angular'])
            block = read(angular['block'])
            base = (control['record'] or ref)['sha256']
            W.require(block['role']=='training' and control['schedule']==row['schedule']==block['schedule']
                      and base==item['background'] and set(item['mixed'])==angular['records'].keys(),
                      'Use only the paired training measurements and their original controls.')
            for uid,result in [(base,control['result']),*angular['records'].items()]:
                entries = index['records'][uid]['entries']
                radial = attach(entries,result,index['labels'],pose)
                if uid in records:
                    W.require(records[uid]==radial,'Preserve shared background and empty columns.')
                    continue
                records[uid] = radial
                totals = Counter(index['labels'][k] for _,_,k in entries)
                for side,ray in pose.items():
                    lo,hi = ray['radius_mm']
                    W.require(bounds(radial,side,lo,hi,float('inf'))==(totals[side],totals[side]+totals['both']),
                              'A whole ray must recover the original exclusive and inclusive trigger totals.')
                summary.update(totals)
                for event in radial:
                    hits = event['intersections']
                    options = list(supports(hits))
                    summary.update(crossing_triggers=1,cone_ray_pairs=len(hits),solutions=len(options),
                                   two_roots=sum(len(h.get('roots_mm',[]))==2 for h in hits),
                                   coincident=sum('interval_mm' in h for h in hits),
                                   multiple_radii=int(len({(a,b) for _,a,b in options})>1))
    W.require(records.keys()==index['records'].keys()
              and sum(summary[k] for k in index['labels'])==index['summary']['accepted'],
              'Keep every training record and all accepted triggers in the linked timeline.')
    return dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),timeline=cfg['timeline'],
                segments=calibration['segments'],records=records,summary=summary,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Preserve existing radial records.')
    result = build(bind(path))
    save(dest,result)
    print(dict(result['summary']))
