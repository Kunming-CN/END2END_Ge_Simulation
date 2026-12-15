"""Continuous Co and initial Ba readout on the frozen off-grid exposure."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from pathlib import Path

import gegi_mixed_pose_readout as mixed

W, bind, read, save = mixed.W, mixed.bind, mixed.read, mixed.save
KIND = 'gegi_interior_stream_v1'


def inputs(declaration):
    cfg = read(declaration)
    source = read(cfg['transport'])
    co, ba = read(source['co_schedule']), read(source['ba_schedule'])
    prior = read(cfg['protocol'])
    report = read(prior['report'])
    for ref in prior['inputs'] + cfg['inputs']:
        mixed.model.bound(ref)
    clocks = dict(co={x['id']:x for x in co['exposures']}, ba=ba['views'])
    plans = {k:read(cfg['plans'][k]) for k in clocks}
    seeds = cfg['noise_seeds']
    W.require(cfg['kind']==KIND+'_declaration' and source['kind']=='gegi_interior_pose_v1_transport'
              and co['declaration']==read(ba['declaration'])['declaration']==source['declaration']
              and ba['exposure_ns']==read(read(source['declaration'])['cobalt'])['exposure_seconds']*1e9
              and set(seeds)==set(clocks['co']) and len(set(seeds.values()))==len(seeds)==3
              and set(seeds.values()).isdisjoint(prior['noise_seeds'].values())
              and report['identity']['readout_tail_ns']==prior['tail_ns']
              and report['readout']['producer_sha256']==mixed.model.stream.PRODUCER_SHA256
              and plans['co']['native_channels']==plans['ba']['native_channels']
              and plans['co']['native_response_identity']==plans['ba']['native_response_identity'],
              'Use the independent exposure clocks with the original detector and readout.')
    for k,plan in plans.items():
        W.require(plan['library']==source['batches'][k] and plan['reference_full']==source['native_reference']
                  and plan['initial_parent_count']==sum(len(x['births_ns']) for x in clocks[k].values()),
                  'Keep the complete parent inventory for each source.')
    return cfg, clocks, plans, ba['exposure_ns'], prior['tail_ns']


def prepare(declaration, folder):
    cfg, clocks, plans, duration, tail = inputs(declaration)
    order = {v:[] for v in clocks['co']}
    for k,plan in plans.items():
        for item in plan['groups']:
            name,i = item['source_parent_identity']
            group = item['group']
            clock = clocks[k][name]
            key = name if k=='co' else clock['view']
            birth = clock['births_ns'][i]
            W.require(group['source_parent_identity']==[name,i] and 0<=birth<duration
                      and group['transport_parent_origin_absolute_ns']==birth,
                      'Preserve birth time and delayed deposit time separately.')
            order[key].append([birth+group['group_origin_time_ns'],name,i])
    for rows in order.values():
        rows.sort(key=lambda x:x[0])
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'schedule.json',dict(kind=KIND+'_schedule',declaration=declaration,
         producer=bind(Path(__file__)),exposure_ns=duration,tail_ns=tail,order=order))
    print('Scheduled groups by view', {k:len(v) for k,v in order.items()},flush=True)


def run(schedule, native, folder):
    table = read(schedule)
    cfg, clocks, plans, duration, tail = inputs(table['declaration'])
    producer = bind(Path(__file__))
    W.require(table['kind']==KIND+'_schedule' and table['producer']==producer
              and (table['exposure_ns'],table['tail_ns'])==(duration,tail)
              and not (folder/'COMPLETE.json').exists(),'Use the original sealed schedule.')
    folder.mkdir(exist_ok=True,parents=True)
    views = {}
    with ExitStack() as stack:
        store = mixed.Currents()
        items = {key:[] for key in clocks['co']}
        for k,plan in plans.items():
            done = read(native[k])
            W.require(done['plan']==cfg['plans'][k] and done['native_response_identity']==plan['native_response_identity'],
                      'Use the scheduled response stores.')
            for name,rows in store.attach(stack,k,done,plan,clocks[k]).items():
                key = name if k=='co' else clocks[k][name]['view']
                items[key].extend(rows)
        for key,rows in items.items():
            rows.sort(key=lambda x:x[0])
            W.require([[t,*r['source_parent_identity']] for t,r in rows]==table['order'][key],
                      'Keep every scheduled current in order.')
            path = folder/(key+'.json')
            identity = dict(view=key,schedule=schedule,native=native,producer=producer)
            if not path.exists():
                rec = mixed.continuous.record(rows,store,plans['co']['native_channels'],
                                              duration+tail,cfg['noise_seeds'][key])
                save(path,dict(**identity,recording=rec))
            data = W.read(path)
            W.require(all(data[k]==v for k,v in identity.items()),'Resume the same readout only.')
            rec = data['recording']
            views[key] = dict(record=bind(path),status=rec['status'],count=rec['count'],
                              committed=rec['committed'],missing=rec['missing'],
                              committed_candidates=sum(c['candidate'] for c in rec['cards']))
            print(key,rec['status'],rec['committed'],flush=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=producer,schedule=schedule,native=native,
         live_time_ns=duration+tail,recordings=views,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--declaration',type=Path)
    source.add_argument('--schedule',type=Path)
    parser.add_argument('--co-native',type=Path)
    parser.add_argument('--ba-native',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    dest = args.output.resolve()
    W.require(dest.is_relative_to(W.ROOT/'.local'),'Keep exposures local.')
    if args.declaration:
        prepare(bind(args.declaration),dest)
    else:
        if not (args.co_native and args.ba_native):
            parser.error('Both native completions are required for continuous readout.')
        run(bind(args.schedule),dict(co=bind(args.co_native),ba=bind(args.ba_native)),dest)
