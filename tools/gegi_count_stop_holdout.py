"""Evaluate the frozen count-stop estimator on independent isolated parent signals."""
from __future__ import annotations

import argparse
from collections import defaultdict
import math
from pathlib import Path

import gegi_count_stop_mixture as model
import gegi_decay_position_readout as source

W,read,bind,save=model.W,model.read,model.bind,model.save
KIND='gegi_count_stop_holdout_v1'


def infer(n,known,marked,unknown,calibration,grid):
    """Enumerate count completions, never using the simulated position."""
    trials=[]
    for added in range(unknown+1):
        for extra_mark in range(added+1):
            counts=[marked+extra_mark,known-marked+added-extra_mark,n-known-added]
            W.require(min(counts)>0,'This fitted protocol requires three occupied classes.')
            for case in calibration:
                fits={k:model.fit(counts,case['uniform_cs'],case['final_cs'],co) for k,co in grid.items()}
                best=max(r['log_likelihood'] for r in fits.values())
                points={k:dict(co_fraction=r['co_fraction'],log_likelihood=r['log_likelihood'],
                               relative_likelihood=math.exp(r['log_likelihood']-best)) for k,r in fits.items()}
                trials.append(dict(observed_counts=counts,calibration_added=case['additional_counts'],profiles=points,
                                   maximizing=[k for k,r in fits.items() if r['log_likelihood']==best]))
    return trials


def assess(trials,grid,truth):
    keys=sorted({k for r in trials for k in r['maximizing']})
    radii=sorted({math.hypot(*grid[k]) for k in keys})
    sides=sorted({math.copysign(1,grid[k][0]) for k in keys})
    def decision(options,answer):
        if answer not in options:
            return 'wrong_for_all'
        return 'correct_for_all' if len(options)==1 else 'ambiguous'
    return dict(maximizers=keys,distances_mm=radii,position=decision(keys,truth),
                side=decision(sides,math.copysign(1,grid[truth][0])),
                radius=decision(radii,math.hypot(*grid[truth])))


def run(declaration,folder):
    cfg=read(declaration)
    for item in cfg['inputs']:
        source.decay.lines.bound(item)
    fixed=read(cfg['model'])
    reference=read(fixed['declaration'])
    strip=read(reference['strip'])
    base=read(strip['declaration'])
    original=read(read(base['cobalt'])['declaration'])
    independent=read(cfg['independent'])
    physical=read(independent['declaration'])
    done=read(independent['native'])
    plan=read(done['plan'])
    W.require(cfg['kind']==KIND+'_declaration' and fixed['kind']==model.KIND
              and fixed['producer']==bind(Path(model.__file__)) and physical['reference']==base['mixed']
              and plan['independent_mixed_cases'] and plan['live_time_ns']==read(reference['acquisition'])['live_time_ns']
              and done['native_response_identity']==read(original['reference_native'])['native_response_identity']
              and original['mark']==source.counts.MARK and original['phase_ns']==0. and original['noise_seed'] is None
              and not (folder/'COMPLETE.json').exists(),'Keep the original independent cohorts and frozen readout model.')
    grid={k:model.probabilities(r['parents'],r['counts'][8],r['counts'][0]) for k,r in strip['cobalt'].items()}
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/'readout.json'
    producer=bind(Path(__file__))
    if not path.exists():
        rows=source._readout(original,independent['native'])
        save(path,dict(declaration=declaration,producer=producer,rows=rows))
    stage=W.read(path)
    W.require(stage['declaration']==declaration and stage['producer']==producer,
              'Keep the saved isolated observations and their original identities.')
    groups=defaultdict(list)
    census=plan['census']
    for row in stage['rows']:
        groups[census[row['block']]['case_id']].append(row)
    cases=[]
    for case,prior in zip(physical['cases'],independent['rows'],strict=True):
        name=case['case_id']
        blocks=[r for r in census.values() if r['case_id']==name]
        n=sum(r['parents'] for r in blocks)
        rows=groups[name]
        W.require(prior['case_id']==name and n==fixed['clock']['parent_count']
                  and len(rows)==sum(r['in_window'] for r in blocks)
                  and len(rows)==len({(r['block'],r['id']) for r in rows}),
                  'Keep each original in-window parent once and all initial parents in the denominator.')
        unknown=[[r['block'],r['id']] for r in rows if r['triggered'] is None or r.get('triggers',0)>1]
        selected=[r for r in rows if r.get('triggers')==1]
        hits=sum(any(1<=cid<=8 for cid in r['first_step_contacts']) for r in selected)
        trials=infer(n,len(selected),hits,len(unknown),fixed['fits'],grid)
        truth=case['configured_position']
        assessment=assess(trials,fixed['positions_mm'],truth)
        cases.append(dict(case_id=name,configured=truth,parents=n,triggered=len(selected),marked=hits,
                          unknown=unknown,completions=len(trials),trials=trials,continuous_status=prior['status'],
                          **assessment))
        print(name,len(selected),hits,len(unknown),len(trials),assessment,flush=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,producer=producer,readout=bind(path),
         cases=cases,positions_mm=fixed['positions_mm'],scope=cfg['scope'],status='isolated_count_stop_holdout'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep held-out measurements under .local.')
    run(bind(args.declaration),folder)
