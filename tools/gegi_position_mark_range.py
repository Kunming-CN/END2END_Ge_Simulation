"""Three-pose isolated range inference using separate calibrated detector positions."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import nnls

import gegi_marked_pose_range as model
import gegi_measured_mark_range as measured
import gegi_position_mark_response as response
from gegi_pose_range_response import W, bind, read, save
from gegi_stream_mark_range import contractions

KIND = 'gegi_position_mark_range_v1'


def export(matched):
    """Freeze the eight detector columns and the three independent Ba donor pools."""
    pairs = read(matched)
    original = read(pairs['response'])
    cfg = read(original['declaration'])
    cal,columns = response.inputs(cfg)
    roster = read(read(cal['declaration'])['calibration'])['roster']
    W.require(pairs['status']=='matched_calibration' and len(pairs['banks'])==4
              and columns[read(cfg['archive'])['position']]['source']=='archive',
              'Use the paired calibration and the independent right-near archive.')
    for k,parts in pairs['banks'].items():
        summary = pairs['columns'][k]
        block = dict(source='guided',n=summary['parents'],marks=[],weights=[],ids=[],missing=summary['missing'])
        for ref in parts:
            item = read(ref)
            row = item['record']
            if row['triggered']:
                block['marks'].append(model.mark(dict(row,key=row['mark'])))
                block['weights'].append(item['mass'])
                block['ids'].append(row['id'])
        W.require(summary['position_mm']==cal['positions'][k] and len(block['ids'])==summary['triggers']
                  and math.isclose(sum(block['weights']),summary['mass']),'Keep all guided trigger weights.')
        columns[k] = block
    for profile in cal['profiles'].values():
        for k,node in zip(profile['endpoints'],[profile['nodes'][0],profile['nodes'][-1]],strict=True):
            W.require([cal['positions'][i] for i in roster[k]]==node['local_mm']
                      and [cal['offsets'][i] for i in roster[k]]==node['offsets'],
                      'Keep the detector-frame coordinates and direct probabilities.')
    return dict(kind=KIND+'_calibration',producer=bind(Path(__file__)),matched=matched,
                columns=columns,roster=roster,profiles=cal['profiles'],donors=cal['donors'],
                ba=cal['ba'],energy_scale_keV=cal['energy_scale_keV'])


def prepare(cal,views):
    """Use one shared coefficient per physical column, including across detector poses."""
    names = list(cal['columns'])+['ba0','ba1','ba2','obs0','obs1','obs2']
    rows,indices,masses,blocks = [],[],[],[]
    missing = np.zeros(len(names))
    def add(name,b,w,source,unresolved):
        j = names.index(name)
        start = len(rows)
        rows.extend(b['marks'])
        indices.extend([j]*len(w))
        masses.extend(w)
        missing[j] += unresolved
        blocks.append((source,j,slice(start,len(rows)),b))
    for k,b in cal['columns'].items():
        add(k,b,b['weights'],b['source'],b['missing'])
    for j,group in enumerate(cal['donors']):
        n = sum(cal['ba'][k]['n'] for k in group)
        for k in group:
            b = cal['ba'][k]
            add('ba'+str(j),b,[1/n]*len(b['marks']),'barium',b['unknown']/n)
        add('obs'+str(j),views[j],[1.]*len(views[j]['marks']),'observation',views[j]['unknown'])
    weights = np.array(masses)
    mapping = np.eye(len(names))[indices]*weights[:,None]
    cross = contractions(rows,mapping,cal['energy_scale_keV'])
    gram = mapping.T@cross
    return dict(names=names,blocks=blocks,cross=cross*weights[:,None],gram=(gram+gram.T)/2,
                mass=mapping.sum(axis=0),missing=missing)


def basis(cal,stats,profile,node):
    """Interpolate response per direct interaction, then apply local geometry once."""
    first,last = profile['nodes'][0],profile['nodes'][-1]
    t = (node['distance_mm']-first['distance_mm'])/(last['distance_mm']-first['distance_mm'])
    rows = np.zeros((3,len(stats['names'])))
    for k,endpoint,fraction in zip(profile['endpoints'],[first,last],[1-t,t],strict=True):
        for j,key in enumerate(cal['roster'][k]):
            rows[j,stats['names'].index(key)] += fraction*node['offsets'][j]/endpoint['offsets'][j]
    return rows


def variance(stats,design,normal,beta,slope):
    """Local range derivative under independent Poisson exposures and fixed calibration sizes."""
    x = design[:,:,1:]
    residual = design[:,:,0]-x@beta
    projection = x@np.linalg.solve(normal,slope)
    change = residual.T@projection+projection.T@residual
    parts = dict(observation=0.,archive=0.,pilot=0.,barium=0.,guided=0.)
    paired = None
    def fixed(q,n):
        return max(0.,float(n*(q@q)-q.sum()**2)/(n-1))
    for source,j,sl,b in stats['blocks']:
        q = stats['cross'][sl]@change[:,j]
        if source=='observation':
            parts[source] += float(q@q)
        elif source=='guided':
            if paired is None:
                paired = np.zeros(b['n'])
            W.require(len(paired)==b['n'] and b['n']%2==0,'Retain the paired parent denominator.')
            paired[b['ids']] += q
        else:
            parts[source] += fixed(q,b['n'])
    for stratum in (paired[0::2],paired[1::2]):
        parts['guided'] += fixed(stratum,len(stratum))
    return dict(variance_mm2=parts,sd_mm=math.sqrt(sum(parts.values())))


def fit(stats,design,a,b,seconds):
    q = sum(d.T@stats['gram']@d for d in design)
    q = (q+q.T)/2
    normal = q[1:,1:]
    if np.linalg.matrix_rank(normal)<3:
        return dict(status='unidentified')
    root = np.linalg.cholesky(normal)
    beta = nnls(root.T,np.linalg.solve(root,q[1:,0]))[0]
    residual = np.r_[1.,-beta]
    mass = float(beta[0]+beta[1])
    result = dict(score=float(residual@q@residual),weights=beta.tolist(),co_Bq=mass/seconds,
                  mean_ba_per_s=float(beta[2])/seconds)
    if not mass:
        return dict(result,status='no_cobalt')
    t = float(beta[1]/mass)
    xyz = [(1-t)*x+t*y for x,y in zip(a['source_mm'],b['source_mm'],strict=True)]
    local = None
    if np.all(beta>0):
        slope = np.array([-t,1-t,0.])*(b['distance_mm']-a['distance_mm'])/mass
        local = variance(stats,design,normal,beta,slope)
    return dict(result,status='interior' if local else 'boundary',source_mm=xyz,
                distance_mm=math.hypot(*xyz),local=local)


def completion(rows,designs,stats):
    """Outer set for missing parents alone, using the constant count coordinate."""
    known,missing = stats['mass'],stats['missing']
    def upper(r,d):
        return math.sqrt(max(0.,r['score']))+float(np.linalg.norm((d.transpose(0,2,1)@missing)@np.r_[1.,r['weights']]))
    limit = min(upper(r,d) for r,d in zip(rows,designs,strict=True))
    retained = []
    for r,d in zip(rows,designs,strict=True):
        count,shift = d.transpose(0,2,1)@known,d.transpose(0,2,1)@missing
        if np.any(count[:,1:]<=0):
            return dict(status='unresolved_calibration')
        # A completed optimizer has predicted count at most the largest observed
        # count plus sqrt(2) times the residual norm, separately for each pose.
        maximum = count[:,0]+shift[:,0]+math.sqrt(2.)*limit
        delta = shift[:,0]+maximum*np.max(shift[:,1:]/count[:,1:],axis=1)
        lower = math.sqrt(max(0.,r['score']))-float(np.linalg.norm(delta))
        if lower<=limit or math.isclose(lower,limit,rel_tol=1e-12,abs_tol=1e-12):
            retained.append(dict(side=r['side'],index=r['index'],distance_mm=r['segment_mm']))
    return dict(status='outer_segments',retained=retained,norm_bound=limit)


def infer(cal,raw):
    W.require(cal['kind']==KIND+'_calibration','Use the frozen position-dependent calibration.')
    views = measured.observation(raw)
    stats = prepare(cal,views)
    designs,rows = [],[]
    for side,profile in cal['profiles'].items():
        nodes = profile['nodes']
        columns = [basis(cal,stats,profile,n) for n in nodes]
        for i,(a,b) in enumerate(zip(nodes,nodes[1:])):
            d = np.zeros((3,len(stats['names']),4))
            d[:,:,1],d[:,:,2] = columns[i:i+2]
            for j in range(3):
                d[j,stats['names'].index('obs'+str(j)),0] = 1.
                d[j,stats['names'].index('ba'+str(j)),3] = 1.
            designs.append(d)
            rows.append(dict(side=side,index=i,segment_mm=[a['distance_mm'],b['distance_mm']],
                             **fit(stats,d,a,b,raw['seconds'])))
    result = dict(kind=KIND,producer=bind(Path(__file__)),seconds=raw['seconds'],segments=rows,
                  observed=[len(v['marks']) for v in views],unknown=[v['unknown'] for v in views],
                  scope='Isolated first triggers on two rays. Local errors condition on the fitted segment '
                        'and fixed geometric factors. Completion addresses missing parents only. '
                        'Interpolation bias and coverage require independent measurements.')
    if any('score' not in r for r in rows):
        return dict(result,status='unidentified',best=[])
    score = min(r['score'] for r in rows)
    best = []
    for r in rows:
        if r['score']==score and all(r.get('source_mm')!=m.get('source_mm') for m in best):
            best.append(r)
    status = 'unconstrained' if any('source_mm' not in r for r in best) else 'known_only'
    return dict(result,status=status,best=best,completion=completion(rows,designs,stats))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--matched',type=Path)
    group.add_argument('--calibration',type=Path)
    parser.add_argument('--observation',type=Path)
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    if args.matched:
        W.require(args.output and not args.observation,'Specify the calibration output file.')
        result = export(bind(args.matched))
    else:
        W.require(args.observation,'Supply the three measured views.')
        result = infer(W.read(args.calibration),W.read(args.observation))
        result.update(calibration_sha256=W.sha(args.calibration),observation_sha256=W.sha(args.observation))
    if args.output:
        W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep measured data local.')
        save(args.output,result)
    else:
        print(json.dumps(result,indent=2,allow_nan=False))
