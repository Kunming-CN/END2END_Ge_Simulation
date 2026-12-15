"""Isolated Co-60 parent blocks on a finite source grid."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import gegi_isolated_line_response as lines

W,bind,read,save=lines.W,lines.bind,lines.read,lines.save
KIND='gegi_decay_position_v1'


def transport(declaration,folder):
    """Reuse an existing full native block and generate missing positions only."""
    sys.path.insert(0,str(W.ROOT/'transport'))
    import gegi_source as source
    import gegi_parent_history_input as parents
    cfg=read(declaration)
    old=read(cfg['reference_library'])
    inputs=old['provenance']['transport_inputs']
    base=read(inputs['prepared.json'])['selection']
    cases=cfg['cases']
    W.require(cfg['kind']==KIND+'_declaration' and old['source_id']=='co60_point_decay_v1'
              and len({r['seed'] for r in cases}|{base['seed']})==len(cases)+1
              and len({r['id'] for r in cases}|{old['library_id']})==len(cases)+1
              and len({tuple(r['source_mm']) for r in cases}|{tuple(base['source_position_mm'])})==len(cases)+1
              and not (folder/'batch.json').exists(),'Use new independent cobalt positions.')
    blocks=[]
    for case in cases:
        key=case['id']
        W.require(key.isascii() and key.replace('-','').isalnum(),'Use a simple block name.')
        dest=folder/key
        directory=dest/'transport'
        selection=dict(base,name=key,source_position_mm=case['source_mm'],seed=case['seed'])
        if not directory.exists():
            source.prepare(selection,directory,source.check(selection))
        W.require(W.read(directory/'checked-plan.json')['selection']==selection
                  and W.sha(directory/'geometry.gdml')==inputs['geometry.gdml']['sha256'],
                  'Preserve position, clock, geometry, seed and parent count.')
        if not (directory/'run.json').exists():
            source.run(directory)
        local=dest/'input.json'
        parents.declare(W.ROOT,directory,local,library_id=key)
        lib=parents.export_completed(W.ROOT,bind(local),dest/'library')
        W.require(lib['source_position_global_mm']==case['source_mm'] and lib['seed']==case['seed']
                  and lib['initial_parent_count']==old['initial_parent_count'],'Keep the complete parent roster.')
        blocks.append(bind(dest/'library/library.json'))
        print(key,lib['census'],flush=True)
    save(folder/'batch.json',dict(kind=KIND+'_batch',declaration=declaration,blocks=blocks,
         native_reference=cfg['native_reference'],producer=bind(Path(__file__))))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep source records under .local.')
    transport(bind(args.declaration),folder)
