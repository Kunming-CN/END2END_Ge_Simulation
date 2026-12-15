"""Changed training timelines after adding new Cs family currents on the common readout."""
from __future__ import annotations

import argparse
from pathlib import Path

import gegi_cs_family_readout as common
import gegi_spatial_clock_patterns as times
from gegi_spatial_inputs import W,bind,read,save

KIND = 'gegi_cs_family_timeline_v1'


def build(result,timeline):
    data = read(result)
    cfg = read(data['declaration'])
    family = read(cfg['families'])
    inputs = read(family['declaration'])
    index = read(timeline)
    rates = read(read(index['declaration'])['transfer'])
    paired = read(cfg['paired'])
    end = times.horizon(index['live_ns'])
    W.require(data['kind']==common.KIND and data['producer']==bind(Path(common.__file__))
              and index['producer']==bind(Path(times.__file__)) and data['labels']==index['labels']
              and cfg['paired']==read(rates['declaration'])['paired']==inputs['paired']
              and data['columns']==['zero-co',*paired['points']] and cfg['rates_per_s']==rates['rates_per_s'],
              'Use the paired electronics, calibrated timeline and original rates.')
    updated = {}
    for key,bank in data['banks'].items():
        for entry,ids,old in zip(bank['rows'],index['banks'][key],paired['banks'][key]['rows'],strict=True):
            W.require(entry['schedule']==old['schedule'],'Match the original training schedule.')
            labels = [ids['background'],*ids['mixed']]
            for j,uid in enumerate(labels):
                before = index['records'][uid]['entries']
                after = before
                if entry['records']:
                    link = entry['records'][j]
                    if uid not in updated:
                        trace = read(link)
                        W.require(trace['schedule']==entry['schedule'] and trace['declaration']==data['declaration'],
                                  'Do not exchange signals between clocks.')
                        tape = times.tape(trace['measured'],trace['result'],data['labels'],index['live_ns'])
                        updated[uid] = dict(record=link,entries=tape['entries'])
                    W.require(updated[uid]['record']==link,'Reuse shared zero-Co controls.')
                    after = updated[uid]['entries']
                total = times.counts(after,end)
                delta = [a-b for a,b in zip(total,times.counts(before,end),strict=True)]
                W.require(total==entry['counts'][j] and delta==entry['delta'][j],
                          'Verify all five categories and all signed changes on the full clock.')
    W.require(len(updated)==data['counts']['new_readouts'],'Retain every changed time sequence.')
    return dict(kind=KIND,producer=bind(Path(__file__)),common=result,timeline=timeline,delays=inputs['response'],
                co_Bq=cfg['rates_per_s'][0],ba_initial_per_s=cfg['rates_per_s'][1],cs_Bq=cfg['cs_Bq'],
                no_unknown=[v['no_unknown'] for v in family['laws']],updated=updated,counts=data['counts'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--common',type=Path,required=True)
    parser.add_argument('--timeline',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    path = args.output.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not path.exists(),'Use a new local timeline.')
    save(path,build(bind(args.common),bind(args.timeline)))
