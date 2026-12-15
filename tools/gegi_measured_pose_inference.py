"""Export the mixed-source calibration or locate a new isolated three-pose exposure."""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

import gegi_pooled_pose_response as model
import gegi_pose_range_profile as ranges
from gegi_guided_cobalt import W, bind, bound, save

KIND = 'gegi_measured_pose_inference_v1'
FIELDS = (*model.LABELS,'unknown')
POSES = ('a','b_minus','b_plus')


def export(declaration, folder):
    cfg = W.read(bound(declaration))
    pooled = W.read(bound(cfg['pooled']))
    m = W.read(bound(cfg['matrix']))
    for item in cfg['inputs']:
        bound(item)
    W.require(cfg['kind']==KIND+'_declaration' and pooled['kind']==model.KIND and
              pooled['matrix']==cfg['matrix'] and pooled['labels']==list(model.LABELS),
              'Keep the sealed response calibration and original measured partition.')
    donors = list(zip(*(c['views'] for c in m['cases']),strict=True))
    ids = [key for group in donors for key in group]
    ledger = m['daughter_ledger']
    W.require(len(donors)==3 and len(ids)==len(ledger) and set(ids)==set(ledger),
              'Include all Ba donor exposures exactly once in their own poses.')
    background = []
    for group in donors:
        column = model.matrix.pool([ledger[key] for key in group])
        # Only the exclusive categories enter this measured estimator.
        counts = model.matrix.indicators(column['marks'])
        column['marks'] = {k:counts[k] for k in model.LABELS}
        background.append(column)
    calibration = {k:v for k,v in pooled['calibration'].items() if k!='reserved'}
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND+'_calibration',declaration=declaration,producer=bind(Path(__file__)),
         matrix=cfg['matrix'],pooled=cfg['pooled'],inputs=cfg['inputs'],calibration=calibration,
         tail=pooled['tail'],confidence=pooled['confidence'],offsets=pooled['offsets'],roster=m['roster'],
         positions_mm=m['positions_mm'],poses_mm=m['poses'],rotation_y_deg=m['rotation'],
         ba_position_mm=m['background_mm'],background=background,donors=donors,
         window_keV=m['line']['window_keV'],fields=list(FIELDS),scope=cfg['scope']))
    print('Ba calibration parents per pose', [b['n'] for b in background])


def segment_region(case, calibration, a, b):
    """Project an outer set over the full segment by dividing by Co exposure.

    The two endpoint amplitudes become 1-u and u. Allowing their category
    scales to vary independently contains every common-scale solution.
    """
    n = len(model.LABELS)
    basis = np.eye(4+n*(2+len(case['observation'])))
    left,right,ba,inv = basis[:4]
    lo,hi,*background = basis[4:].reshape(-1,n,len(basis))
    constraints = []
    def classes(rows,limits,multiplier):
        for name,row in zip((*model.LABELS,'trigger'),[*rows,rows.sum(axis=0)],strict=True):
            low,high = limits[name]
            constraints.extend([low*multiplier-row,row-high*multiplier])
    classes(lo,calibration['calibration']['limits'],left)
    classes(hi,calibration['calibration']['limits'],right)
    for v,p,q,obs,donor in zip(background,a['offsets'],b['offsets'],case['observation'],
                               case['background'],strict=True):
        classes(v,model.matrix.limits(donor,calibration['tail']),ba)
        classes(p*lo+q*hi+v,model.outer.count_limits(obs,calibration['tail']),inv)
    # inv = 1 / expected Co parents. A zero limiting value is retained
    # conservatively in the closure of the outer projection.
    ends = []
    for sign in (1,-1):
        result = linprog(sign*right,A_ub=constraints,b_ub=np.zeros(len(constraints)),
                         A_eq=[left+right],b_eq=[1.],bounds=(0,None),method='highs')
        if result.status==2 and not ends:
            return dict(status='excluded')
        if not result.success:
            return dict(status='undecided',reason=result.message)
        u = float(result.x[1])
        ends.append((1-u)*a['distance_mm']+u*b['distance_mm'])
    return dict(status='outer_interval',distance_mm=ends)


def continuous(case, result, calibration, response, seconds):
    W.require(response['kind']=='gegi_pose_range_response_v1' and response['matrix']==calibration['matrix']
              and {k for p in response['profiles'].values() for k in p['endpoints']}==result['fits'].keys(),
              'Use both rays of the same calibration.')
    witness = ranges.background_witness(result)
    # A feasible zero lower bound is also a background-only solution.
    # The solver can return a different feasible point for the stored witness.
    zero = any(f['region']['status']=='feasible' and f['region']['cobalt_Bq'][0]==0
               for f in result['fits'].values())
    profiles,regions = {},{}
    for side,profile in response['profiles'].items():
        nodes = profile['nodes']
        for k,node in zip(profile['endpoints'],(nodes[0],nodes[-1]),strict=True):
            W.require(node['source_mm']==calibration['positions_mm'][k] and
                      node['offsets']==[calibration['offsets'][v] for v in calibration['roster'][k]],
                      'Endpoint coordinates and efficiencies must match the measured calibration.')
        profiles[side] = ranges.ray(case,result,profile,calibration['calibration'],seconds)
        if zero:
            regions[side] = [dict(status='unconstrained',distance_mm=[nodes[0]['distance_mm'],nodes[-1]['distance_mm']])]
        else:
            regions[side] = [segment_region(case,calibration,a,b) for a,b in zip(nodes,nodes[1:])]
    maxima = []
    status = 'unavailable'
    if all(p['status']=='profiled' for p in profiles.values()):
        rows = [(s,r) for s,p in profiles.items() for r in p['segments']]
        best = max(r['fit']['conditional_log_likelihood'] for s,r in rows)
        for side,r in rows:
            if r['fit']['conditional_log_likelihood']==best and r['fit']['co_trigger_fraction']>0:
                if all(r['source_mm']!=m['source_mm'] for m in maxima):
                    maxima.append(dict(side=side,**r))
        status = 'estimated' if maxima else 'background_only'
    outcomes = {r['status'] for rows in regions.values() for r in rows}
    region = ('background_permitted' if zero else 'undecided' if 'undecided' in outcomes
              else 'excluded' if outcomes=={'excluded'} else 'outer_projection')
    return dict(status=status,maxima=maxima,profiles=profiles,region=region,regions=regions,
                background_witness=witness,confidence=calibration['confidence'],
                scope='Known-only fits on two finite rays. Simultaneous outer intervals include unresolved counts '
                      'and allow separate calibration scales at segment ends. No off-ray or extrapolated range.')


def estimate(calibration, counts, seconds, response=None):
    W.require(calibration['kind']==KIND+'_calibration' and calibration['fields']==list(FIELDS)
              and math.isfinite(seconds) and seconds>0 and len(counts)==3,
              'Supply three equal positive live times and the original category order.')
    observation = []
    for row in counts:
        W.require(len(row)==len(FIELDS) and all(type(n) is int and n>=0 for n in row),
                  'Each pose needs nonnegative counts for guard, missing, below, line, above and unknown.')
        observation.append(dict(marks=dict(zip(model.LABELS,row[:-1])),unknown=row[-1]))
    case = dict(case_id='new_isolated_exposure',observation=observation,background=calibration['background'])
    result = model.infer(case,calibration['roster'],calibration['offsets'],calibration['calibration'],
                         seconds,calibration['tail'])
    grid = calibration['positions_mm']
    result.update(kind=KIND+'_result',positions_mm=grid,seconds_per_pose=seconds,
                  observations=observation,confidence=calibration['confidence'],
                  distances_mm=sorted({math.hypot(*grid[k]) for k in result['retained']}),
                  scope=calibration['scope'])
    if response is not None:
        result['continuous_range'] = continuous(case,result,calibration,response,seconds)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode',required=True)
    prepare = commands.add_parser('export')
    prepare.add_argument('--declaration',type=Path,required=True)
    prepare.add_argument('--output',type=Path,required=True)
    locate = commands.add_parser('infer',description='Independent isolated counts only. Use the same live time per pose.')
    locate.add_argument('--calibration',type=Path,required=True)
    locate.add_argument('--range-response',type=Path,help='Optional two-ray direct response COMPLETE.json')
    locate.add_argument('--seconds',type=float,required=True,help='Live seconds per view')
    for key in POSES:
        locate.add_argument('--'+key.replace('_','-'),type=int,nargs=len(FIELDS),metavar=FIELDS,required=True)
    locate.add_argument('--output',type=Path,help='New JSON result. Otherwise print to the terminal.')
    args = parser.parse_args()
    if args.mode=='export':
        export(bind(args.declaration.resolve()),args.output.resolve())
        return
    result = estimate(W.read(args.calibration),[getattr(args,k) for k in POSES],args.seconds,
                      W.read(args.range_response) if args.range_response else None)
    if args.range_response:
        result.update(range_response_sha256=W.sha(args.range_response),range_solver_sha256=W.sha(ranges.__file__))
    result.update(calibration_sha256=W.sha(args.calibration),producer_sha256=W.sha(__file__))
    if args.output:
        with args.output.open('xb') as stream:
            stream.write(W.encoded(result)+b'\n')
    else:
        print(json.dumps(result,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
