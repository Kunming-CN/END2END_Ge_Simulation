"""Compare isolated whole Co-60 decays without using incident photon labels."""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import closing
import math
from pathlib import Path
import sqlite3

import gegi_decay_position as decay
import gegi_line_count_distance as counts

W,read,save,bind=decay.W,decay.read,decay.save,decay.bind


def _readout(cfg,completion):
    done=read(completion)
    plan=read(done['plan'])
    file=decay.lines.bound(done['plan']).parent/'native.sqlite'
    W.require(W.sha(file)==done['artifacts']['native.sqlite']
              and plan['native_response_identity']==done['native_response_identity']
              and [(g['source_parent_identity'],g['input_sha256']) for g in plan['groups']]
              ==[(r['source_parent_identity'],r['input_sha256']) for r in done['records']],
              'Keep the original detector response and every pulse group.')
    groups=defaultdict(list)
    for row in done['records']:
        groups[tuple(row['source_parent_identity'])].append(row)
    rows=[]
    with closing(sqlite3.connect(file.as_uri()+'?mode=ro',uri=True)) as db:
        store=object.__new__(counts.storage.Store)
        store.path,store.db=file,db
        for (block,i),records in groups.items():
            if len(records)==1:
                # All prompt products already share the same original current.
                rows.append(counts._adc(cfg,plan,records[0],store))
            else:
                # Multiple time groups need a joint acquisition window. Never
                # count a daughter as a second independent source observation.
                rows.append(dict(block=block,id=i,triggered=None,native_status='multiple_groups_unavailable',
                                 group_ids=[r['group_id'] for r in records]))
    return rows


def _split(libraries,rows):
    roster,calibration,evaluation={},{},{}
    for lib in libraries:
        name=lib['library_id']
        roster[name]=lib['source_position_global_mm']
        n=lib['initial_parent_count']
        events={r['id']:r for r in rows if r['block']==name}
        W.require(n%2==0 and len(events)==lib['census']['nonzero_parents']
                  and all(0<=i<n for i in events),'Require every positive parent before imputing quiet zeros.')
        for part,start in ((calibration,0),(evaluation,n//2)):
            selected=[r for i,r in events.items() if start<=i<start+n//2]
            triggers=[r for r in selected if r['triggered']]
            part[name]=dict(n=n//2,positive=len(selected),triggered=len(triggers),
                unknown=sum(r['triggered'] is None for r in selected),
                marked=sum(any(1<=i<=8 for i in r['first_step_contacts']) for r in triggers))
    W.require(sum(lib['census']['nonzero_parents'] for lib in libraries)==len(rows)
              and len(roster)==len(libraries),'Account for each position and original parent exactly once.')
    return roster,calibration,evaluation


def compare(observation,calibration,confidence,conditional):
    """One parent stratum, so no line selection or across-line correction."""
    tests=[]
    for key,ref in calibration.items():
        p=[counts.fisher(x,n,y,m) for x,n in counts._outcomes(observation,conditional)
           for y,m in counts._outcomes(ref,conditional)]
        tests.append(dict(candidate=key,p_bounds=[min(p),max(p)]))
    return dict(comparisons=tests,
        possible_set=[r['candidate'] for r in tests if r['p_bounds'][1]>1-confidence],
        definite_set=[r['candidate'] for r in tests if r['p_bounds'][0]>1-confidence])


def run(declaration,completion,folder):
    cfg=read(declaration)
    old=read(cfg['reference_library'])
    prior=read(cfg['reference_native'])
    current=read(completion)
    plan=read(current['plan'])
    batch=read(plan['library'])
    W.require(cfg['kind']==decay.KIND+'_declaration' and cfg['phase_ns']==0. and cfg['noise_seed'] is None
              and cfg['trigger_profile']=='standard' and cfg['mark']==counts.MARK
              and cfg['endpoint']=='at_least_one_coincident_trigger' and 0.<cfg['confidence']<1.
              and cfg['reference_native']==old['provenance']['parent_native_response']['completion']
              and prior['native_response_identity']==current['native_response_identity']
              and plan.get('decay_position_batch') and batch['declaration']==declaration
              and not (folder/'COMPLETE.json').exists(),'Use the declared independent whole-parent comparison.')
    libraries=[old]+[read(ref) for ref in batch['blocks']]
    folder.mkdir(parents=True,exist_ok=True)
    adc=folder/'readout.json'
    if not adc.exists():
        rows=_readout(cfg,cfg['reference_native'])+_readout(cfg,completion)
        save(adc,dict(declaration=declaration,native=completion,rows=rows,producer=bind(Path(__file__))))
    signals=W.read(adc)
    W.require(signals['declaration']==declaration and signals['native']==completion,'Keep the original ADC decisions.')
    roster,calibration,evaluation=_split(libraries,signals['rows'])
    analyses,summary={},{}
    for key in ('known_exposure','conditional_on_trigger'):
        results=[]
        for name,obs in evaluation.items():
            case=compare(obs,calibration,cfg['confidence'],key=='conditional_on_trigger')
            candidates=case['possible_set']
            case.update(reference_id=name,covered=name in candidates,
                        distance_set_mm=sorted({math.hypot(*roster[k]) for k in candidates}),
                        unique_position_mm=roster[candidates[0]] if len(candidates)==1
                        and candidates==case['definite_set'] else None)
            results.append(case)
        analyses[key]=results
        summary[key]=dict(cases=len(results),covered=sum(c['covered'] for c in results),
            unique=sum(c['unique_position_mm'] is not None for c in results),
            single_radius=sum(len(c['distance_set_mm'])==1 for c in results))
    save(folder/'COMPLETE.json',dict(kind=decay.KIND,declaration=declaration,native=completion,
        readout=bind(adc),positions_mm=roster,calibration=calibration,evaluation=evaluation,
        confidence=cfg['confidence'],analyses=analyses,summary=summary,scope=cfg['scope'],
        status='isolated_whole_decays_finite_grid_only',producer=bind(Path(__file__)),
        dependencies=[bind(Path(m.__file__)) for m in (counts,counts.pulse,counts.pulse.D)]))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--native',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep the holdout under .local.')
    run(bind(args.declaration),bind(args.native),folder)
