"""Reduce sealed archived response blocks to isolated first-trigger marks."""
from __future__ import annotations

import argparse
from contextlib import closing
from pathlib import Path
import sqlite3

import numpy as np

import gegi_single_parent_matrix as model

W,read,bind,bound,save=model.W,model.read,model.bind,model.bound,model.save
KIND='gegi_archive_cobalt_marks_v1'


def measure(row,store,channels,template,window):
    index,local=row['source_parent_identity']
    result=dict(block=index,id=local,event_id=row['event_id'],native_status=row['native_status'],triggered=None)
    if not row['native_qualified']:
        return result
    event,signals=store.read(row['event_id'],row['group_id'],with_signals=True)
    group=event['input_group']
    W.require(group['source_parent_identity']==[index,local] and event['input_event_sha256']==row['input_sha256']
              and model.pulse.D.terminal_contacts_complete(event) and signals is not None,
              'Preserve original parent, source clock and terminal currents.')
    current=model.pulse.prepare_native(signals,channels,terminal_complete=True)
    t,codes=model.pulse.acquire([(current,group['group_origin_time_ns'],1.)],phase_ns=template['phase_ns'],noise_seed=None)
    data=model.pulse.reconstruct(t,codes,trigger_profile=template['trigger_profile'])
    result.update(triggered=bool(data['events']),triggers=len(data['events']),samples=len(t),
                  adc_sha256=model.counts.storage.sha(np.asarray(codes,dtype='<i2').tobytes()),flags=data['flags'])
    if data['events']:
        first=data['events'][0]
        info=model.energy.estimate_event_energy(first)
        value=info['energy_keV']
        if info['guard_contact_ids'] or 'guard_collection' in info['flags']:
            category='guard'
        elif value is None:
            category='missing'
        else:
            category='below' if value<window[0] else 'line' if value<window[1] else 'above'
        mask=sum(1<<(i-1) for i in first['step_contact_ids'])
        result.update(first_step_contacts=first['step_contact_ids'],energy_keV=value,
                      energy_flags=info['flags'],trigger_ns=first['trigger_time_ns'],mark=f'{category}/{mask:09x}')
    return result


def run(declaration,folder):
    cfg=read(declaration)
    plan=read(cfg['plan'])
    source=read(cfg['archive'])
    m=read(cfg['matrix'])
    template=read(cfg['template'])
    for item in cfg['inputs']:
        bound(item)
    key=source['case']
    W.require(cfg['kind']==KIND+'_declaration' and plan['declaration']==cfg['archive']
              and source['matrix']==cfg['matrix'] and m['positions_mm'][key]==plan['source_mm']
              and template['phase_ns']==0 and template['noise_seed'] is None and template['trigger_profile']=='standard'
              and not (folder/'COMPLETE.json').exists(),'Use only the original right-near isolated response.')
    native=bound(cfg['plan']).parent
    folder.mkdir(exist_ok=True,parents=True)
    parts,columns=[],[]
    for b in plan['blocks']:
        path=native/f"block-{b['index']:03d}"/'COMPLETE.json'
        if not path.exists():
            break
        ref=bind(path)
        batch=read(ref)
        target=folder/f"block-{b['index']:03d}.json"
        if not target.exists():
            W.require(batch['plan']==cfg['plan'] and batch['index']==b['index'] and batch['parents']==b['n']
                      and batch['positive']==b['positive'],'Keep each original sealed block.')
            file=bound(batch['store'])
            with closing(sqlite3.connect(file.as_uri()+'?mode=ro',uri=True)) as db:
                store=object.__new__(model.counts.storage.Store)
                store.db,store.path=db,file
                W.require(db.execute('SELECT 1 FROM completion').fetchone(),'Wait for the sealed native block.')
                rows=[measure(r,store,plan['native_channels'],template,m['line']['window_keV']) for r in batch['records']]
            col=model.column({r['id']:r for r in rows},b['n'])
            W.require(col['zero']==b['n']-b['positive'] and len(col['unknown_ids'])==b['positive']-batch['qualified']
                      and all(r['event_id']==b['offset']+r['id'] for r in rows),'Keep the original local and global IDs.')
            save(target,dict(declaration=declaration,producer=bind(Path(__file__)),native=ref,rows=rows,column=col))
        part=W.read(target)
        W.require(part['declaration']==declaration and part['native']==ref,'Resume from the same archived marks.')
        parts.append(bind(target))
        columns.append(part['column'])
    print('completed readout blocks',len(parts),flush=True)
    if len(parts)!=len(plan['blocks']) or not (native/'COMPLETE.json').exists():
        return
    receipt=bind(native/'COMPLETE.json')
    done=read(receipt)
    column=model.pool(columns)
    W.require(done['plan']==cfg['plan'] and column['n']==plan['parents'] and column['unknown']==done['unknown']
              and done['blocks']==[read(p)['native'] for p in parts],'Use all original archive parents once.')
    comparison={}
    for half in ('calibration','reserved'):
        old=m[half][key]
        comparison[half]=dict(known_triggers=sum(old['marks'].values()),n=old['n'],
                              unseen={k:v for k,v in old['marks'].items() if k not in column['marks']})
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,native=receipt,
         matrix=cfg['matrix'],position=key,parts=parts,column=column,summary=model.indicators(column['marks']),
         limits=model.limits(column,(1-m['confidence'])/(2*len(model.INDICATORS))),confidence=m['confidence'],
         comparison=comparison,status='single_position_archive_benchmark',scope=cfg['scope']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep measurement records under .local.')
    run(bind(args.declaration),folder)
