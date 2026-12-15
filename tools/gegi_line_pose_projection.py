"""Conditional pose-count inference with arbitrary line fractions and leakage."""
import argparse
from itertools import combinations, product
import math
from pathlib import Path

import numpy as np
from scipy.optimize import brentq
from scipy.special import betaincinv

from gegi_first_interaction_map import _clip
from gegi_guided_cobalt import W, bind, bound, save

KIND = 'gegi_line_pose_projection_v1'
LINES = (1173.228, 1332.492, 661.657)


def projection_limits(counts, confidence):
    """Three exact marginal binomial intervals conditional on one fixed sum."""
    n = sum(counts)
    tail = (1-confidence)/6
    return [[float(betaincinv(x,n-x+1,tail)) if x else 0.,
             float(betaincinv(x+1,n-x,1-tail)) if x<n else 1.] for x in counts]


def profile(counts, vertices, intervals):
    # Clip the simplex in mixture-weight space by each allowed pose probability.
    unit = np.eye(3)
    feasible = list(unit)
    for coefficients, (low,high) in zip(vertices.T, intervals, strict=True):
        feasible = _clip(feasible, coefficients, high)
        feasible = _clip(feasible, -coefficients, -low)
    # A concave likelihood in this two-dimensional triangle is either saturated
    # in its interior or maximized on an edge, including the three vertices.
    n = sum(counts)
    if not n:
        return dict(log_likelihood=0., weights=None, region=unit.tolist())
    y = np.asarray(counts, float)
    proposals = list(unit)
    try:
        weights = np.linalg.solve(vertices.T, y/n)
        if np.all(weights>=0):
            proposals.append(weights/weights.sum())
    except np.linalg.LinAlgError:
        # In a degenerate triangle the edges already span the convex hull.
        pass
    for i,j in combinations(range(3),2):
        a, d = vertices[i], vertices[j]-vertices[i]
        def derivative(t):
            return float(y@(d/(a+t*d)))
        if derivative(0)>0 and derivative(1)<0:
            t = brentq(derivative, 0., 1.)
            proposals.append((1-t)*unit[i]+t*unit[j])
    def likelihood(w):
        return float(y@np.log(w@vertices))
    best = max(proposals, key=likelihood)
    return dict(log_likelihood=likelihood(best), weights=best.tolist(),
                region=[p.tolist() for p in feasible])


def infer(observations, models, confidence):
    """Use only combined measured marks and the number of open outcomes."""
    W.require(len(observations)==3, 'Use three ordered equal-exposure views.')
    above = [sum(n for k,n in row['marks'].items() if k.split('/')[0]=='above') for row in observations]
    unknown = [r['unknown'] for r in observations]
    completions = []
    for extra in product(*(range(u+1) for u in unknown)):
        counts = [x+y for x,y in zip(above, extra)]
        intervals = projection_limits(counts, confidence)
        fits = {k:profile(counts, v, intervals) for k,v in models.items()}
        high = max(f['log_likelihood'] for f in fits.values())
        winners = [k for k,f in fits.items() if f['log_likelihood']==high]
        completions.append(dict(counts=counts, intervals=intervals, fits=fits, highest=winners))
    return dict(above=above, unknown=unknown, completions=completions,
                highest=[k for k in models if any(k in c['highest'] for c in completions)],
                retained=[k for k in models if any(c['fits'][k]['region'] for c in completions)])


def pose_models(maps, matrix):
    shapes = {(r['key'],r['energy_keV']):r['equal_exposure_fraction'] for r in maps['profiles']}
    background, = [k for k,p in matrix['positions_mm'].items() if p==matrix['background_mm']]
    models = {}
    for k in matrix['positions_mm']:
        vertices = np.asarray([shapes[k,LINES[0]], shapes[k,LINES[1]], shapes[background,LINES[2]]])
        W.require(vertices.shape==(3,3) and np.all(vertices>0) and
                  all(math.isclose(float(x),1.) for x in vertices.sum(axis=1)),
                  'Each line must supply positive normalized pose probabilities.')
        models[k] = vertices
    return models


def run(declaration, folder):
    cfg = W.read(bound(declaration))
    maps = W.read(bound(cfg['first_interaction_map']))
    matrix = W.read(bound(cfg['matrix']))
    for item in cfg['inputs']:
        bound(item)
    W.require(cfg['kind']==KIND+'_declaration' and cfg['matrix']==maps['sources'] and
              cfg['confidence']==matrix['confidence'] and matrix['line']['window_keV']==[660,663] and
              maps['poses_mm']==matrix['poses'] and maps['rotation_y_deg']==matrix['rotation'],
              'Keep the original exposure matrix, window and poses.')
    models = pose_models(maps, matrix)
    results = [dict(case_id=c['case_id'], **infer(c['observation'],models,cfg['confidence']))
               for c in matrix['cases']]
    prior = W.read(bound(cfg['regions']))
    W.require(prior['matrix']==cfg['matrix'], 'Use the same whole-parent regions.')
    grid = matrix['positions_mm']
    for r, previous in zip(results, prior['cases'], strict=True):
        W.require(r['case_id']==previous['case_id'], 'Retain the original cases.')
        reference = previous['example']
        r.update(example=reference, original_retained=previous['retained'],
                 distances_mm=sorted({math.hypot(*grid[k]) for k in r['retained']}),
                 contains_reference=reference in r['retained'],
                 errors_mm=[math.dist(grid[k],grid[reference]) for k in r['highest']])
        print(r['case_id'], r['above'], r['unknown'], r['highest'], r['retained'])
    folder.mkdir(exist_ok=True, parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='exploratory_pose_projection',declaration=declaration,
         producer=bind(Path(__file__)), first_interaction_map=cfg['first_interaction_map'], matrix=cfg['matrix'],
         regions=cfg['regions'], positions_mm=grid, confidence=cfg['confidence'], lines_keV=list(LINES),
         models={k:v.tolist() for k,v in models.items()}, cases=results, scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run(bind(args.declaration.resolve()), args.output.resolve())
