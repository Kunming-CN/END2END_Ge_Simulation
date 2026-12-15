"""Check two-line Co-60 support using archived whole-parent responses."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

from scipy.special import betaincinv

import gegi_common_line_support as line
from gegi_cobalt_contact_response import emitted

W, bind, bound, read, save = line.W, line.bind, line.bound, line.read, line.save
KIND = 'gegi_common_cascade_support_v1'


def collect(part, measured, tail):
    block = part['block']
    rays = emitted(part)
    W.require(len(rays)==block['n']
              and len(measured['positive'])==block['positive'],'Match all parents and recorded marks.')
    double = {}
    for k,row in measured['positive'].items():
        i = int(k)
        tracks = row['energy_by_track_keV']
        labels = {rays[i][int(t)][0] for t,e in tracks.items() if t.isdigit() and e>0}
        W.require('unknown' not in tracks,'Retain unassigned ancestry before assessing cascade support.')
        if {1,2}<=labels:
            double[i] = row['outcome']
    # Only inspect the archived timing of double-line parents. If all their
    # Ge steps precede the tail, both branches fit even at the final birth.
    rows = []
    with gzip.open(bound(block['archive']),'rb') as stream:
        for i,raw in zip(sorted(map(int,measured['positive'])),stream,strict=True):
            if i in double:
                e = json.loads(raw)
                W.require(e['event_id']==i and e['initial_primary_id']==i,'Keep the original double-line parent ID.')
                last = max(s['time_ns'] for s in e['steps'])
                outcome = double[i]
                rows.append(dict(parent=i,last_ns=last,within_tail=last<tail,isolated=outcome))
    return dict(index=block['index'],parents=block['n'],rows=rows)


def run(declaration, folder):
    cfg = read(declaration)
    prior = read(cfg['line_support'])
    base = read(prior['declaration'])
    cases = read(base['plan'])
    reference = read(cfg['archive'])
    incidence = read(reference['incidence'])
    plan = read(incidence['plan'])
    original = prior['support']
    key = cfg['position']
    tail = original['live_ns']-original['last_birth_ns']
    W.require(cfg['kind']==KIND+'_declaration' and prior['producer']==bind(Path(line.__file__))
              and reference['source_mm']==incidence['source_mm']==cases['positions_mm'][key]
              and plan['native_response_identity']==read(read(base['prompt'])['native'])['native_response_identity']
              and [d['name'] for d in incidence['lines']]==list(line.CO) and cfg['confidence']==original['confidence'],
              'Preserve the source, two nuclear lines, clock and detector.')
    blocks = []
    for ref,link in zip(reference['parts'],incidence['parts'],strict=True):
        measured = read(ref)
        part = read(link)
        W.require(measured['incidence']==link and part['lines']==incidence['lines'],
                  'Use only measured responses paired with their actual emissions.')
        blocks.append(collect(part,measured,tail))
    n = sum(b['parents'] for b in blocks)
    doubles = [r for b in blocks for r in b['rows']]
    hits = sum(r['within_tail'] for r in doubles)
    states = Counter(r['isolated'] if r['isolated'] in ('unknown','quiet') else 'triggered' for r in doubles)
    W.require(n==plan['parents']==incidence['summary']['parents'] and len(doubles)<=reference['contributions']['multiple_source_photons'],
              'Preserve the complete parent denominator and every contributing decay.')
    low = float(betaincinv(hits,n-hits+1,1-cfg['confidence'])) if hits else 0.
    def chance(p,f):
        return line.law(dict(ordinary=p,final=p),1-f,original['n'])['at_least_one']
    rates = {k:dict(cs_fraction=f,empirical=chance(hits/n,f),lower=chance(low,f)) for k,f in cases['anchors'].items()}
    result = dict(position_mm=reference['source_mm'],parents=n,two_lines=len(doubles),within_tail=hits,
                  isolated=dict(states),probability_lower=low,assignments=rates,
                  original=original['co_law'][key]['cascade']['capable'],original_parents=original['co_parents'][key],
                  confidence=cfg['confidence'],scope=cfg['scope'])
    save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),blocks=blocks,support=result))
    print(result)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    args = parser.parse_args()
    path = args.declaration.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not (path.parent/'COMPLETE.json').exists(),'Keep archive studies local.')
    run(bind(path),path.parent)
