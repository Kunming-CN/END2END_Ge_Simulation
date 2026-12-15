"""Joint constraints from isolated mixed triggers and disjoint Ba observations."""
import argparse
import math
from pathlib import Path

import numpy as np
from scipy.special import betaincinv

from gegi_first_interaction_map import _clip
from gegi_guided_cobalt import W, bind, bound, save

KIND = 'gegi_pose_leakage_bound_v1'


def lower(k, n, tail):
    return float(betaincinv(k, n-k+1, tail)) if k else 0.


def upper(k, n, tail):
    return float(betaincinv(k+1, n-k, 1-tail)) if k<n else 1.


def total(row):
    return sum(row['marks'].values())+row['unknown']


def above(row):
    return sum(n for mark,n in row['marks'].items() if mark.split('/')[0]=='above')


def feasible(vertices, limits):
    """Return allowed weights for the two Co lines and above-window Ba leakage."""
    basis = np.eye(3)
    region = list(basis)
    for pose, bounds in zip(vertices.T, limits, strict=True):
        low, high = bounds['pose']
        region = _clip(region, pose, high)
        region = _clip(region, -pose, -low)
        # At a given pose the other Ba triggers are a subset of all other
        # triggers. Avoid dividing by a possibly zero lower fraction.
        q, r = bounds['ba_upper'], bounds['mixed_lower']
        region = _clip(region, (1-q)*r*pose[2]*basis[2]-q*(1-r)*pose, 0.)
    return [v.tolist() for v in region]


def project(case, original, models, tail):
    obs, donors = case['observation'], case['background']
    W.require(case['case_id']==original['case_id'] and [above(r) for r in obs]==original['above']
              and [r['unknown'] for r in obs]==original['unknown']
              and set(case['views']).isdisjoint(set().union(*case['donors'])),
              'Use the sealed mixed observations and disjoint donor views.')
    ba = [dict(above=above(b), unknown=b['unknown'], maximum_triggers=total(b),
               upper=upper(above(b)+b['unknown'],total(b),tail)) for b in donors]
    completions = []
    for row in original['completions']:
        counts = row['counts']
        n = sum(counts)
        limits = [dict(pose=[lower(x,n,tail),upper(x,n,tail)], ba_upper=b['upper'],
                       mixed_lower=lower(x,total(o),tail)) for x,o,b in zip(counts,obs,ba,strict=True)]
        regions = {k:feasible(v,limits) for k,v in models.items()}
        completions.append(dict(counts=counts, limits=limits, regions=regions))
    shares = {}
    for k in models:
        fractions = [w[2] for c in completions for w in c['regions'][k]]
        if fractions:
            shares[k] = [min(fractions),max(fractions)]
    return dict(case_id=case['case_id'], donors=ba, completions=completions, ba_share=shares,
                retained=list(shares), original_retained=original['retained'])


def run(declaration, folder):
    cfg = W.read(bound(declaration))
    prior = W.read(bound(cfg['projection']))
    matrix = W.read(bound(cfg['matrix']))
    for item in cfg['inputs']:
        bound(item)
    W.require(cfg['kind']==KIND+'_declaration' and prior['matrix']==cfg['matrix']
              and prior['lines_keV']==[1173.228,1332.492,661.657] and prior['confidence']==cfg['confidence'],
              'Retain the original line order, calibration and per-case level.')
    tail = (1-cfg['confidence'])/12
    models = {k:np.asarray(v) for k,v in prior['models'].items()}
    rows = []
    for case, old in zip(matrix['cases'],prior['cases'],strict=True):
        row = project(case,old,models,tail)
        row.update(example=old['example'],contains_reference=old['example'] in row['retained'],
                   distances_mm=sorted({math.hypot(*prior['positions_mm'][k]) for k in row['retained']}))
        rows.append(row)
        print(row['case_id'],row['ba_share'])
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND, status='exploratory_pose_leakage_bounds',
         declaration=declaration, producer=bind(Path(__file__)), projection=cfg['projection'],
         matrix=cfg['matrix'], cases=rows, confidence=cfg['confidence'], tail=tail, scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run(bind(args.declaration.resolve()), args.output.resolve())
