"""Invert the original mixed-source rank test over exact shared-readout cells."""
from __future__ import annotations

import argparse
from bisect import bisect_left
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3

import gegi_fraction_readout as run
from gegi_observation_control import preserve

W, read, bind = run.W, run.read, run.bind
KIND = 'gegi_common_readout_region_v1'


def bands(rows):
    """Join adjacent equal decisions only. Every upper limit is included."""
    result = []
    for end,rank in rows:
        status = 'excluded' if rank==1 else 'retained'
        if result and result[-1]['status']==status:
            result[-1]['upper'] = end
        else:
            result.append(dict(lower=result[-1]['upper'] if result else 0.,include_lower=not result,
                               upper=end,status=status))
    return result


def invert(paths, stop, counts, observed, anchors, rank=run.model._rank):
    # Update all coincident switches together. A threshold itself belongs to
    # the old state, even at zero. No midpoint or floating epsilon is needed.
    end_states = {}
    for end,i,token in run.cells(paths,stop):
        end_states.setdefault(end,[]).append((i,token))
    states = [None]*len(paths)
    rows = []
    saved = {}
    for f,test in anchors:
        if f<=stop:
            W.require('upper_rank' in test,'Reuse the complete original decision.')
            saved[tuple(p[bisect_left([x[0] for x in p],f)][1] for p in paths)] = test['upper_rank']
    for end in sorted(end_states,reverse=True):
        for i,token in end_states[end]:
            states[i] = token
        value = saved.get(tuple(states))
        if value is None:
            value = rank(observed,[counts[t] for t in states])['upper_rank']
        rows.append([end,value])
    rows.reverse()
    return dict(ranks=rows,bands=bands(rows),archived=len(saved))


def collect(execution, folder):
    cfg = read(execution)
    plan = read(cfg['plan'])
    jobs, reused = run.select(cfg,plan)
    declaration = read(plan['declaration'])
    prior = read(declaration['prompt'])
    single = read(declaration['single'])
    source = read(single['declaration'])
    stop = cfg['complete_through']
    store = folder/'responses.sqlite'
    expected = dict(execution=execution,producer=bind(Path(run.__file__)),readout=run.model.stream.PRODUCER_SHA256)
    with closing(sqlite3.connect(store.as_uri()+'?mode=ro',uri=True,timeout=30)) as db:
        meta = json.loads(db.execute('SELECT identity FROM metadata WHERE id=1').fetchone()[0])
        W.require(meta==expected,'Keep the recorded signal producer and original execution.')
        responses = dict(db.execute('SELECT token,value FROM responses'))
    W.require(responses.keys()<=jobs.keys(),'Unexpected recorded fraction state.')
    counts = {t:read(item)['value']['counts'] for t,item in reused.items()}
    counts.update((t,json.loads(buf)['counts']) for t,buf in responses.items())
    reports, summary = {}, {}
    for column,(key,paths) in enumerate(sorted(plan['paths'].items())):
        tokens = sorted({t for _,_,t in run.cells(paths,stop)})
        remaining = sum(t not in counts for t in tokens)
        if remaining:
            print(key,'pending',remaining)
            continue
        digest = hashlib.sha256()
        for t in tokens:
            digest.update(W.encoded([t,counts[t]]))
        identity = dict(execution=execution,producer=bind(Path(__file__)),key=key,
                        count_sha256=digest.hexdigest(),signals=len(tokens))
        target = folder/f'column-{column}.json'
        if not target.exists():
            anchors = [(f,prior['observed']['tests'][name][key]) for name,f in plan['anchors'].items()]
            profile = invert(paths,stop,counts,plan['counts'],anchors)
            preserve(target,dict(**identity,**profile))
        value = W.read(target)
        W.require(all(value[k]==v for k,v in identity.items()) and value['ranks'][-1][0]==stop,
                  'Reuse the same column with its original paired counts.')
        reports[key] = bind(target)
        summary[key] = dict(bands=value['bands'],cells=len(value['ranks']),pure_co_rank=value['ranks'][0][1])
        print(key,summary[key])
    if not (folder/'readout.json').exists() or reports.keys()!=plan['paths'].keys():
        return
    receipt = bind(folder/'readout.json')
    done = read(receipt)
    W.require(responses.keys()==jobs.keys() and done['store']==bind(store) and done['completed']==len(jobs)
              and all(done[k]==v for k,v in expected.items()),'Complete the original common-readout job first.')
    missing = sorted([dict(index=c['index'],level=r['level'],ordinal=r['ordinal'],reason=r['missing'])
                      for c in plan['clocks'] for r in c['cs'] if r['missing'] is not None],key=lambda x:x['level'])
    W.require(missing and missing[0]['level']==stop and stop<1.,
              'Keep the unresolved fraction suffix for the original observation.')
    outcome = dict(status='conditional_fraction_outer_set',positions_mm=plan['positions_mm'],
                   observations=plan['counts'],complete_through=stop,columns=summary,unresolved=missing,
                   pure_cs=dict(status='unresolved_reference',cobalt_position_mm=None),
                   references=len(plan['clocks']),new=done['completed'],reused=done['reused'],
                   scope=declaration['scope'])
    result = folder/'COMPLETE.json'
    preserve(result,dict(kind=KIND,execution=execution,readout=receipt,producer=bind(Path(__file__)),
                         columns=reports,single=declaration['single'],outcome=outcome))
    study = dict(kind='gegi_source_study_v1',title='Shared readout and source activity fraction',
                 acquisition=dict(run_name=folder.name,report=source['acquisition'],candidate_archive=source['archive'],
                                  selected_original_trigger_ids=single['outcome']['candidate_ids']),
                 source_model='finite_whole_parent_mixed_count_stop',
                 source_points=[dict(id=k,source_mm=v) for k,v in plan['positions_mm'].items()],
                 artifacts=[dict(role='single_acquisition_outcome',kind=single['kind'],
                                 title='Original single-view evidence',**declaration['single']),
                            dict(role='common_readout_region',kind=KIND,title='Cs fraction and Co position',**bind(result))],
                 stages=[],scope=declaration['scope'])
    preserve(folder/'study.json',study)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execution',type=Path,required=True)
    args = parser.parse_args()
    path = args.execution.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local'),'Keep measurements under .local.')
    collect(bind(path),path.parent)
