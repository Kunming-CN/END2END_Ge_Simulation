"""Independent Co and initial Ba transport for two-ray position measurements."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

import gegi_decay_position as cobalt
import gegi_pose_inventory as barium
from gegi_guided_cobalt import W, bind, bound, save
from gegi_pose_range_response import local, read

KIND = 'gegi_interior_pose_v1'


def schedule(declaration, folder):
    cfg = read(declaration)
    calibration = read(cfg['calibration'])
    response = read(cfg['response'])
    co = read(cfg['cobalt'])
    ba = read(cfg['inventory'])
    for item in cfg['inputs']:
        bound(item)
    positions = cfg['source_mm']
    nodes = response['profiles'][cfg['side']]['nodes']
    W.require(calibration['matrix']==response['matrix'] and co['native_reference']==ba['native_reference']
              and len(cfg['views'])==3 and positions[1]==0 and abs(positions[0])==positions[2]
              and positions[0]*nodes[0]['source_mm'][0]>0,'Use the calibrated detector and declared source ray.')
    if cfg['kind']=='gegi_spatial_endpoint_transport_v1_declaration':
        angular = read(cfg['angular'])
        protocol = read(cfg['protocol'])
        point = angular['endpoints'][cfg['endpoint']]
        W.require(angular['kind']=='gegi_spatial_crossings_v1' and point['side']==cfg['side']
                  and point['source_mm']==positions and positions in (nodes[0]['source_mm'],nodes[-1]['source_mm'])
                  and all(angular[k]==calibration[k] for k in ('poses_mm','rotation_y_deg'))
                  and protocol['calibration']==cfg['angular'] and protocol['endpoint']==cfg['endpoint']
                  and protocol['views']==cfg['views'] and protocol['ba_transport_seed']==cfg['ba_transport_seed'],
                  'Keep the predeclared angular endpoint, pose order and independent protocol.')
        if protocol['kind']=='gegi_m5_activity_holdout_v1_protocol':
            W.require(0<protocol['co_Bq'] and 0<protocol['cs_Bq'] and
                      protocol['exposure_ns']==co['exposure_seconds']*1e9,
                      'Preserve the original exposure at the independently declared activities.')
            co = dict(co,activity_Bq=protocol['co_Bq'])
            ba = dict(ba,activity_protocol=cfg['protocol'])
    else:
        W.require(cfg['kind']==KIND+'_declaration' and nodes[0]['source_mm'][2]<positions[2]<nodes[-1]['source_mm'][2]
                  and all(n['source_mm']!=positions for n in nodes),
                  'Use an interior non-knot source with the original calibrated detector.')
    old_seeds = {v[k] for c in co['cases'] for v in c['views'] for k in ('seed','clock_seed')}
    old_seeds.update([ba['transport_seed'],*ba['inventory_seeds'].values()])
    new_seeds = [cfg['ba_transport_seed']]+[v[k] for v in cfg['views'] for k in ('seed','clock_seed','inventory_seed')]
    ids = {v['id'] for v in cfg['views']}
    W.require(len(set(new_seeds))==len(new_seeds) and not old_seeds.intersection(new_seeds)
              and len(ids)==3 and all(ids.isdisjoint(d) for d in calibration['donors']),
              'Keep the independent exposures separate from the calibration donors.')
    duration = co['exposure_seconds']*1e9
    folder.mkdir(exist_ok=True,parents=True)
    exposures,background = [],[]
    for i,(v,p,a) in enumerate(zip(cfg['views'],calibration['poses_mm'],calibration['rotation_y_deg'],strict=True)):
        background.append(dict(id=None,view=v['id'],source_mm=local(calibration['ba_position_mm'],p,a)))
        if not (folder/'co-schedule.json').exists():
            rng = np.random.Generator(np.random.PCG64(v['clock_seed']))
            n = int(rng.poisson(co['activity_Bq']*co['exposure_seconds']))
            exposures.append(dict(id=v['id'],seed=v['seed'],clock_seed=v['clock_seed'],pose=i,
                                  source_mm=local(positions,p,a),n=n,
                                  births_ns=np.sort(rng.uniform(0,duration,n)).tolist()))
    if exposures:
        cases = [{k:v for k,v in r.items() if k!='births_ns'} for r in exposures if r['n']]
        save(folder/'co-schedule.json',dict(kind=cobalt.POISSON+'_schedule',declaration=declaration,
             reference_library=co['reference_library'],native_reference=co['native_reference'],cases=cases,
             exposures=exposures,numpy_version=np.__version__,producer=bind(Path(__file__))))
    if not (folder/'ba-declaration.json').exists():
        save(folder/'ba-declaration.json',dict(ba,kind=barium.KIND+'_interior',declaration=declaration,
             declared_utc=cfg['declared_utc'],exposure_ns=duration,inventory_views=background,
             inventory_seeds={v['id']:v['inventory_seed'] for v in cfg['views']},
             ba_position_mm=calibration['ba_position_mm'],transport_seed=cfg['ba_transport_seed'],scope=cfg['scope']))
    co_ref,ba_ref = [bind(folder/name) for name in ('co-schedule.json','ba-declaration.json')]
    W.require(read(co_ref)['declaration']==read(ba_ref)['declaration']==declaration,
              'Resume from the original frozen schedules.')
    return co_ref,ba_ref


def transport(declaration,folder):
    W.require(not (folder/'COMPLETE.json').exists(),'Reuse the completed transport.')
    co,ba = schedule(declaration,folder)
    batches = {}
    for key,source,execute in [('co',co,cobalt.transport),('ba',ba,barium.transport)]:
        dest = folder/key
        if not (dest/'batch.json').exists():
            execute(source,dest)
        batches[key] = bind(dest/'batch.json')
    first,second = read(batches['co']),read(batches['ba'])
    inventory = read(second['schedule'])
    W.require(first['declaration']==co and inventory['declaration']==ba
              and first['native_reference']==second['native_reference']
              and set(inventory['views'])=={'ba-'+r['id'] for r in read(co)['exposures']},
              'Bind all three independent views and both parent types.')
    save(folder/'COMPLETE.json',dict(kind=KIND+'_transport',declaration=declaration,producer=bind(Path(__file__)),
         co_schedule=co,ba_schedule=second['schedule'],batches=batches,native_reference=first['native_reference']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    folder = args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep scientific inputs and recorded events local.')
    transport(bind(args.declaration),folder)
