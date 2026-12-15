"""Read weighted off-axis cobalt parents with the original isolated electronics."""
from __future__ import annotations

import argparse
from contextlib import closing
import math
from pathlib import Path
import sqlite3

import gegi_archive_cobalt_marks as measured
from gegi_weighted_source_clock import STORE, W, bind, bound, read, save

KIND = 'gegi_weighted_contact_response_v1'


def run(declaration, folder):
    cfg = read(declaration)
    for item in cfg['inputs']:
        bound(item)
    clock = read(cfg['clock'])
    prepared = read(clock['weighted_inputs'])
    template = read(cfg['template'])
    native = read(clock['stores'][STORE])
    plan = read(native['plan'])
    db = bound(native['plan']).parent/'native.sqlite'
    matrix = read(clock['matrix'])
    W.require(cfg['kind']==KIND+'_declaration' and native['plan']==prepared['native_plan']
              and W.sha(db)==native['artifacts']['native.sqlite'] and template['phase_ns']==0
              and template['trigger_profile']=='standard' and template['noise_seed'] is None
              and not (folder/'COMPLETE.json').exists(),'Use the original isolated electronics and guided stores.')
    folder.mkdir(parents=True,exist_ok=True)
    rows = {tuple(r['source_parent_identity']):r for r in native['records']}
    outputs = {}
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as connection:
        store = object.__new__(measured.model.counts.storage.Store)
        store.db,store.path = connection,db
        for key in prepared['banks']:
            bank = clock['co'][key]
            parts, triggered, unknown = [], [], []
            for mark in bank['marks']:
                row = rows.pop(tuple(mark['parent']))
                index = mark['parent'][1]
                W.require(row['event_id']==mark['event_id'] and row['input_sha256']==mark['input_sha256']
                          and mark['mass']==bank['weights'][index]/bank['n']
                          and mark['qualified']==row['native_qualified'],'Keep the weighted parent and current together.')
                path = folder/f"parent-{row['event_id']}.json"
                if not path.exists():
                    record = measured.measure(row,store,plan['native_channels'],template,matrix['line']['window_keV'])
                    save(path,dict(declaration=declaration,mass=mark['mass'],record=record))
                saved = W.read(path)
                event = saved['record']
                W.require(saved['declaration']==declaration and saved['mass']==mark['mass']
                          and [event['block'],event['id']]==mark['parent'],'Resume the original measured parent.')
                parts.append(bind(path))
                if event['triggered'] is None:
                    unknown.append(mark['mass'])
                elif event['triggered']:
                    triggered.append((mark['mass'],set(event['first_step_contacts'])))
            missing = math.fsum(unknown)
            def envelope(contact):
                total = math.fsum(w for w,ids in triggered if contact is None or contact in ids)
                return [total,total+missing]
            W.require(bank['zero']+len(parts)==bank['n']==len(bank['weights']),
                      'Keep the original physical zeros and denominator.')
            outputs[key] = dict(position_mm=bank['position_mm'],parents=bank['n'],zeros=bank['zero'],
                records=parts,triggered=len(triggered),unknown=len(unknown),unknown_mass=missing,
                trigger_mass=envelope(None),contact_mass=[envelope(i) for i in range(1,35)])
            print(key,len(triggered),len(unknown),envelope(None),flush=True)
    W.require(not rows,'All guided currents must be accounted for.')
    save(folder/'COMPLETE.json',dict(kind=KIND,status='isolated_offaxis_response',declaration=declaration,
         producer=bind(Path(__file__)),clock=cfg['clock'],banks=outputs,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep measured parents local.')
    run(bind(args.declaration),args.output.resolve())
