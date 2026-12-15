"""Supply the three missing aligned response columns for isolated range inference."""
from __future__ import annotations

import argparse
from contextlib import closing
import math
from pathlib import Path
import sqlite3

import gegi_archive_cobalt_marks as measured
import gegi_position_mark_range as estimator
from gegi_weighted_source_clock import W, bank, bind, bound, read, save

KIND = 'gegi_aligned_cobalt_response_v1'


def run(declaration,folder):
    cfg = read(declaration)
    for item in cfg['inputs']:
        bound(item)
    cal = read(cfg['baseline'])
    matched = read(cal['matched'])
    previous = read(matched['native'])
    native = read(cfg['native'])
    plan = read(native['plan'])
    transport = read(read(plan['library'])['transport'])
    guide = read(read(transport['prepared'])['declaration'])
    original = read(guide['original'])
    donor = read(guide['source'])
    template = read(cfg['template'])
    geo = read(cfg['geometry'])
    db = bound(native['plan']).parent/'native.sqlite'
    W.require(cfg['kind']==KIND+'_declaration' and guide['calibration']==cal['matched']
              and cal['producer']==bind(Path(estimator.__file__))
              and all(guide[k]==original[k] for k in ('source','orientation','isotropic_fraction','engine',
                                                        'seed','parents','build','producer'))
              and guide['orientation']=='balanced_offaxis' and cfg['template']==original['grid']
              and template['noise_seed'] is None and template['phase_ns']==0
              and template['trigger_profile']=='standard' and geo['roster']==cal['roster']
              and sum(geo['window_keV'])/2==cal['energy_scale_keV']
              and native['native_response_identity']==previous['native_response_identity']
              and plan['native_channels']==read(previous['plan'])['native_channels']
              and native['artifacts']['native.sqlite']==W.sha(db) and not native['new_field_solve']
              and not (folder/'COMPLETE.json').exists(),'Keep the original paired emissions and isolated response.')
    groups = {tuple(g['source_parent_identity']):g for g in plan['groups']}
    rows = {tuple(r['source_parent_identity']):r for r in native['records']}
    W.require(len(groups)==len(plan['groups'])==len(rows)==len(native['records']),
              'Keep each current on its original decay.')
    folder.mkdir(exist_ok=True,parents=True)
    columns = cal['columns']
    missing = {k for k,v in columns.items() if v['source']=='pilot'}
    summary = {}
    records = {}
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as connection:
        store = object.__new__(measured.model.counts.storage.Store)
        store.db,store.path = connection,db
        for item,ref in zip(guide['positions'],transport['positions'],strict=True):
            k = item['bank']
            loc = read(ref)
            W.require(k in missing and k not in records and loc['id']==item['id']=='guided-'+k
                      and loc['reference']==item['reference'] and loc['source_position_global_mm']==geo['positions_mm'][k]
                      and loc['initial_parent_count']==donor['initial_parent_count']==guide['parents'],
                      'Only replace the three pilot training columns in the derived calibration.')
            inputs = bank(loc,groups,donor['library_id'])
            marks,ids,weights,unknown = [],[],[],[]
            records[k] = []
            for event in inputs['marks']:
                row = rows.pop(tuple(event['parent']))
                W.require(row['event_id']==event['event_id'] and row['input_sha256']==event['input_sha256'],
                          'Preserve the original weighted group.')
                path = folder/f"parent-{row['event_id']}.json"
                if not path.exists():
                    signal = measured.measure(row,store,plan['native_channels'],template,geo['window_keV'])
                    save(path,dict(declaration=declaration,record=signal,mass=event['mass']))
                saved = W.read(path)
                value = saved['record']
                W.require(saved['declaration']==declaration and saved['mass']==event['mass']
                          and [value['block'],value['id']]==event['parent'],'Resume the declared parent.')
                records[k].append(bind(path))
                if value['triggered'] is None:
                    unknown.append(event['mass'])
                elif value['triggered']:
                    ids.append(value['id'])
                    weights.append(event['mass'])
                    marks.append(estimator.model.mark(dict(value,key=value['mark'])))
            total,unavailable = math.fsum(weights),math.fsum(unknown)
            W.require(total>0 and len(ids)==len(set(ids)),'Keep one measured first trigger per parent.')
            summary[k] = dict(position_mm=inputs['position_mm'],parents=inputs['n'],zeros=inputs['zero'],
                 prior_triggers=len(columns[k]['marks']),triggers=len(ids),unknown=len(unknown),mass=total,
                 missing=unavailable,effective_triggers=total**2/math.fsum(w*w for w in weights))
            columns[k] = dict(source='guided',n=inputs['n'],ids=ids,weights=weights,marks=marks,missing=unavailable)
    W.require(records.keys()==missing and not groups and not rows,'Use all and only the missing physical columns.')
    # All seven guided columns now contribute to a single paired influence
    # vector in estimator.variance. The archive and Ba pools are unchanged.
    producer = bind(Path(__file__))
    cal.update(aligned=declaration,aligned_producer=producer)
    target = folder/'calibration.json'
    if not target.exists():
        save(target,cal)
    W.require(W.read(target)==cal,'Resume only the original derived calibration.')
    save(folder/'COMPLETE.json',dict(kind=KIND,status='aligned_calibration',producer=producer,
         declaration=declaration,baseline=cfg['baseline'],matched=cal['matched'],native=cfg['native'],
         calibration=bind(target),columns=summary,records=records,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep calibration signals local.')
    run(bind(args.declaration),args.output.resolve())
