"""Recover the last usable common charge knot in incomplete native groups."""
from __future__ import annotations

import argparse
from contextlib import closing
import math
from pathlib import Path
import sqlite3
import subprocess

import gegi_event_store as storage
import scenario_workflow as W

KIND = 'gegi_unfinished_clock_v1'
WORKER = Path(__file__).with_suffix('.jl')


def bind(path):
    return dict(ref=path.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(path))


def read(item):
    path = W.safe_path(W.ROOT,item['ref'])
    W.require(bind(path)==item,'Keep the sealed clock inputs.')
    return W.read(path)


def carrier_rows(event):
    for step in event['steps']:
        pair = step['endpoints']
        W.require([p['species'] for p in pair]==['electron','hole'],'Keep both members of each charge pair.')
        for endpoint in pair:
            if endpoint['status']=='contact' and endpoint['contact_ids'] and not endpoint['step_limit_reached']:
                continue
            W.require(not endpoint['contact_ids'] and endpoint['inside_semiconductor']
                      and endpoint['status'] in ('step_limit','stopped_without_contact'),
                      'Only modeled noncontact stops have recoverable times.')
            yield dict(step=step['input_step_index'],raw_row_index=step['raw_row_index'],endpoint=endpoint,
                       delay_ns=step['deposition_delay_ns'],position_mm=step['position_mm'],energy_keV=step['energy_keV'])


def prepare(declaration):
    cfg = read(declaration)
    req = read(cfg['request'])
    groups = []
    identity = None
    for key,item in cfg['stores'].items():
        done = read(item)
        model = done['native_response_identity']
        if identity is None:
            identity = model
            for name,digest in model['source_sha256'].items():
                W.require(W.sha(W.safe_path(W.ROOT,'simulation/'+name))==digest,'Keep the original field and drift code.')
        plan = read(done['plan'])
        db = (W.ROOT/done['plan']['ref']).parent/'native.sqlite'
        W.require(identity==model==plan['native_response_identity'] and W.sha(db)==done['artifacts']['native.sqlite']
                  and model['field_cache_sha256']==req['field_cache']['sha256'] and model['model_sha256']==req['model_sha256']
                  and model['analytic_semiconductor_boundary'] and not model['diffusion'] and not model['self_repulsion']
                  and model['drift_precision_bits']==64 and model['field_precision_bits']==32
                  and read(plan['native_request'])['numerics']==req['numerics'],
                  'Use one sealed set of fields and numerical settings.')
        with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as conn:
            store = object.__new__(storage.Store)
            store.db,store.path = conn,db
            for record in done['records']:
                if record['native_qualified'] or record['native_status']=='native_failed':
                    continue
                event,signals = store.read(record['event_id'],record['group_id'],with_signals=True)
                W.require(event['input_event_sha256']==record['input_sha256'] and event['status']==record['native_status']
                          and event['input_group']['source_parent_identity']==record['source_parent_identity']
                          and event['response_mode']==storage.NATIVE_SIGNAL_ONLY and signals is not None
                          and set(signals)==set(range(1,35)),'Keep the original group and all electrode signals.')
                dt = model['drift_dt_ns']
                grid = signals[1]['time_ns']
                W.require(grid==[i*dt for i in range(len(grid))] and len(grid)>1
                          and all(v['time_ns']==grid and len(v['signed_induced_keV'])==len(grid) for v in signals.values()),
                          'Require the regular, summed native grid.')
                rows = list(carrier_rows(event))
                W.require(rows and all(math.isfinite(r['delay_ns']) and r['delay_ns']>=0 for r in rows),
                          'Preserve the original deposit delays and unresolved endpoints.')
                groups.append(dict(store=key,event=record['event_id'],group=record['group_id'],parent=record['source_parent_identity'],
                                   input_sha256=record['input_sha256'],status=event['status'],samples=len(grid),carriers=rows))
    W.require(cfg['kind']==KIND+'_declaration' and len(groups)==cfg['expected_groups']
              and sum(len(g['carriers']) for g in groups)==cfg['expected_carriers'],
              'Keep every declared unresolved group.')
    return dict(kind=KIND+'_plan',declaration=declaration,request=cfg['request'],worker=bind(WORKER),
                producer=bind(Path(__file__)),groups=groups,dt_ns=identity['drift_dt_ns'],max_steps=identity['max_steps'])


def collect(plan,folder):
    data = read(plan)
    dt = data['dt_ns']
    results = []
    for i,group in enumerate(data['groups'],1):
        link = bind(folder/f'clock-{i}.json')
        record = read(link)
        W.require(record['index']==i and record['plan_sha256']==plan['sha256']
                  and record['worker_sha256']==data['worker']['sha256'],'Keep each timing checkpoint on its own group.')
        last = group['samples']-1
        for row,stop in zip(group['carriers'],record['times'],strict=True):
            W.require((stop['step'],stop['species'],stop['raw_row_index'])==
                      (row['step'],row['endpoint']['species'],row['raw_row_index'])
                      and math.isfinite(stop['end_ns']) and stop['end_ns']>=0
                      and 0<=stop['last_knot']<row['endpoint']['samples']
                      and (not stop['last_knot'] or dt*stop['last_knot']<stop['end_ns']),
                      'Keep the original unfinished path and its last interior knot.')
            # replay.causal_sum interpolates at age = group_time - delay.
            # A fractional delay can put the next group knot beyond support.
            while last>0 and last*dt-row['delay_ns']>stop['last_knot']*dt:
                last -= 1
        result = {k:v for k,v in group.items() if k!='carriers'}
        result.update(clock=link,carriers=len(record['times']),last_index=last,open_stop_ns=dt*last,
                      earliest_stop_ns=min(r['end_ns']+a['delay_ns'] for r,a in zip(record['times'],group['carriers'],strict=True)))
        results.append(result)
        print(group['store'],group['event'],len(record['times']),result['earliest_stop_ns'],last*dt,flush=True)
    return dict(kind=KIND,plan=plan,groups=results,terminal_complete=False,scope=read(data['declaration'])['scope'])


def run(path):
    root = path.parent
    W.require(root.is_relative_to(W.ROOT/'.local') and not (root/'COMPLETE.json').exists(),
              'Keep unfinished clocks alongside the private input declaration.')
    plan = root/'plan.json'
    with W.execution_lease(W.ROOT):
        if not plan.exists():
            W.write(plan,prepare(bind(path)))
        data = W.read(plan)
        W.require(data['declaration']==bind(path) and data['worker']==bind(WORKER)
                  and data['producer']==bind(Path(__file__)),'Resume only this timing plan.')
        if any(not (root/f'clock-{i}.json').exists() for i in range(1,len(data['groups'])+1)):
            threads = read(data['request'])['selection']['threads']
            env = W.child_env(threads)
            subprocess.run([env['JULIA_EXE'],'--startup-file=no','--threads='+str(threads),
                            '--project='+str(W.ROOT/'simulation'),str(WORKER),str(plan)],env=env,cwd=W.ROOT,check=True)
        W.write(root/'COMPLETE.json',collect(bind(plan),root))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    run(parser.parse_args().declaration.resolve())
