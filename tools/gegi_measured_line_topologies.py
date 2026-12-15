"""Connect original measured line-region cards to their finite-site initial states."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import gegi_photon_chain_initialization_runner as engine

W=engine.W
KIND='gegi_measured_line_topologies_v1'


def read(ref):
    return W.read(engine.bound(W.ROOT,ref))


def assignments(complete,declared,card,archive):
    done=read(complete)
    result=read(done['result'])
    event,=result['events']
    item,=event['groups']
    group=read(item['result'])
    observation=read(event['observation'])
    values={r['contact_id']:r['slow_energy_keV'] for r in observation['observation']['measured_collectors']}
    xs,ys=card['x_collecting_strips'],card['y_collecting_strips']
    n=group['site_count']
    W.require(done['kind']==engine.KIND and result['declaration']==declared
              and result['candidate_archive']==archive and result['selected_original_trigger_ids']==[card['id']]
              and group['observation']==event['observation'] and group['original_trigger_id']==card['id']
              and len(xs)==len(ys)==n and set(values)==set(xs+ys),
              'Use each original candidate and its declared equal-face strip cover.')
    rows=[]
    for h in group['hypotheses']:
        saved=read(h['result'])
        pairs=saved['hypothesis']['cells']
        W.require(saved['plan']==result['plan'] and saved['observation']==event['observation']
                  and sorted(x for x,_ in pairs)==sorted(xs) and sorted(y for _,y in pairs)==sorted(ys),
                  'Match each measured contact exactly once in this declared model.')
        delta=[values[x]-values[y] for x,y in pairs]
        rows.append(dict(cells=pairs,x_minus_y_keV=delta,maximum_absolute_difference_keV=max(map(abs,delta)),
                         initialization=h['result'],unknown_reasons=saved['initialization']['unknown_reasons'],
                         starts=h['outcome_count'],alternatives=h['alternative_count']))
    W.require(len({tuple(sorted(map(tuple,r['cells']))) for r in rows})==len(rows)==math.factorial(n),
              'Retain every pairing in this equal-face cover.')
    return dict(complete=complete,site_count=n,observation=event['observation'],pairs=rows,
                starts=group['outcome_count'],alternatives=group['alternative_count'],
                unresolved=group['unknown_hypothesis_count'],status=group['status'],
                minimum_maximum_difference_keV=min(r['maximum_absolute_difference_keV'] for r in rows))


def run(declaration,completions,output):
    cfg=read(declaration)
    study=read(cfg['spectra'])
    measured=read(study['single'])
    prior=read(cfg['prior'])
    inputs={}
    for ref in completions:
        tid,=read(ref)['selected_original_trigger_ids']
        inputs[str(tid)]=ref
    W.require(cfg['kind']==KIND+'_declaration' and measured['archive']==prior['archive']
              and len(inputs)==len(completions) and inputs.keys()==cfg['initializations'].keys(),
              'Use the original observation and all declared finite inputs.')
    windows=[line for key in ('cesium','library') for line in read(cfg[key])['source_contract']['diagnostic_lines']]
    old={r['original_trigger_id']:r for r in prior['records']}
    events=[]
    for card in measured['cards']:
        tid=card['id']
        energy=card['energy_keV']
        names=[w['name'] for w in windows if energy is not None and w['window_keV'][0]<=energy<w['window_keV'][1]]
        entry=dict(id=tid,candidate=card['candidate'],energy_keV=energy,windows=names,
                   x_strips=card['x_collecting_strips'],y_strips=card['y_collecting_strips'],
                   previous_status=old[tid]['fit_status'] if tid in old else None)
        if str(tid) in inputs:
            W.require(card['candidate'] and names and tid in old and old[tid]['modes']==0,
                      'Preserve the old unavailable two-cell outcome.')
            entry['topology']=assignments(inputs[str(tid)],cfg['initializations'][str(tid)],card,measured['archive'])
        events.append(entry)
    W.require(len(events)==measured['summary']['triggers'] and
              {str(e['id']) for e in events if 'topology' in e}==inputs.keys(),
              'Keep all accepted cards, including unavailable energies.')
    W.require(output.is_relative_to(W.ROOT/'.local') and not output.exists(),'Use a fresh local result.')
    document=dict(kind=KIND,producer=engine.binding(W.ROOT,Path(__file__).resolve()),
                declaration=declaration,spectra=cfg['spectra'],single=study['single'],windows=windows,
                events=events,status='measured_initialization_only',scope=cfg['scope'])
    body=W.encoded(document)+b'\n'
    with output.open('xb') as stream:
        stream.write(body)
    print([(e['id'],e.get('topology',{}).get('minimum_maximum_difference_keV')) for e in events if e['windows']])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--complete',type=Path,nargs='+',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    run(engine.binding(W.ROOT,args.declaration.resolve()),
        [engine.binding(W.ROOT,p.resolve()) for p in args.complete],args.output.resolve())
