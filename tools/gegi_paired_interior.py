"""Move Co to the opposite ray while retaining the paired exposure clocks."""
from __future__ import annotations

import argparse
from pathlib import Path

import gegi_decay_position as cobalt
from gegi_guided_cobalt import W, bind, bound, save
from gegi_pose_range_response import local, read

KIND = 'gegi_paired_interior_left_v1'


def fixed(path, data):
    if not path.exists():
        save(path,data)
    W.require(W.read(path)==data,'Resume only the declared paired observation.')
    return bind(path)


def transport(declaration, folder):
    pair = read(declaration)
    right = read(pair['right'])
    original = read(right['declaration'])
    original_clock = read(right['co_schedule'])
    stream = read(read(pair['right_clock'])['declaration'])
    for item in original['inputs']+pair['inputs']:
        bound(item)
    cal = read(pair['count_calibration'])
    x,y,z = original['source_mm']
    seeds = pair['co_transport_seeds']
    old = {r[k] for r in original['views'] for k in ('seed','clock_seed','inventory_seed')}
    W.require(pair['kind']==KIND+'_declaration' and stream['transport']==pair['right']
              and original_clock['declaration']==right['declaration']
              and original['calibration']==pair['count_calibration'] and original['response']==pair['response']
              and original['side']=='right' and x==z>0 and y==0 and pair['source_mm']==[-x,y,z]
              and len(set(seeds))==len(seeds)==3 and set(seeds).isdisjoint(old)
              and not (folder/'COMPLETE.json').exists(),'Keep the frozen geometry and paired protocol.')
    folder.mkdir(parents=True,exist_ok=True)
    views,exposures = [],[]
    for i,(v,r,p,a,seed) in enumerate(zip(original['views'],original_clock['exposures'],
                                         cal['poses_mm'],cal['rotation_y_deg'],seeds,strict=True)):
        xyz = local(pair['source_mm'],p,a)
        W.require(r['id']==v['id'] and r['pose']==i and r['n']==len(r['births_ns'])
                  and r['source_mm']==local(original['source_mm'],p,a) and r['source_mm']!=xyz,
                  'Retain the original parent indices, view order and detector frame.')
        views.append(dict(v,seed=seed))
        exposures.append(dict(r,seed=seed,source_mm=xyz))
    producer = bind(Path(__file__))
    cfg = fixed(folder/'paired-input.json',dict(kind=KIND+'_input',pair=declaration,producer=producer,
        source_mm=pair['source_mm'],side='left',views=views,inputs=original['inputs']+pair['inputs'],
        calibration=pair['count_calibration'],response=pair['response'],cobalt=original['cobalt'],
        template=original['template'],scope=pair['scope']))
    cases = [{k:v for k,v in r.items() if k!='births_ns'} for r in exposures if r['n']]
    schedule = fixed(folder/'co-schedule.json',dict(original_clock,declaration=cfg,producer=producer,
                     paired_schedule=right['co_schedule'],exposures=exposures,cases=cases))
    if not (folder/'co/batch.json').exists():
        cobalt.transport(schedule,folder/'co')
    batch = bind(folder/'co/batch.json')
    co = read(batch)
    W.require(co['declaration']==schedule and co['native_reference']==right['native_reference'],
              'Preserve the original detector response identity.')
    save(folder/'COMPLETE.json',dict(kind=KIND+'_transport',declaration=cfg,producer=producer,
         right=pair['right'],native_reference=right['native_reference'],co_schedule=schedule,
         ba_schedule=right['ba_schedule'],batches=dict(co=batch,ba=right['batches']['ba'])))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    dest = args.output.resolve()
    W.require(dest.is_relative_to(W.ROOT/'.local'),'Keep transport and clocks local.')
    transport(bind(args.declaration),dest)
