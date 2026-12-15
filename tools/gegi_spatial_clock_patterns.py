"""Measured time and cone category per accepted trigger on each paired calibration clock."""
from __future__ import annotations

import argparse
from collections import Counter
from inspect import signature
import math
from pathlib import Path

from gegi_continuous_source_clock import W,bind,bound,read,save,stream
import gegi_spatial_rate_transfer as transfer

KIND = 'gegi_spatial_clock_patterns_v1'
DT = stream.legacy.SAMPLE_PERIOD_NS
LIMIT = signature(stream.StreamingReadout).parameters['max_context_samples'].default


def settled_stop(frames,limit=LIMIT):
    """Exclusive pivot index. Assume standard phase and a completion within the same context bound.

    A trigger context contains its pivot and spans at most limit ticks.
    A context that could extend across the input boundary, including a
    trailing quiet test, cannot start earlier than frames-limit-guard.
    One more context length keeps the pivot's entire context disjoint
    from any such context, even when the next rise would be rejected.
    """
    guard = stream.pulse._QUIET_SAMPLES+stream.pulse._FAST_SAMPLES
    return max(0,frames-2*limit-guard)


def horizon(live_ns,watermark_ns=None):
    if watermark_ns is None:
        return math.ceil(live_ns/DT)
    W.require(0<=watermark_ns<live_ns,'Require the first unavailable input time, in ns.')
    return settled_stop(math.ceil(watermark_ns/DT))


def tape(record,result,labels,live_ns):
    stats = record['readout']
    if 'spatial' in record:
        cards = [r for r in record['spatial']['rows'] if r['rejection'] is None]
    else:
        cards = record['cards']
    W.require(stats['status']=='completed' and stats['producer_sha256']==stream.PRODUCER_SHA256
              and stats['maximum_context_samples']<=LIMIT and stats['sample_frames_processed']==horizon(live_ns)
              and stats['accepted_trigger_count']==len(cards)==result['accepted']
              and stats['rejected_rise_count']==result['rejected'],'Match the original complete electronics clock.')
    patterns = {r['id']:r['pattern'] for r in result['rows']}
    entries = []
    for card in cards:
        index = round(card['trigger_time_ns']/DT)
        W.require(index*DT==card['trigger_time_ns'] and 0<=index<stats['sample_frames_processed']
                  and (not entries or (entries[-1][0]<index and entries[-1][1]<card['id'])),
                  'Require strict trigger order and the original zero-phase sampling clock.')
        entries.append([index,card['id'],labels.index(patterns.pop(card['id'],'other'))])
    counts = Counter(r[2] for r in entries)
    W.require(not patterns and [counts[i] for i in range(len(labels))]==result['values'],
              'Recover the original angular pattern of every accepted trigger.')
    return dict(entries=entries,rejected=result['rejected'],max_context=stats['maximum_context_samples'])


def counts(entries,stop):
    result = [0]*5
    for index,_,category in entries:
        if index>=stop:
            break
        result[category] += 1
    return result


def build(declaration):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    rate = read(cfg['transfer'])
    paired = read(read(rate['declaration'])['paired'])
    setup = read(paired['declaration'])
    background,activity = read(setup['background']),read(setup['activity'])
    clock = read(paired['clock'])
    W.require(cfg['kind']==KIND+'_declaration' and rate['kind']==transfer.KIND
              and rate['producer']==bind(Path(transfer.__file__)) and rate['labels']==paired['labels']==background['labels']
              and len(rate['labels'])==5 and cfg['context_limit']==LIMIT,
              'Use the sealed activity model, categories and original context capacity.')
    live = clock['live_ns']
    stores,banks = {},{}
    for key,bank in paired['banks'].items():
        rows = []
        for entry,roster,ref in zip(bank['rows'],activity['groups'][key],background['parts'][key],strict=True):
            ctrl = read(ref)
            mixed = read(ctrl['angular'])['records']
            W.require(entry['schedule']==ctrl['schedule']==roster['schedule'],'Preserve the paired history.')
            bkey = (ctrl['record'] or ref)['sha256']
            blank = read(ctrl['record']) if ctrl['record'] else ctrl['measured']
            stores[bkey] = tape(blank,ctrl['result'],rate['labels'],live)
            keys = []
            for j,point in enumerate(paired['points']):
                link = roster['points'][point]['record']
                k = link['sha256']
                if k not in stores:
                    stores[k] = tape(read(link),mixed[k],rate['labels'],live)
                expected = [x+y for x,y in zip(entry['background'],entry['changes'][j],strict=True)]
                W.require(counts(stores[k]['entries'],horizon(live))==expected,
                          'Preserve every zero, pairing and signed change after time indexing.')
                keys.append(k)
            rows.append(dict(background=bkey,mixed=keys))
        banks[key] = rows
    stats = dict(records=len(stores),accepted=sum(len(v['entries']) for v in stores.values()),
                 rejected=sum(v['rejected'] for v in stores.values()),
                 largest_context=max(v['max_context'] for v in stores.values()))
    return dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),labels=rate['labels'],
                banks=banks,records=stores,summary=stats,live_ns=live,exposure_ns=clock['exposure_ns'],
                sample_period_ns=DT,context_limit=LIMIT,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Use a fresh local calibration output.')
    result = build(bind(path))
    save(dest,result)
    print(result['summary'])
