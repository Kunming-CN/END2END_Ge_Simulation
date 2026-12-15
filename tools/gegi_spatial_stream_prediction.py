"""Calibrate the five measured angle-pattern totals as one continuous record per pose."""
from __future__ import annotations

import argparse
from collections import Counter,defaultdict
from fractions import Fraction
import math
from pathlib import Path

import numpy as np

import gegi_spatial_stream_angles as angles
import gegi_stream_prediction_region as region
from gegi_spatial_inputs import W, bind, bound, read, save

prediction = region.prediction
KIND = 'gegi_spatial_stream_prediction_v1'


def extract(data):
    """Index each unique record once. Paired empty-source rows reference the same vector."""
    values = {}
    for blocks in data['parts'].values():
        for link in blocks:
            for key,item in read(link)['records'].items():
                W.require(key not in values and sum(item['values'])==item['accepted'],
                          'Use one vector of measured counts per distinct continuous recording.')
                values[key] = item['values']
    return values


def calibrate_pose(pose,prior,values):
    ids = prior['indices']
    rows = [pose['rows'][i] for i in ids]
    x = np.asarray([pose['design'][i] for i in ids],float)
    y = np.asarray([values[r['record']['sha256']] for r in rows],float)
    blocks,cells = {},defaultdict(list)
    for i,r in enumerate(rows):
        blocks.setdefault((r['view'],r['replicate']),[]).append(i)
        cells[r['view'],r['point']].append(i)
    W.require(len(blocks)==prior['schedules'],'Keep the paired calibration split.')
    # Euclidean product of the five totals. Only complete training records enter the slopes.
    kernel = y@y.T
    keep = np.ones(len(rows),dtype=bool)
    inv,w = prediction.dual(x,kernel,keep)
    basis = y.T@w
    offset = inv[0]@y@basis
    z = y@basis-offset
    observation = np.max([z[idx].std(axis=0,ddof=1) for idx in cells.values()],axis=0)
    influence = []
    for block in blocks.values():
        selected = keep.copy()
        selected[block] = False
        leave,weights = prediction.dual(x,kernel,selected)
        influence.append(x@(inv-leave)@kernel@weights)
    calibration = (np.std(influence,axis=0)*math.sqrt(len(blocks)-1)).max(axis=0)
    scale = np.hypot(observation,calibration)
    W.require(np.all(np.isfinite(scale)&(scale>0)) and np.allclose((inv@y@basis)[1:],np.eye(len(scale))),
              'Require identifiable response slopes with positive measured scales.')
    params = {k:prior[k] for k in ('indices','reserved','hull','schedules','coordinates','outside')}
    return dict(params,basis=basis.tolist(),offset=offset.tolist(),observation_sd=observation.tolist(),
                calibration_sd=calibration.tolist(),scale=scale.tolist(),response=(inv@y).tolist())


def calibrate(declaration):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    data = read(cfg['angles'])
    source = read(data['declaration'])
    refs = read(source['windows'])
    old = read(cfg['prediction'])
    split = read(old['declaration'])
    cal,clock = read(split['calibration']),read(split['clock'])
    n = split['replicates']
    partitions,unique = prediction.partition(cal,clock,read(cal['weighted']),split['reserved_cohort'],n)
    W.require(cfg['kind']==KIND+'_declaration' and data['kind']==angles.KIND
              and data['producer']==bind(Path(angles.__file__)) and old['kind']==prediction.KIND
              and old['declaration']==read(refs['declaration'])['split'] and split['geometry']==cal['response']
              and split['confidence']==old['confidence'] and old['calibration']==split['calibration'],
              'Keep the original geometry, split and block coverage rule.')
    values = extract(data)
    W.require(len(values)==unique==old['unique_records'],'Retain every complete reference recording.')
    poses,scores = [],np.zeros(n)
    for j,(pose,prior,parts) in enumerate(zip(cal['poses'],old['poses'],partitions,strict=True)):
        W.require(parts==(prior['indices'],prior['reserved']),'Preserve every reserved schedule.')
        params = calibrate_pose(pose,prior,values)
        maxima = np.zeros(n)
        for i in params['reserved']:
            row = pose['rows'][i]
            point = row['point']
            view = clock['views'][row['view']]
            co,ba = view['cobalt'][point]['known'],view['background']['known']
            side = pose['endpoint'][point]['side']
            target = np.array([ba,*[co if s==side else 0. for s in pose['signs']]])
            z = np.asarray(values[row['record']['sha256']])@params['basis']-params['offset']
            rep = row['replicate']
            maxima[rep] = max(maxima[rep],float(np.max(np.abs(z-target)/params['scale'])))
        params['block_scores'] = maxima.tolist()
        poses.append(params)
        scores = np.maximum(scores,maxima)
    rank = math.ceil((n+1)*Fraction(str(split['confidence'])))
    W.require(rank==old['rank']<=n and np.all(np.isfinite(scores)),'Preserve the original rank rule.')
    return dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,calibration=split['calibration'],
                geometry=cal['response'],segments=source['segments'],labels=data['labels'],settings=data['settings'],
                center=source['center'],confidence=split['confidence'],rank=rank,threshold=float(np.sort(scores)[rank-1]),
                scores=scores.tolist(),poses=poses,scope=cfg['scope'])


def observation(params,source):
    """Apply the sealed calibration to anonymous site fits. Open prefixes have no full totals."""
    data = read(source)
    config = read(data['declaration'])
    samples = read(config['samples'])
    cal = read(params['calibration'])
    segments = read(params['segments'])['segments']
    W.require(params['kind']==KIND and params['producer']==bind(Path(__file__))
              and data['kind']==angles.positions.KIND and data['producer']==bind(Path(angles.positions.__file__))
              and config['center']==params['center'] and data['settings']==params['settings']
              and samples['exposure_ns']==cal['exposure_ns'] and samples['live_time_ns']==cal['live_ns'],
              'Use anonymous continuous site fits on the matching detector, clock and exposure.')
    views,centers,complete = [],[],[]
    for j,name in enumerate(angles.positions.samples.POSES):
        view = data['views'][name]
        p = params['poses'][j]
        counts = Counter()
        patterns = []
        for row in view['rows']:
            if row['status']=='rejected_rise':
                continue
            label,hits = angles.pattern(row,params['settings']['incident_energies_keV'],segments[j])
            patterns.append(dict(id=row['id'],label=label,intersections=hits))
            counts[label] += 1
        values = [counts[k] for k in params['labels']]
        W.require(sum(values)==view['committed'] and (view['count'] is None)==(view['status']=='open'),
                  'Keep the full confirmed prefix separate from any missing suffix.')
        center = None
        if view['count'] is not None:
            W.require(view['committed']==view['count'],'Retain all complete trigger counts.')
            center = np.asarray(values)@p['basis']-p['offset']
            complete.append(j)
        views.append(dict(confirmed=values,patterns=patterns,full_count=view['count'],
                          watermark_ns=view['input_watermark_ns'],projected=None if center is None else center.tolist()))
        centers.append(center)
    report = dict(kind=KIND+'_observation',labels=params['labels'],views=views,positions=source,complete_views=complete)
    if not complete:
        return dict(report,status='open_observation')
    bounds = region.invert(cal,params,read(params['geometry']),centers)
    if len(complete)<len(views):
        return dict(report,status='open_observation',completion_envelope=bounds)
    return dict(report,**bounds)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Keep the prediction private.')
    cfg = W.read(path)
    if cfg['kind']==KIND+'_observation_declaration':
        result = observation(read(cfg['prediction']),cfg['positions'])
        result.update(declaration=bind(path),prediction=cfg['prediction'],producer=bind(Path(__file__)),scope=cfg['scope'])
        print(result['status'],result['complete_views'],[r['confirmed'] for r in result['views']])
    else:
        result = calibrate(bind(path))
        print(result['rank'],result['threshold'])
    save(dest,result)
