"""Paired three-view measurements with shared initial Ba, detector settings and noise."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from pathlib import Path

import gegi_spatial_samples as samples
from gegi_spatial_recording import W,bind,mixed,read,record,save,stream

KIND = 'gegi_paired_inventory_readout_v1'


def capture(folder,identity,views,store,channels,noise,exposure,live):
    """One independent readout state per view. Export only anonymous ADC observations."""
    folder.mkdir(exist_ok=True)
    snapshots,records = {},{}
    for j,(key,items) in enumerate(views):
        name = samples.POSES[j]
        path = folder/(name+'.json')
        if not path.exists():
            rec = record(items,store,channels,live,noise[key])
            save(path,dict(identity=identity,view=key,recording=rec))
        data = W.read(path)
        W.require(data['identity']==identity and data['view']==key,'Resume the original view and pairing.')
        rec = data['recording']
        snapshots[name] = samples.pack(rec)
        samples.unpack(snapshots[name])
        records[name] = bind(path)
        print(folder.name,name,rec['status'],rec['committed'],flush=True)
    digital = samples.digital
    value = dict(kind=samples.KIND,views=snapshots,exposure_ns=exposure,live_time_ns=live,
                 contact_ids=list(digital.CONTACT_IDS),sample_period_ns=digital._DT,volts_per_code=digital._LSB_V,
                 digital_profile_sha256=digital.PROFILE_SHA256,digital_timing_sha256=digital.TIMING_SHA256)
    path = folder/'samples.json'
    if not path.exists():
        save(path,value)
    W.require(W.read(path)==value,'Keep the same measured samples after resuming.')
    return dict(records=records,samples=bind(path))


def run(schedule,native,folder):
    table = read(schedule)
    cfg,clocks,plans,duration,tail = stream.inputs(table['declaration'])
    producer = bind(Path(__file__))
    cohort = read(cfg['cohort'])
    source = read(read(cfg['transport'])['declaration'])
    W.require(table['kind']==stream.KIND+'_schedule' and table['producer']==bind(Path(stream.__file__))
              and (table['exposure_ns'],table['tail_ns'])==(duration,tail)
              and source['protocol']==cfg['cohort'] and cohort['noise_seeds']==cfg['noise_seeds']
              and sorted(cfg['recording_order'])==['blank','mixed']
              and all(x in cfg['inputs'] for x in (producer,bind(Path(samples.__file__)),bind(Path(samples.recording.__file__))))
              and not (folder/'COMPLETE.json').exists(),'Use one declared inventory and paired noise sequence.')
    folder.mkdir(exist_ok=True,parents=True)
    order = sorted(clocks['co'],key=lambda key:clocks['co'][key]['pose'])
    W.require([clocks['co'][key]['pose'] for key in order]==[0,1,2],'Keep the physical pose order.')
    pairs = {}
    with ExitStack() as stack:
        store = mixed.Currents()
        signals = {key:{'co':[],'ba':[]} for key in order}
        for kind,plan in plans.items():
            done = read(native[kind])
            W.require(done['plan']==cfg['plans'][kind] and done['native_response_identity']==plan['native_response_identity'],
                      'Use the original native response for each group.')
            for name,rows in store.attach(stack,kind,done,plan,clocks[kind]).items():
                key = name if kind=='co' else clocks[kind][name]['view']
                signals[key][kind].extend(rows)
        for key in order:
            rows = sorted(signals[key]['co']+signals[key]['ba'],key=lambda x:x[0])
            W.require([[t,*r['source_parent_identity']] for t,r in rows]==table['order'][key],
                      'Preserve the complete delayed arrival order.')
        for slot,model in enumerate(cfg['recording_order']):
            views = [(key,(signals[key]['co'] if model=='mixed' else [])+signals[key]['ba']) for key in order]
            identity = dict(schedule=schedule,native=native,producer=producer,model=model)
            pairs[model] = capture(folder/f'input-{slot}',identity,views,store,plans['co']['native_channels'],
                                   cfg['noise_seeds'],duration,duration+tail)
    save(folder/'COMPLETE.json',dict(kind=KIND,schedule=schedule,producer=producer,native=native,pairs=pairs))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('schedule','co-native','ba-native','output'):
        parser.add_argument('--'+flag,type=Path,required=True)
    args = parser.parse_args()
    dest = args.output.resolve()
    W.require(dest.is_relative_to(W.ROOT/'.local'),'Keep the recorded measurements local.')
    run(bind(args.schedule),dict(co=bind(args.co_native),ba=bind(args.ba_native)),dest)
