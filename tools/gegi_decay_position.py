"""Whole-parent transport for isolated positions and shared detector poses."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import gegi_isolated_line_response as lines

W,bind,read,save=lines.W,lines.bind,lines.read,lines.save
KIND='gegi_decay_position_v1'
POISSON='gegi_poisson_pose_exposure_v1'
CESIUM='gegi_cesium_pose_exposure_v1'


def cesium_schedule(declaration,cfg,folder):
    """Transform one fixed world source into each original detector frame."""
    import numpy as np
    live=read(cfg['continuous'])
    protocol=read(live['declaration'])
    report=read(protocol['report'])
    old=read(protocol['schedule'])
    exposure=read(old['declaration'])
    geometry=read(exposure['fixed'])
    src=report['identity']['source_config']
    cs,co=src['sources']
    duration=exposure['exposure_seconds']*1e9
    prior={v[k] for v in old['exposures'] for k in ('clock_seed','seed')}|set(protocol['noise_seeds'].values())
    seeds={v[k] for v in cfg['views'] for k in ('clock_seed','seed')}
    W.require(live['kind']=='gegi_continuous_pose_readout_v1' and live['poses']==geometry['poses']
              and geometry['rotation_about_y_degrees']==[0,180,180]
              and duration+protocol['tail_ns']==live['live_time_ns']
              and cs['id']=='cs137_point_decay_v1' and cs['activity_Bq']==cfg['activity_Bq']
              and cs['position_global_mm']==cfg['source_world_mm'] and co['activity_Bq']==exposure['activity_Bq']
              and src['initial_state']['policy']=='new_parent_decays_empty_daughters_at_start'
              and cfg['native_reference']==exposure['native_reference']
              and len(seeds)==2*len(cfg['views']) and not seeds&prior
              and not (folder/'schedule.json').exists(),'Use separate Cs137 clocks at the actual Co60 poses.')
    for item in cfg['inputs']:
        lines.bound(item)
    blocks=[]
    views=[]
    for new,prev in zip(cfg['views'],old['exposures'],strict=True):
        j=prev['pose']
        W.require(new['view']==prev['id'] and prev['id'] in live['recordings'],'Keep the original view order.')
        dx,dy,dz=[x-c for x,c in zip(cfg['source_world_mm'],geometry['poses'][j],strict=True)]
        xyz=[-dx,dy,-dz] if j else [dx,dy,dz]
        rng=np.random.Generator(np.random.PCG64(new['clock_seed']))
        n=int(rng.poisson(cfg['activity_Bq']*exposure['exposure_seconds']))
        births=np.sort(rng.uniform(0,duration,n)).tolist()
        row=dict(**new,case_id=prev['case_id'],pose=j,source_mm=xyz,n=n)
        views.append(dict(**row,births_ns=births))
        if n:
            blocks.append(row)
    folder.mkdir(parents=True,exist_ok=True)
    save(folder/'schedule.json',dict(kind=CESIUM+'_schedule',producer=bind(Path(__file__)),
         declaration=declaration,live_time_ns=live['live_time_ns'],numpy_version=np.__version__,
         reference_library=cfg['reference_library'],native_reference=cfg['native_reference'],
         exposures=views,cases=blocks))
    print([(r['view'],r['source_mm'],r['n']) for r in views])


def schedule(declaration,folder):
    """Freeze all birth clocks, including empty exposures, before transport."""
    import numpy as np
    cfg=read(declaration)
    if cfg['kind']==CESIUM+'_declaration':
        return cesium_schedule(declaration,cfg,folder)
    fixed=read(cfg['fixed'])
    template=read(fixed['declaration'])
    old=read(read(template['cobalt'])['declaration'])
    local={**fixed['positions_mm'],**fixed['local_positions_mm']}
    path=folder/'schedule.json'
    cases=cfg['cases']
    views=[v for c in cases for v in c['views']]
    seeds={v[k] for v in views for k in ('seed','clock_seed')}
    prior={r['seed'] for d in (old,template) for r in d['cases']}|{read(old['reference_library'])['seed']}
    W.require(cfg['kind']==POISSON+'_declaration' and fixed['kind']=='gegi_three_pose_location_v1'
              and cfg['clock_policy']=='independent_PCG64_poisson_then_ordered_uniform_per_equal_time_view'
              and sorted(c['world_id'] for c in cases)==sorted(fixed['positions_mm'])
              and len({c['id'] for c in cases})==len(cases) and len({v['id'] for v in views})==len(views)
              and all(len(c['views'])==3 for c in cases) and len(seeds)==2*len(views) and not seeds&prior
              and cfg['reference_library']==old['reference_library'] and cfg['native_reference']==old['native_reference']
              and cfg['confidence']==fixed['confidence'] and cfg['activity_Bq']>0 and cfg['exposure_seconds']>0
              and not path.exists(),'Bind the independent clocks to the frozen three-pose model.')
    for ref in cfg['inputs']:
        lines.bound(ref)
    exposures=[]
    blocks=[]
    for case in cases:
        for j,(view,key) in enumerate(zip(case['views'],fixed['roster'][case['world_id']],strict=True)):
            rng=np.random.Generator(np.random.PCG64(view['clock_seed']))
            n=int(rng.poisson(cfg['activity_Bq']*cfg['exposure_seconds']))
            births=np.sort(rng.uniform(0,cfg['exposure_seconds']*1e9,n)).tolist()
            row=dict(**view,case_id=case['id'],pose=j,local_id=key,source_mm=local[key],n=n)
            exposures.append(dict(**row,births_ns=births))
            if n:
                blocks.append(row)
    folder.mkdir(parents=True,exist_ok=True)
    save(path,dict(kind=POISSON+'_schedule',declaration=declaration,producer=bind(Path(__file__)),
         numpy_version=np.__version__,reference_library=cfg['reference_library'],
         native_reference=cfg['native_reference'],exposures=exposures,cases=blocks))
    print([(r['id'],r['n']) for r in exposures])


def transport(declaration,folder):
    """Reuse an existing full native block and generate missing positions only."""
    sys.path.insert(0,str(W.ROOT/'transport'))
    import gegi_source as source
    import gegi_parent_history_input as parents
    cfg=read(declaration)
    old=read(cfg['reference_library'])
    inputs=old['provenance']['transport_inputs']
    base=read(inputs['prepared.json'])['selection']
    cases=cfg['cases']
    cesium=cfg['kind']==CESIUM+'_schedule'
    timed=cfg['kind']==POISSON+'_schedule' or cesium
    isotope='cs137_point_decay_v1' if cesium else 'co60_point_decay_v1'
    W.require((cfg['kind']==KIND+'_declaration' or timed) and old['source_id']==isotope
              and len({r['seed'] for r in cases}|{base['seed']})==len(cases)+1
              and len({r['id'] for r in cases}|{old['library_id']})==len(cases)+1
              and (timed or len({tuple(r['source_mm']) for r in cases}|{tuple(base['source_position_mm'])})==len(cases)+1)
              and not (folder/'batch.json').exists(),'Use distinct declared parent blocks.')
    blocks=[]
    for case in cases:
        key=case['id']
        W.require(key.isascii() and key.replace('-','').isalnum(),'Use a simple block name.')
        dest=folder/key
        directory=dest/'transport'
        selection=dict(base,name=key,source_position_mm=case['source_mm'],seed=case['seed'])
        if timed:
            selection['primary_count']=case['n']
        if not directory.exists():
            source.prepare(selection,directory,source.check(selection))
        W.require(W.read(directory/'checked-plan.json')['selection']==selection
                  and W.sha(directory/'geometry.gdml')==inputs['geometry.gdml']['sha256'],
                  'Preserve position, clock, geometry, seed and parent count.')
        if not (directory/'run.json').exists():
            source.run(directory)
        local=dest/'input.json'
        parents.declare(W.ROOT,directory,local,library_id=key)
        lib=parents.export_completed(W.ROOT,bind(local),dest/'library')
        W.require(lib['source_position_global_mm']==case['source_mm'] and lib['seed']==case['seed']
                  and lib['initial_parent_count']==selection['primary_count'],'Keep the complete parent roster.')
        blocks.append(bind(dest/'library/library.json'))
        print(key,lib['census'],flush=True)
    save(folder/'batch.json',dict(kind=KIND+'_batch',declaration=declaration,blocks=blocks,
         native_reference=cfg['native_reference'],producer=bind(Path(__file__))))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--schedule-only',action='store_true')
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep source records under .local.')
    if args.schedule_only:
        schedule(bind(args.declaration),folder)
    else:
        transport(bind(args.declaration),folder)
