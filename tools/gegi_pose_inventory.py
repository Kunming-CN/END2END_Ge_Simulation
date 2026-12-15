"""Pre-existing Ba137m decays in the same independent Cs/Co exposures."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import time

import gegi_isolated_line_response as io

W,bind,bound,read,save=io.W,io.bind,io.bound,io.read,io.save
KIND='gegi_initial_pose_inventory_v1'


def schedule(declaration,cfg,clock,stop,folder,inv):
    path=folder/'schedule.json'
    if not path.exists():
        views={}
        roots=[]
        for source in clock['exposures']:
            view=source['view']
            name='ba-'+view
            law=inv.contract(inv.installed_parameters(),cfg['activity_Bq'],source['source_mm'])
            start=state=inv.initialize(law,read(declaration)['inventory_seeds'][view],name)
            births=[]
            while True:
                rows,state=inv.next_block(state,stop)
                for r in rows:
                    roots.append(dict(r,event_id=len(roots)))
                    births.append(r['absolute_decay_time_ns'])
                if len(rows)<500:
                    break
            views[name]=dict(view=view,cs_id=source['id'],start=start,checkpoint=state,births_ns=births)
        save(path,dict(kind=KIND+'_schedule',declaration=declaration,views=views,roots=roots,
                       exposure_ns=stop,live_time_ns=clock['live_time_ns']))
    data=W.read(path)
    W.require(data['declaration']==declaration and data['exposure_ns']==stop,
              'Resume the scheduled initial inventory on its own clock.')
    return bind(path),data


def transport(declaration,folder):
    sys.path.insert(0,str(W.ROOT/'transport'))
    import gegi_mixed_source as M
    import gegi_source as S
    import gegi_source_inventory as inv

    cfg=read(declaration)
    prior=read(cfg['empty'])
    clock=read(prior['schedule'])
    cs=read(clock['declaration'])
    live=read(cs['continuous'])
    stop=live['live_time_ns']-read(live['declaration'])['tail_ns']
    if cfg['kind']==KIND+'_interior':
        # A new isolated observation shares only the old exposure duration
        # and inventory law. No original donor birth is an observed parent.
        W.require(stop==cfg['exposure_ns'] and cs['source_world_mm']==cfg['ba_position_mm']
                  and not set(cfg['inventory_seeds']).intersection(v['view'] for v in clock['exposures']),
                  'Use independent inventory clocks at the same physical background position.')
        clock=dict(live_time_ns=clock['live_time_ns'],exposures=cfg['inventory_views'])
        if 'activity_protocol' in cfg:
            trial=read(cfg['activity_protocol'])
            W.require(trial['kind']=='gegi_m5_activity_holdout_v1_protocol'
                      and read(cfg['declaration'])['protocol']==cfg['activity_protocol']
                      and trial['cs_template']==read(prior['schedule'])['declaration']
                      and trial['exposure_ns']==stop and trial['cs_Bq']>0,
                      'Use the Cs activity of this independent measurement for its initial inventory.')
            cs=dict(cs,activity_Bq=trial['cs_Bq'])
    batch=read(read(read(prior['native'])['plan'])['library'])
    paths=read(batch['blocks'][0])['provenance']['transport_inputs']
    meta=read(paths['prepared.json'])
    for ref in cfg['inputs']:
        bound(ref)
    W.require(cfg['kind'] in (KIND+'_declaration',KIND+'_interior') and meta['runtime']==S.runtime_snapshot()
              and clock['live_time_ns']==live['live_time_ns'] and stop>0
              and sorted(cfg['inventory_seeds'])==sorted(v['view'] for v in clock['exposures'])
              and not (folder/'batch.json').exists(),'Use the existing independent exposures and geometry.')
    folder.mkdir(parents=True,exist_ok=True)
    reference,data=schedule(declaration,cs,clock,stop,folder,inv)
    roots=data['roots']
    params=inv.installed_parameters()
    print('initial Ba137m',len(roots),'exposure ns',stop,flush=True)
    # FromFile supplies each independent event position and absolute decay
    # time. The macro must register the excited ion before reading its PDG.
    if not (folder/'prepared.json').exists():
        setup=dict(seed=cfg['transport_seed'],primary_count=len(roots),
                   sources=[dict(position_global_mm=roots[0]['source_position_global_mm'])])
        macro=M.macro(dict(config=setup,cryostat_contract=meta['cryostat_contract']))
        marker='/RMG/Generator/Select FromFile'
        macro=macro.replace(marker,'\n'.join(inv.gps_registration(params))+'\n'+marker)
        M.write_primaries(folder/'primaries.lh5',roots)
        with (folder/'geometry.gdml').open('xb') as out, bound(paths['geometry.gdml']).open('rb') as src:
            shutil.copyfileobj(src,out)
        with (folder/'run.mac').open('x',encoding='utf-8') as out:
            out.write(macro)
        save(folder/'prepared.json',dict(schedule=reference,command=M.command(setup),
             producer=bind(Path(__file__)),reference=paths['prepared.json'],
             inputs=[bind(folder/f) for f in ('primaries.lh5','geometry.gdml','run.mac')]))
    prepared=W.read(folder/'prepared.json')
    W.require(prepared['schedule']==reference,'Preserve scheduled daughters.')
    for item in prepared['inputs']:
        bound(item)
    if not (folder/'run.json').exists():
        started=time.monotonic()
        with (folder/'run.log').open('xb') as stream:
            result=subprocess.run(prepared['command'],cwd=folder,stdout=stream,stderr=subprocess.STDOUT)
        save(folder/'run.json',dict(prepared=bind(folder/'prepared.json'),log=bind(folder/'run.log'),
             seconds=time.monotonic()-started,returncode=result.returncode,
             truth=bind(folder/'truth.lh5') if result.returncode==0 else None))
    run=W.read(folder/'run.json')
    W.require(run['returncode']==0 and run['prepared']==bind(folder/'prepared.json'),'Keep the transport receipt.')

    def metadata(index):
        r=roots[index]
        xyz=r['source_position_global_mm']
        return dict(meta,source_id=r['source_id'],source_contract=inv.daughter_contract(params,xyz),
                    source_position_global_mm=xyz,primary_vertex_time_ns=r['absolute_decay_time_ns'])

    def tracks(rows,names,current):
        return inv.validate_initial_tracks(rows,names,current,params)

    positive=[]
    for r,event in zip(roots,S.events(bound(run['truth']),dict(meta,primary_count=len(roots)),
                       event_metadata=metadata,native_empty_uid_aliases=True,primary_track_reader=tracks),strict=True):
        W.require(event['event_id']==r['event_id'],'Retain transport order within each exposure.')
        if event['steps']:
            positive.append(event)
    save(folder/'batch.json',dict(kind=KIND+'_batch',schedule=reference,run=bind(folder/'run.json'),
         native_reference=cfg['native_reference'],geometry=paths['geometry.gdml'],events=positive))
    print('deaths',len(roots),'positive',len(positive),'zero',len(roots)-len(positive),'transport s',run['seconds'])


def native_batch(batch):
    clock=read(batch['schedule'])
    cfg=read(clock['declaration'])
    layout=read(cfg['reference_library'])
    W.require(layout['provenance']['transport_inputs']['geometry.gdml']['sha256']==batch['geometry']['sha256']
              and batch['native_reference']==cfg['native_reference'],'Retain the native detector geometry.')
    parents=[]
    census={k:dict(deaths=len(v['births_ns']),zeros=len(v['births_ns']),positive=0,in_window=0,after_window=0)
            for k,v in clock['views'].items()}
    for e in batch['events']:
        r=clock['roots'][e['event_id']]
        name,ordinal=r['acquisition_id'],r['initial_daughter_id']
        birth=r['absolute_decay_time_ns']
        W.require(r['parent_decay_id'] is None and r['new_parent_decay_id'] is None
                  and birth==clock['views'][name]['births_ns'][ordinal]==e['vertex']['time'],
                  'Keep initial inventories distinct from the newly emitted cesium families.')
        e.update(transport_event_id=e['event_id'],origin=r['origin'],prehistory_identity=r['prehistory_identity'],
                 parent_decay_id=None,new_parent_decay_id=None,initial_daughter_id=ordinal)
        steps={s['raw_row_index']:s for s in e['steps']}
        groups=[dict(original_group_id=g['group_id'],onset_from_parent_ns=g['origin_time_ns'],
                     expected_transport_steps=[steps[k] for k in g['row_indices']]) for g in e['pulse_groups']]
        c=census[name]
        c['positive']+=1
        c['zeros']-=1
        for g in groups:
            c['in_window' if birth+g['onset_from_parent_ns']<clock['live_time_ns'] else 'after_window']+=1
        parents.append(dict(parent_id=ordinal,source_parent_identity=[name,ordinal],source_id=r['source_id'],
            parent_origin_absolute_ns=birth,transport_event=e,native_groups=groups,deposition_status='nonzero_deposit'))
    return dict(initial_parent_count=len(clock['roots']),parents=parents,census=census,
                live_time_ns=clock['live_time_ns']),layout


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Use project-local transport storage.')
    transport(bind(args.declaration),folder)
