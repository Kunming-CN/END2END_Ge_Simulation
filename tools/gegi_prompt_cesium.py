"""Use the archived full Cs-137 exposure with a finite mixed recording clock."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import gegi_isolated_line_response as io

W,bind,bound,read,save=io.W,io.bind,io.bound,io.read,io.save
KIND='gegi_prompt_cesium_v1'


def prepare(declaration,folder):
    cfg=read(declaration)
    campaign=read(cfg['campaign'])
    activity=read(cfg['activity'])
    base=read(read(activity['declaration'])['reference'])
    source=read(base['declaration'])
    ref=read(source['cesium'])
    template=read(ref['provenance']['transport_inputs']['prepared.json'])
    report=read(source['acquisition'])
    live=report['live_time_ns']
    key=cfg['source_group']
    W.require(cfg['kind']==KIND+'_declaration' and key=='cs137-left'
              and template['source_id']=='cs137_point_decay_v1'
              and not (folder/'batch.json').exists(),'Keep the independent forward cesium roster.')
    for item in cfg['inputs']:
        bound(item)
    expected=campaign['groups'][key]
    folder.mkdir(parents=True,exist_ok=True)
    blocks=[]
    offset=positive=groups=early=0
    seeds=set()
    for i,item in enumerate(cfg['blocks']):
        path=bound(item)
        done=W.read(path)
        ident=done['identity']
        batch=ident['batch']
        W.require(campaign['chunks'][str(ident['chunk_index'])]==item['sha256'] and batch['batch_index']==i
                  and batch['global_initial_offset']==offset and batch['radiation_seed'] not in seeds,
                  'Retain the entire ordered campaign before response selection.')
        seeds.add(batch['radiation_seed'])
        def file(name):
            return bound(dict(ref=(path.parent/name).relative_to(W.ROOT).as_posix(),
                              sha256=done['artifacts'][name]['sha256']))
        meta=W.read(file('transport/prepared.json'))
        manifest=W.read(file('transport/stream/manifest.json'))
        n=batch['primary_count']
        archive=done['archives']['transport/stream/events.jsonl']
        W.require(all(meta[k]==template[k] for k in ('source_contract','model_contract','coordinate_transform',
                  'material_tables','runtime','clock_policy','source_position_global_mm'))
                  and manifest['geometry_sha256']==template['files_sha256']['geometry.gdml']
                  and manifest['primary_count']==n==meta['primary_count']
                  and manifest['seed']==batch['radiation_seed']==meta['seed']
                  and manifest['events_sha256']==archive['original_sha256'],
                  'Use the original geometry, nuclear decay law, parent timing and positive-deposit stream.')
        dest=folder/f'block-{i:03d}.json'
        if not dest.exists():
            rows=[]
            last=-1
            with gzip.open(file('transport/stream/events.jsonl.gz'),'rb') as f:
                for line in f:
                    e=json.loads(line)
                    j=e['event_id']
                    W.require(last<j<n and e['initial_primary_id']==j and e['steps'] and e['vertex']['time']==0.
                              and e['source_id']==template['source_id'],'Preserve every original positive cesium parent.')
                    last=j
                    delays=[g['origin_time_ns'] for g in e['pulse_groups']]
                    W.require(delays and min(delays)>=0,'Keep parent-relative group onset times.')
                    rows.append(dict(local_id=j,delays_ns=delays,event=e if min(delays)<live else None))
            save(dest,dict(declaration=declaration,original=item,offset=offset,parents=n,positive=rows))
        data=W.read(dest)
        W.require(data['declaration']==declaration and data['original']==item and data['offset']==offset
                  and len(data['positive'])==manifest['event_storage']['nonzero_primaries'],
                  'Retain late parents and original zero mass.')
        offset+=n
        positive+=len(data['positive'])
        groups+=sum(len(r['delays_ns']) for r in data['positive'])
        early+=sum(t<live for r in data['positive'] for t in r['delays_ns'])
        blocks.append(bind(dest))
    W.require((offset,positive,groups)==tuple(expected[k] for k in ('initial_primaries','nonzero_primaries','pulse_groups')),
              'Keep all declared initial parents and physical groups, independent of collection status.')
    census=dict(parents=offset,zeros=offset-positive,positive=positive,groups=groups,early=early,late=groups-early)
    save(folder/'batch.json',dict(kind=KIND+'_batch',declaration=declaration,blocks=blocks,census=census,
         reference=source['cesium'],native_reference=cfg['native_reference'],live_time_ns=live,producer=bind(Path(__file__))))
    print(census)


def native_batch(batch):
    ref=read(batch['reference'])
    parents=[]
    for i,item in enumerate(batch['blocks']):
        block=read(item)
        for row in block['positive']:
            e=row['event']
            if e is None:
                continue
            local=row['local_id']
            e['transport_event_id']=local
            e['event_id']=block['offset']+local
            steps={s['raw_row_index']:s for s in e['steps']}
            groups=[dict(original_group_id=g['group_id'],onset_from_parent_ns=g['origin_time_ns'],
                         expected_transport_steps=[steps[k] for k in g['row_indices']]) for g in e['pulse_groups']]
            parents.append(dict(parent_id=e['event_id'],source_parent_identity=[f'cs137-left-b{i:06d}',local],
                source_id=e['source_id'],parent_origin_absolute_ns=0.,transport_event=e,native_groups=groups,
                deposition_status='nonzero_deposit'))
    return dict(parents=parents,initial_parent_count=batch['census']['parents'],census=batch['census'],
                live_time_ns=batch['live_time_ns']),ref


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep the archived parent inputs under .local.')
    prepare(bind(args.declaration),folder)
