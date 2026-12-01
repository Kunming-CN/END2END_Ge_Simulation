"""Independent direct lateral calibration and off-grid native position controls.

This collector needs NumPy only. It reuses the normal pinned native worker and
field cache; exporting/fitting the portable bank is a separate SciPy operation.
"""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sqlite3
import time

import numpy as np

import gegi_calibration_admission as admission
import gegi_campaign_response as response
import gegi_event_store as storage
import gegi_mixed_acquisition as mixed
import gegi_native_center_calibration as center
from gegi_resource_monitor import Monitor, available_memory
import scenario_workflow as W

KIND = 'gegi_blind_position_native_v1'
CELLS = ((3, 23), (3, 29), (4, 29), (10, 23), (10, 25), (10, 29))
CONTROL_CELLS = ((3, 29), (4, 29), (10, 23), (10, 25))
FRACTIONS = (-.4, 0., .4)
DEPTHS = (-5., 0., 5.)
CONTROL_POINTS = ((.17, -.23, -2.3), (-.27, .13, 2.4))
ENERGY_KEV = 500.


def recipe(cells=CELLS, control_cells=CONTROL_CELLS):
    points = [{'role': 'training', 'cell': list(cell), 'coordinates': [x, y, z]}
              for cell in cells for x, y, z in product(FRACTIONS, FRACTIONS, DEPTHS)
              if (x, y) != (0., 0.)]
    points += [{'role': 'holdout', 'cell': list(cell), 'coordinates': list(xyz)}
               for cell in control_cells for xyz in CONTROL_POINTS]
    return points


def prepare(output, center_path):
    output = Path(output).resolve(); center_path = Path(center_path).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output != W.ROOT/'.local', 'Use a project-local output root.')
    W.require(not output.exists() or not any(output.iterdir()), 'Keep existing native evidence; choose an empty output root.')
    with np.load(center_path, allow_pickle=False) as archive:
        manifest = json.loads(archive['manifest_utf8'].tobytes())
    W.require(set(CELLS) <= {tuple(cell) for cell in manifest['calibrated_cells']}, 'Requested direct cells need matching centers.')
    points = recipe(); output.mkdir(parents=True, exist_ok=True)
    request = mixed.native_request(output, len(points), response_mode='native_signals_only_v1',
                                   drift_cap_ns=1000., corrected_native=True)
    plan = {'kind': KIND, 'points': points, 'injection_energy_keV': ENERGY_KEV,
            'center_calibration': {'ref': center_path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(center_path)},
            'native_request_sha256': W.sha(request), 'source_sha256': {Path(__file__).name: W.sha(__file__)},
            'scope': 'Direct all34 lateral templates plus independent off-grid positions. No transport, new field solve or experimental validation.'}
    mixed.candidates.write_new(output/'plan.json', plan)
    return {'groups': len(points), 'training': sum(p['role']=='training' for p in points),
            'holdout': sum(p['role']=='holdout' for p in points)}


def checked_plan(output):
    output = Path(output).resolve(); plan = W.read(output/'plan.json')
    W.require(plan['kind']==KIND and W.sha(output/'native-request.json')==plan['native_request_sha256'] and
              W.sha(W.ROOT/plan['center_calibration']['ref'])==plan['center_calibration']['sha256'] and
              all(W.sha(Path(__file__).with_name(ref))==digest for ref,digest in plan['source_sha256'].items()),
              'Prepared native/control provenance changed.')
    return output, plan, W.read(output/'native-request.json')


def injection_group(point, ordinal, channels):
    geometry = {row['id']: row for row in channels}; cell = point['cell']; x,y,z = point['coordinates']
    pitch = geometry[2]['strip_center_mm']-geometry[1]['strip_center_mm']
    position = [geometry[cell[0]]['strip_center_mm']+pitch*x, geometry[cell[1]]['strip_center_mm']+pitch*y, z]
    return {'event_id': ordinal, 'group_id': 0, 'primary_time_ns': 0., 'group_origin_time_ns': 0.,
            'horizon_ns': 100000., 'calibration_role': point['role'],
            'steps': [{'raw_row_index': 0, 'position_mm': position, 'time_ns': 0., 'energy_keV': ENERGY_KEV}]}


def open_store(output):
    store = storage.Store.__new__(storage.Store); store.path = Path(output)/'native.sqlite'
    store.db = sqlite3.connect(store.path.resolve().as_uri()+'?mode=ro', uri=True)
    return store


def collect(output):
    output,plan,request = checked_plan(output)
    if (output/'native-complete.json').exists():
        complete = W.read(output/'native-complete.json')
        W.require(complete['plan_sha256']==W.sha(output/'plan.json') and all(W.sha(output/ref)==h for ref,h in complete['artifacts'].items()),
                  'Completed native artifacts changed.')
        return complete
    begun = time.perf_counter(); worker = response.ResidentWorker(output/'native-request.json',output/'native-spool')
    monitor = Monitor(output); monitor.data['available_memory_before_worker_bytes'] = available_memory()
    store = None; records=[]; counts=Counter()
    try:
        with monitor:
            ready=worker.start(); monitor.pids['native']=worker.process.pid; monitor.sample()
            native_identity=admission.native_response_identity(request,field_precision_bits=ready['fields']['precision_bits'])
            W.require(ready['new_field_solve'] is False and ready['field_cache_sha256']==request['field_cache']['sha256'] and
                      ready['fields']['drift_precision_bits']==native_identity['drift_precision_bits'] and
                      ready['native_boundary_policy']['analytic_semiconductor_boundary']==native_identity['analytic_semiconductor_boundary'] and
                      all(ready['source_code_sha256'].get(k)==v for k,v in native_identity['source_sha256'].items()),
                      'Native fields, arithmetic, boundary or producer identity changed.')
            W.write(output/'native-ready.json',ready)
            path=output/'native.sqlite'
            store=storage.Store(path,{'plan_sha256':W.sha(output/'plan.json'),'request_sha256':plan['native_request_sha256']},create=not path.exists())
            for ordinal,point in enumerate(plan['points']):
                group=injection_group(point,ordinal,ready['channels']); started=time.perf_counter()
                saved=worker.process_group(group,store); _,native=store.read(ordinal,0,with_signals=True)
                qualified=center.qualify_cell(saved,native,tuple(point['cell']))
                records.append({**point,'event_id':ordinal,'input_sha256':storage.sha(storage.encoded(group)),
                                'position_mm':group['steps'][0]['position_mm'],'qualified':qualified,'status':saved['status'],
                                'elapsed_seconds':time.perf_counter()-started})
                counts[point['role']]+=1;counts['qualified' if qualified else 'unavailable']+=1
                monitor.sample();W.write(output/'native-progress.json',{'completed':len(records),'requested':len(plan['points']),'counts':dict(counts)})
            W.require(list(store.keys())==[(i,0) for i in range(len(plan['points']))], 'Native injection identity census changed.')
            if store.db.execute('SELECT 1 FROM completion').fetchone() is None:
                store.seal({'plan_sha256':W.sha(output/'plan.json'),'counts':dict(counts)})
            store.close();store=None
        complete={'kind':KIND,'status':'completed','plan_sha256':W.sha(output/'plan.json'),'counts':dict(counts),
                  'records':records,'native_response_identity':native_identity,'elapsed_seconds':time.perf_counter()-begun,
                  'artifacts':{ref:W.sha(output/ref) for ref in ('native.sqlite','native-ready.json')},'new_field_solve':False}
        mixed.candidates.write_new(output/'native-complete.json',complete)
        return complete
    except BaseException as error:
        with (output/'native-failures.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps({'error':str(error),'type':type(error).__name__,'completed':len(records)})+'\n')
        raise
    finally:
        if store is not None:store.close()
        worker.close(); W.write(output/'resources.json',monitor.data)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=('prepare','collect'))
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--center',type=Path,default=W.ROOT/'.local/gegi-corrected-center-calibration.npz')
    args=parser.parse_args();result=prepare(args.output,args.center) if args.stage=='prepare' else collect(args.output)
    print(json.dumps({k:v for k,v in result.items() if k not in ('records','native_response_identity','artifacts')}))


if __name__=='__main__':main()
