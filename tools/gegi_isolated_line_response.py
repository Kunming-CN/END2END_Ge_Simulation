"""Independent single-photon blocks for a fixed-direction source measurement."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import gegi_guided_cobalt as io

W,bind,bound,save=io.W,io.bind,io.bound,io.save
KIND='gegi_isolated_line_response_v1'


def read(item):
    return W.read(bound(item))


def _metadata(row):
    # The first precision-corrected study reuses its original detector
    # preparation. Ordinary mono-photon blocks carry it directly.
    ref=row['prepared'] if 'prepared' in row else read(row['previous'])['prepared']
    return read(ref)


def transport(declaration,folder):
    """Run each declared primary block once using the existing remage interface."""
    sys.path.insert(0,str(W.ROOT/'transport'))
    import gegi_source as source
    original=read(declaration)
    W.require(original['kind']=='gegi_isolated_line_holdout_v1_declaration'
              and len({c['selection']['seed'] for c in original['cases']})==len(original['cases'])
              and not (folder/'transport.json').exists(),'Keep independent, explicitly declared photon streams.')
    results=[]
    for case in original['cases']:
        sel=case['selection']
        W.require(sel['source']==source.SOURCE and case['id']==sel['name'],'Require a named mono-photon source.')
        checked=source.check(sel)
        target=folder/case['id']
        if not target.exists():
            source.prepare(sel,target,checked)
        W.require(W.read(target/'checked-plan.json')==checked and W.sha(target/'geometry.gdml')==original['geometry']['sha256'],
                  'Retain the original simulated position, line, seed and geometry.')
        if not (target/'run.json').exists():
            source.run(target)
        _,_,_,receipt=source.read_run(target)
        record=target/'observed.json'
        value=dict(case=case,declaration=declaration,prepared=bind(target/'prepared.json'),run=bind(target/'run.json'),
                   raw=dict(ref=(target/'truth.lh5').relative_to(W.ROOT).as_posix(),sha256=receipt['source_lh5_sha256']))
        if not record.exists():
            save(record,value)
        W.require(W.read(record)==value,'Preserve any completed independent block.')
        results.append(bind(record))
    save(folder/'transport.json',dict(declaration=declaration,results=results))


def export(declaration,folder):
    sys.path.insert(0,str(W.ROOT/'transport'))
    import gegi_source as source
    cfg=read(declaration)
    original=read(cfg['original'])
    transport=read(cfg['transport'])
    W.require(cfg['kind']==KIND+'_declaration' and not (folder/'batch.json').exists(),
              'Keep the original independent simulation and sealed batch.')
    folder.mkdir(parents=True,exist_ok=True)
    blocks=[]
    for case,item in zip(original['cases'],transport['results'],strict=True):
        row=read(item)
        meta=_metadata(row)
        W.require(row['case']==case and meta['selection']==case['selection']
                  and meta['source_id']==source.SOURCE and meta['files_sha256']['geometry.gdml']==original['geometry']['sha256']
                  and row['declaration']==transport['declaration'],'Use the corrected transport and unchanged detector.')
        file=folder/(case['id']+'.json')
        if not file.exists():
            positive=[]
            count=0
            for event in source.events(bound(row['raw']),meta,native_empty_uid_aliases=True):
                W.require(count==event['event_id']==event['initial_primary_id'],'Require every original primary.')
                count+=1
                if event['steps']:
                    positive.append({k:event[k] for k in ('event_id','initial_primary_id','energy_keV','steps','vertex')})
            W.require(count==meta['primary_count'] and count%2==0,'Use the full even exposure per block.')
            save(file,dict(declaration=declaration,transport=item,id=case['id'],primary_count=count,
                           source_id=meta['source_id'],positive=positive,producer=bind(Path(__file__))))
        data=W.read(file)
        W.require(data['declaration']==declaration and data['transport']==item,'Keep every original block.')
        blocks.append(dict(id=case['id'],records=bind(file),primary_count=data['primary_count'],groups=len(data['positive'])))
        print(case['id'],data['primary_count'],len(data['positive']),flush=True)
    save(folder/'batch.json',dict(kind=KIND+'_batch',declaration=declaration,blocks=blocks,
        native_reference=cfg['native_reference'],geometry=original['geometry'],producer=bind(Path(__file__))))


def native_batch(batch):
    """Only positive events need a drift group. The offset includes all zeros."""
    cfg=read(batch['declaration'])
    cases=read(cfg['original'])['cases']
    base=0
    parents=[]
    census={}
    model=None
    for block,case in zip(batch['blocks'],cases,strict=True):
        data=read(block['records'])
        meta=_metadata(read(data['transport']))
        if model is None:
            model=meta['model_contract']
        count=block['primary_count']
        W.require(model==meta['model_contract'] and data['declaration']==batch['declaration']
                  and data['id']==block['id']==case['id'] and data['primary_count']==count
                  and block['groups']==len(data['positive']) and case['id'] not in census,
                  'Keep separate original position and line blocks on the same detector.')
        last=-1
        for event in data['positive']:
            i=event['event_id']
            W.require(last<i<count and event['initial_primary_id']==i and event['vertex']['time']==0.,
                      'Preserve original photon ID and time.')
            last=i
            steps=event['steps']
            group=dict(original_group_id=0,onset_from_parent_ns=min(s['time_ns'] for s in steps),
                       expected_transport_steps=steps)
            parents.append(dict(parent_id=i,source_parent_identity=[block['id'],i],source_id=data['source_id'],
                parent_origin_absolute_ns=0.,transport_event=dict(event,event_id=base+i,transport_event_id=i),
                native_groups=[group],deposition_status='nonzero_deposit'))
        census[block['id']]=dict(primaries=count,positive=block['groups'],zero=count-block['groups'])
        base+=count
    return (dict(parents=parents,census=census,initial_parent_count=base),
            dict(provenance={'transport_inputs':{'geometry.gdml':batch['geometry']}},
                 model_contract=model,coordinate_transform=model['coordinate_transform']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',choices=('transport','export'),default='export')
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    target=args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local'),'Keep simulation records under .local.')
    (transport if args.stage=='transport' else export)(bind(args.declaration),target)
