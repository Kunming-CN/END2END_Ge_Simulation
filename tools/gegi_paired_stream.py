"""Read the opposite Co position with the same Ba arrivals and electronic noise."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from pathlib import Path

import gegi_interior_stream as original
from gegi_paired_interior import KIND, W, bind, fixed, read, save


def prepare(transport, co_plan, folder):
    left = read(transport)
    cfg = read(left['declaration'])
    pair = read(cfg['pair'])
    right = read(pair['right_clock'])
    stream, clocks, plans, duration, tail = original.inputs(right['declaration'])
    plan = read(co_plan)
    schedule = read(left['co_schedule'])
    W.require(left['kind']==KIND+'_transport' and left['right']==pair['right']==stream['transport']
              and schedule['paired_schedule']==read(left['right'])['co_schedule']
              and plan['library']==left['batches']['co'] and plans['ba']['library']==left['batches']['ba']
              and left['ba_schedule']==read(left['right'])['ba_schedule']
              and plan['native_channels']==plans['ba']['native_channels']
              and plan['native_response_identity']==plans['ba']['native_response_identity']
              and right['exposure_ns']==duration and right['tail_ns']==tail,
              'Keep the same detector, paired source births, initial Ba clock and electronics.')
    # The original sequence places Co before Ba on an exact time tie.
    order = {key:[] for key in clocks['co']}
    for v in schedule['exposures']:
        W.require(v['births_ns']==clocks['co'][v['id']]['births_ns'],'Do not resample the activity clock.')
    for item in plan['groups']:
        name,i = item['source_parent_identity']
        group = item['group']
        t = clocks['co'][name]['births_ns'][i]
        W.require(group['source_parent_identity']==[name,i] and group['transport_parent_origin_absolute_ns']==t,
                  'Keep the independent Co flight time relative to the same parent birth.')
        order[name].append([t+group['group_origin_time_ns'],name,i])
    for key,rows in order.items():
        rows.extend(r for r in right['order'][key] if r[1] in clocks['ba'])
        rows.sort(key=lambda r:r[0])
    W.require(sum(map(len,order.values()))==len(plan['groups'])+len(plans['ba']['groups']),
              'Every scheduled background current must occur exactly once.')
    folder.mkdir(parents=True,exist_ok=True)
    producer = bind(Path(__file__))
    declaration = fixed(folder/'paired-stream.json',dict(kind=KIND+'_stream',transport=transport,
        pair=cfg['pair'],right_clock=pair['right_clock'],producer=producer,protocol=stream['protocol'],
        plans=dict(co=co_plan,ba=stream['plans']['ba']),noise_seeds=stream['noise_seeds'],scope=pair['scope']))
    save(folder/'schedule.json',dict(kind=KIND+'_schedule',declaration=declaration,producer=producer,
                                    exposure_ns=duration,tail_ns=tail,order=order))
    print('Scheduled paired currents', {k:len(v) for k,v in order.items()})


def run(schedule, co_native, right_recording, folder):
    table = read(schedule)
    cfg = read(table['declaration'])
    right = read(right_recording)
    stream, clocks, plans, duration, tail = original.inputs(read(cfg['right_clock'])['declaration'])
    producer = bind(Path(__file__))
    W.require(table['kind']==KIND+'_schedule' and cfg['producer']==table['producer']==producer
              and right['schedule']==cfg['right_clock'] and right['live_time_ns']==duration+tail
              and cfg['noise_seeds']==stream['noise_seeds'] and not (folder/'COMPLETE.json').exists(),
              'Read only the matched noise and source clocks.')
    folder.mkdir(parents=True,exist_ok=True)
    native = dict(co=co_native,ba=right['native']['ba'])
    plans['co'] = read(cfg['plans']['co'])
    views = {}
    with ExitStack() as stack:
        stores = original.mixed.Currents()
        arrivals = {key:[] for key in clocks['co']}
        for isotope,plan in plans.items():
            done = read(native[isotope])
            W.require(done['plan']==cfg['plans'][isotope] and done['native_response_identity']==plan['native_response_identity'],
                      'Use the scheduled Co currents and the original Ba store.')
            groups = stores.attach(stack,isotope,done,plan,clocks[isotope])
            for name,rows in groups.items():
                key = name if isotope=='co' else clocks['ba'][name]['view']
                arrivals[key].extend(rows)
        for key,rows in arrivals.items():
            rows.sort(key=lambda item:item[0])
            W.require([[t,*r['source_parent_identity']] for t,r in rows]==table['order'][key],
                      'Preserve the complete paired clock and every unresolved current.')
            path = folder/(key+'.json')
            identity = dict(view=key,producer=producer,schedule=schedule,native=native,right=right_recording)
            if not path.exists():
                rec = original.mixed.continuous.record(rows,stores,plans['co']['native_channels'],
                                                       duration+tail,cfg['noise_seeds'][key])
                save(path,dict(**identity,recording=rec))
            saved = W.read(path)
            W.require(all(saved[k]==v for k,v in identity.items()),'Resume the same paired observation.')
            rec = saved['recording']
            views[key] = dict(record=bind(path),status=rec['status'],count=rec['count'],
                              committed=rec['committed'],missing=rec['missing'],
                              committed_candidates=sum(c['candidate'] for c in rec['cards']))
            print(key,rec['status'],rec['committed'],flush=True)
    save(folder/'COMPLETE.json',dict(kind=original.KIND,producer=producer,schedule=schedule,native=native,
         right=right_recording,live_time_ns=duration+tail,recordings=views,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--transport',type=Path)
    mode.add_argument('--schedule',type=Path)
    parser.add_argument('--co-plan',type=Path)
    parser.add_argument('--co-native',type=Path)
    parser.add_argument('--right-recording',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    dest = args.output.resolve()
    W.require(dest.is_relative_to(W.ROOT/'.local'),'Keep the paired recordings local.')
    if args.transport:
        W.require(args.co_plan,'Supply the paired Co plan.')
        prepare(bind(args.transport),bind(args.co_plan),dest)
    else:
        W.require(args.co_native and args.right_recording,'Supply both the new Co store and right recording.')
        run(bind(args.schedule),bind(args.co_native),bind(args.right_recording),dest)
