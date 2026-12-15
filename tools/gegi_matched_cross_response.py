"""Joint calibrated response at the four cross positions, paired by decay ordinal."""
from __future__ import annotations

import argparse
from contextlib import closing
import math
from pathlib import Path
import sqlite3

import numpy as np

import gegi_archive_cobalt_marks as measured
import gegi_marked_pose_range as model
from gegi_weighted_source_clock import W, bind, bound, read, save, bank, STORE

KIND = 'gegi_matched_cross_response_v1'


def collect(declaration, cfg, prior, folder):
    """Reuse both old measured banks and reduce the complementary currents once."""
    old = read(prior['guided'])
    original = read(old['declaration'])
    clock = read(old['clock'])
    first = read(read(clock['weighted_inputs'])['declaration'])
    original_guide = read(read(first['transport'])['prepared'])['declaration']
    old_guide = read(original_guide)
    template = read(original['template'])
    earlier = read(clock['stores'][STORE])
    previous = read(earlier['plan'])
    new = read(cfg['native'])
    plan = read(new['plan'])
    transport = read(read(plan['library'])['transport'])
    ref = read(transport['prepared'])['declaration']
    guide = read(ref)
    donor = read(guide['source'])
    matrix = read(clock['matrix'])
    db = bound(new['plan']).parent/'native.sqlite'
    W.require(guide['original']==original_guide and guide['calibration']==cfg['response']
              and all(guide[k]==old_guide[k] for k in ('source','orientation','isotropic_fraction','engine',
                                                       'seed','grid','parents','build','producer'))
              and guide['orientation']=='balanced_offaxis' and plan['importance_batch']
              and plan['native_channels']==previous['native_channels']
              and new['native_response_identity']==earlier['native_response_identity']
              and new['artifacts']['native.sqlite']==W.sha(db) and not new['new_field_solve']
              and template['noise_seed'] is None and template['phase_ns']==0
              and template['trigger_profile']=='standard','Keep the common emission library, detector and electronics.')
    groups = {tuple(g['source_parent_identity']):g for g in plan['groups']}
    rows = {tuple(r['source_parent_identity']):r for r in new['records']}
    W.require(len(groups)==len(plan['groups'])==len(rows)==len(new['records']),'Keep every native identity.')
    banks = {k:v['records'] for k,v in old['banks'].items()}
    folder.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as connection:
        store = object.__new__(measured.model.counts.storage.Store)
        store.db,store.path = connection,db
        for item,source in zip(guide['positions'],transport['positions'],strict=True):
            k = item['bank']
            position = read(source)
            W.require(k not in banks and position['id']==item['id']=='guided-'+k
                      and position['reference']==item['reference']
                      and position['source_position_global_mm']==matrix['local_positions_mm'][k]
                      and position['initial_parent_count']==donor['initial_parent_count'],
                      'Keep each physical position and all original decay ordinals.')
            inputs = bank(position,groups,donor['library_id'])
            banks[k] = []
            for mark in inputs['marks']:
                row = rows.pop(tuple(mark['parent']))
                W.require(row['input_sha256']==mark['input_sha256'] and row['event_id']==mark['event_id'],
                          'Use the original parent current and weight.')
                path = folder/f"parent-{row['event_id']}.json"
                if not path.exists():
                    record = measured.measure(row,store,plan['native_channels'],template,matrix['line']['window_keV'])
                    save(path,dict(declaration=declaration,mass=mark['mass'],record=record))
                saved = W.read(path)
                W.require(saved['declaration']==declaration and saved['mass']==mark['mass']
                          and [saved['record']['block'],saved['record']['id']]==mark['parent'],
                          'Resume only the matching measured parent.')
                banks[k].append(bind(path))
    W.require(not groups and not rows and banks.keys()==matrix['local_positions_mm'].keys(),
              'Include the complete cross-position roster.')
    return donor['initial_parent_count'],banks


def covariance(values,kernel):
    """Covariance traces for paired position sums within each alternating guide."""
    result = np.zeros((len(values),len(values)))
    for parity in (0,1):
        sample = values[:,parity::2,:]
        n = sample.shape[1]
        delta = sample-sample.mean(axis=1,keepdims=True)
        result += (n/(n-1))*np.einsum('aij,bij->ab',delta@kernel,delta)
    return result


def run(declaration,folder):
    cfg = read(declaration)
    for item in cfg['inputs']:
        bound(item)
    previous = read(cfg['response'])
    prior = read(previous['declaration'])
    cal = read(prior['calibration'])
    W.require(cfg['kind']==KIND+'_declaration' and previous['status']=='calibration_only'
              and not (folder/'COMPLETE.json').exists(),'Use the independent position calibration once.')
    n,banks = collect(declaration,cfg,prior,folder/'measured')
    order = sorted(banks)
    columns,marks,weights = {},[],[]
    for j,k in enumerate(order):
        unknown = []
        ids = set()
        first = len(marks)
        for ref in banks[k]:
            saved = read(ref)
            row = saved['record']
            i = row['id']
            W.require(0<=i<n and i not in ids and row['block']=='guided-'+k,
                      'A measured parent occurs once per position.')
            ids.add(i)
            if row['triggered'] is None:
                unknown.append(saved['mass'])
            elif row['triggered']:
                weights.append((j,i,saved['mass']))
                marks.append(model.mark(dict(row,key=row['mark'])))
        columns[k] = dict(position_mm=cal['positions'][k],parents=n,zeros=n-len(ids),unknown=len(unknown),
                          missing=math.fsum(unknown),triggers=len(marks)-first,offset=cal['offsets'][k])
    # Each vector includes the original absolute 1/N importance weight.
    y = np.zeros((len(order),n,len(marks)))
    for index,(j,i,w) in enumerate(weights):
        y[j,i,index] = w
    kernel = model.kernel(marks,cal['energy_scale_keV'],False)
    totals = y.sum(axis=1)
    mass = totals.sum(axis=1)
    W.require(bool(np.all(mass>0)), 'Each conditional distribution needs measured triggers.')
    for k,v in zip(order,mass,strict=True):
        columns[k]['mass'] = float(v)
    offsets = np.array([columns[k]['offset'] for k in order])
    gram = totals@kernel@totals.T
    absolute = covariance(y,kernel)
    # Influence of each parent on the conditional mean, including the
    # random denominator. Untriggered parents remain in the paired strata.
    shape = (y-y.sum(axis=2,keepdims=True)*(totals/mass[:,None])[:,None,:])/mass[:,None,None]
    conditional = covariance(shape,kernel)
    contrasts = []
    for a,b in cfg['pairs']:
        v = np.zeros(len(order))
        v[order.index(a)],v[order.index(b)] = -1.,1.
        result = dict(first=a,second=b)
        for name,scale,cov in [('response',offsets,absolute/np.outer(offsets,offsets)),('shape',mass,conditional)]:
            d = v/scale
            distance = math.sqrt(max(0.,float(d@gram@d)))
            shift = sum(columns[k]['missing']/(scale[order.index(k)]+(columns[k]['missing'] if name=='shape' else 0.))
                        for k in (a,b))
            result[name] = dict(distance=distance,sampling_rms=math.sqrt(max(0.,float(v@cov@v))),
                                completion=[max(0.,distance-shift),distance+shift])
        contrasts.append(result)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='matched_calibration',declaration=declaration,
         producer=bind(Path(__file__)),response=cfg['response'],native=cfg['native'],order=order,
         columns=columns,banks=banks,gram=gram.tolist(),absolute_covariance=absolute.tolist(),
         shape_covariance=conditional.tolist(),contrasts=contrasts,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep calibration signals local.')
    run(bind(args.declaration),args.output.resolve())
