"""Common detector poses for all four isolated cobalt hypotheses."""
from __future__ import annotations

import argparse
from itertools import combinations
import json
import math
from pathlib import Path

import gegi_two_pose_distance as pair

W,bind,read,save=pair.W,pair.bind,pair.read,pair.save
KIND='gegi_three_pose_location_v1'
PAIRS=list(combinations(range(3),2))


def local_map(grid,extra,poses):
    lookup={tuple(v):key for key,v in {**grid,**extra}.items()}
    W.require(len(lookup)==len(grid)+len(extra) and poses==[[0,0,0],[-120,0,120],[120,0,120]],
              'Require unique detector-relative positions and the same three views for every case.')
    out={}
    for key,(x,y,z) in grid.items():
        out[key]=[key]+[lookup[(cx-x,y-cy,cz-z)] for cx,cy,cz in poses[1:]]
    W.require(all(len(set(r))==3 for r in out.values()) and set(sum(out.values(),[]))==set(lookup.values()),
              'Use every declared block with separate exposures within each example.')
    return out


def locate(calibration,counts,grid,confidence):
    """Reject only a simultaneous order reversal, without using true position."""
    W.require(len(counts)==3 and calibration.keys()==grid.keys(),'Supply A, B-minus and B-plus in order.')
    observed=[pair.order(counts[i],counts[j],(1-confidence)/3) for i,j in PAIRS]
    conflicts={}
    for key,tests in calibration.items():
        # For a true nonnegative difference, either the calibration
        # or observation must have a significant negative order to err.
        # Each one-sided probability is <= alpha/6. Use the union bound
        # for these two events, then for all three pairs. The same bound
        # applies if the true difference is negative.
        conflicts[key]=[index for index,(c,o) in enumerate(zip(tests,observed,strict=True))
                        if c['order']*o['order']==-1]
    retained=[k for k,v in conflicts.items() if not v]
    return dict(counts=counts,comparisons=observed,conflict_pair_indices=conflicts,
                retained=retained,positions_mm=[grid[k] for k in retained],
                distances_mm=sorted({math.hypot(*grid[k]) for k in retained}))


def run(declaration,completion,folder):
    cfg=read(declaration)
    co=read(cfg['cobalt'])
    old=read(co['declaration'])
    two=read(cfg['known_rays'])
    current=read(completion)
    plan=read(current['plan'])
    batch=read(plan['library'])
    model=pair.source
    confidence=cfg['confidence']
    W.require(cfg['kind']==model.decay.KIND+'_declaration' and plan['decay_position_batch']
              and cfg['rule']=='reject_only_for_opposite_orders_with_both_two_sided_p_at_most_alpha_over_three'
              and cfg['rotation_about_y_degrees']==[0,180,180] and batch['declaration']==declaration
              and read(two['declaration'])['cobalt']==cfg['cobalt'] and co['positions_mm']==two['positions_mm']
              and all(cfg[k]==old[k] for k in ('phase_ns','noise_seed','trigger_profile','endpoint','confidence','mark'))
              and current['native_response_identity']==read(co['native'])['native_response_identity']
              and not (folder/'COMPLETE.json').exists(),'Keep the original independent whole-parent setup.')
    for item in co['dependencies']:
        model.decay.lines.bound(item)
    libs=[read(item) for item in batch['blocks']]
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/'readout.json'
    producer=bind(Path(__file__))
    if not path.exists():
        rows=model._readout(cfg,completion)
        save(path,dict(declaration=declaration,native=completion,producer=producer,rows=rows))
    part=W.read(path)
    W.require(part['declaration']==declaration and part['native']==completion and part['producer']==producer,
              'Resume from the original off-axis readout.')
    extra,calibration,evaluation=model._split(libs,part['rows'])
    grid=co['positions_mm']
    roster=local_map(grid,extra,cfg['poses'])
    calibration.update(co['calibration'])
    evaluation.update(co['evaluation'])
    W.require(len({r['n'] for r in calibration.values()})==len({r['n'] for r in evaluation.values()})==1,
              'Require matched emitted parent counts across views in each split.')
    tests={}
    for key,ids in roster.items():
        values=[calibration[name] for name in ids]
        tests[key]=[pair.order(pair.interval(values[i]),pair.interval(values[j]),(1-confidence)/3,
                              calibration_n=values[i]['n']) for i,j in PAIRS]
    cases=[]
    for key,ids in roster.items():
        result=locate(tests,[pair.interval(evaluation[name]) for name in ids],grid,confidence)
        cases.append(dict(**result,example=key,evaluation_blocks=ids,contains_example=key in result['retained']))
        print(key,result['counts'],result['retained'])
    save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,native=completion,producer=producer,
         readout=bind(path),positions_mm=grid,local_positions_mm=extra,poses=cfg['poses'],roster=roster,
         rotation_about_y_degrees=cfg['rotation_about_y_degrees'],pose_pairs=PAIRS,
         calibration=calibration,evaluation=evaluation,orders=tests,confidence=confidence,cases=cases,
         dependencies=[bind(Path(m.__file__)) for m in (pair,model)],scope=cfg['scope'],
         status='matched_three_pose_isolated_grid'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    study=sub.add_parser('study')
    study.add_argument('--declaration',type=Path,required=True)
    study.add_argument('--native',type=Path,required=True)
    study.add_argument('--output',type=Path,required=True)
    infer=sub.add_parser('infer',help='Triggered parent counts for three matched emission exposures')
    infer.add_argument('--result',type=Path,required=True)
    infer.add_argument('--counts',type=int,nargs=3,required=True,metavar=('A','B_MINUS','B_PLUS'))
    args=parser.parse_args()
    if args.action=='study':
        folder=args.output.resolve()
        W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep the study under .local.')
        run(bind(args.declaration),bind(args.native),folder)
    else:
        study=W.read(args.result)
        W.require(study['kind']==KIND and study['pose_pairs']==[list(p) for p in PAIRS],
                  'Supply the original three-pose calibration.')
        result=locate(study['orders'],[[n,n] for n in args.counts],study['positions_mm'],study['confidence'])
        print(json.dumps(dict(**result,poses=study['poses'],scope=study['scope'])))
