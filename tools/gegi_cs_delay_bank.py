"""Whole Cs-137 parent delays in the two additional detector frames."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

from gegi_isolated_line_response import W,bind,read,save

KIND = 'gegi_cs_delay_bank_v1'


def transport_block(work):
    declaration,folder,case = work
    target = folder/case['id']
    result = target/'delays.json'
    cfg = read(declaration)
    if result.exists():
        prior = W.read(result)
        W.require(prior['declaration']==declaration and prior['case']==case,'Keep the original parent block.')
        return bind(result)
    sys.path.insert(0,str(W.ROOT/'transport'))
    import gegi_source as source
    template = read(cfg['template'])
    selection = dict(template['selection'],name=case['id'],source_position_mm=case['source_mm'],
                     seed=case['seed'],primary_count=case['parents'])
    directory = target/'transport'
    if not directory.exists():
        source.prepare(selection,directory,source.check(selection))
    meta = W.read(directory/'prepared.json')
    W.require(meta['selection']==selection and meta['source_id']==template['source_id']=='cs137_point_decay_v1'
              and meta['source_contract']==dict(template['source_contract'],position_global_mm=case['source_mm'])
              and meta['files_sha256']['geometry.gdml']==template['files_sha256']['geometry.gdml']
              and all(meta[k]==template[k] for k in ('model_contract','material_tables','runtime','clock_policy')),
              'Change only the independent seeds and the detector-relative source coordinates.')
    if not (directory/'run.json').exists():
        receipt = source.run(directory)
    else:
        receipt = source.read_run(directory)[-1]
    counts = receipt['counts']
    rows = []
    parents = 0
    for event in source.events(directory/'truth.lh5',meta):
        W.require(event['event_id']==event['initial_primary_id']==parents and event['vertex']['time']==0.,
                  'Preserve parent order and original daughter delays.')
        parents += 1
        if not event['steps']:
            continue
        delays = [g['origin_time_ns'] for g in event['pulse_groups']]
        W.require(delays and min(delays)>=0,'Missing physical onset.')
        rows.append(dict(local_id=event['event_id'],delays_ns=delays,
                         event=event if min(delays)<cfg['live_ns'] else None))
    W.require(parents==case['parents']==counts['initial_primaries']
              and [r['local_id'] for r in rows]==counts['nonzero_event_ids']
              and sum(len(r['delays_ns']) for r in rows)==counts['pulse_groups'],
              'Require the full decay population, including zero-deposit parents.')
    ref = save(result,dict(declaration=declaration,case=case,parents=parents,positive=rows,
                           run=bind(directory/'run.json'),prepared=bind(directory/'prepared.json')))
    print(case['id'],parents,len(rows),sum(r['event'] is not None for r in rows),flush=True)
    return ref


def run(declaration,folder):
    cfg = read(declaration)
    W.require(cfg['kind']==KIND+'_declaration' and cfg['producer']==bind(Path(__file__))
              and not (folder/'COMPLETE.json').exists(),'Use the declared delay inputs once.')
    for ref in cfg['software']:
        read_path = W.safe_path(W.ROOT,ref['ref'])
        W.require(bind(read_path)==ref,'Use the declared source and transport implementation.')
    cases = cfg['cases']
    W.require(len({r['id'] for r in cases})==len({r['seed'] for r in cases})==len(cases)
              and all(r['id'].isascii() and r['id'].replace('-','').isalnum() for r in cases),
              'Keep each independent calibration block distinct.')
    jobs = [(declaration,folder,case) for case in cases]
    with ProcessPoolExecutor(max_workers=cfg['workers']) as pool:
        blocks = list(pool.map(transport_block,jobs[:cfg['workers']]))
        blocks.extend(pool.map(transport_block,jobs[cfg['workers']:]))
    save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,blocks=blocks,archive=cfg['archive']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local'),'Keep simulation outputs in the project data folder.')
    run(bind(path),path.parent)
