"""Joint contact-pattern comparison on the saved continuous three-view exposures."""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path

from gegi_ordered_line_geometry import W, bind, read, save

KIND='gegi_three_view_strip_patterns_v1'


def marks(record):
    result=[]
    for c in read(record)['recording']['cards']:
        ids=c['x_collecting_strips']+c['y_collecting_strips']+c['guard_contact_ids']
        W.require(all(1<=i<=34 for i in ids),'Use the measured contacts on the original detector.')
        result.append(dict(id=c['id'],time_ns=c['trigger_time_ns'],energy_keV=c['energy_keV'],
                           mask=sum(1<<(i-1) for i in set(ids))))
    return dict(record=record,cards=result)


def prefix(view,end):
    return Counter(c['mask'] for c in view['cards'] if c['time_ns']<end)


def mean_distance(a,b):
    return math.fsum(n*m*math.sqrt((x^y).bit_count()) for x,n in a.items()
                     for y,m in b.items())/(sum(a.values())*sum(b.values()))


def discrepancy(a,b):
    if not a or not b:
        return None
    return math.fsum([2*mean_distance(a,b),-mean_distance(a,a),-mean_distance(b,b)])


def combine(rows):
    scores={k:None if any(r[k] is None for r in rows) else math.fsum(r[k] for r in rows)/len(rows)
            for k in rows[0]}
    closest=[] if None in scores.values() else [k for k,v in scores.items() if v==min(scores.values())]
    return dict(scores=scores,closest=closest)


def compare(case,others,views,templates,grid):
    trials=[]
    for old in case['trials']:
        donor=others[old['donor']]
        W.require(set(case['views']).isdisjoint(donor['views']),'Exclude the current case from the donors.')
        pairs=[]
        for view,ref,previous in zip(case['views'],donor['views'],old['pairs'],strict=True):
            end=previous['end_ns']
            actual=prefix(views[view],end)
            expected={k:prefix(templates[ref][k],end) for k in grid}
            W.require(sum(actual.values())==previous['observed']['triggers']
                      and all(sum(row.values())==previous['predicted'][k]['triggers'] for k,row in expected.items()),
                      'Preserve all original triggers in each common time prefix.')
            pairs.append(dict(view=view,template=ref,end_ns=end,
                              scores={k:discrepancy(actual,row) for k,row in expected.items()}))
        trials.append(dict(donor=old['donor'],pairs=pairs,**combine([p['scores'] for p in pairs])))
    W.require(len(trials)==len(others)==3 and {r['donor'] for r in trials}==set(others),
              'Keep all independent background cases.')
    return dict(case_id=case['case_id'],trials=trials,**combine([t['scores'] for t in trials]))


def run(declaration,folder):
    cfg=read(declaration)
    original=read(cfg['spectra'])
    stage=read(cfg['calibration'])
    grid=original['positions_mm']
    W.require(cfg['kind']==KIND+'_declaration' and original['calibration']==cfg['calibration']
              and not (folder/'COMPLETE.json').exists(),'Use the declared continuous comparison only once.')
    views={k:marks(v['record']) for k,v in original['views'].items()}
    templates={k:{p:marks(v['record']) for p,v in rows.items()} for k,rows in stage['records'].items()}
    cases=original['cases']
    results=[compare(c,{d['case_id']:d for d in cases if d['case_id']!=c['case_id']},views,templates,grid)
             for c in cases]
    # The configured source is only opened for scoring these frozen choices.
    for result,c in zip(results,cases):
        where=c['example']
        truth=grid[where]
        errors=[dict(point=k,position_mm=math.dist(grid[k],truth),range_mm=math.hypot(*grid[k])-math.hypot(*truth),
                     side_match=grid[k][0]*truth[0]>0) for k in result['closest']]
        outcome=('unavailable' if not errors else 'ambiguous' if len(errors)>1 else
                 'matched' if where in result['closest'] else 'missed')
        result.update(example=where,outcome=outcome,errors=errors)
        print(where,outcome,errors)
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),
         spectra=cfg['spectra'],views=views,templates=templates,cases=results,positions_mm=grid,
         scope=cfg['scope'],status='conditional_three_view_patterns'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep raw measured patterns under .local.')
    run(bind(args.declaration),folder)
