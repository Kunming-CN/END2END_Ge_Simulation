"""Partition the original parent populations by direct intersections of both Co lines."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from gegi_cobalt_incidence import ge_halfspaces_from_gdml, ray_intervals
from gegi_isolated_line_response import W, bind, bound, read, save

KIND = 'gegi_direct_pair_stratum_v1'


def both(crystal, source, n, ids, labels, momenta):
    """An emitted pair belongs to this stratum before attenuation or interaction."""
    unit = momenta/np.linalg.norm(momenta,axis=1)[:,None]
    _,length = ray_intervals(crystal,np.array(source,dtype=float),unit)
    mask = np.zeros(n,dtype=np.int8)
    for label in (1,2):
        mask[ids[(labels==label)&(length>0)]] |= label
    return np.flatnonzero(mask==3).tolist()


def guided(crystal,position,lines):
    ids,labels,momenta = [],[],[]
    with bound(position['emissions']).open('rb') as stream:
        for i,raw in enumerate(stream):
            row = json.loads(raw)
            W.require(i==row['parent_id'],'Keep each guided emission in its original order.')
            for leaf in row['particles']:
                if leaf['pdg']!=22 or not leaf['propagate']:
                    continue
                for number,line in enumerate(lines,1):
                    lo,hi = line['window_keV']
                    if lo<=leaf['energy_MeV']*1000<=hi:
                        ids.append(i)
                        labels.append(number)
                        momenta.append(leaf['momentum_MeV_c'])
    W.require(i+1==position['initial_parent_count'],'Retain zeros in the proposal population.')
    return both(crystal,position['source_position_global_mm'],i+1,np.array(ids),np.array(labels),np.array(momenta))


def run(declaration, folder):
    cfg = read(declaration)
    cal,archive = read(cfg['paired']),read(cfg['incidence'])
    prior = read(cal['declaration'])
    crystal = ge_halfspaces_from_gdml(bound(cfg['geometry']))
    W.require(cfg['kind']==KIND+'_declaration' and cfg['incidence']==read(prior['contact_archive'])['incidence']
              and cfg['geometry']==read(archive['declaration'])['geometry'] and cfg['engine']=='MTwist'
              and archive['source_mm']==cal['archive']['position_mm']
              and [r['name'] for r in archive['lines']]==['Ni60_1173.239','Ni60_1332.514'],
              'Use the same Co emission archive and detector coordinates.')
    columns = {}
    for tr in prior['transports']:
        result = read(tr)
        for item in result['positions']:
            loc = read(item)
            k = loc['id'].removeprefix('guided-')
            W.require(k not in columns and loc['geometry']['sha256']==cfg['geometry']['sha256']
                      and loc['initial_parent_count']==cfg['parents']
                      and loc['source_position_global_mm']==cal['columns'][k]['position_mm'],
                      'Keep each guided bank at its physical position.')
            columns[k] = dict(position_mm=loc['source_position_global_mm'],archive=[],guided=guided(crystal,loc,archive['lines']))
    W.require(set(columns)=={p['bank'] for p in cfg['positions']}==set(cal['columns']),
              'Do not drop any off-axis or aligned projection.')
    offset = 0
    for link in archive['parts']:
        part = read(link)
        block = part['block']
        W.require(block['offset']==offset and part['lines']==archive['lines'],'Keep the entire ordered population.')
        with np.load(bound(part['rays']),allow_pickle=False) as rays:
            selected = rays['line']>0
            ids,labels,momenta = [rays[k][selected] for k in ('primary','line','momentum_MeV')]
            W.require(np.all(rays['position_mm'][selected]==archive['source_mm'])
                      and np.all(rays['time_ns'][selected]==0),'Translate only prompt co-located nuclear emissions.')
        for row in columns.values():
            eligible = both(crystal,row['position_mm'],block['n'],ids,labels,momenta)
            row['archive'].extend([block['index'],i] for i in eligible)
        offset += block['n']
    W.require(offset==archive['summary']['parents']==cal['archive']['parents'],'Retain all archive zeros.')
    for item in cfg['positions']:
        k = item['bank']
        row = columns[k]
        size = min(len(row['archive']),cfg['parents'])
        W.require(item['position_mm']==row['position_mm'] and len(set(map(tuple,row['archive'])))==len(row['archive']),
                  'Each eligible parent can appear only once per position.')
        row.update(selected=size,mass=len(row['archive'])/offset,weight=len(row['archive'])/(offset*size) if size else None)
        print(k,len(row['archive']),size,len(row['guided']),flush=True)
    save(folder/'intersections.json',dict(kind=KIND+'_intersections',declaration=declaration,producer=bind(Path(__file__)),
                                         columns=columns,parents=offset))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not (path.parent/'intersections.json').exists(),
              'Keep the partition alongside its local declaration.')
    run(bind(path),path.parent)
