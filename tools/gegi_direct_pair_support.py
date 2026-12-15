"""Join straight-ray selection to the actual full-cascade deposits before readout."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

import gegi_paired_cascade_response as paired
from gegi_isolated_line_response import W, bind, bound, read, save
from gegi_pose_leakage_bound import lower, upper

KIND = 'gegi_direct_pair_support_v1'


def direct(position, col, lines):
    n = position['initial_parent_count']
    trees = paired.tracks(read(position['transport'])['raw'],n)
    positive = {}
    with bound(position['records']).open('rb') as rows,bound(position['emissions']).open('rb') as histories:
        for i,(r,h) in enumerate(zip(rows,histories,strict=True)):
            row,history = json.loads(r),json.loads(h)
            event = row['transport_event']
            W.require(row['parent_id']==history['parent_id']==event['event_id']==i
                      and row['original_identity']==history['original_identity']==col['archive'][i]
                      and history['proposal']['target_over_proposal']==row['target_over_proposal']==col['mass'],
                      'Keep each selected emission at its original archive identity.')
            if not event['steps']:
                W.require(event['truth_edep_keV']==0,'A silent decay has no Ge energy.')
                continue
            category,energy = paired.assign(event,history['particles'],trees[i],lines)
            positive[str(i)] = dict(original_identity=history['original_identity'],category=category,deposit_keV=energy)
    W.require(i+1==n==col['selected'] and len(positive)==position['census']['groups'],
              'Preserve every conditional transport and all positive groups.')
    return positive


def run(declaration,folder):
    cfg = read(declaration)
    tr = read(cfg['transport'])
    part = read(tr['partition'])
    inputs = read(part['declaration'])
    original = read(inputs['paired'])
    lines = read(inputs['incidence'])['lines']
    base = read(cfg['region'])
    W.require(cfg['kind']==KIND+'_declaration' and base['source']==read(read(original['declaration'])['aligned'])['calibration']
              and read(tr['prepared'])['partition']==tr['partition'] and part['parents']==original['archive']['parents'],
              'Use the matching measured calibration, selection and original population.')
    # Two two-sided binomial bounds per position. Shared emission trees
    # permit a union bound. The first m eligible trees are a conditional
    # sample given K. This interval covers the direct stratum alone.
    tail = (1-base['confidence'])/(4*len(part['columns']))
    columns = {}
    for item,ref in zip(inputs['positions'],tr['positions'],strict=True):
        k = item['bank']
        loc,col = read(ref),part['columns'][k]
        guided = original['ledgers'][k]
        W.require(k not in columns and loc['partition']==tr['partition'] and item['id']==loc['id']
                  and loc['source_position_global_mm']==col['position_mm']==original['columns'][k]['position_mm']
                  and len(guided['weights'])==inputs['parents'],'Use the same detector coordinates and parent counts.')
        rows = direct(loc,col,lines)
        count = Counter(row['category'] for row in rows.values())
        n,m,K = part['parents'],col['selected'],len(col['archive'])
        W.require(m==min(K,inputs['parents']) and col['weight']==K/(n*m),'Retain the original conditional weight.')
        lo,hi = lower(K,n,tail),upper(K,n,tail)
        left = lower(count['both'],m,tail)
        right = upper(count['both']+count['unknown'],m,tail)
        outside = [p for p in guided['positive'] if p['parent'] not in col['guided']]
        mass = math.fsum(p['mass'] for p in outside if p['category']=='both')
        columns[k] = dict(position_mm=col['position_mm'],transport=ref,positive=rows,
            selected=m,eligible=K,counts=dict(count),zeros=m-len(rows),weight=col['weight'],
            complement_positive=[p['parent'] for p in outside],complement_both_mass=mass,
            direct_both_mass=count['both']*col['weight'],membership_limits=[lo,hi],
            conditional_both_limits=[left,right],direct_both_limits=[lo*left,hi*right])
        print(k,m,len(rows),dict(count),mass,flush=True)
    W.require(columns.keys()==part['columns'].keys()==original['columns'].keys(),
              'Retain all matched positions, including sparse off-axis columns.')
    save(folder/'support.json',dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,columns=columns,
         confidence=base['confidence'],tail=tail,partition=tr['partition'],paired=inputs['paired'],scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',required=True,type=Path)
    path = parser.parse_args().declaration.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not (path.parent/'support.json').exists(),
              'Keep the derived ancestry alongside its local declaration.')
    run(bind(path),path.parent)
