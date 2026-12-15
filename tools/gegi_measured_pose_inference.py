"""Export the mixed-source calibration or locate a new isolated three-pose exposure."""
import argparse
import json
import math
from pathlib import Path

import gegi_pooled_pose_response as model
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


def estimate(calibration, counts, seconds):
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
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode',required=True)
    prepare = commands.add_parser('export')
    prepare.add_argument('--declaration',type=Path,required=True)
    prepare.add_argument('--output',type=Path,required=True)
    locate = commands.add_parser('infer',description='Independent isolated counts only. Use the same live time per pose.')
    locate.add_argument('--calibration',type=Path,required=True)
    locate.add_argument('--seconds',type=float,required=True,help='Live seconds per view')
    for key in POSES:
        locate.add_argument('--'+key.replace('_','-'),type=int,nargs=len(FIELDS),metavar=FIELDS,required=True)
    locate.add_argument('--output',type=Path,help='New JSON result. Otherwise print to the terminal.')
    args = parser.parse_args()
    if args.mode=='export':
        export(bind(args.declaration.resolve()),args.output.resolve())
        return
    result = estimate(W.read(args.calibration),[getattr(args,k) for k in POSES],args.seconds)
    result.update(calibration_sha256=W.sha(args.calibration),producer_sha256=W.sha(__file__))
    if args.output:
        with args.output.open('xb') as stream:
            stream.write(W.encoded(result)+b'\n')
    else:
        print(json.dumps(result,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
