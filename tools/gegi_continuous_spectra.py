"""Compare continuous measured energies on matched, independently recorded prefixes."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
import zlib

import gegi_spectral_calibration as calibration

W,read,bind,save=calibration.W,calibration.read,calibration.bind,calibration.save
model=calibration.mixed.model
KIND=calibration.KIND


def spectrum(cards):
    energies=[c['energy_keV'] for c in cards if c['energy_keV'] is not None]
    return dict(histogram=model.dual._spectrum(energies),triggers=len(cards),
                without_energy=len(cards)-len(energies),candidates=sum(c['candidate'] for c in cards),
                guard=sum(bool(c['guard_contact_ids']) for c in cards))


def original(cfg):
    report=read(cfg['report'])
    path=model.bound(cfg['archive'])
    W.require(report['artifacts'][path.name]['sha256']==cfg['archive']['sha256'],
              'Use the accepted cards from the original count-stop acquisition.')
    cards=[]
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        for i,blob in db.execute('SELECT trigger_id,record FROM triggers ORDER BY trigger_id'):
            item=json.loads(zlib.decompress(blob))
            candidate=item['decision']=='candidate'
            card=item['card'] if candidate else item['summary']
            keys=('trigger_time_ns','rise_end_ns','x_collecting_strips','y_collecting_strips',
                  'guard_contact_ids','x_sum_keV','y_sum_keV','energy_keV','flags','event_energy_flags')
            cards.append(dict(id=i,candidate=candidate,**{k:card[k] for k in keys if k in card}))
    value=spectrum(cards)
    saved=report['spectra']['combined']
    W.require(value['triggers']==report['counts']['qualified_triggers']
              and all(value['histogram'][k]==v for k,v in saved.items()),'Retain the original spectrum and nulls.')
    return dict(cards=cards,summary=value,archive=cfg['archive'],report=cfg['report'],
                live_time_ns=report['live_time_ns'],status='original_count_stop')


def recording(row,live):
    record=read(row['record'])['recording']
    end=live
    if record['missing']:
        state=record['checkpoint']
        # The streaming reader retains the start of every pending context.
        # Anything before the buffer is already settled, including quiet time.
        W.require(state['producer_sha256']==model.stream.PRODUCER_SHA256 and not state['finalized'],
                  'Keep the original open electronics state.')
        end=max(0.,state['settings']['phase_ns']+state['buffer_first_index']*model.stream.legacy.SAMPLE_PERIOD_NS)
        W.require(end<=min(m['onset_ns'] for m in record['missing']),'Never cross a missing current.')
    W.require(record['committed']==len(record['cards'])==row['committed']
              and record['count']==row['count'],'Keep every recorded trigger and open prefix.')
    return dict(cards=record['cards'],end_ns=end,missing=record['missing'],status=record['status'],
                record=row['record'],summary=spectrum(record['cards']))


def prefix(row,end):
    W.require(end<=row['end_ns'],'Use only settled observations.')
    return spectrum([c for c in row['cards'] if c['trigger_time_ns']<end])


def difference(a,b):
    """Integer numerator of the mean absolute upper-count gap plus the null gap."""
    def bins(row):
        h=row['histogram']
        return [h['underflow'],*h['counts'],h['overflow']]
    W.require(a['histogram']['bin_edges_keV']==b['histogram']['bin_edges_keV'],'Use identical energy bins.')
    total=running=0
    x,y=bins(a),bins(b)
    for left,right in zip(reversed(x),reversed(y),strict=True):
        running+=left-right
        total+=abs(running)
    return total+len(x)*abs(a['without_energy']-b['without_energy'])


def compare(observed,templates,points):
    end=min([observed['end_ns']]+[v['end_ns'] for v in templates.values()])
    W.require(end>0,'No common measured prefix for this view.')
    actual=prefix(observed,end)
    predictions={k:prefix(templates[k],end) for k in points}
    gaps={k:difference(actual,predictions[k]) for k in points}
    return dict(end_ns=end,observed=actual,predicted=predictions,gaps=gaps)


def summarize(case,others,records,templates,grid):
    trials=[]
    for donor in others:
        paired=[compare(records[seen],templates[ref],grid)
                for seen,ref in zip(case['views'],donor['views'],strict=True)]
        gaps={key:sum(p['gaps'][key] for p in paired) for key in grid}
        trials.append(dict(donor=donor['case_id'],pairs=paired,gaps=gaps,
                           closest=[key for key in gaps if gaps[key]==min(gaps.values())]))
    total={k:sum(t['gaps'][k] for t in trials) for k in grid}
    scale=len(trials)*(len(trials[0]['pairs'][0]['observed']['histogram']['counts'])+2)
    best=[k for k in grid if total[k]==min(total.values())]
    return dict(case_id=case['case_id'],example=case['example'],views=case['views'],trials=trials,
                scores={k:v/scale for k,v in total.items()},closest=best,
                distances_mm=sorted({math.hypot(*grid[k]) for k in best}),
                donor_choices=sorted({k for t in trials for k in t['closest']}))


def run(binding,folder):
    stage=read(binding)
    cfg,study,clock,_,fixed=calibration.sources(stage['declaration'])
    grid=fixed['positions_mm']
    W.require(stage['kind']==KIND+'_calibration' and stage['producer']==bind(Path(calibration.__file__))
              and fixed['positions_mm']==study['positions_mm'] and not (folder/'COMPLETE.json').exists(),
              'Use the original measured and calibration views.')
    folder.mkdir(parents=True,exist_ok=True)
    archive=folder/'single.json'
    if not archive.exists():
        save(archive,original(cfg))
    single=W.read(archive)
    W.require(single['report']==cfg['report'] and single['archive']==cfg['archive'],'Keep the count-stop observation.')
    observed={k:recording(r,clock['live_time_ns']) for k,r in study['recordings'].items()}
    templates={k:{p:recording(r,clock['live_time_ns']) for p,r in by_pos.items()}
               for k,by_pos in stage['records'].items()}
    cases=[]
    for case in study['cases']:
        others=[r for r in study['cases'] if r['case_id']!=case['case_id']]
        W.require(others and all(set(case['views']).isdisjoint(o['views']) for o in others),
                  'Exclude the complete observation from its own background calibration.')
        result=summarize(case,others,observed,templates,grid)
        cases.append(result)
        print(result['case_id'],result['closest'],result['distances_mm'],result['donor_choices'])
    summary={k:{f:r[f] for f in ('end_ns','status','record','summary','missing')} for k,r in observed.items()}
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=bind(Path(__file__)),declaration=stage['declaration'],
         calibration=binding,inventory=cfg['inventory'],single=bind(archive),original=single['summary'],
         positions_mm=grid,views=summary,cases=cases,scope=cfg['scope'],status='continuous_spectral_comparison'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--calibration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep recordings under .local.')
    run(bind(args.calibration),folder)
