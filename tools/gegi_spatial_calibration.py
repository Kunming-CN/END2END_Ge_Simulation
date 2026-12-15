"""Can a common conditional vertex response explain both ranges and initial Ba?"""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
import math
from pathlib import Path

from gegi_pose_leakage_bound import lower, upper
from gegi_position_region import weighted_limits
from gegi_spatial_inputs import W, bind, bound, read, save

KIND = 'gegi_spatial_calibration_v1'
SIGNS = ('near','far','ambiguous')
OTHER = 'unavailable/unavailable'


def samples(projection,archive,background,response,rest):
    """The direct stratum is conditional on membership. Keep its multiplier outside."""
    key = projection['column']
    measured = sum(projection['counts'].values())
    if isinstance(key,list):
        cols = [background['columns'][view] for view in key]
        n = sum(c['denominator'] for c in cols)
        yield 'inventory',n,measured,sum(c['counts'].get('unknown',0) for c in cols),None
    elif key==archive['key']:
        yield 'archive',archive['denominator'],measured,archive['counts']['unknown'],None
    else:
        direct = response['direct'][key]
        guide = rest['columns'][key]
        W.require(len(direct['ids'])+len(guide['ids'])==measured,'Keep both original strata.')
        yield 'direct',direct['n'],len(direct['ids']),len(direct['unknown_ids']),None
        yield 'complement',guide['n'],len(guide['ids']),guide['missing'],dict(zip(guide['ids'],guide['weights'],strict=True))


def table(name,n,triggered,missing,weights,projection,labels,cap,tail):
    rows = [r for r in projection['rows'] if r['component']==name]
    counts = Counter(r['key'] for r in rows)
    counts[OTHER] = triggered-len(rows)
    W.require(set(counts)<=set(labels) and min(counts.values())>=0,'Keep every centered and vertex category.')
    values = {}
    if weights is None:
        for key in labels:
            k = counts[key]
            values[key] = dict(mass=k/n,limits=[lower(k,n,tail),upper(k+missing,n,tail)])
    else:
        groups = {k:[] for k in labels}
        for r in rows:
            W.require(weights.pop(r['parent'])==r['mass'],'Keep the original guided parent weight.')
            groups[r['key']].append(r['mass'])
        groups[OTHER] = list(weights.values())
        for key,group in groups.items():
            values[key] = dict(mass=math.fsum(group),limits=weighted_limits(group,n,missing,cap,tail))
    W.require(all(v['limits'][0]<=v['mass']<=v['limits'][1] for v in values.values()),
              'Check every nominal per-parent contribution against its marginal bounds.')
    return dict(column=projection['column'],component=name,n=n,triggered=triggered,counts=counts,
                cells=values,unknown_mass=missing if weights is not None else missing/n)


def split(views):
    """Match detector-local near and far when the two endpoints exchange places."""
    bounds = {key:[0.,1.] for key in SIGNS}
    for view in views:
        if view['cross']:
            for row in view['tables']:
                if any(v['mass'] and key.split('/')[0]!=key.split('/')[1] for key,v in row['cells'].items()):
                    return dict(status='cross_pose_identity_unavailable')
            continue
        for row in view['tables']:
            cells = row['cells']
            total = math.fsum(v['mass'] for key,v in cells.items() if key!=OTHER)
            if not total:
                continue
            for label,key in view['canonical'].items():
                lo,hi = cells['ambiguous/'+label]['limits']
                a,b = bounds[key]
                bounds[key] = [max(a,lo/total),min(b,hi/total)]
    low = math.fsum(a for a,b in bounds.values())
    high = math.fsum(b for a,b in bounds.values())
    if not low<=1<=high or any(a>b for a,b in bounds.values()):
        return dict(status='no_common_split_at_nominal_totals',bounds=bounds)
    f = (1-low)/(high-low) if high>low else 0.
    choice = {k:a+f*(b-a) for k,(a,b) in bounds.items()}
    W.require(math.isclose(math.fsum(choice.values()),1.,rel_tol=1e-13),'The shared split must sum to one.')
    for view in views:
        for row in view['tables']:
            cells = row['cells']
            total = math.fsum(v['mass'] for key,v in cells.items() if key!=OTHER)
            for key,v in cells.items():
                if view['cross'] or key==OTHER:
                    value = v['mass']
                else:
                    value = total*choice[view['canonical'][key.split('/')[1]]]
                W.require(v['limits'][0]<=value<=v['limits'][1],'The constructed split must lie inside every band.')
                v['example'] = value
    return dict(status='common_split_possible',bounds=bounds,local_split=choice)


def build(declaration):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    study = read(cfg['parallax'])
    original = read(study['declaration'])
    archive,background = read(original['archive']),read(original['background'])
    measurements = read(read(read(original['sites'])['declaration'])['measurements'])
    response = read(read(measurements['declaration'])['response'])
    rest = read(read(response['declaration'])['complement'])
    previous = read(rest['previous'])
    cap = previous['importance_cap']
    W.require(cfg['kind']==KIND+'_declaration' and study['kind']=='gegi_spatial_parallax_v1'
              and cfg['confidence']==rest['confidence'] and previous['source']==read(background['declaration'])['source'],
              'Keep the original isolated response, confidence and donors.')
    plan = []
    for view in study['views']:
        a,b = view['local_mm']
        cross = a!=[2*x for x in b] and b!=[2*x for x in a]
        centers = SIGNS if cross else ('ambiguous',)
        labels = [c+'/'+v for c in centers for v in SIGNS]+[OTHER]
        entries = [(item,p) for p in view['projections'] for item in samples(p,archive,background,response,rest)]
        reverse = math.hypot(*a)>math.hypot(*b)
        canonical = dict(zip(SIGNS,('far','near','ambiguous') if reverse else SIGNS,strict=True))
        plan.append((view,cross,canonical,labels,entries))
    tails = 2*sum(len(labels)*len(entries) for _,_,_,labels,entries in plan)
    alpha = (1-Fraction(str(cfg['confidence'])))/tails
    sides = {}
    for view,cross,canonical,labels,entries in plan:
        tables = [table(*item,p,labels,cap,float(alpha)) for item,p in entries]
        sides.setdefault(view['side'],[]).append(dict(pose=view['pose'],cross=cross,canonical=canonical,tables=tables))
    examples = {side:split(views) for side,views in sides.items()}
    return dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,confidence=cfg['confidence'],
                tails=tails,tail=str(alpha),sides=sides,examples=examples,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep the original response comparison.')
    out = build(bind(path))
    save(target,out)
    print(out['tails'],out['tail'],out['examples'])
