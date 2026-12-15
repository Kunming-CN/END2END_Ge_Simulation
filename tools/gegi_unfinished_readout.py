"""Continue a saved ADC prefix only inside a recovered common current interval."""
from __future__ import annotations

import argparse
from contextlib import closing
import math
from pathlib import Path
import sqlite3

import numpy as np

import gegi_native_finite_context as finite
import gegi_unfinished_clock as clock
from gegi_continuous_pose_readout import model, read, save, bind, W

KIND = 'gegi_unfinished_readout_v1'


class _Prefix(model.stream.StreamingReadout):
    """Limit partial pulse evaluation to its interior. Never create a free-decay tail."""

    def _analog(self,times):
        voltage = super()._analog(times)
        age = times-self.onset
        W.require(times[-1]<self.stop and age[0]>=0 and age[-1]<self.partial.time_ns[-1],
                  'Read only the interior of the supported prefix.')
        return voltage + model.pulse._sample_pulse(self.partial,age)

    def finalize(self,*args,**kwargs):
        raise ValueError('An unfinished charge path cannot close the readout.')

    def checkpoint(self):
        raise ValueError('Keep the original checkpoint. The partial component has no known tail.')


def timeline(sources,cache):
    """Use the actual groups at their original detector time, including later arrivals."""
    result = []
    for item in sources:
        link = item['native']
        if link['sha256'] not in cache:
            done = read(link)
            plan = read(done['plan'])
            cache[link['sha256']] = done,plan
        done,plan = cache[link['sha256']]
        for row,info in zip(done['records'],plan['groups'],strict=True):
            name,index = row['source_parent_identity']
            if name!=item['view']:
                continue
            group = info['group']
            W.require(row['input_sha256']==info['input_sha256'] and group['source_parent_identity']==[name,index]
                      and row['event_id']==group['event_id'],'Keep each original arrival on its own clock.')
            onset = group['transport_parent_origin_absolute_ns'] + group['group_origin_time_ns']
            result.append((onset,row,link))
    return sorted(result,key=lambda v:v[0])


def extend(view,old,clocks,stores,cache,checked):
    saved = old['checkpoint']
    start = saved['input_watermark_ns']
    arrivals = timeline(view['sources'],cache)
    missing = old['missing'][0]
    before = old['groups_used']
    onset,row,link = arrivals[before]
    W.require(start==onset==missing['onset_ns'] and not row['native_qualified']
              and all(t<start and r['native_qualified'] for t,r,_ in arrivals[:before])
              and row['source_parent_identity']==missing['parent'] and row['original_group_id']==missing['group']
              and saved['accepted_count']==old['committed']==len(old['cards'])
              and not saved['finalized'] and old['count'] is None and old['status']=='open',
              'Resume at the first unresolved input without closing pending gates.')
    group, = [g for g in clocks if stores[g['store']]==link and
              (g['event'],g['group'])==(row['event_id'],row['group_id'])]
    W.require(group['input_sha256']==row['input_sha256'] and group['parent']==row['source_parent_identity']
              and group['status']==row['native_status'],'Require matched incomplete carrier clocks.')
    done,plan = cache[link['sha256']]
    file = (W.ROOT/done['plan']['ref']).parent/'native.sqlite'
    if file not in checked:
        W.require(W.sha(file)==done['artifacts']['native.sqlite'],'Resume from the original current store.')
        checked.add(file)
    with closing(sqlite3.connect(file.as_uri()+'?mode=ro',uri=True)) as db:
        store = object.__new__(model.storage.Store)
        store.db,store.path = db,file
        event,signals = store.read(row['event_id'],row['group_id'],with_signals=True)
    W.require(event['input_event_sha256']==group['input_sha256'] and not model.pulse.D.terminal_contacts_complete(event)
              and len(list(clock.carrier_rows(event)))==group['carriers'],'Retain all unresolved carriers.')
    channels = plan['native_channels']
    W.require([v['id'] for v in channels]==list(model.pulse.D.CONTACT_IDS)
              and {v['id']:v['wiring_factor'] for v in channels}==model.pulse._WIRING,
              'Keep all 34 signed electrodes in their wired order.')
    grid = np.asarray(signals[1]['time_ns'])
    size = group['last_index']+1
    W.require(len(grid)==group['samples'] and grid[size-1]==group['open_stop_ns']
              and all(np.array_equal(v['time_ns'],grid) for v in signals.values()),
              'Use the same summed group knots.')
    # A newly arriving group is a separate input, even if it starts before
    # the partial path ends. Do not skip it or advance over a simultaneous onset.
    following = arrivals[before+1][0] if before+1<len(arrivals) else None
    stop = min(onset+group['open_stop_ns'],view['live_time_ns'],
               following if following is not None else math.inf)
    blocks,cards = [],[]
    neighbors = model.dual._strip_neighbors(channels)

    def observe(event,context):
        if context['readout_rejection_reason'] is not None:
            return
        card = model.dual._trigger_card(event,neighbors,geometry=channels)
        keys = ('trigger_time_ns','rise_end_ns','x_collecting_strips','y_collecting_strips',
                'guard_contact_ids','x_sum_keV','y_sum_keV','energy_keV','flags','event_energy_flags')
        cards.append(dict(id=context['readout_trigger_id'],candidate=bool(model.selection.candidate_decision(card)[0]),
                          **{k:card[k] for k in keys}))

    first = saved['next_sample_index']
    def samples(index,code):
        W.require(first+sum(c.shape[1] for c in blocks)==index,'Append only new contiguous ADC samples.')
        blocks.append(code.copy())

    adc = _Prefix.restore(saved,on_readout_context=observe,on_adc_block=samples)
    adc.stop,adc.onset = stop,onset
    if size>1 and stop>onset:
        adc.partial = finite._bounded_pulse(signals,channels,grid,size)
    stats = adc.advance(stop)
    codes = np.concatenate(blocks,axis=1) if blocks else np.empty((len(channels),0),int)
    n = codes.shape[1]
    W.require(stats['status']=='open' and stats['accepted_trigger_count']==old['committed']+len(cards)
              and first+n==stats['sample_frames_processed'],'Only count fully committed trigger contexts.')
    return dict(status='open',count=None,previous_committed=old['committed'],added_cards=cards,
                committed=old['committed']+len(cards),first_frame=first,added_frames=n,
                onset_ns=onset,stop_ns=stop,next_onset_ns=following,clock=group['clock'],
                sample_ns=model.stream._DT,phase_ns=adc.phase_ns,adc_digest=stats['adc_digest'],
                new_codes=codes.tolist(),terminal_complete=False)


def run(declaration,folder):
    cfg = read(declaration)
    result = read(cfg['clocks'])
    plan = read(result['plan'])
    stores = read(plan['declaration'])['stores']
    W.require(cfg['kind']==KIND+'_declaration' and result['kind']==clock.KIND and not result['terminal_complete']
              and plan['producer']==bind(Path(clock.__file__)) and plan['worker']==bind(clock.WORKER),
              'Use the matching clock recovery implementation.')
    cache,checked,parts = {},set(),{}
    producer = bind(Path(__file__))
    for view in cfg['views']:
        source = read(view['record'])
        key = view['key']
        W.require(key==source.get('view',source.get('key')) and key not in parts,'Keep distinct saved view identities.')
        path = folder/f'view-{len(parts)}.json'
        if not path.exists():
            row = extend(view,source['recording'],result['groups'],stores,cache,checked)
            save(path,dict(declaration=declaration,producer=producer,view=view,extension=row))
        item = W.read(path)
        W.require(item['view']==view and item['declaration']==declaration and item['producer']==producer,
                  'Resume the same ADC prefix.')
        parts[key] = bind(path)
        row = item['extension']
        print(key,row['first_frame'],row['added_frames'],len(row['added_cards']),flush=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=producer,declaration=declaration,parts=parts,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not (path.parent/'COMPLETE.json').exists(),
              'Keep the original open checkpoint and derived codes separately.')
    run(bind(path),path.parent)
