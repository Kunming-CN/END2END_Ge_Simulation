"""Post-seal simulation attribution on fixed, retained ADC windows of one mixed readout."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import numpy as np

import gegi_mixed_position_readout as model
from gegi_observation_control import preserve

W,read,bind,bound = model.W,model.read,model.bind,model.bound
adc,digital = model.stream.legacy,model.stream.digital
KIND = 'gegi_mixed_window_contributions_v1'


def database(path):
    return closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True))


def components(archive,store_path,report,validation):
    with database(archive) as db:
        state = json.loads(db.execute('SELECT state FROM checkpoint').fetchone()[0])
        inputs = list(db.execute('SELECT parent,group_id,onset_ns,input_sha256 FROM input_groups '
                                 "WHERE status='completed' ORDER BY onset_ns,ordinal"))
        roster = [r[0] for r in db.execute('SELECT trigger_id FROM triggers ORDER BY trigger_id')]
    checkpoint = state['readout']
    settings = checkpoint['settings']
    W.require(checkpoint['finalized'] and not state['excluded_intervals_ns']
              and checkpoint['producer_sha256']==report['readout']['producer_sha256']==model.stream.PRODUCER_SHA256
              and checkpoint['readout_source_sha256']==adc._CONTEXT_SOURCES
              and settings['live_time_ns']==report['live_time_ns'] and settings['phase_ns']==0.
              and len(inputs)==report['source']['complete_native_groups'],'Keep the sealed readout and all native inputs.')
    sources = validation['comparison']['by_source']
    groups = {key:[] for key in sources}
    with database(store_path) as db:
        store = object.__new__(model.storage.Store)
        store.path,store.db = store_path,db
        identity = json.loads(db.execute('SELECT body FROM identity').fetchone()[0])
        W.require(identity['identity']['request_sha256']==report['identity']['native_request_sha256']
                  and set(store.keys())=={(i,g) for i,g,_,_ in inputs},'Require the retained native response store.')
        for i,g,start,digest in inputs:
            event,signals = store.read(i,g,with_signals=True)
            W.require(event['input_event_sha256']==digest and event['group_origin_time_ns']==start
                      and model.pulse.D.terminal_contacts_complete(event),'Match every archived input to its current.')
            pulse = model.pulse.prepare_native(signals,state['channels'],terminal_complete=True)
            groups[event['source_id']].append((pulse,start,1.))
    W.require(len(groups)==2 and all(len(groups[k])==v['active_groups'] for k,v in sources.items()),
              'Keep every active group from both original source histories.')
    return groups,checkpoint,roster


def noise(checkpoint,ticks):
    """Recover the original channel noise at the retained ticks, including preamble alignment."""
    seed = checkpoint['settings']['noise_seed']
    size = checkpoint['next_sample_index']+adc.PREAMBLE_SAMPLES
    result = np.zeros((len(digital.CONTACT_IDS),len(ticks)))
    for j,cid in enumerate(digital.CONTACT_IDS):
        rng = np.random.Generator(np.random.PCG64([seed,cid]))
        path = rng.normal(0.,digital._PROFILE['optional_noise_rms_V'],size)
        W.require(rng.bit_generator.state==checkpoint['rng_states'][j],'Preserve the original channel sequence.')
        preamble = digital._digitize(path[:adc.PREAMBLE_SAMPLES])[1]
        W.require(preamble.mean()==checkpoint['baseline_v'][j],'Recover the original preamble baseline.')
        result[j] = path[ticks+adc.PREAMBLE_SAMPLES]
    return result


def attribute(groups,checkpoint,cards):
    def span(card):
        ctx = card['context']
        return ctx['first_sample_index'],ctx['stop_sample_index']
    ticks = np.unique(np.concatenate([np.arange(*span(card)) for card in cards]))
    times = ticks*adc.SAMPLE_PERIOD_NS
    def analog(items):
        exposure = adc.ADCExposure(items,live_time_ns=checkpoint['settings']['live_time_ns'])
        return exposure._analog(times)
    both = analog(sorted([row for bank in groups.values() for row in bank],key=lambda x:x[1]))
    signals = {key:analog(bank) for key,bank in groups.items()}
    residual = float(np.abs(both-sum(signals.values())).max())
    baseline = noise(checkpoint,ticks)
    def codes(v):
        return digital._digitize(v+baseline)[0]
    original = codes(both)
    left,right = groups
    remaining = {left:codes(signals[right]),right:codes(signals[left])}
    W.require(np.array_equal(original,codes(sum(signals.values()))),'Recover the same codes from separated analog signals.')
    rows = []
    for card in cards:
        ctx = card['context']
        lo,hi = span(card)
        a,b = np.searchsorted(ticks,[lo,hi])
        W.require(ctx['sample_period_ns']==adc.SAMPLE_PERIOD_NS and ctx['contact_ids']==list(digital.CONTACT_IDS)
                  and ctx['adc_phase_ns']==0. and ctx['digital_profile_sha256']==digital.PROFILE_SHA256
                  and ctx['digital_timing_sha256']==digital.TIMING_SHA256
                  and np.array_equal(original[:,a:b],ctx['adc_codes']),
                  f"Preserve all recorded codes for trigger {card['trigger_id']}.")
        components = {}
        for key,bank in groups.items():
            native = sum(np.searchsorted(times[a:b],t)<np.searchsorted(times[a:b],t+p.time_ns[-1]) for p,t,_ in bank)
            delta = original[:,a:b]-remaining[key][:,a:b]
            components[key] = dict(native_groups=int(native),changed_codes=int(np.count_nonzero(delta)),
                                   peak_codes=int(np.abs(delta).max()))
        rows.append(dict(id=card['trigger_id'],first_tick=lo,stop_tick=hi,contributions=components))
    counts = {}
    for key in groups:
        parts = [row['contributions'][key] for row in rows]
        counts[key] = dict(active=sum(bool(p['native_groups']) for p in parts),
                           changed=sum(bool(p['changed_codes']) for p in parts),
                           tail_only=sum(not p['native_groups'] and bool(p['changed_codes']) for p in parts))
    return dict(rows=rows,sources=counts,distinct_frames=len(ticks),channels=len(digital.CONTACT_IDS),
                max_superposition_error_V=residual,
                both_changed=sum(all(v['changed_codes'] for v in r['contributions'].values()) for r in rows))


def run(declaration):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    validation = read(cfg['validation'])
    verified = read(validation['declaration'])
    region = read(validation['region'])
    measured = read(verified['single'])['outcome']
    report = read(verified['acquisition'])
    archive = bound(verified['archive'])
    W.require(cfg['kind']==KIND+'_declaration' and validation['comparison']['status']=='simulation_truth_only'
              and region['single']==verified['single'] and region['execution']==verified['execution']
              and read(cfg['activity'])['declaration']==cfg['activity_declaration']
              and read(cfg['activity_declaration'])['fraction']==validation['region'],
              'Open simulation truth only after sealing the measured mixture and activity sets.')
    groups,checkpoint,roster = components(archive,bound(cfg['native']),report,validation)
    records = [model.selection.load_candidate(archive,i) for i in roster]
    cards = [r for r in records if r['decision']=='candidate']
    W.require(roster==measured['trigger_ids'] and [r['trigger_id'] for r in cards]==measured['candidate_ids'],
              'Preserve all original IDs, including triggers without a stored waveform.')
    result = attribute(groups,checkpoint,cards)
    result.update(unavailable=[r['trigger_id'] for r in records if r['decision']!='candidate'],
                  total=len(roster),status='simulation_truth_only',scope=cfg['scope'],
                  original_numpy_version=report['identity']['environment']['numpy'],numpy_version=np.__version__)
    return dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),comparison=result)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Keep sealed attribution results.')
    result = run(bind(path))
    preserve(dest,result)
    print(result['comparison']['sources'],result['comparison']['both_changed'])
