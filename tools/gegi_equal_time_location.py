"""Three fixed views of a steady Co-60 source with independent Poisson births."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

import gegi_three_pose_location as views

W,bind,read,save=views.W,views.bind,views.read,views.save
source=views.pair.source
KIND='gegi_equal_time_location_v1'


def inputs(schedule,completion):
    clock=read(schedule)
    cfg=read(clock['declaration'])
    fixed=read(cfg['fixed'])
    native=read(completion)
    plan=read(native['plan'])
    batch=read(plan['library'])
    template=read(fixed['declaration'])
    W.require(clock['kind']==source.decay.POISSON+'_schedule' and cfg['kind']==source.decay.POISSON+'_declaration'
              and fixed['kind']==views.KIND and fixed['pose_pairs']==[list(x) for x in views.PAIRS]
              and plan['decay_position_batch'] and batch['declaration']==schedule
              and native['native_response_identity']==read(fixed['native'])['native_response_identity']
              and cfg['confidence']==fixed['confidence'] and fixed['producer']==bind(Path(views.__file__)),
              'Keep the original geometry, calibration, detector and pair rule.')
    for dep in cfg['inputs']:
        source.decay.lines.bound(dep)
    layout={**fixed['positions_mm'],**fixed['local_positions_mm']}
    exposures={v['id']:v for v in clock['exposures']}
    W.require(len(exposures)==3*len(cfg['cases'])==len(clock['exposures']) and
              sum(v['n'] for v in exposures.values())==plan['initial_parent_count'],
              'Keep the three independent clocks of every case.')
    for case in cfg['cases']:
        for j,view in enumerate(case['views']):
            row=exposures[view['id']]
            key=fixed['roster'][case['world_id']][j]
            times=row['births_ns']
            W.require(row['case_id']==case['id'] and row['pose']==j and row['local_id']==key
                      and row['source_mm']==layout[key] and row['seed']==view['seed']
                      and row['clock_seed']==view['clock_seed'] and len(times)==row['n']
                      and times==sorted(times) and all(0<=t<cfg['exposure_seconds']*1e9 for t in times),
                      'Preserve the common exposure time and all independent birth times.')
    for item in plan['groups']:
        label,i=item['source_parent_identity']
        W.require(item['group']['transport_parent_origin_absolute_ns']==exposures[label]['births_ns'][i],
                  'Bind each group to its own birth on the correct view.')
    return cfg,fixed,template,exposures,plan


def infer(fixed,counts):
    """Conditional on their sum, two independent thinned Poisson counts
    are binomial. Equal response makes the same fair-binomial tail exact
    here that bounds the matched fixed-count experiment. Neither rate,
    parent count, true position nor arrival times enter this decision.
    """
    return views.locate(fixed['orders'],counts,fixed['positions_mm'],fixed['confidence'])


def evaluate(cfg,fixed,census):
    cases=[]
    for case in cfg['cases']:
        ids=[r['id'] for r in case['views']]
        result=infer(fixed,[views.pair.interval(census[k]) for k in ids])
        truth=case['world_id']
        radius=math.hypot(*fixed['positions_mm'][truth])
        cases.append(dict(**result,example=truth,case_id=case['id'],views=ids,
                          contains_example=truth in result['retained'],radius_in_set=radius in result['distances_mm']))
    stats=dict(cases=len(cases),contains_example=sum(c['contains_example'] for c in cases),
               empty=sum(not c['retained'] for c in cases),
               unique_correct=sum(len(c['retained'])==1 and c['contains_example'] for c in cases),
               unique_wrong=sum(len(c['retained'])==1 and not c['contains_example'] for c in cases),
               single_correct_radius=sum(len(c['distances_mm'])==1 and c['radius_in_set'] for c in cases),
               single_wrong_radius=sum(len(c['distances_mm'])==1 and not c['radius_in_set'] for c in cases))
    return cases,stats


def run(schedule,completion,folder):
    cfg,fixed,template,exposures,plan=inputs(schedule,completion)
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/'readout.json'
    W.require(not (folder/'COMPLETE.json').exists(),'Keep the completed independent observations.')
    producer=bind(Path(__file__))
    if not path.exists():
        rows=source._readout(template,completion) if plan['groups'] else []
        save(path,dict(producer=producer,schedule=schedule,native=completion,rows=rows))
    stage=W.read(path)
    W.require(stage['producer']==producer and stage['schedule']==schedule and stage['native']==completion,
              'Resume with the same physical exposures and isolated readout.')
    events=defaultdict(dict)
    for row in stage['rows']:
        key,i=row['block'],row['id']
        W.require(key in exposures and 0<=i<exposures[key]['n'] and i not in events[key],
                  'Use one outcome for each original positive parent.')
        events[key][i]=row['triggered']
    census={}
    for key,row in exposures.items():
        values=list(events[key].values())
        n=row['n']
        if n:
            expected=plan['census'][key]
            W.require(n==expected['initial_source_parents'] and len(values)==expected['nonzero_deposit_parents'],
                      'Keep each nonzero parent, including unavailable responses.')
        census[key]=dict(n=n,zeros=n-len(values),positive=len(values),triggered=values.count(True),
                         unknown=values.count(None),quiet=values.count(False))
    cases,stats=evaluate(cfg,fixed,census)
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=producer,schedule=schedule,native=completion,
         fixed=cfg['fixed'],readout=bind(path),cases=cases,summary=stats,census=census,
         positions_mm=fixed['positions_mm'],poses=fixed['poses'],confidence=fixed['confidence'],
         exposure_seconds=cfg['exposure_seconds'],scope=cfg['scope'],status='isolated_independent_poisson_views'))
    print(stats,[(r['counts'],r['retained']) for r in cases])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    study=sub.add_parser('study')
    study.add_argument('--schedule',type=Path,required=True)
    study.add_argument('--native',type=Path,required=True)
    study.add_argument('--output',type=Path,required=True)
    locate=sub.add_parser('infer',help='One triggered-parent count per equal-time view of a steady source')
    locate.add_argument('--calibration',type=Path,required=True)
    locate.add_argument('--counts',type=int,nargs=3,required=True,metavar=('A','B_MINUS','B_PLUS'))
    args=parser.parse_args()
    if args.action=='study':
        folder=args.output.resolve()
        W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep independent records under .local.')
        run(bind(args.schedule),bind(args.native),folder)
    else:
        fixed=W.read(args.calibration)
        W.require(fixed['kind']==views.KIND and fixed['pose_pairs']==[list(x) for x in views.PAIRS],
                  'Select the original three-pose calibration.')
        result=infer(fixed,[[n,n] for n in args.counts])
        print(json.dumps(dict(**result,poses=fixed['poses'],scope='Isolated Co60, common intensity, equal live times.')))
