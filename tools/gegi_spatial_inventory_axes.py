"""Apply the frozen two-cell transverse estimator to the original initial Ba inventory."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import gegi_spatial_axes as axes
from gegi_spatial_inputs import W, bind, bound, read, save

KIND = 'gegi_spatial_inventory_axes_v1'


def build(declaration):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    original = read(cfg['axes'])
    method = read(original['declaration'])
    inventory = read(cfg['background'])
    W.require(cfg['kind']==KIND+'_declaration' and original['producer']==bind(Path(axes.__file__))
              and original['sites']==read(inventory['declaration'])['sites'],
              'Use the matched inventory and the original transverse estimator.')
    templates,banks,missing,source = axes.corrections(method)
    W.require(source['sites']==original['sites'] and sorted(banks)==list(map(tuple,original['cells']))
              and missing==original['unavailable_native_ids'],'Preserve identical strip support and native failures.')
    columns = {}
    totals = Counter()
    for group in inventory['donors']:
        pooled = sum(inventory['columns'][key]['denominator'] for key in group)
        for key in group:
            old = inventory['columns'][key]
            rows = []
            for record in old['rows']:
                if record['status']!='conditional_positions':
                    continue
                W.require(record['block']==old['block'] and record['component']=='inventory',
                          'Match the original donor, waveform and parent.')
                row = axes.measured(dict(record,mass=1/pooled),record,templates,banks)
                outcomes = [m['status'] for branch in row['alternatives'] for m in branch['modes']]
                totals.update(outcomes)
                totals['parents'] += 1
                totals['all_estimated' if outcomes and set(outcomes)=={'estimated'} else 'partial_or_unknown'] += 1
                rows.append(row)
            W.require(len(rows)==old['counts'].get('conditional_positions',0)
                      and len({r['parent'] for r in rows})==len(rows),'Keep the original conditional parents once.')
            columns[key] = dict(block=old['block'],denominator=old['denominator'],pooled=pooled,rows=rows)
    W.require(columns.keys()==inventory['columns'].keys() and totals['parents']==inventory['counts']['conditional_positions'],
              'Retain all initial inventory exposures and original parent counts.')
    return dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),columns=columns,
                donors=inventory['donors'],counts=totals,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Preserve existing results.')
    result = build(bind(path))
    save(target,result)
    print(result['counts'])
