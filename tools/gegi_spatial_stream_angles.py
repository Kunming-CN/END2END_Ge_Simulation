"""Joint measured cone patterns by entire continuous recording, conditional on the original detector calibration."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import numpy as np

import gegi_spatial_crossings as cones
import gegi_spatial_reference_windows as windows
import gegi_spatial_stream_positions as positions
from gegi_spatial_inputs import W, bind, bound, read, save, window_volts

KIND = 'gegi_spatial_stream_angles_v1'


def pattern(row,lines,segments):
    """Classify all viable pairings and orders together, without choosing a photon history."""
    if row['status']!='conditional_positions' or max(row['shape'])!=2:
        return 'other',[]
    modes = []
    for choice in row['alternatives']:
        wave = choice.get('waveform')
        if not wave:
            continue
        for fit in [wave['fit'],*wave['sampled_near_ties']]:
            modes.append(dict(center=fit['site_positions_mm'] if fit['optimizer_success'] else None,
                              orders=list(cones.angular.orders(fit['site_energies_keV'],lines))))
    return cones.classify(dict(status=row['status'],modes=modes),'center',segments)


def measure(record,templates,lines,segments):
    """Only the measured window and shared-context flag enter the fit."""
    rows = []
    counts = Counter(other=record['accepted']-len(record['windows']))
    for event in record['windows']:
        codes = None
        if event['window_status']=='captured':
            codes = np.rint(window_volts(event['measured'])/positions.digital._LSB_V).astype('<i2')
        shared = {event['id']} if event['shared_context'] else set()
        row = positions.reconstruct(event,shared,codes,templates,lines)
        label,hits = pattern(row,lines,segments)
        counts[label] += 1
        rows.append(dict(row,pattern=label,intersections=hits))
    W.require(counts['other']>=0 and len({r['id'] for r in rows})==len(rows)
              and sum(counts.values())==record['accepted'],'Retain each accepted trigger once per recording.')
    return dict(rows=rows,values=[counts[k] for k in cones.LABELS],accepted=record['accepted'],
                rejected=record['rejected'],status_counts=Counter(r['status'] for r in rows))


def build(declaration,folder):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    refs = read(cfg['windows'])
    split = read(read(refs['declaration'])['split'])
    clock = read(split['clock'])
    geometry = read(split['geometry'])
    angles = read(cfg['segments'])
    manifest,templates,_,digest = positions.sites.calibration.load(bound(cfg['center']))
    expected = [{side:dict(local_mm=[nodes[i]['local_mm'][j] for i in (0,-1)],
                           radius_mm=[nodes[i]['distance_mm'] for i in (0,-1)])
                 for side in ('left','right') for nodes in [geometry['profiles'][side]['nodes']]}
                for j in range(3)]
    for source in clock['stores'].values():
        plan = read(read(source)['plan'])
        W.require(plan['native_response_identity']==manifest['native_response_identity']
                  and plan['native_channels']==manifest['channels'],'Use the matching fields and readout channels.')
    W.require(cfg['kind']==KIND+'_declaration' and refs['kind']==windows.KIND
              and refs['producer']==bind(Path(windows.__file__)) and angles['kind']==cones.KIND
              and angles['labels']==list(cones.LABELS) and digest==cfg['center']['sha256']
              and angles['segments']==expected,
              'Use the original two finite segments, detector poses and sampling model.')
    settings = positions.sites.incidence.hypotheses.configuration(cfg['lines_keV'])
    lines = settings['incident_energies_keV']
    producer = bind(Path(__file__))
    counts,states,parts = Counter(),Counter(),{}
    for key,blocks in refs['parts'].items():
        parts[key] = []
        for i,link in enumerate(blocks):
            path = folder/f'{key}-{i:02d}.json'
            batch = read(link)
            if not path.exists():
                records = {k:measure(item,templates,lines,angles['segments'][batch['pose']])
                           for k,item in batch['records'].items()}
                save(path,dict(declaration=declaration,producer=producer,block=link,records=records))
            result = W.read(path)
            W.require(result['declaration']==declaration and result['producer']==producer and result['block']==link
                      and result['records'].keys()==batch['records'].keys(),'Preserve original paired schedules.')
            for item in result['records'].values():
                states.update(item['status_counts'])
                counts.update(records=1,windows=len(item['rows']),accepted=item['accepted'],rejected=item['rejected'],
                              angular=sum(item['values'][:-1]))
            parts[key].append(bind(path))
        print(key,dict(counts),flush=True)
    W.require(all(counts[k]==refs['counts'][k] for k in ('records','windows','accepted','rejected')),
              'Count unique records only once before mapping the paired position references.')
    return dict(kind=KIND,declaration=declaration,producer=producer,parts=parts,settings=settings,counts=counts,
                labels=cones.LABELS,states=states,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Keep the original calibration private.')
    save(dest,build(bind(path),path.parent))
