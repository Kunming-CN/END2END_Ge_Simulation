"""Paired continuous readout of cobalt, initial barium and newly born cesium families."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

import numpy as np

import gegi_cs_family_clock as family
import gegi_spatial_paired_background as background
from gegi_spatial_inputs import W,bind,bound,read,save

KIND = 'gegi_cs_family_readout_v1'


def attach(stack,clock,protocol,schedules):
    stores = protocol['stores']
    W.require(not set(stores).intersection(clock['stores']),'Keep the original current stores distinct.')
    library = background.windows.reference.Library(stack,dict(clock,stores={**clock['stores'],**stores}))
    for law in schedules['laws']:
        for parent in law['families']:
            for group in parent['groups']:
                key = group['store'],group['event_id'],group['group_id']
                W.require(key not in library.marks,'Each Cs current needs a distinct native key.')
                library.marks[key] = group
    return library


def sources(block,old,points,counts):
    """The saved weighted recording determines the added cobalt list, including empty columns."""
    for point,n in zip(points,counts,strict=True):
        trace = read(block['recordings'][point])
        signals = trace.get('added',old['cobalt'][point])
        W.require(trace['schedule']==block['schedule'] and len(signals)==n
                  and trace['point']==(point if n else None),'Keep the effective cobalt inputs.')
        yield signals


def changed(folder,identity,old,extra,signals,library,live,settings):
    path = folder/(identity['view']+'-%02d-%s.json'%(identity['replicate'],identity['point']))
    if not path.exists():
        batch = dict(noise_seed=old['noise_seed'],background=old['background']+signals+extra)
        item = background.record(batch,library,live)
        result = background.angles.measure(item,*settings)
        save(path,dict(**identity,measured=item,result=result))
    item = W.read(path)
    W.require(all(item[k]==v for k,v in identity.items()),'Resume the original paired readout only.')
    return dict(record=bind(path),values=item['result']['values'])


def compare(folder,identity,row,addition,control,points,library,live,settings):
    baseline = np.asarray(row['background'])
    previous = np.vstack([baseline,baseline+row['changes']])
    extra = [g for f in addition['families'] for g in f['groups']]
    refs = []
    current = previous.copy()
    if extra:
        block = read(read(control['angular'])['block'])
        old = read(row['schedule'])
        W.require(block['role']=='training' and block['schedule']==row['schedule']==control['schedule']
                  and old['numpy']==np.__version__ and len(old['background'])==row['ba'],
                  'Use the original background, noise and training clock.')
        for j,signals in enumerate([[],*sources(block,old,points,row['co'])]):
            if j and not signals:
                refs.append(refs[0])
                current[j] = current[0]
                continue
            key = points[j-1] if j else 'zero-co'
            entry = changed(folder,dict(identity,point=key),old,extra,signals,library,live,settings)
            refs.append(entry['record'])
            current[j] = entry['values']
    delta = current-previous
    return dict(schedule=row['schedule'],replicate=row['replicate'],families=len(addition['families']),
                groups=len(extra),records=refs,counts=current.tolist(),delta=delta.tolist())


def run(declaration,folder):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    schedules = read(cfg['families'])
    protocol = read(schedules['declaration'])
    paired = read(protocol['paired'])
    origin = read(paired['declaration'])
    blank = read(origin['background'])
    prediction = read(read(read(origin['activity'])['declaration'])['prediction'])
    clock = read(paired['clock'])
    W.require(cfg['kind']==KIND+'_declaration' and schedules['kind']==family.KIND
              and protocol['paired']==cfg['paired'] and schedules['numpy']==np.__version__
              and paired['rates_per_s']==cfg['rates_per_s'] and protocol['cs_Bq']==cfg['cs_Bq'],
              'Use the original rates and training protocol.')
    _,templates,_,_ = background.angles.positions.sites.calibration.load(bound(prediction['center']))
    lines = prediction['settings']['incident_energies_keV']
    segments = read(prediction['segments'])['segments']
    todo = {a['schedule']['sha256']:a for a in schedules['schedules']}
    producer = bind(Path(__file__))
    banks = {}
    counts = Counter()
    with ExitStack() as stack:
        library = attach(stack,clock,protocol,schedules)
        for key,bank in paired['banks'].items():
            j = bank['pose']
            rows = []
            for row,link in zip(bank['rows'],blank['parts'][key],strict=True):
                addition = todo.pop(row['schedule']['sha256'])
                i = row['replicate']
                W.require((key,j,i,row['schedule'])==(addition['view'],addition['pose'],
                          addition['replicate'],addition['schedule']),'Use every Cs schedule once.')
                identity = dict(producer=producer,declaration=declaration,schedule=row['schedule'],
                                view=key,replicate=i,control=link)
                result = compare(folder,identity,row,addition,read(link) if addition['families'] else None,
                                 paired['points'],library,clock['live_ns'],(templates,lines,segments[j]))
                rows.append(result)
                if result['records']:
                    counts['changed_schedules'] += 1
                    counts['new_readouts'] += len({ref['sha256'] for ref in result['records']})
                    print(key,i,'signed trigger changes',list(map(sum,result['delta'])),flush=True)
                else:
                    counts['reused_schedules'] += 1
            delta = np.asarray([r['delta'] for r in rows])
            banks[key] = dict(pose=j,rows=rows,delta_totals=delta.sum(axis=0).tolist(),
                              changed_counts=(delta.sum(axis=2)!=0).sum(axis=0).tolist(),
                              changed_patterns=np.any(delta!=0,axis=2).sum(axis=0).tolist())
    W.require(not todo and len(schedules['schedules'])==sum(len(v['rows']) for v in banks.values())
              and counts==cfg['expected'],'Account for every original and changed schedule.')
    return dict(kind=KIND,declaration=declaration,producer=producer,counts=counts,banks=banks,
                columns=['zero-co',*paired['points']],labels=paired['labels'],scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Preserve completed paired readouts.')
    save(dest,run(bind(path),path.parent))
