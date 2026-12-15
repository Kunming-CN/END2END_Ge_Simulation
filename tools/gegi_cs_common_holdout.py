"""Independent three-view control with new Cs families, an initial Ba inventory and optional Co."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from pathlib import Path

import numpy as np

import gegi_decay_position as decay
from gegi_paired_inventory_readout import W,bind,capture,mixed,read,save,stream


def cesium(protocol,folder):
    cfg = read(protocol)
    original = read(cfg['cs_template'])
    angular = read(cfg['calibration'])
    source = original['source_world_mm']
    model = read(cfg['delays'])
    profile = read(cfg['common'])
    independent = cfg['kind']=='gegi_m5_activity_holdout_v1_protocol'
    W.require((independent or cfg['kind']=='gegi_m5_common_holdout_v1_protocol') and profile['delays']==cfg['delays']
              and original['activity_Bq']==profile['cs_Bq'] and cfg['cs_Bq']>0
              and (independent or cfg['cs_Bq']==profile['cs_Bq'])
              and cfg['exposure_ns']==model['exposure_ns'] and cfg['live_ns']==model['live_ns']
              and angular['rotation_y_deg']==[0,180,180],'Keep the same source activity, detector and clock.')
    for ref in cfg['software']:
        mixed.model.bound(ref)
    path = folder/'schedule.json'
    if not path.exists():
        exposures,cases = [],[]
        for j,(v,co,pose) in enumerate(zip(cfg['cs_views'],cfg['views'],angular['poses_mm'],strict=True)):
            dx,dy,dz = [a-b for a,b in zip(source,pose,strict=True)]
            xyz = [-dx,dy,-dz] if j else [dx,dy,dz]
            W.require(v['view']==co['id'] and v['pose']==j and v['source_mm']==xyz==model['views'][j]['source_mm'],
                      'Preserve the declared detector coordinates and Cs clock.')
            rng = np.random.Generator(np.random.PCG64(v['clock_seed']))
            n = int(rng.poisson(cfg['cs_Bq']*cfg['exposure_ns']*1e-9))
            births = np.sort(rng.uniform(0,cfg['exposure_ns'],n)).tolist()
            exposures.append(dict(v,n=n,births_ns=births))
            if n:
                cases.append(dict(v,n=n))
        folder.mkdir(parents=True,exist_ok=True)
        save(path,dict(kind=decay.CESIUM+'_schedule',producer=bind(Path(__file__)),declaration=protocol,
                       live_time_ns=cfg['live_ns'],numpy_version=np.__version__,native_reference=original['native_reference'],
                       reference_library=original['reference_library'],exposures=exposures,cases=cases))
    schedule = W.read(path)
    W.require(schedule['declaration']==protocol and schedule['producer']==bind(Path(__file__)),
              'Resume the same independent Cs families.')
    if not (folder/'batch.json').exists():
        decay.transport(bind(path),folder)
    W.require(W.read(folder/'batch.json')['declaration']==bind(path),'Keep the full Cs transport roster.')


def background_inputs(cfg,protocol):
    """A Cs-only control has two physical populations and no Co clock or position."""
    for ref in cfg['inputs']:
        mixed.model.bound(ref)
    ba = read(cfg['plans']['ba'])
    inventory = read(read(ba['library'])['schedule'])
    initial = read(inventory['declaration'])
    source = read(initial['declaration'])
    duration,live = protocol['exposure_ns'],protocol['live_ns']
    setup = read(source['calibration'])
    angular = read(protocol['calibration'])
    W.require(protocol['kind']=='gegi_m5_activity_holdout_v1_protocol' and protocol['co_Bq']==0
              and protocol['recording_order']==['blank'] and set(cfg['plans'])==set(cfg['native'])=={'ba','cs'}
              and initial['activity_protocol']==cfg['cohort'] and ba['initial_pose_inventory']
              and inventory['exposure_ns']==duration and inventory['live_time_ns']==ba['live_time_ns']==live
              and source['views']==protocol['views'] and initial['ba_position_mm']==setup['ba_position_mm']
              and all(angular[k]==setup[k] for k in ('poses_mm','rotation_y_deg'))
              and [(v['view'],v['source_mm']) for v in initial['inventory_views']]==
                  [(v['view'],v['source_mm']) for v in protocol['cs_views']],
              'Bind the independent initial inventory to the same Cs-only exposure and detector.')
    return source,dict(ba=inventory['views']),dict(ba=ba),duration,live-duration


def acquire(declaration,folder):
    cfg = read(declaration)
    protocol = read(cfg['cohort'])
    independent = protocol['kind']=='gegi_m5_activity_holdout_v1_protocol'
    background = independent and protocol['co_Bq']==0
    if background:
        source,clocks,plans,duration,tail = background_inputs(cfg,protocol)
    else:
        cfg,clocks,plans,duration,tail = stream.inputs(declaration)
        source = read(read(cfg['transport'])['declaration'])
    schedule = read(cfg['cs_schedule'])
    cs = read(cfg['plans']['cs'])
    plans['cs'] = cs
    clocks['cs'] = {v['id']:v for v in schedule['exposures']}
    producer = bind(Path(__file__))
    if independent:
        W.require(protocol['recording_order']==(['blank'] if background else ['mixed']) and
                  all(v['start']['contract']['cs137_activity_Bq']==protocol['cs_Bq'] for v in clocks['ba'].values()),
                  'Match both Cs populations and keep a single blind recording.')
    W.require(producer in cfg['inputs'] and source['protocol']==schedule['declaration']==cfg['cohort']
              and protocol['noise_seeds']==cfg['noise_seeds']
              and (independent or set(protocol['recording_order'])=={'blank','mixed'})
              and schedule['producer']==producer and cs['cesium_pose_batch']
              and read(cs['library'])['declaration']==cfg['cs_schedule']
              and schedule['live_time_ns']==cs['live_time_ns']==duration+tail==protocol['live_ns']
              and all(cs['native_channels']==p['native_channels'] and
                      cs['native_response_identity']==p['native_response_identity'] for p in plans.values())
              and cs['initial_parent_count']==sum(v['n'] for v in clocks['cs'].values()),
              'Require the declared paired clocks, complete source populations and common readout.')
    order = [v['id'] for v in protocol['views']]
    W.require([(v['view'],v['pose']) for v in schedule['exposures']]==[(k,i) for i,k in enumerate(order)],
              'Keep all three Cs views in the declared pose order.')
    signals = {k:{name:[] for name in plans} for k in order}
    folder.mkdir(exist_ok=True,parents=True)
    pairs = {}
    with ExitStack() as stack:
        store = mixed.Currents()
        for name,plan in plans.items():
            done = read(cfg['native'][name])
            W.require(done['plan']==cfg['plans'][name] and done['native_response_identity']==plan['native_response_identity'],
                      'Use the original currents and detector identity.')
            for tag,items in store.attach(stack,name,done,plan,clocks[name]).items():
                key = tag if name=='co' else clocks[name][tag]['view']
                signals[key][name].extend(items)
        for i,key in enumerate(order):
            W.require((background or clocks['co'][key]['pose']==i) and all(0<=t<duration+tail for t,_ in signals[key]['cs']),
                      'Keep every new-family onset within its own view.')
        for i,model in enumerate(protocol['recording_order']):
            views = [(key,(s['co'] if model=='mixed' else [])+s['ba']+s['cs']) for key,s in signals.items()]
            identity = dict(declaration=declaration,producer=producer,model=model)
            pairs[model] = capture(folder/f'input-{i}',identity,views,store,cs['native_channels'],
                                   cfg['noise_seeds'],duration,duration+tail,source)
    kind = 'gegi_m5_activity_holdout_v1' if independent else 'gegi_m5_common_holdout_v1'
    save(folder/'COMPLETE.json',dict(kind=kind,declaration=declaration,
                                     producer=producer,pairs=pairs))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--protocol',type=Path)
    action.add_argument('--capture',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    target = args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local') and not (target/'COMPLETE.json').exists(),
              'Reuse the saved measured pair.')
    if args.protocol:
        cesium(bind(args.protocol),target)
    else:
        acquire(bind(args.capture),target)
