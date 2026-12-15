"""Continuous source range and free activity along the two registered rays."""
import argparse
import math
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

import gegi_pooled_pose_response as pooled
from gegi_pose_range_response import W, bind, read, save

KIND = 'gegi_pose_range_profile_v1'


def background_witness(case):
    """At zero Co amplitude the pose offsets multiply an identically zero vector."""
    for key,fit in case['fits'].items():
        region = fit['region']
        if region['status']=='feasible':
            x = region['witness']
            if x[0]==0 and all(v==0 for v in x[2:2+len(pooled.LABELS)]):
                return dict(candidate=key,witness=x)
    return None


def ray(case,old,profile,calibration,seconds):
    nodes = profile['nodes']
    endpoints = [old['fits'][k]['known'] for k in profile['endpoints']]
    segment_fits = []
    if any(f['status']!='estimated' for f in endpoints):
        return dict(status='unsupported_or_unidentified',endpoints=endpoints)
    y = np.concatenate([pooled.marked(r) for r in case['observation']])
    ba = np.concatenate([pooled.marked(r)/r['n'] for r in case['background']])
    scale = [calibration['scales'][k] for k in pooled.LABELS]
    seen = y>0
    mix = (ba/ba.sum())[seen]
    def at(index):
        if index==0:
            return endpoints[0]
        if index==len(nodes)-1:
            return endpoints[1]
        return pooled.known_only(case,nodes[index]['offsets'],calibration,seconds)
    fits = [at(i) for i in range(len(nodes))]
    if any(f['status']!='estimated' for f in fits):
        return dict(status='unidentified',nodes=fits)
    for i,(a,b) in enumerate(zip(nodes,nodes[1:])):
        left,right = np.array(a['offsets']),np.array(b['offsets'])
        # For a fixed Co fraction the conditional log likelihood is concave
        # in the normalized source column. Its slope has the same sign in
        # the physical coordinate since both endpoint totals are positive.
        x,z = [np.outer(p/p.sum(),scale).ravel()[seen]/sum(scale) for p in (left,right)]
        def evaluate(u):
            if u==0 or u==1:
                return fits[i+int(u)]
            return pooled.known_only(case,(1-u)*left+u*right,calibration,seconds)
        def slope(u):
            f = evaluate(u)['co_trigger_fraction']
            p = (1-u)*left+u*right
            t = u*right.sum()/p.sum()
            pred = f*((1-t)*x+t*z)+(1-f)*mix
            # At the background boundary the one-sided Co derivative
            # decides which direction can leave the flat profile.
            return float(y[seen]@((z-x)/pred))
        if fits[i]['co_trigger_fraction']==fits[i+1]['co_trigger_fraction']==0:
            segment_fits.append(dict(status='background_only',fit=fits[i],
                                     interval_mm=[a['distance_mm'],b['distance_mm']]))
            continue
        u = 0. if slope(0.)<=0 else 1. if slope(1.)>=0 else brentq(slope,0.,1.)
        source = [(1-u)*s+u*t for s,t in zip(a['source_mm'],b['source_mm'],strict=True)]
        segment_fits.append(dict(status='estimated',source_mm=source,distance_mm=math.hypot(*source),
                                 fraction=u,fit=evaluate(u)))
    return dict(status='profiled',segments=segment_fits)


def run(declaration,folder):
    cfg = read(declaration)
    maps = read(cfg['response'])
    reference = read(cfg['pooled'])
    matrix = read(maps['matrix'])
    for item in cfg['inputs']:
        pooled.bound(item)
    W.require(cfg['kind']==KIND+'_declaration' and reference['matrix']==maps['matrix']
              and reference['direct']==maps['direct'] and list(pooled.LABELS)==reference['labels'],
              'Use the original disjoint calibration and the correct measured categories.')
    cases = []
    for case,old in zip(matrix['cases'],reference['cases'],strict=True):
        W.require(case['case_id']==old['case_id'],'Keep original case IDs.')
        profiles = {k:ray(case,old,row,reference['calibration'],reference['exposure_seconds'])
                    for k,row in maps['profiles'].items()}
        candidates = []
        if all(p['status']=='profiled' for p in profiles.values()):
            candidates = [r for p in profiles.values() for r in p['segments']]
        best = max((r['fit']['conditional_log_likelihood'] for r in candidates),default=None)
        maxima = []
        for row in candidates:
            if row['fit']['conditional_log_likelihood']==best and row['status']=='estimated':
                if row['source_mm'] not in [v['source_mm'] for v in maxima]:
                    maxima.append(row)
        witness = background_witness(old)
        status = 'unavailable' if not candidates else 'background_only' if not maxima else 'estimated'
        cases.append(dict(case_id=case['case_id'],example=old['example'],profiles=profiles,
                          maxima=maxima,status=status,unknown=old['unknown'],background=witness,
                          region='both_entire_rays' if witness else 'unresolved'))
        print(case['case_id'],status,[r['source_mm'] for r in maxima],bool(witness),flush=True)
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='conditional_two_ray_profile',
         declaration=declaration,producer=bind(Path(__file__)),response=cfg['response'],pooled=cfg['pooled'],
         confidence=reference['confidence'],cases=cases,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    run(bind(args.declaration),args.output.resolve())
