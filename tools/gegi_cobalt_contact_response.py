"""Whole-parent response conditional on the original emitted Co-60 rays."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path

import numpy as np

from gegi_guided_cobalt import W, bind, bound, save

KIND = 'gegi_cobalt_contact_response_v1'


def read(item):
    return W.read(bound(item))


def emitted(part):
    by_id = [dict() for _ in range(part['block']['n'])]
    with np.load(bound(part['rays']),allow_pickle=False) as data:
        for i,tid,line,xy,energy,row in zip(*(data[k].tolist() for k in
                ('primary','track','line','entry_xy_bin','energy_keV','raw_row')),strict=True):
            W.require(tid not in by_id[i], 'Repeated emitted photon identity.')
            by_id[i][tid] = (line,xy[0],energy,row)
    return by_id


def signature(photons):
    """Keep both photons even where only one ray intersects the crystal."""
    pairs = sorted((line,x) for line,x,_,_ in photons.values())
    return ','.join(f'{line}:{x}' for line,x in pairs) or 'none'


def ancestry(event, photons):
    """Attribute deposits only in the simulated forward calibration."""
    tracks = {t['trackid']:t for t in event['tracks']}
    W.require(len(tracks)==len(event['tracks']) and
              all(tracks[tid]['particle']==22 and tracks[tid]['raw_row_index']==row
                  and tracks[tid]['ekin']*1000.==energy for tid,(_,_,energy,row) in photons.items()),
              'Source track birth and positive transport record differ.')
    deposits = defaultdict(list)
    for step in event['steps']:
        tid = step['track_id']
        W.require(step['raw_table']=='stp/germanium' and 0<step['energy_keV']<math.inf,
                  'Use all positive Ge deposition steps.')
        seen = set()
        while tid and tid not in photons and tid in tracks and tid not in seen:
            seen.add(tid)
            tid = tracks[tid]['parent_trackid']
        key = str(tid) if tid in photons else 'other' if not tid else 'unknown'
        deposits[key].append(step['energy_keV'])
    ledger = {k:math.fsum(v) for k,v in deposits.items()}
    W.require(math.isclose(math.fsum(ledger.values()),event['material_energy_keV']['G4_Ge'],rel_tol=1e-12),
              'The complete parent energy ledger must close.')
    return ledger


def response(counts):
    """Any outcome subset has an empirical envelope, including missing readouts."""
    n = sum(counts.values())
    marks = {k:v for k,v in counts.items() if k not in ('quiet','unknown')}
    contacts = Counter()
    for mark,count in marks.items():
        mask = int(mark.split('/')[1],16)
        contacts.update({str(i+1):count for i in range(34) if mask & (1<<i)})
    return dict(n=n, quiet=counts['quiet'], unknown=counts['unknown'], triggered=sum(marks.values()),
                marks=marks, contacts=dict(contacts))


def bounds(column, contact=None):
    """An absent class has no estimate. A known class may have zero hits."""
    if not column or not column['n']:
        return None
    if contact is not None:
        W.require(1<=contact<=34, 'Use an original contact ID.')
    k = column['triggered'] if contact is None else column['contacts'].get(str(contact),0)
    return [k/column['n'],(k+column['unknown'])/column['n']]


def block_response(cfg, part, measured):
    block = part['block']
    native = read(measured['native'])
    W.require(measured['declaration']==cfg['marks'] and native['plan']==cfg['plan'] and
              native['index']==block['index'] and native['offset']==block['offset'] and
              len(measured['rows'])==block['positive'], 'Incompatible native and measured blocks.')
    parents = emitted(part)
    positive, contributions = {}, Counter()
    with gzip.open(bound(block['archive']),'rb') as stream:
        for line,record,row in zip(stream,native['records'],measured['rows'],strict=True):
            event = json.loads(line)
            i = row['id']
            W.require(i not in positive and i==event['initial_primary_id']==event['event_id']
                      and row['block']==block['index'] and record['source_parent_identity']==[block['index'],i]
                      and record['event_id']==row['event_id']==block['offset']+i and record['group_id']==0
                      and record['native_qualified']==(row['triggered'] is not None),
                      'Keep the original local, block and global parent identities.')
            outcome = 'unknown' if row['triggered'] is None else row['mark'] if row['triggered'] else 'quiet'
            ledger = ancestry(event,parents[i])
            positive[i] = dict(outcome=outcome,energy_by_track_keV=ledger)
            contributions['positive'] += 1
            contributions['multiple_source_photons'] += sum(k.isdigit() for k in ledger)>1
            contributions['other_ancestry'] += 'other' in ledger
            contributions['unknown_ancestry'] += 'unknown' in ledger
            contributions['no_crossing'] += not any(v[1]>=0 for v in parents[i].values())
    groups = defaultdict(Counter)
    for i,photons in enumerate(parents):
        outcome = positive[i]['outcome'] if i in positive else 'quiet'
        groups[signature(photons)][outcome] += 1
    column = measured['column']
    check = response(sum(groups.values(), Counter()))
    W.require(check['marks']==column['marks'] and check['n']==column['n']==block['n']
              and check['quiet']==len(column['quiet_ids'])+column['zero']
              and check['unknown']==len(column['unknown_ids']), 'Original measured outcomes changed.')
    return dict(groups=dict(groups), positive={str(k):v for k,v in positive.items()},
                contributions=dict(contributions))


def aggregate(parts, marks):
    counts, contributions = defaultdict(Counter), Counter()
    for item,measurement in zip(parts,marks['parts'],strict=True):
        row = read(item)
        W.require(row['measured']==measurement, 'Require every sealed measured block in order.')
        contributions.update(row['contributions'])
        for key,group in row['groups'].items():
            counts[key].update(group)
    crossings = defaultdict(Counter)
    for key,group in counts.items():
        n = sum(int(pair.split(':')[1])>=0 for pair in key.split(',')) if key!='none' else 0
        crossings[str(min(n,2))].update(group)
    overall = response(sum(crossings.values(),Counter()))
    W.require(all(overall[k]==v for k,v in marks['column'].items()), 'Close the whole-parent response.')
    summary = {}
    for key,group in crossings.items():
        col = response(group)
        summary[key] = {k:v for k,v in col.items() if k not in ('marks','contacts')}
        summary[key].update(trigger_bounds=bounds(col),contact_bounds=[bounds(col,i) for i in range(1,35)])
    return dict(columns={key:response(group) for key,group in counts.items()},
                crossings=summary, contributions=dict(contributions))


def run(declaration, folder):
    cfg = read(declaration)
    incidence = read(cfg['incidence'])
    plan = read(cfg['plan'])
    for item in cfg['inputs']:
        bound(item)
    measured = W.safe_path(W.ROOT,cfg['marks_folder'])
    W.require(cfg['kind']==KIND+'_declaration' and cfg['plan']==incidence['plan']==read(cfg['marks'])['plan']
              and not (folder/'COMPLETE.json').exists(), 'Use one original incidence and readout plan.')
    folder.mkdir(exist_ok=True,parents=True)
    parts = []
    for block,ref in zip(plan['blocks'],incidence['parts'],strict=True):
        name = f"block-{block['index']:03d}.json"
        if not (measured/name).is_file():
            break
        measurement = bind(measured/name)
        target = folder/name
        if not target.exists():
            part = read(ref)
            W.require(part['block']==block,'Incidence and measured parent ranges differ.')
            data = block_response(cfg,part,read(measurement))
            save(target,dict(declaration=declaration,producer=bind(Path(__file__)),incidence=ref,
                             measured=measurement,**data))
            print(name,data['contributions'],flush=True)
        saved = W.read(target)
        W.require(saved['declaration']==declaration and saved['incidence']==ref and
                  saved['measured']==measurement,'Resume from the original joined block.')
        parts.append(bind(target))
    if len(parts)!=len(plan['blocks']) or not (measured/'COMPLETE.json').exists():
        return
    receipt = bind(measured/'COMPLETE.json')
    marks = read(receipt)
    W.require(marks['declaration']==cfg['marks'], 'Use the same completed response.')
    save(folder/'COMPLETE.json',dict(kind=KIND, status='single_position_response', declaration=declaration,
         producer=bind(Path(__file__)), incidence=cfg['incidence'], marks=receipt, parts=parts,
         source_mm=incidence['source_mm'], scope=cfg['scope'], **aggregate(parts,marks)))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    run(bind(args.declaration.resolve()),args.output.resolve())
