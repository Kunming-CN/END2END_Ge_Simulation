"""Apply the frozen isolated estimators to the paired source with shared Ba readout."""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path

import gegi_interior_measurement as isolated
import gegi_measured_mark_range as marked
from gegi_paired_interior import KIND, W, bind, bound, fixed, read, save


def combine(transport, co_native, right_marks, folder):
    source = read(transport)
    cfg = read(source['declaration'])
    pair = read(cfg['pair'])
    previous = read(right_marks)
    right_fit = read(previous['count_fit'])
    old = read(right_fit['measurement'])
    calibration = read(cfg['calibration'])
    for item in cfg['inputs']:
        bound(item)
    W.require(source['kind']==KIND+'_transport' and old['transport']==source['right']==pair['right']
              and previous['calibration']==pair['marked'] and right_fit['calibration']==cfg['calibration']
              and right_fit['response']==cfg['response'] and old['fields']==list(isolated.inference.FIELDS)
              and old['seconds']==read(cfg['cobalt'])['exposure_seconds']
              and read(co_native)['native_response_identity']==read(old['ba_native'])['native_response_identity'],
              'Use the same initial Ba measurement, detector and sealed estimators.')
    clocks = {row['id']:row['births_ns'] for row in read(source['co_schedule'])['exposures']}
    W.require(list(clocks)==old['views'],'Preserve all three original view IDs and their order.')
    folder.mkdir(exist_ok=True,parents=True)
    co = isolated.reduce_store(co_native,source,'co',clocks,read(cfg['template']),calibration['window_keV'],folder)
    ba = old['columns']['ba']
    matrix = isolated.marks.model
    counts = []
    for key in old['views']:
        col = matrix.pool([co[key],ba['ba-'+key]])
        classes = matrix.indicators(col['marks'])
        counts.append([classes[c] for c in matrix.CATEGORIES]+[col['unknown']])
    return fixed(folder/'COMPLETE.json',dict(kind=isolated.KIND+'_measurement',producer=bind(Path(__file__)),
                 transport=transport,co_native=co_native,ba_native=old['ba_native'],right_marks=right_marks,
                 columns=dict(co=co,ba=ba),counts=counts,seconds=old['seconds'],fields=old['fields'],views=old['views']))


def records(measurement):
    """Read original Ba rows by their right-hand bindings without duplicating event files."""
    data = read(measurement)
    right = read(data['right_marks'])
    n_ba = len(read(data['ba_native'])['records'])
    ba_refs = right['records'][-n_ba:] if n_ba else []
    folder = bound(measurement).parent
    co_refs = [bind(folder/f'co-{r["event_id"]}.json') for r in read(data['co_native'])['records']]
    inputs = {key:dict(triggers=[],unknown=0) for key in data['views']}
    for isotope,parts in (('co',co_refs),('ba',ba_refs)):
        native = data[isotope+'_native']
        seen = {name:Counter() for name in data['columns'][isotope]}
        missing = {name:[] for name in seen}
        for item,ref in zip(read(native)['records'],parts,strict=True):
            saved = read(ref)
            r = saved['record']
            name,i = item['source_parent_identity']
            W.require(saved['native']==native and [r['block'],r['id']]==[name,i]
                      and r['event_id']==item['event_id'],'Keep every first mark on its original parent.')
            view = inputs[name if isotope=='co' else name.removeprefix('ba-')]
            if r['triggered'] is None:
                missing[name].append(i)
                view['unknown'] += 1
            elif r['triggered']:
                seen[name][r['mark']] += 1
                view['triggers'].append(dict(first_step_contacts=r['first_step_contacts'],
                    energy_keV=r['energy_keV'],energy_flags=r['energy_flags'],guard=r['mark'].startswith('guard/')))
        for name,col in data['columns'][isotope].items():
            W.require(seen[name]==col['marks'] and sorted(missing[name])==sorted(col['unknown_ids']),
                      'Keep the same marks and failures for counts and energy inference.')
    raw = dict(kind=marked.KIND+'_observation',seconds=data['seconds'],
               views=dict(zip(marked.POSES,inputs.values(),strict=True)))
    return raw,co_refs+ba_refs


def run(transport, co_native, right_marks, folder):
    W.require(not (folder/'COMPLETE.json').exists(),'Reuse the completed paired fit.')
    path = folder/'measurement/COMPLETE.json'
    if not path.exists():
        combine(transport,co_native,right_marks,path.parent)
    measurement = bind(path)
    data = read(measurement)
    W.require(data['transport']==transport and data['co_native']==co_native and data['right_marks']==right_marks,
              'Resume only the paired measurement with the same current stores.')
    count = folder/'counts/COMPLETE.json'
    if not count.exists():
        isolated.evaluate(measurement,count.parent)
    previous = W.read(count)
    W.require(previous['measurement']==measurement,'Keep the same original counts.')
    raw,parts = records(measurement)
    calibration = read(right_marks)['calibration']
    result = marked.infer(read(calibration),raw)
    profile = result['profile']
    W.require([sum(r[:-1]) for r in data['counts']]==profile['observed']
              and [r[-1] for r in data['counts']]==profile['unknown'],'Retain every paired outcome.')
    truth = previous['source_mm']
    errors = [dict(distance_error_mm=r['distance_mm']-math.hypot(*truth),
                   position_error_mm=math.dist(r['source_mm'],truth)) if 'source_mm' in r else None
              for r in profile['best']]
    observed = fixed(folder/'observation.json',raw)
    save(folder/'COMPLETE.json',dict(result,adapter=bind(Path(__file__)),calibration=calibration,
        count_fit=bind(count),observation=observed,records=parts,right_marks=right_marks,
        source_mm=truth,errors=errors))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--transport',required=True,type=Path)
    parser.add_argument('--co-native',required=True,type=Path)
    parser.add_argument('--right-marks',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args = parser.parse_args()
    dest = args.output.resolve()
    W.require(dest.is_relative_to(W.ROOT/'.local'),'Keep the paired observations local.')
    run(bind(args.transport),bind(args.co_native),bind(args.right_marks),dest)
