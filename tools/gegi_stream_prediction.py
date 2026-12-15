"""Paired, complete-record prediction calibration for the continuous three-view response."""
from __future__ import annotations

import argparse
from collections import defaultdict
from fractions import Fraction
import math
from pathlib import Path

import numpy as np
from scipy.spatial import ConvexHull

import gegi_stream_mark_range as model
from gegi_observation_control import preserve
from gegi_pose_range_response import W, bind, bound, read

KIND = 'gegi_stream_prediction_v1'


def project(traces, weights, scale):
    """Sum the original contact/energy kernel by recording, retaining empty traces."""
    indices = np.repeat(np.arange(len(traces)),[len(t) for t in traces])
    marks = [m for trace in traces for m in trace]
    out = np.zeros_like(weights,dtype=float)
    if marks:
        np.add.at(out,indices,model.contractions(marks,weights[indices],scale))
    return out


def dual(design, gram, keep):
    """Fit signal versus inputs and invert just the fitted kernel slope directions."""
    x = design[keep]
    W.require(np.linalg.matrix_rank(x)==x.shape[1],'Unidentified continuous input design.')
    inverse = np.zeros((x.shape[1],len(design)))
    inverse[:,keep] = np.linalg.pinv(x)
    slopes = inverse[1:]
    information = slopes@gram@slopes.T
    W.require(np.linalg.matrix_rank(information)==len(slopes),'Indistinguishable stream response slopes.')
    # With B = X^+ Phi, W maps a trace kernel vector to its coordinates
    # along the slopes B[1:]. The intercept is removed separately.
    weights = np.linalg.solve(information,slopes).T
    return inverse,weights


def train(pose,indices,scale):
    rows = [pose['rows'][i] for i in indices]
    design = np.array([pose['design'][i] for i in indices],float)
    ids,blocks,cells = [],{},defaultdict(list)
    hulls = defaultdict(list)
    for i,r in enumerate(rows):
        key = r['view'],r['replicate']
        ids.append(blocks.setdefault(key,len(blocks)))
        cells[r['view'],r['point']].append(i)
        sign = pose['endpoint'][r['point']]['side']
        W.require(design[i].tolist()==[1,r['ba'],*[r['co'] if s==sign else 0 for s in pose['signs']]],
                  'Keep the original realized input counts and detector-local direction.')
        hulls[sign].append([r['co'],r['ba']])
    hull = {sign:ConvexHull(points).equations.tolist() for sign,points in hulls.items()}
    kernel = project([r['marks'] for r in rows],np.eye(len(rows)),scale)
    kernel = (kernel+kernel.T)/2
    groups = np.array(ids)
    inverse,w = dual(design,kernel,groups>=0)
    offset = inverse[0]@kernel@w
    z = kernel@w-offset
    # Within a fixed complete reference cell this includes stochastic
    # activity, overlapping currents, detector readout and all electronic noise.
    observation = np.max([z[idx].std(axis=0,ddof=1) for idx in cells.values()],axis=0)
    # The same four positions share one Ba draw and noise. Delete the
    # entire schedule and refit the projection as well as the intercept.
    effects = []
    for i in range(len(blocks)):
        leave,weights = dual(design,kernel,groups!=i)
        effects.append(design@(inverse-leave)@kernel@weights)
    spread = np.std(effects,axis=0,ddof=0)*math.sqrt(len(blocks)-1)
    # Each coordinate's norm of centered affine deviations is convex.
    # Its maximum over the training hull occurs at a training vertex.
    calibration = spread.max(axis=0)
    total = np.hypot(observation,calibration)
    W.require(np.all(np.isfinite(total) & (total>0)),'The projected response scale is unavailable.')
    return dict(indices=indices,schedules=len(blocks),hull=hull,weights=w.tolist(),offset=offset.tolist(),
                coordinates=['ba',*['co_'+s for s in pose['signs']]],observation_sd=observation.tolist(),
                calibration_sd=calibration.tolist(),scale=total.tolist())


def coordinates(params,pose,marks,scale):
    """Project an independent recording without using simulated source or input counts."""
    training = [pose['rows'][i]['marks'] for i in params['indices']]
    weights = np.asarray(params['weights'])
    output = project([*training,*marks],np.pad(weights,((0,len(marks)),(0,0))),scale)
    return output[len(training):]-params['offset']


def partition(cal,clock,weighted,cohort,n):
    seen,records,parts = set(),{},[]
    for j,pose in enumerate(cal['poses']):
        train_ids,held_ids = [],[]
        for i,r in enumerate(pose['rows']):
            key,rep,point = r['view'],r['replicate'],r['point']
            view = clock['views'][key]
            part = weighted['parts'][key][rep]
            W.require(not view['observation']['open'] and view['pose']==r['pose']==j
                      and part['recordings'][point]==r['record'] and part['schedule']==r['schedule']
                      and (key,rep,point) not in seen,'Keep complete paired recording and schedule identities.')
            seen.add((key,rep,point))
            record = r['record']['sha256']
            W.require(records.setdefault(record,(key,rep))==(key,rep),'A reused trace must stay on one clock.')
            (held_ids if key==f'{cohort}-{j}' else train_ids).append(i)
        W.require(len(held_ids)==n*len(clock['positions_mm']),'Reserve one full cohort per pose.')
        parts.append((train_ids,held_ids))
    expected = {(k,i,p) for k,v in clock['views'].items() if not v['observation']['open']
                for i in range(n) for p in clock['positions_mm']}
    W.require(expected==seen,'Use every complete reference exactly as scheduled.')
    return parts,len(records)


def calibrate(declaration):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    cal = read(cfg['calibration'])
    clock,weighted = read(cfg['clock']),read(cal['weighted'])
    n = weighted['replicates']
    W.require(cfg['kind']==KIND+'_declaration' and cal['kind']==model.calibration.KIND
              and cal['producer']==bind(Path(model.calibration.__file__))
              and cal['clock']==cfg['clock']==weighted['clock'] and cal['response']==cfg['geometry']
              and cfg['replicates']==n and len(cal['poses'])==3 and 0<cfg['confidence']<1,
              'Keep the original three complete view banks, geometry and calibration.')
    parts,unique = partition(cal,clock,weighted,cfg['reserved_cohort'],n)
    scores = np.zeros(n)
    poses = []
    for j,(pose,(training,reserved)) in enumerate(zip(cal['poses'],parts,strict=True)):
        params = train(pose,training,cal['scale_keV'])
        rows = [pose['rows'][i] for i in reserved]
        predicted = coordinates(params,pose,[r['marks'] for r in rows],cal['scale_keV'])
        maxima = np.zeros(n)
        outside = set()
        for row,z in zip(rows,predicted,strict=True):
            v = clock['views'][row['view']]
            co = v['cobalt'][row['point']]['known']
            ba = v['background']['known']
            sign = pose['endpoint'][row['point']]['side']
            # Center at the Poisson input means, not the counts actually
            # drawn on a particular schedule. Keep all four alternatives.
            target = [ba,*[co if s==sign else 0. for s in pose['signs']]]
            error = float(np.max(np.abs(z-target)/params['scale']))
            i = row['replicate']
            maxima[i] = max(maxima[i],error)
            if np.any(np.array(params['hull'][sign])@[co,ba,1.]>0.):
                outside.add(row['point'])
        params.update(reserved=reserved,block_scores=maxima.tolist(),outside=sorted(outside))
        scores = np.maximum(scores,maxima)
        poses.append(params)
        print(j,len(training),len(reserved),params['schedules'],sorted(outside),flush=True)
    rank = math.ceil((n+1)*Fraction(str(cfg['confidence'])))
    W.require(rank<=n and np.all(np.isfinite(scores)),'The requested prediction rank is unavailable.')
    return dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,calibration=cfg['calibration'],
                geometry=cal['response'],confidence=cfg['confidence'],scores=scores.tolist(),rank=rank,
                threshold=float(np.sort(scores)[rank-1]),unique_records=unique,poses=poses,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'prediction.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Preserve the original calibration.')
    result = calibrate(bind(path))
    preserve(target,result)
    print(result['unique_records'],result['rank'],result['threshold'])
