"""Score sealed mixed-source predictions using complete simulated parent histories."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import gegi_common_line_support as line

W, bind, bound, read, save = line.W, line.bind, line.bound, line.read, line.save
KIND = 'gegi_common_line_validation_v1'


def decision(region, key, fraction):
    if fraction>region['complete_through']:
        return 'unresolved_reference'
    # Cells are closed on the right. The first one also contains zero.
    return next(cell['status'] for cell in region['columns'][key]['bands'] if fraction<=cell['upper'])


def realized(archive, report, lines):
    """Read the full source stream only. No proximity links or trigger truth."""
    path = bound(archive)
    live = report['live_time_ns']
    source = report['identity']['source_config']
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        blocks = db.execute('SELECT block_index,manifest,manifest_sha256 FROM source_blocks ORDER BY block_index').fetchall()
        inputs = {(i,j):(t,status,json.loads(meta)) for i,j,t,status,meta in db.execute(
            'SELECT parent,group_id,onset_ns,status,metadata FROM input_groups')}
    totals = {k:Counter(parents=0,zero=0,nonzero=0,active=0,delayed_groups=0,active_groups=0,
                        line_parents=0,cascade=0,unknown_ancestry=0,other_only=0) for k in lines}
    seen = set()
    for index,(block,body,digest) in enumerate(blocks):
        folder = path.parent/'transport'/f'b{block:06d}'/'stream'
        manifest = read(dict(ref=(folder/'manifest.json').relative_to(W.ROOT).as_posix(),sha256=digest))
        W.require(manifest==json.loads(body) and manifest['block_index']==index==block
                  and manifest['source_contract']==source and manifest['initial_inventory_contract'] is None,
                  'Keep all original transport blocks and the empty initial state.')
        for k,counts in manifest['counts']['by_source'].items():
            totals[k].update({name:counts[name] for name in ('parents','zero','nonzero')})
        file = bound(dict(ref=(folder/'events.jsonl').relative_to(W.ROOT).as_posix(),sha256=manifest['events_sha256']))
        positive = Counter()
        with file.open('rb') as stream:
            for raw in stream:
                event = json.loads(raw)
                i,k = event['event_id'],event['source_id']
                origin = event['absolute_parent_time_ns']
                W.require(i not in seen and event['block_index']==index and 0<=origin<live
                          and all(s['absolute_time_ns']==origin+s['time_ns'] for s in event['steps']),
                          'Keep event identities and deposit clocks from transport.')
                seen.add(i)
                positive[k] += 1
                row = totals[k]
                for group in event['pulse_groups']:
                    onset,status,meta = inputs.pop((i,group['group_id']))
                    W.require(onset==origin+group['origin_time_ns'] and meta['source_id']==k
                              and meta['raw_row_indices']==group['row_indices']
                              and (onset>=live)==(status=='daughter_deposits_after_acquisition'),
                              'Match every delayed and processed group to its archive.')
                    row['delayed_groups' if onset>=live else 'active_groups'] += 1
                groups = line.classify(event,lines[k],live-origin)
                if not groups:
                    continue
                row['active'] += 1
                labels = {label for g in groups for label in g['first_ns']}
                matches = labels.intersection(d['name'] for d in lines[k])
                row['line_parents'] += int(bool(matches))
                row['cascade'] += int(set(line.CO)<=matches)
                row['unknown_ancestry'] += int('unknown' in labels)
                row['other_only'] += int(labels=={'other'})
                for name in matches:
                    row[name] += 1
        W.require(all(positive[k]==v['nonzero'] for k,v in manifest['counts']['by_source'].items()),
                  'Reconcile all positive parents by source in the original order.')
    expected = report['source']
    W.require(not inputs and len(seen)==expected['nonzero_parents']
              and all(v['parents']==v['zero']+v['nonzero'] for v in totals.values())
              and all(sum(v[k] for v in totals.values())==expected[name] for k,name in (
                  ('parents','initial_parents'),('zero','zero_deposit_parents'),
                  ('active_groups','complete_native_groups'),('delayed_groups','delayed_groups_after_acquisition'))),
              'Preserve every parent and every native or delayed group.')
    return len(blocks),{k:dict(v) for k,v in totals.items()}


def run(declaration, result, folder, cascade=None):
    cfg = read(declaration)
    sealed = read(result)
    measurement = read(cfg['single'])
    inputs = read(measurement['declaration'])
    prediction = read(cfg['line_support'])
    prior = read(prediction['declaration'])
    region = sealed['outcome']
    report = read(cfg['acquisition'])
    receipt = read(sealed['readout'])
    execution = read(cfg['execution'])
    W.require(cfg['kind']==KIND+'_declaration' and sealed['kind']=='gegi_common_readout_region_v1'
              and receipt['execution']==sealed['execution']==cfg['execution']
              and receipt['completed']==execution['needed'] and prior['plan']==execution['plan']
              and sealed['single']==prior['single']==cfg['single']
              and cfg['acquisition']==inputs['acquisition']==prior['acquisition'] and cfg['archive']==inputs['archive']
              and prediction['producer']==bind(Path(line.__file__)) and region['columns'].keys()==region['positions_mm'].keys()
              and all(read(ref)['bands']==region['columns'][key]['bands'] for key,ref in sealed['columns'].items()),
              'Seal the measured region and line predictions before any truth comparison.')
    bound(receipt['store'])
    cs = read(prior['cesium'])
    co = read(read(read(prior['cobalt'])['declaration'])['reference_library'])
    definitions = {s['source_id']:s['source_contract']['diagnostic_lines'] for s in (cs,co)}
    src = report['identity']['source_config']['sources']
    W.require([s['id'] for s in src]==list(definitions) and not report['source']['initial_daughter_decays'],
              'Only compare the original empty-daughter mixture.')
    fraction = src[0]['activity_Bq']/sum(s['activity_Bq'] for s in src)
    key, = [k for k,v in region['positions_mm'].items() if v==src[1]['position_global_mm']]
    assignment = prediction['support']['assignments']['as_configured']
    W.require(fraction==assignment['fraction'],'Keep the original configured mixture.')
    blocks,totals = realized(cfg['archive'],report,definitions)
    comparison = dict(status='simulation_truth_only',blocks=blocks,by_source=totals,configured_key=key,
                      configured_mm=region['positions_mm'][key],configured_fraction=fraction,
                      configured_decision=decision(region,key,fraction),scope=cfg['scope'])
    save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,region=result,producer=bind(Path(__file__)),
                                     comparison=comparison))
    manifest = dict(kind='gegi_source_study_v1',title='Simulated deposits after sealing the mixed-source estimate',
                    acquisition=dict(run_name=folder.name,report=cfg['acquisition'],candidate_archive=cfg['archive'],
                                     selected_original_trigger_ids=measurement['outcome']['candidate_ids']),
                    source_model='finite_whole_parent_mixed_count_stop',
                    source_points=[dict(id=k,source_mm=v) for k,v in region['positions_mm'].items()],
                    artifacts=[dict(role='single_acquisition_outcome',kind=measurement['kind'],
                                    title='Original observation',**cfg['single']),
                               dict(role='common_readout_region',kind=sealed['kind'],title='Sealed fraction region',**result),
                               dict(role='common_line_support',kind=prediction['kind'],title='Prior line prediction',**cfg['line_support']),
                               dict(role='common_line_validation',kind=KIND,title='Simulation truth only',**bind(folder/'COMPLETE.json'))],
                    stages=[],scope=cfg['scope'])
    if cascade:
        independent = read(cascade)
        W.require(read(independent['declaration'])['line_support']==cfg['line_support'],
                  'Keep the independent cascade calibration tied to the original forward model.')
        manifest['artifacts'].append(dict(role='common_cascade_support',kind=independent['kind'],
                                          title='Separate right-near cascade calibration',**cascade))
    save(folder/'study.json',manifest)
    print(comparison)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--region',type=Path,required=True)
    parser.add_argument('--cascade',type=Path)
    args = parser.parse_args()
    folder = args.declaration.resolve().parent
    W.require(folder.is_relative_to(W.ROOT/'.local') and not (folder/'COMPLETE.json').exists(),
              'Preserve the validation separately.')
    run(bind(args.declaration),bind(args.region),folder,bind(args.cascade) if args.cascade else None)
