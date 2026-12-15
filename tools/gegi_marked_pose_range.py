"""Fit three isolated exposures using all first-trigger energies and step contacts."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import math
from pathlib import Path

import numpy as np
from scipy.optimize import nnls

from gegi_pose_range_response import KIND as GEOMETRY, W, bind, bound, read, save

KIND = 'gegi_marked_pose_range_v1'


def side(x):
    W.require(x!=0, 'The two rays require a nonzero local X coordinate.')
    return 'left' if x<0 else 'right'


def mark(row):
    category,mask = row['key'].split('/')
    contacts = int(mask,16)
    energy = row['energy_keV']
    W.require(0<=contacts<2**34 and (energy is None or math.isfinite(energy)),
              'Require a measured 34-contact mask and a finite or missing energy.')
    return dict(mask=contacts,energy_keV=energy,guard=category=='guard',
                energy_flags=row['energy_flags'])


def columns(matrix):
    """Extract only the original calibration, reserved and inventory records."""
    rows = defaultdict(dict)
    for role in ('cobalt','offset','barium'):
        for ref in matrix['parts'][role]:
            part = read(ref)
            W.require(part['declaration']==matrix['declaration'],'Use measured marks from this matrix.')
            for row in part['rows']:
                key,i = row['block'],row['id']
                W.require(i not in rows[key],'Each parent contributes at most one first trigger.')
                rows[key][i] = row

    def block(key,ledger):
        start,n = ledger['start'],ledger['n']
        selected = [row for i,row in rows[key].items() if start<=i<start+n]
        W.require(Counter(r['key'] for r in selected)==ledger['marks'],
                  'Keep the fixed parent split and every observed contact pattern.')
        return dict(n=n,unknown=len(ledger['unknown_ids']),marks=[mark(r) for r in selected])

    train, reserved = [{k:block(k,c['ledger']) for k,c in matrix[field].items()}
                       for field in ('calibration','reserved')]
    ba = {key:block('ba-'+key,c) for key,c in matrix['daughter_ledger'].items()}
    return train, reserved, ba


def kernel(marks, scale, totals):
    """Unit diagonals. A common count term plus joint spectral and contact similarity."""
    n = len(marks)
    if totals:
        return np.ones((n,n))
    bits = np.array([m['mask'] for m in marks],dtype=np.int64)
    strips = ((bits[:,None]>>np.arange(34))&1).astype(float)
    flags = np.array([[1,m['guard'],m['energy_keV'] is None] for m in marks],float).reshape(n,3)
    contacts = np.column_stack((flags,strips))
    contacts /= np.linalg.norm(contacts,axis=1,keepdims=True)
    # The integral of equal threshold decisions over the whole real energy axis.
    # The Cauchy scale is fixed by the existing Ba diagnostic window.
    known = np.array([m['energy_keV'] is not None for m in marks],bool)
    z = np.array([math.atan((m['energy_keV'] or 0.)/scale)/math.pi for m in marks])
    spectral = 1.-np.abs(z[:,None]-z[None,:])
    spectral[known[:,None]!=known[None,:]] = 0.
    return (1.+spectral*(contacts@contacts.T))/2.


def prepare(cal, observed, totals, background):
    """One shared calibration column per incident side and one Ba column per pose."""
    blocks = {k:dict(c,group=side(cal['positions'][k][0])) for k,c in cal['train'].items()}
    if background:
        for j,names in enumerate(cal['donors']):
            for name in names:
                blocks['ba-'+name] = dict(cal['ba'][name],group='ba'+str(j))
    denom = defaultdict(float)
    for key,c in blocks.items():
        denom[c['group']] += c['n']*cal['offsets'].get(key,1.)
    for j,c in enumerate(observed):
        blocks['view'+str(j)] = dict(c,group='obs'+str(j))
        denom['obs'+str(j)] = 1.
    names = list(denom)
    marks,indices = [],[]
    for c in blocks.values():
        c['begin'] = len(marks)
        marks.extend(c['marks'])
        indices.extend([names.index(c['group'])]*len(c['marks']))
    mapping = np.eye(len(names))[np.asarray(indices,dtype=int)]/np.array(list(denom.values()))
    cross = kernel(marks,cal['energy_scale_keV'],totals)@mapping
    return names,dict(denom),blocks,cross,mapping.T@cross


def sensitivity(prepared, design, weights, slope, poisson):
    """Differentiate the interior least-squares equations, sharing calibration across poses."""
    names,denom,blocks,cross,gram = prepared
    x = design[:,:,1:]
    system = sum(m.T@gram@m for m in x)
    adjoint = np.linalg.solve(system,slope)
    residual = design[:,:,0]-x@weights
    # Each row of cross contains the event's inner products with all response columns.
    change = sum(np.outer(r,m@adjoint)+np.outer(m@adjoint,r)
                 for r,m in zip(residual,x,strict=True))
    variances = dict(observation=0.,calibration=0.)
    for block in blocks.values():
        group,start = block['group'],block['begin']
        q = cross[start:start+len(block['marks'])]@change[:,names.index(group)]/denom[group]
        measured = group.startswith('obs')
        value = float(q@q)
        if not (poisson and measured):
            n = block['n']
            value = max(0.,(n*value-float(q.sum())**2)/(n-1))
        variances['observation' if measured else 'calibration'] += value
    return dict(variance_mm2=variances,sd_mm=math.sqrt(sum(variances.values())))


def fit_segment(prepared, left, right, background, seconds):
    names,_,_,_,gram = prepared
    design = np.zeros((3,len(names),4 if background else 3))
    for j,view in enumerate(design):
        view[names.index('obs'+str(j)),0] = 1.
        for i,node in enumerate([left,right],1):
            view[names.index(side(node['local_mm'][j][0])),i] = node['offsets'][j]
        if background:
            view[names.index('ba'+str(j)),3] = 1.
    q = sum(d.T@gram@d for d in design)
    q = (q+q.T)/2
    normal = q[1:,1:]
    if np.linalg.matrix_rank(normal)<len(normal):
        return dict(status='unidentified')
    root = np.linalg.cholesky(normal)
    beta = nnls(root.T,np.linalg.solve(root,q[1:,0]))[0]
    residual = np.r_[1.,-beta]
    mass = float(beta[0]+beta[1])
    output = dict(score=float(residual@q@residual),co_parents=mass,weights=beta.tolist())
    if background:
        output.update(co_Bq=mass/seconds,mean_ba_per_s=float(beta[2])/seconds)
    if not mass:
        return dict(output,status='no_cobalt')
    t = float(beta[1]/mass)
    point = [(1-t)*a+t*b for a,b in zip(left['source_mm'],right['source_mm'],strict=True)]
    local = None
    if np.all(beta>0):
        slope = np.zeros_like(beta)
        slope[:2] = np.array([-t,1-t])*(right['distance_mm']-left['distance_mm'])/mass
        local = sensitivity(prepared,design,beta,slope,background)
    return dict(output,status='interior' if local is not None else 'boundary',
                distance_mm=math.hypot(*point),source_mm=point,local=local)


def estimate(cal, observed, seconds=None, *, totals=False):
    """The three ordered observations enter without any source labels or known position."""
    background = seconds is not None
    W.require(len(observed)==3 and (not background or seconds>0),'Use three equally exposed views.')
    prepared = prepare(cal,observed,totals,background)
    segments = []
    for name,profile in cal['profiles'].items():
        nodes = profile['nodes']
        for j,(a,b) in enumerate(zip(nodes,nodes[1:])):
            fit = fit_segment(prepared,a,b,background,seconds)
            segments.append(dict(side=name,index=j,**fit))
    result = dict(segments=segments,observed=[len(r['marks']) for r in observed],
                  unknown=[r['unknown'] for r in observed])
    if any('score' not in r for r in segments):
        return dict(result,status='unidentified',best=[])
    score = min(r['score'] for r in segments)
    best = []
    for row in segments:
        if row['score']==score and not any(m.get('source_mm')==row.get('source_mm') for m in best):
            best.append(row)
    status = 'unconstrained' if any('source_mm' not in r for r in best) else 'known_only'
    return dict(result,status=status,best=best)


def run(declaration,folder):
    cfg = read(declaration)
    for item in cfg['inputs']:
        bound(item)
    original = read(cfg['calibration'])
    response = read(cfg['response'])
    matrix = read(original['matrix'])
    W.require(cfg['kind']==KIND+'_declaration' and response['kind']==GEOMETRY
              and response['matrix']==original['matrix'] and matrix['roster']==original['roster']
              and not (folder/'COMPLETE.json').exists(),'Use the original split and geometric calibration.')
    train,reserved,ba = columns(matrix)
    positions = matrix['positions_mm'] | matrix['local_positions_mm']
    W.require(set(train)==set(original['offsets'])==set(positions) and
              all(c['n']==sum(ba[k]['n'] for k in group)
                  for group,c in zip(original['donors'],original['background'],strict=True)),
              'Preserve every independent donor and its exposure.')
    cal = dict(kind=KIND+'_calibration',declaration=declaration,producer=bind(Path(__file__)),
               train=train,ba=ba,positions=positions,profiles=response['profiles'],
               offsets=original['offsets'],donors=original['donors'],
               energy_scale_keV=sum(original['window_keV'])/2.,scope=cfg['scope'])
    folder.mkdir(exist_ok=True,parents=True)
    target = folder/'calibration.json'
    if not target.exists():
        save(target,cal)
    W.require(W.read(target)==cal,'Retain the original measured calibration.')
    cases = []
    for key,ids in matrix['roster'].items():
        views = [reserved[k] for k in ids]
        W.require(len({c['n'] for c in views})==1,'The held-out exposures must be equal.')
        data = dict(case=key,views=ids)
        for mode in ('totals','marked'):
            profile = estimate(cal,views,totals=mode=='totals')
            truth = positions[key]
            for best in profile['best']:
                if 'source_mm' in best:
                    best.update(position_error_mm=math.dist(best['source_mm'],truth),
                                distance_error_mm=best['distance_mm']-math.hypot(*truth))
            data[mode] = profile
        cases.append(dict(data,source_mm=truth))
        print(key,[(name,[r.get('distance_mm') for r in data[name]['best']])
                   for name in ('totals','marked')],flush=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='reserved_equal_parent_comparison',
         declaration=declaration,producer=cal['producer'],matrix=original['matrix'],
         calibration=bind(target),response=cfg['response'],cases=cases,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args = parser.parse_args()
    dest = args.output.resolve()
    W.require(dest.is_relative_to(W.ROOT/'.local'),'Keep measured data local.')
    run(bind(args.declaration),dest)
