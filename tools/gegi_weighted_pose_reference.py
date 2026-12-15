"""Update only previously empty Co-60 inputs in a sealed three-view comparison."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import math
from pathlib import Path

import numpy as np

import gegi_continuous_pose_rank as scores
import gegi_continuous_pose_reference as ref
from gegi_continuous_source_clock import W, bind, bound, read, save
from gegi_weighted_source_clock import KIND as WEIGHTED_CLOCK, STORE

KIND = 'gegi_weighted_pose_reference_v1'


def schedule(declaration, folder):
    """Draw potential deposits before the first native qualification is known."""
    cfg = read(declaration)
    for item in cfg['inputs']:
        bound(item)
    weights = read(cfg['weighted_inputs'])
    base = read(weights['clock'])
    original = read(cfg['reference'])
    settings = read(original['declaration'])
    prior = read(cfg['rank'])
    W.require(cfg['kind']==KIND+'_declaration' and weights['kind']==WEIGHTED_CLOCK
              and prior['reference']==cfg['reference'] and prior['score']==settings['score']
              and prior['clock']==original['clock']==weights['clock']==settings['clock']
              and settings['replicates']==original['replicates'] and original['kind']==ref.KIND,
              'Use the original paired comparison at the same cutoffs and activities.')
    keys = sorted(base['views'])
    pending = []
    for edit in weights['updates']:
        key,point = edit['view'],edit['point']
        view = base['views'][key]
        lane = 2+sorted(view['cobalt']).index(point)
        W.require(not base['co'][edit['bank']]['marks'] and view['cobalt'][point]['bank']==edit['bank']
                  and len(original['parts'][key])==original['replicates'],
                  'Only a previously unused cobalt stream can supply a new schedule.')
        rows = []
        for rep,part in enumerate(original['parts'][key]):
            previous = read(part['schedule'])
            W.require(previous['replicate']==rep and previous['view']==key
                      and previous['declaration']==original['declaration'] and not previous['cobalt'][point]
                      and previous['numpy']==np.__version__,
                      'Retain the original background, noise and stream index.')
            rng = np.random.Generator(np.random.PCG64([settings['seed'],keys.index(key),rep,lane]))
            deposits = []
            for mark,mean,end in zip(weights['banks'][edit['bank']]['marks'],edit['means'],
                                     edit['end_birth_ns'],strict=True):
                if not mean:
                    continue
                for birth in rng.random(rng.poisson(mean))*end:
                    onset = float(birth)+mark['delay_ns']
                    W.require(0<=birth<end and onset<view['observation']['watermark_ns'],
                              'Keep every additional deposit in the original window.')
                    deposits.append(dict(parent=mark['parent'],birth_ns=float(birth),onset_ns=onset))
            rows.append(dict(schedule=part['schedule'],replicate=rep,deposits=deposits))
        pending.append(dict(view=key,point=point,bank=edit['bank'],lane=lane,rows=rows))
    folder.mkdir(parents=True,exist_ok=True)
    save(folder/'arrivals.json',dict(kind=KIND+'_arrivals',producer=bind(Path(__file__)),declaration=declaration,
         numpy=np.__version__,pending=pending,replicates=original['replicates'],reference=cfg['reference'],
         rank=cfg['rank'],weighted_inputs=cfg['weighted_inputs'],scope=cfg['scope']))


def acquire(arrivals, clock_ref, folder):
    """Reuse the complete background acquisition when all added currents are absent."""
    data = read(arrivals)
    clock = read(clock_ref)
    original = read(data['reference'])
    for item in read(data['declaration'])['inputs']:
        bound(item)
    W.require(data['kind']==KIND+'_arrivals' and data['numpy']==np.__version__
              and clock['weighted_inputs']==data['weighted_inputs'] and clock['base_clock']==original['clock']
              and clock['status']=='weighted_continuous_clock',
              'Use the sealed response to the same weighted schedules.')
    parts = original['parts']
    folder.mkdir(parents=True,exist_ok=True)
    producer = bind(Path(__file__))
    updates = []
    with ExitStack() as stack:
        library = ref.Library(stack,clock)
        for edit in data['pending']:
            key,point = edit['view'],edit['point']
            view = clock['views'][key]
            W.require(view['cobalt'][point]['bank']==edit['bank'],'The local bank must match the pose.')
            marks = {tuple(m['parent']):m for m in clock['co'][edit['bank']]['marks']}
            sub = folder/key/point
            sub.mkdir(parents=True,exist_ok=True)
            changed,known,missing = [],0,0
            for part,row in zip(parts[key],edit['rows'],strict=True):
                W.require(row['schedule']==part['schedule'],'Keep paired reference identities.')
                signals = []
                for deposit in row['deposits']:
                    mark = marks[tuple(deposit['parent'])]
                    if not mark['qualified']:
                        missing += 1
                        continue
                    signals.append(dict(store=STORE,event_id=mark['event_id'],group_id=mark['group_id'],
                                        birth_ns=deposit['birth_ns'],onset_ns=deposit['onset_ns']))
                if not signals:
                    continue
                known += len(signals)
                rep = row['replicate']
                changed.append(rep)
                target = sub/f'{rep:02d}.json'
                identity = dict(arrivals=arrivals,clock=clock_ref,schedule=part['schedule'],point=point,
                                producer=producer,replicate=rep,added=signals)
                if not target.exists():
                    previous = read(part['schedule'])
                    trace = ref.acquire(previous['background']+signals,library,view['observation'],previous['noise_seed'])
                    save(target,dict(**identity,**trace))
                actual = W.read(target)
                W.require(all(actual[k]==v for k,v in identity.items()),'Resume the original weighted readout.')
                part['recordings'][point] = bind(target)
            updates.append(dict(view=key,point=point,changed=changed,known=known,unavailable=missing))
            print(key,point,len(changed),known,missing,flush=True)
    total = sum(len(samples)*len(clock['positions_mm']) for samples in parts.values())
    count = sum(len(u['changed']) for u in updates)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='weighted_references_complete',producer=producer,
         arrivals=arrivals,original=data['reference'],prior_rank=data['rank'],clock=clock_ref,parts=parts,
         updates=updates,changed=count,reused=total-count,replicates=original['replicates'],scope=data['scope']))


def compare(reference, folder):
    """Use the old joint ranks unchanged for hypotheses with identical inputs."""
    batch = read(reference)
    previous = read(batch['prior_rank'])
    clock = read(batch['clock'])
    settings = read(read(batch['original'])['declaration'])
    matrix = read(clock['matrix'])
    W.require(batch['kind']==KIND and previous['reference']==batch['original']
              and previous['positions_mm']==clock['positions_mm'] and previous['score']==settings['score']
              and previous['confidence']==settings['confidence'] and batch['replicates']==settings['replicates'],
              'Keep the original score, all candidates and the fixed rank resolution.')
    cases = []
    for case,old in zip(matrix['cases'],previous['cases'],strict=True):
        W.require(case['case_id']==old['case_id'] and set(case['views'])==old['views'].keys(),
                  'Require the original three observations for every candidate.')
        changed = {u['point'] for u in batch['updates'] if u['view'] in case['views'] and u['changed']}
        positions = {k:v for k,v in clock['positions_mm'].items() if k in changed}
        updated = scores.compare(case,dict(clock,positions_mm=positions),batch,settings,matrix['line']['window_keV'])
        W.require(updated['views']==old['views'],'Preserve the exact exposure cutoffs and trigger counts.')
        by_point = old['by_point'] | updated['by_point']
        retained = [k for k,r in by_point.items() if r['retained']]
        distances = sorted({math.hypot(*clock['positions_mm'][k]) for k in retained})
        cases.append(dict(case_id=case['case_id'],views=old['views'],by_point=by_point,retained=retained,
                          distances_mm=distances,prior_retained=old['retained'],updated_points=sorted(changed)))
    for case,old in zip(cases,previous['cases'],strict=True):
        case.update(example=old['example'],contains_example=old['example'] in case['retained'])
    folder.mkdir(parents=True,exist_ok=True)
    save(folder/'COMPLETE.json',dict(previous,producer=bind(Path(__file__)),status='weighted_continuous_comparison',
         reference=reference,clock=batch['clock'],prior_rank=batch['prior_rank'],changed=batch['changed'],
         reused=batch['reused'],updates=batch['updates'],scope=batch['scope'],cases=cases))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    stage = parser.add_mutually_exclusive_group(required=True)
    stage.add_argument('--declaration',type=Path)
    stage.add_argument('--arrivals',type=Path)
    stage.add_argument('--reference',type=Path)
    parser.add_argument('--clock',type=Path)
    args = parser.parse_args()
    if args.declaration:
        schedule(bind(args.declaration),args.output.resolve())
    elif args.arrivals:
        W.require(args.clock is not None,'Supply the attached weighted clock.')
        acquire(bind(args.arrivals),bind(args.clock),args.output.resolve())
    else:
        compare(bind(args.reference),args.output.resolve())
