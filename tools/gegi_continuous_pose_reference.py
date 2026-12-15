"""Censored three-view reference acquisitions with continuous signed currents."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing
import math
from pathlib import Path
import sqlite3
import time

import numpy as np

from gegi_continuous_source_clock import W, bind, bound, read, save, stream
from gegi_event_store import Store
import gegi_mixed_position_readout as model

KIND = 'gegi_continuous_pose_reference_v1'


def arrivals(bank, law, rng):
    """Thin by the original library denominator, including each internal delay."""
    rows = []
    for mark,mean,end in zip(bank,law['means'],law['end_birth_ns'],strict=True):
        if not mark['qualified'] or not mean:
            continue
        u = rng.random(rng.poisson(mean))
        lam = law['decay_per_ns']
        births = u*end if lam==0. else -np.log1p(u*math.expm1(-lam*end))/lam
        for birth in births:
            W.require(0<=birth<end,'Birth outside the original right-open support.')
            rows.append(dict(store=mark['store'],event_id=mark['event_id'],group_id=mark['group_id'],
                             birth_ns=float(birth),onset_ns=float(birth)+mark['delay_ns']))
    return rows


def schedule(clock,cfg,view,index,rep):
    def rng(lane):
        return np.random.Generator(np.random.PCG64([cfg['seed'],index,rep,lane]))
    ba = [m for k in view['donors'] for m in clock['ba'][k]['marks']]
    background = arrivals(ba,view['background'],rng(1))
    cobalt = {}
    for lane,point in enumerate(sorted(view['cobalt']),2):
        law = view['cobalt'][point]
        cobalt[point] = arrivals(clock['co'][law['bank']]['marks'],law,rng(lane))
    return dict(background=background,cobalt=cobalt,noise_seed=int(rng(0).bit_generator.random_raw()),
                numpy=np.__version__)


class Library:
    """Resident pulse cache. The only writable files are new reference outputs."""
    def __init__(self,stack,clock):
        self.pulses = {}
        self.stores = {}
        self.marks = {}
        for bank in (clock['co'],clock['ba']):
            for row in bank.values():
                for m in row['marks']:
                    self.marks[m['store'],m['event_id'],m['group_id']] = m
        for key,ref in clock['stores'].items():
            complete = read(ref)
            plan = bound(complete['plan'])
            layout = W.read(plan)['native_channels']
            if self.stores:
                W.require(self.layout==layout,'Require one measured channel order.')
            self.layout = layout
            path = plan.parent/'native.sqlite'
            W.require(W.sha(path)==complete['artifacts']['native.sqlite'],'The calibration store changed.')
            store = object.__new__(Store)
            store.path = path
            store.db = stack.enter_context(closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)))
            self.stores[key] = store
        self.neighbors = model.dual._strip_neighbors(self.layout)

    def pulse(self,row):
        key = row['store'],row['event_id'],row['group_id']
        if key not in self.pulses:
            mark = self.marks[key]
            event,signals = self.stores[key[0]].read(*key[1:],with_signals=True)
            W.require(mark['qualified'] and mark['input_sha256']==event['input_event_sha256']
                      and mark['parent']==event['input_group']['source_parent_identity']
                      and model.pulse.D.terminal_contacts_complete(event),
                      'Keep each qualified current attached to its original complete decay.')
            self.pulses[key] = model.pulse.prepare_native(signals,self.layout,terminal_complete=True)
        return self.pulses[key]


def acquire(items,library,observation,seed):
    cards = []
    def observe(event,context):
        if context['readout_rejection_reason'] is not None:
            return
        card = model.dual._trigger_card(event,library.neighbors,geometry=library.layout)
        keys = ('trigger_time_ns','rise_end_ns','x_collecting_strips','y_collecting_strips',
                'guard_contact_ids','x_sum_keV','y_sum_keV','energy_keV','flags','event_energy_flags')
        cards.append(dict(id=context['readout_trigger_id'],candidate=bool(model.selection.candidate_decision(card)[0]),
                          **{k:card[k] for k in keys}))
    adc = stream.StreamingReadout(noise_seed=seed,on_readout_context=observe)
    end = observation['watermark_ns']
    for row in sorted(items,key=lambda x:x['onset_ns']):
        onset = row['onset_ns']
        W.require(onset<end,'Current arrives beyond the original horizon.')
        adc.advance(onset)
        adc.push(library.pulse(row),onset)
    stats = adc.advance(end) if observation['open'] else adc.finalize(end)
    W.require(stats['sample_frames_processed']==observation['frames'] and len(cards)==stats['accepted_trigger_count']
              and stats['status']==('open' if observation['open'] else 'completed'),
              'A reference must use the exact original input horizon and readout operation.')
    return dict(cards=cards,readout=stats)


def run(declaration,folder):
    cfg = read(declaration)
    clock = read(cfg['clock'])
    for item in cfg['inputs']:
        bound(item)
    W.require(cfg['kind']==KIND+'_declaration' and clock['matrix']==cfg['matrix']
              and not (folder/'COMPLETE.json').exists(),'Keep the original clock and one reference ensemble.')
    folder.mkdir(exist_ok=True,parents=True)
    start = time.monotonic()
    producer = bind(Path(__file__))
    parts = {}
    new = 0
    with ExitStack() as stack:
        library = Library(stack,clock)
        for index,key in enumerate(sorted(clock['views'])):
            view = clock['views'][key]
            sub = folder/key
            sub.mkdir(exist_ok=True)
            parts[key] = []
            for rep in range(cfg['replicates']):
                path = sub/f'{rep:02d}-schedule.json'
                if not path.exists():
                    save(path,dict(declaration=declaration,producer=producer,view=key,replicate=rep,
                                   **schedule(clock,cfg,view,index,rep)))
                batch = W.read(path)
                W.require(batch['declaration']==declaration and batch['view']==key and batch['replicate']==rep,
                          'Resume the same random streams.')
                source = bind(path)
                refs = {}
                for j,(point,signals) in enumerate(sorted(batch['cobalt'].items())):
                    # With no cobalt current the entire ADC input is shared.
                    target = sub/f"{rep:02d}-{'background' if not signals else j}.json"
                    identity = point if signals else None
                    if not target.exists():
                        result = acquire(batch['background']+signals,library,view['observation'],batch['noise_seed'])
                        save(target,dict(schedule=source,producer=producer,point=identity,**result))
                        new += 1
                    actual = W.read(target)
                    W.require(actual['schedule']==source and actual['point']==identity,
                              'Keep the observed electronics bound to their complete schedule.')
                    refs[point] = bind(target)
                parts[key].append(dict(schedule=source,recordings=refs))
            print(key,len(parts[key]),new,round(time.monotonic()-start,2),flush=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='references_complete',producer=producer,
         declaration=declaration,clock=cfg['clock'],parts=parts,replicates=cfg['replicates'],scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    run(bind(args.declaration.resolve()),args.output.resolve())
