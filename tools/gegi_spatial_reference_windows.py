"""Recover only measured two-cell contexts at archived continuous calibration trigger times."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

import numpy as np

import gegi_continuous_pose_reference as reference
import gegi_spatial_recording as recording
from gegi_spatial_inputs import W, bind, bound, read, save

KIND = 'gegi_spatial_reference_windows_v1'
stream = reference.stream
adc,pulse,digital = stream.legacy,stream.pulse,stream.digital
DT = adc.SAMPLE_PERIOD_NS
PRE = adc.PREAMBLE_SAMPLES


def eligible(card):
    shape = tuple(len(card[k+'_collecting_strips']) for k in ('x','y'))
    return (card['energy_keV'] is not None and not card['guard_contact_ids']
            and shape in ((1,2),(2,1),(2,2)))


def supports(trace,select=eligible):
    stats = trace['readout']
    W.require(stats['status']=='completed' and stats['producer_sha256']==stream.PRODUCER_SHA256
              and stats['accepted_trigger_count']==len(trace['cards']),'Require an original closed trigger roster.')
    # Include any overlapping context and the two preceding face samples for the fast difference.
    margin = 2*stats['maximum_context_samples']+pulse._FAST_SAMPLES+2*pulse._QUIET_SAMPLES
    spans = []
    for card in trace['cards']:
        if not select(card):
            continue
        pivot = round(card['trigger_time_ns']/DT)
        W.require(pivot*DT==card['trigger_time_ns'],'Use the original ADC phase.')
        lo,hi = max(-PRE,pivot-margin),min(stats['sample_frames_processed'],pivot+margin+1)
        if not spans or spans[-1][1]<lo:
            spans.append([lo,hi,[]])
        spans[-1][1] = max(spans[-1][1],hi)
        spans[-1][2].append(card)
    return spans


def common_noise(seed,windows):
    """Draw each original channel sequence once per paired schedule, retaining only the requested ticks."""
    ticks = np.unique(np.concatenate([np.arange(-PRE,0)]+[np.arange(lo,hi) for lo,hi,_ in windows]))
    noise = np.empty((len(digital.CONTACT_IDS),len(ticks)))
    for row,cid in zip(noise,digital.CONTACT_IDS,strict=True):
        rng = np.random.Generator(np.random.PCG64([seed,cid]))
        row[:] = rng.normal(0.,digital._PROFILE['optional_noise_rms_V'],int(ticks[-1])+PRE+1)[ticks+PRE]
    preamble = digital._digitize(noise[:,:PRE])[0].astype(np.int16)
    return ticks,noise,(preamble*digital._LSB_V).mean(axis=1)


def extract(trace,components,layout,live_ns,spans,paired):
    clock = adc.ADCExposure(components,live_time_ns=live_ns)
    W.require(clock.live_samples==trace['readout']['sample_frames_processed'],'Keep the full reference horizon.')
    neighbors = reference.model.dual._strip_neighbors(layout)
    ticks,noise,baseline = paired
    offset = np.array([baseline[face].sum() for face in pulse._FACES])[:,None]
    targets = np.concatenate([np.arange(lo,hi) for lo,hi,_ in spans]) if spans else np.array([],dtype=int)
    values = noise[:,ticks.searchsorted(targets)].copy()
    active = targets>=0
    if np.any(active):
        values[:,active] += clock._analog(clock.sample_time_ns(targets[active]))
    codes = digital._digitize(values)[0].astype(np.int16)
    windows = []
    for lo,hi,cards in spans:
        a,b = targets.searchsorted([lo,hi])
        code = codes[:,a:b]
        begin = max(0,lo+pulse._FAST_SAMPLES)
        face = adc._face_voltages(code[:,begin-lo-pulse._FAST_SAMPLES:])-offset
        inc = face[:,1:]-adc._ALPHA*face[:,:-1]
        groups = []
        adc._register_groups(groups,begin,(inc[:,1:]+inc[:,:-1])/(pulse._FAST_SAMPLES*pulse._SLOW_GAIN))
        contexts = {groups[c.pivot][0]:c for c in adc._contexts(clock,groups)}
        for old in cards:
            index = round(old['trigger_time_ns']/DT)
            ctx = contexts.get(index)
            W.require(ctx is not None and lo<=ctx.lo<ctx.hi<=hi,'Recover only complete measured support.')
            ctx.codes = code[:,ctx.lo-lo:ctx.hi-lo]
            event = adc._context_readout(ctx,clock,groups,baseline)
            card = reference.model.dual._trigger_card(event,neighbors,geometry=layout)
            W.require(all(card[k]==old[k] for k in recording.CARD)
                      and bool(reference.model.selection.candidate_decision(card)[0])==old['candidate'],
                      'Recovered electronics must exactly reproduce the archived trigger card.')
            saved = adc.readout_context(ctx,clock,groups,baseline,trigger_id=old['id'])
            saved.update(streaming_producer_sha256=stream.PRODUCER_SHA256,recording_length_scope='final')
            item = recording.spatial.capture(event,saved,neighbors)
            item['shared_context'] = any(c is not ctx and c.lo<ctx.hi and ctx.lo<c.hi for c in contexts.values())
            windows.append(item)
    return dict(windows=windows,frames=len(targets),accepted=len(trace['cards']),
                rejected=trace['readout']['rejected_rise_count'])


def recover(part,library,live_ns):
    schedule = read(part['schedule'])
    W.require(schedule['numpy']==np.__version__,'Match the archived noise generator.')
    unique,roster = {},{}
    for point,link in part['recordings'].items():
        key = link['sha256']
        roster[point] = key
        if key in unique:
            continue
        trace = read(link)
        W.require(trace['schedule']==part['schedule'] and trace['point'] in (None,point),
                  'Keep paired signal and background recordings together.')
        signals = trace['added'] if 'added' in trace else schedule['cobalt'][point]
        W.require((trace['point'] is None)==(not signals),'Match the original shared empty-source record.')
        unique[key] = (trace,signals,supports(trace))
    noise = common_noise(schedule['noise_seed'],[span for _,_,spans in unique.values() for span in spans])
    records = {}
    for key,(trace,signals,spans) in unique.items():
        items = schedule['background']+signals
        components = [(library.pulse(r),r['onset_ns'],1.) for r in items] if spans else []
        records[key] = extract(trace,components,library.layout,live_ns,spans,noise)
    return dict(roster=roster,records=records)


def run(declaration,folder):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    protocol = read(cfg['split'])
    calibration = read(protocol['calibration'])
    ensemble = read(calibration['weighted'])
    clock = read(protocol['clock'])
    W.require(cfg['kind']==KIND+'_declaration' and calibration['clock']==ensemble['clock']==protocol['clock']
              and ensemble['replicates']==protocol['replicates'] and clock['live_ns']==calibration['live_ns'],
              'Use the original continuous reference population and reserved cohort.')
    producer = bind(Path(__file__))
    parts,counts = {},Counter()
    with ExitStack() as stack:
        library = reference.Library(stack,clock)
        for key,blocks in sorted(ensemble['parts'].items()):
            view = clock['views'][key]
            if view['observation']['open']:
                continue
            role = 'reserved' if key.rsplit('-',1)[0]==protocol['reserved_cohort'] else 'training'
            parts[key] = []
            for i,block in enumerate(blocks):
                path = folder/f'{key}-{i:02d}.json'
                identity = dict(declaration=declaration,producer=producer,view=key,pose=view['pose'],
                                role=role,replicate=i,schedule=block['schedule'],recordings=block['recordings'])
                if not path.exists():
                    save(path,dict(**identity,**recover(block,library,clock['live_ns'])))
                result = W.read(path)
                W.require(all(result[k]==v for k,v in identity.items()),'Keep every completed schedule unchanged.')
                parts[key].append(bind(path))
                counts[role] += len(result['roster'])
                counts['schedules'] += 1
                for item in result['records'].values():
                    counts.update(records=1,frames=item['frames'],accepted=item['accepted'],rejected=item['rejected'],
                                  windows=len(item['windows']),shared=sum(r['shared_context'] for r in item['windows']))
            print(key,dict(counts),flush=True)
    return dict(kind=KIND,declaration=declaration,producer=producer,parts=parts,counts=counts,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Keep the original calibration private.')
    save(dest,run(bind(path),path.parent))
