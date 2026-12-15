"""Keep both Co line contributions on one parent across the paired response banks."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path

import h5py
import numpy as np

from gegi_isolated_line_response import W, bind, bound, read, save

KIND = 'gegi_paired_cascade_response_v1'
LABELS = ('first','second','both','other','unknown')
VARIABLES = ('known_trigger','both_deposit','both_known_trigger')


def tracks(raw, n):
    """Recover the parent chain omitted from the compact guided deposit stream."""
    trees = [{} for _ in range(n)]
    with h5py.File(bound(raw),'r') as store:
        data = store['tracks']
        W.require(int(store['number_of_simulated_events'][()])==n and data['ekin'].attrs['units'] in ('MeV',b'MeV'),
                  'Keep the complete transport denominator and energy units.')
        cols = [data[k][:].tolist() for k in ('evtid','trackid','parent_trackid','particle','ekin')]
        for i,tid,parent,pdg,energy in zip(*cols,strict=True):
            W.require(0<=i<n and tid not in trees[i] and 0<=parent<tid,'Use event-local track identities.')
            trees[i][tid] = parent,pdg,energy
    return trees


def assign(event, particles, tree, lines):
    roots = {}
    for j,p in enumerate((t for t in particles if t['propagate']),1):
        parent,pdg,energy = tree[j]
        W.require(not parent and pdg==p['pdg'] and math.isclose(p['energy_MeV'],energy,rel_tol=1e-12,abs_tol=1e-12)
                  and event['decay_track_by_primary_track'][str(j)]==p['track_id'],
                  'Keep the original decay-to-transport primary map.')
        label = 'other'
        if pdg==22:
            for index,line in enumerate(lines):
                lo,hi = line['window_keV']
                if lo<=1000*energy<=hi:
                    label = LABELS[index]
        roots[j] = label
    deposits = defaultdict(list)
    for step in event['steps']:
        tid = step['track_id']
        W.require(step['energy_keV']>0 and (tid not in tree or tree[tid][:2]==(step['parent_track_id'],step['particle_pdg'])),
                  'Use the saved positive Ge steps with their original identities.')
        while tid in tree and tid not in roots:
            tid = tree[tid][0]
        deposits[roots.get(tid,'unknown')].append(step['energy_keV'])
    ledger = {k:math.fsum(v) for k,v in deposits.items()}
    W.require(math.isclose(math.fsum(ledger.values()),event['truth_edep_keV'],rel_tol=1e-12),
              'Conserve full Ge deposited energy including non-line steps.')
    if 'unknown' in ledger:
        return 'unknown',ledger
    hits = [k for k in LABELS[:2] if k in ledger]
    return ('both' if len(hits)==2 else hits[0] if hits else 'other'),ledger


def column(position, records, donor, summary):
    n = position['initial_parent_count']
    run = read(position['transport'])
    W.require(n==donor['initial_parent_count']==summary['parents'] and n%2==0 and run['id']==position['id']
              and position['source_position_global_mm']==summary['position_mm'],'Use all original paired decays.')
    trees = tracks(run['raw'],n)
    measured = {}
    for item in records:
        r = read(item)
        k = r['record']['id']
        W.require(k not in measured and r['record']['block']==position['id'],'Keep one measured group per parent.')
        measured[k] = r,item
    weights,positive = [],[]
    joint = np.zeros((n,len(VARIABLES)))
    definitions = donor['source_contract']['diagnostic_lines']
    W.require([d['name'] for d in definitions]==['Ni60_1173.239','Ni60_1332.514'],'Use the two original line windows.')
    with bound(position['records']).open('rb') as rows,bound(position['emissions']).open('rb') as emissions:
        for i,(raw,source) in enumerate(zip(rows,emissions,strict=True)):
            row,guide = json.loads(raw),json.loads(source)
            event = row['transport_event']
            w = row['target_over_proposal']
            W.require(row['original_identity']==guide['original_identity']==[donor['library_id'],i]
                      and row['parent_id']==event['event_id']==guide['parent_id']==i
                      and w==guide['proposal']['target_over_proposal'] and 0<w<math.inf,
                      'Preserve each emitted decay and the original absolute importance weight.')
            weights.append(w)
            if not event['steps']:
                W.require(i not in measured,'A transport zero has no measured signal.')
                continue
            value,ref = measured.pop(i)
            flag = value['record']['triggered']
            label,ledger = assign(event,guide['particles'],trees[i],definitions)
            W.require(value['mass']==w/n and len(event['pulse_groups'])==1,
                      'Keep the one measured group and its weight over all parents.')
            outcome = 'unknown' if flag is None else 'triggered' if flag else 'quiet'
            positive.append(dict(parent=i,category=label,deposit_keV=ledger,outcome=outcome,mass=w/n,measured=ref))
            joint[i] = np.array([flag is True,label=='both',label=='both' and flag is True])*(w/n)
    W.require(len(weights)==n and not measured and n-len(positive)==summary['zeros']
              and math.isclose(float(joint[:,0].sum()),summary['mass'],rel_tol=1e-12)
              and math.isclose(math.fsum(r['mass'] for r in positive if r['outcome']=='unknown'),summary['missing'],
                               rel_tol=1e-12),'Reconcile the sealed trigger, zero and missing response masses.')
    groups = {}
    for name in LABELS:
        selected = [r for r in positive if r['category']==name]
        counts = Counter(r['outcome'] for r in selected)
        groups[name] = dict(parents=len(selected),mass=math.fsum(r['mass'] for r in selected),
                            counts=dict(counts),by_outcome={k:math.fsum(r['mass'] for r in selected if r['outcome']==k)
                                                         for k in ('triggered','quiet','unknown')})
    return dict(position_mm=summary['position_mm'],parents=n,zeros=summary['zeros'],groups=groups,
                trigger_mass=summary['mass'],unknown_mass=summary['missing']),dict(weights=weights,positive=positive),joint


def archive_column(cfg):
    full,linked = read(cfg['archive']),read(cfg['contact_archive'])
    summary = full['support']
    measured = read(linked['marks'])['column']
    n = summary['parents']
    W.require(read(full['declaration'])['archive']==cfg['contact_archive'] and n==measured['n']
              and summary['position_mm']==linked['source_mm'],'Keep the independent archive separate.')
    hits = sum(measured['marks'].values())
    both = summary['two_lines']
    triggered = summary['isolated'].get('triggered',0)
    W.require(hits+measured['quiet']+measured['unknown']==n and triggered<=both<=n,
              'Include every archive zero and incomplete current.')
    # For a single parent the product of any two different indicators
    # equals the joint hit indicator. Retain their covariance.
    p = np.array([hits,both,triggered],dtype=float)/n
    second = np.full((len(p),len(p)),triggered/n)
    np.fill_diagonal(second,p)
    return dict(position_mm=summary['position_mm'],parents=n,counts=summary['isolated'],both=both,
                triggers=hits,unknown=measured['unknown'],means=p.tolist(),covariance=((second-np.outer(p,p))/(n-1)).tolist())


def run(declaration,folder):
    cfg = read(declaration)
    aligned,matched = read(cfg['aligned']),read(cfg['cross'])
    W.require(cfg['kind']==KIND+'_declaration' and aligned['matched']==cfg['cross']
              and aligned['records'].keys().isdisjoint(matched['banks']),'Use one matched calibration.')
    summaries = {**matched['columns'],**aligned['columns']}
    records = {**matched['banks'],**aligned['records']}
    columns,ledgers,signals = {},{},{}
    guide = None
    for binding in cfg['transports']:
        transport = read(binding)
        current = read(read(transport['prepared'])['declaration'])
        if guide is None:
            guide = current
        W.require(current['orientation']=='balanced_offaxis' and all(current[k]==guide[k] for k in
                  ('source','orientation','isotropic_fraction','engine','seed','parents','build','producer')),
                  'Keep both original proposal strata and their paired donor.')
        donor = read(current['source'])
        for ref in transport['positions']:
            position = read(ref)
            key = position['id'].removeprefix('guided-')
            W.require(key not in columns and read(position['transport'])['prepared']==transport['prepared'],
                      'Retain the original source-to-position binding.')
            columns[key],ledgers[key],signals[key] = column(position,records[key],donor,summaries[key])
    W.require(columns.keys()==records.keys()==summaries.keys(),'Include every guided column exactly once.')
    keys = sorted(columns)
    x = np.column_stack([signals[k] for k in keys])
    cov = np.zeros((x.shape[1],x.shape[1]))
    for parity in (0,1):
        sample = x[parity::2]
        d = sample-sample.mean(axis=0)
        cov += len(sample)/(len(sample)-1)*(d.T@d)
    archive = archive_column(cfg)
    status = 'whole_parent_cascade_calibration'
    out = dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),status=status,order=keys,
               variables=VARIABLES,columns=columns,ledgers=ledgers,archive=archive,covariance=cov.tolist(),scope=cfg['scope'])
    save(folder/'COMPLETE.json',out)
    for k,v in columns.items():
        print(k,v['groups']['both'],v['groups']['unknown']['parents'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    args = parser.parse_args()
    path = args.declaration.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not (path.parent/'COMPLETE.json').exists(),'Keep this derived calibration local.')
    run(bind(path),path.parent)
