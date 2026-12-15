"""Background-only controls paired to the original training clocks and noise histories."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

import numpy as np

import gegi_spatial_stream_angles as angles
from gegi_spatial_inputs import W,bind,bound,read,save

KIND = 'gegi_spatial_paired_background_v1'
windows = angles.windows


def record(batch,library,live):
    """A first Ba-only readout on an existing schedule. Keep the entire digital record."""
    observer = windows.recording.spatial.Windows(library.layout)
    stream = windows.stream.StreamingReadout(noise_seed=batch['noise_seed'],on_readout_context=observer)
    for row in sorted(batch['background'],key=lambda r:r['onset_ns']):
        stream.advance(row['onset_ns'])
        stream.push(library.pulse(row),row['onset_ns'])
    stats = stream.finalize(live)
    snapshot = observer.snapshot(stats)
    shared = {i for span in snapshot['overlap'] if len(span['ids'])>1 for i in span['ids']}
    chosen = [dict(r,shared_context=r['id'] in shared) for r in snapshot['rows']
              if r['rejection'] is None and windows.eligible(r['measured'])]
    return dict(accepted=stats['accepted_trigger_count'],rejected=stats['rejected_rise_count'],windows=chosen,
                readout=stats,spatial=snapshot)


def control(row,original,stored,library,live,templates,lines,segments):
    batch = read(row['schedule'])
    W.require(batch['numpy']==np.__version__ and len(batch['background'])==row['ba']
              and original['schedule']==row['schedule'],'Keep the same initial inventory and noise sequence.')
    if row['background_record']:
        link = row['background_record']
        W.require(read(link)['point'] is None,'Require a pure background trace.')
        return dict(origin='existing',record=link,result=stored[link['sha256']])
    # An original empty Co column may have been superseded by a weighted signal.
    empty = {k:v for k,v in original['recordings'].items() if not batch['cobalt'][k]}
    if empty:
        key,link = next(iter(empty.items()))
        W.require(all(v==link for v in empty.values()),'Use a single shared background trace.')
        block = dict(schedule=row['schedule'],recordings={key:link})
        item = windows.recover(block,library,live)['records'][link['sha256']]
        source = dict(origin='original',record=link)
    else:
        item = record(batch,library,live)
        source = dict(origin='new',record=None)
    return dict(**source,measured=item,result=angles.measure(item,templates,lines,segments))


def run(declaration,folder):
    cfg = read(declaration)
    for f in cfg['software']:
        bound(f)
    support = read(cfg['activity'])
    prediction = read(read(support['declaration'])['prediction'])
    source = read(read(prediction['declaration'])['angles'])
    clock = read(support['clock'])
    original = read(cfg['original'])
    W.require(cfg['kind']==KIND+'_declaration' and source['kind']==angles.KIND
              and source['producer']==bind(Path(angles.__file__)) and clock['base_clock']==cfg['base_clock']==original['clock']
              and prediction['settings']==source['settings'],'Keep the training clocks and measured angular model.')
    _,templates,_,_ = angles.positions.sites.calibration.load(bound(prediction['center']))
    lines = prediction['settings']['incident_energies_keV']
    segments = read(prediction['segments'])['segments']
    producer = bind(Path(__file__))
    counts,parts,summary = Counter(),{},{}
    with ExitStack() as stack:
        library = windows.reference.Library(stack,clock)
        for key,group in support['groups'].items():
            parts[key] = []
            values = []
            for row in group:
                i = row['replicate']
                target = folder/f'{key}-{i:02d}.json'
                ident = dict(declaration=declaration,producer=producer,schedule=row['schedule'],view=key,replicate=i,
                             angular=source['parts'][key][i])
                if not target.exists():
                    stored = read(ident['angular'])['records']
                    item = control(row,original['parts'][key][i],stored,library,clock['live_ns'],templates,lines,
                                   segments[row['pose']])
                    save(target,dict(**ident,**item))
                item = W.read(target)
                W.require(all(item[k]==v for k,v in ident.items()),'Resume the same background controls.')
                parts[key].append(bind(target))
                counts[item['origin']] += 1
                result = item['result']
                counts.update(accepted=result['accepted'],rejected=result['rejected'],angular=sum(result['values'][:-1]))
                values.append(result['values'])
            law = clock['views'][key]['background']
            summary[key] = dict(schedules=len(values),no_missing=law['no_missing'],
                                totals=np.sum(values,axis=0).tolist(),record_sd=np.std(values,axis=0,ddof=1).tolist())
            print(key,dict(counts),flush=True)
    W.require(all(counts[k]==v for k,v in cfg['expected'].items()),'Account for every reused and new control.')
    return dict(kind=KIND,declaration=declaration,producer=producer,parts=parts,counts=counts,summary=summary,
                labels=source['labels'],scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Preserve sealed background inputs.')
    save(dest,run(bind(path),path.parent))
