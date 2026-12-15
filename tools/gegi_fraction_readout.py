"""Resume only new complete-signal cells for the mixed-source outer set."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import multiprocessing
from pathlib import Path
import sqlite3
import time

import gegi_common_readout_fraction as fraction

W, read, bind, save = fraction.W, fraction.read, fraction.bind, fraction.save
model = fraction.model


def cells(paths, upper):
    """Yield exactly the states covering [0, upper], including switches at zero."""
    for i,path in enumerate(paths):
        for boundary,token in path:
            yield min(boundary,upper),i,token
            if boundary>=upper:
                break


def select(cfg, plan):
    stop = min([1.]+[r['level'] for c in plan['clocks'] for r in c['cs'] if r['missing'] is not None])
    tokens = {t for paths in plan['paths'].values() for _,_,t in cells(paths,stop)}
    jobs = {t:plan['jobs'][t] for t in tokens if t in plan['jobs']}
    reused = {t:plan['reused'][t] for t in tokens if t in plan['reused']}
    W.require(cfg['kind']==fraction.KIND+'_execution' and plan['kind']==fraction.KIND+'_plan'
              and plan['producer']==bind(Path(fraction.__file__)) and model.np.__version__==plan['numpy_version']
              and cfg['complete_through']==stop and len(jobs)==cfg['needed'] and len(reused)==cfg['reused']
              and len(jobs)+len(reused)==len(tokens) and not tokens.intersection(plan['unavailable'])
              and len(plan['jobs'])-len(jobs)==cfg['deferred'],'Preserve the exact complete-reference domain.')
    return jobs,reused


def simulate(item):
    token,job = item
    clocks,cs,banks,layout,live,noise = _shared
    i = job['index']
    t,levels,parents = clocks[i]
    start = time.perf_counter()
    draw = t,levels<job['upper'],parents
    val = model._simulate(draw,cs,banks[job['key']],layout,noise+i,live)
    W.require(val['groups_in_window']==job['groups'],'Signal count changed in a fraction cell.')
    return token,W.encoded(val),time.perf_counter()-start


def run(execution, folder):
    global _shared
    cfg = read(execution)
    plan = read(cfg['plan'])
    jobs,reused = select(cfg,plan)
    for ref in reused.values():
        model.bound(ref)
    store = folder/'responses.sqlite'
    identity = dict(execution=execution,producer=bind(Path(__file__)),readout=model.stream.PRODUCER_SHA256)
    started = time.monotonic()
    with closing(sqlite3.connect(store)) as db:
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY, identity BLOB)')
            db.execute('CREATE TABLE IF NOT EXISTS responses (token TEXT PRIMARY KEY, value BLOB, elapsed_s REAL)')
            db.execute('INSERT OR IGNORE INTO metadata VALUES (1,?)',(W.encoded(identity),))
        done = {t for t, in db.execute('SELECT token FROM responses')}
        W.require(done<=jobs.keys() and json.loads(db.execute('SELECT identity FROM metadata WHERE id=1').fetchone()[0])==identity,
                  'Resume only the declared readout, kernels and clocks.')
        todo = [(token,job) for token,job in jobs.items() if token not in done]
        # Finish all positions at the pure-Co boundary first, then complete one column at a time.
        first = {path[0][1] for paths in plan['paths'].values() for path in paths}
        todo.sort(key=lambda x:(x[0] not in first,x[1]['key'],x[1]['upper'],x[1]['index']))
        print('remaining',len(todo),'saved',len(done),flush=True)
        if todo:
            base,report,_,_,cs,_,banks,layout = fraction.inputs(plan['declaration'])
            clocks = [fraction.clock(report,base['random_seed'],i) for i in range(base['replicates'])]
            _shared = clocks,cs,banks,layout,report['live_time_ns'],base['noise_seed_base']
            # Workers inherit the same immutable calibrated currents. Only the parent writes.
            with multiprocessing.get_context('fork').Pool(cfg['workers']) as pool:
                for token,payload,elapsed in pool.imap_unordered(simulate,todo):
                    with db:
                        db.execute('INSERT INTO responses VALUES (?,?,?)',(token,payload,elapsed))
                    done.add(token)
                    if len(done)%25==0 or len(done)==len(jobs) or len(done)==len(first):
                        print(len(done),'of',len(jobs),'elapsed_s',round(time.monotonic()-started,2),flush=True)
        W.require(done==jobs.keys(),'Keep all distinct response states.')
    save(folder/'readout.json',dict(**identity,store=bind(store),completed=len(done),reused=len(reused),
                                    deferred=cfg['deferred'],complete_through=cfg['complete_through']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execution',type=Path,required=True)
    args = parser.parse_args()
    path = args.execution.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not (path.parent/'readout.json').exists(),
              'Keep the frozen readout local. Resume only missing responses.')
    run(bind(path),path.parent)
