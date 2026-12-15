"""One measured observation, its marked point estimate and simultaneous outer region."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import gegi_position_region as region
from gegi_pose_range_response import W, bind, save

KIND = 'gegi_joint_position_v1'


def decision(bounds):
    """A point estimate alone never eliminates a competing side or an open band."""
    rays = []
    for side,rows in bounds['regions'].items():
        if any(r['status']!='excluded' for r in rows):
            rays.append(side)
    status = bounds['status']
    if status=='outer_projection':
        status = 'both_sides' if len(rays)>1 else 'one_side'
    return dict(status=status,possible_sides=rays,
                zero_co_permitted=any(r['status']=='background_permitted'
                                      for rows in bounds['regions'].values() for r in rows)
                                  or (None if status=='undecided' else False))


def infer(source,limits,observed):
    """All three paths may be relocated together. Bind them by content."""
    cal = W.read(limits)
    W.require(W.sha(source)==cal['source']['sha256'] and cal['producer']==bind(Path(region.__file__)),
              'Use the response from which these simultaneous limits were computed.')
    model = W.read(source)
    W.require(model['producer']==bind(Path(region.estimator.__file__)),
              'Use the matching measured point estimator.')
    raw = W.read(observed)
    point = region.estimator.infer(model,raw)
    bounds = region.infer(cal,raw)
    W.require(point['unknown']==[v['unknown'] for v in bounds['observations']]
              and point['observed']==[sum(v['marks'].values()) for v in bounds['observations']],
              'Use identical measured triggers and unresolved outcomes for both estimates.')
    return dict(kind=KIND,producer=bind(Path(__file__)),observation_sha256=W.sha(observed),
                calibration_sha256=cal['source']['sha256'],region_sha256=W.sha(limits),
                decision=decision(bounds),point=point,region=bounds)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('calibration','limits','observation'):
        parser.add_argument('--'+name,required=True,type=Path)
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    result = infer(args.calibration,args.limits,args.observation)
    if args.output:
        W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep measured data local.')
        save(args.output,result)
    else:
        print(json.dumps(result,indent=2,allow_nan=False))
