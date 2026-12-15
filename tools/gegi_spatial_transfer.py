"""Test a common conditional vertex distribution using only sealed spatial probability bands."""
from __future__ import annotations

import argparse
from fractions import Fraction
from pathlib import Path

from gegi_spatial_inputs import W, bind, bound, read, save

KIND = 'gegi_spatial_transfer_v1'
SIGNS = ('near','far','ambiguous')


def kernel(views,center):
    """Intersect interval constraints for one row of a stochastic matrix, exactly."""
    bounds = {v:(Fraction(0),Fraction(1)) for v in SIGNS}
    check = []
    for view in views:
        for row in view['tables']:
            cells = row['cells']
            group = {view['canonical'][v]:cells[center+'/'+v] for v in SIGNS}
            total = sum(Fraction(cell['mass']) for cell in group.values())
            if not total:
                W.require(all(cell['limits'][0]==0 for cell in group.values()),'Preserve empty center classes.')
                continue
            for v,cell in group.items():
                lo,hi = map(Fraction,cell['limits'])
                a,b = bounds[v]
                bounds[v] = max(a,lo/total),min(b,hi/total)
                check.append((total,v,lo,hi))
    lo = sum(a for a,b in bounds.values())
    hi = sum(b for a,b in bounds.values())
    result = dict(intervals={v:[str(a),str(b)] for v,(a,b) in bounds.items()})
    if lo>1 or hi<1 or any(a>b for a,b in bounds.values()):
        return dict(result,status='no_common_row_at_fixed_totals')
    share = (1-lo)/(hi-lo) if hi>lo else 0
    row = {v:a+(b-a)*share for v,(a,b) in bounds.items()}
    W.require(sum(row.values())==1 and all(lo<=total*row[v]<=hi for total,v,lo,hi in check),
              'Preserve every centered mass and simultaneous marginal interval.')
    return dict(result,status='feasible',checks=len(check),row={k:str(p) for k,p in row.items()})


def build(declaration):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    data = read(cfg['calibration'])
    W.require(cfg['kind']==KIND+'_declaration' and data['kind']=='gegi_spatial_calibration_v1'
              and data['confidence']==cfg['confidence'] and data['tail']==cfg['tail'],
              'Reuse the original confidence allocation and every interval unchanged.')
    results = {}
    for side,views in data['sides'].items():
        first = data['examples'][side]['status']
        if first=='common_split_possible':
            results[side] = dict(status=first,source='original',local_split=data['examples'][side]['local_split'])
            continue
        aligned = [v for v in views if not v['cross']]
        cross, = [v for v in views if v['cross']]
        W.require(len(aligned)==2 and all(x['limits'][0]<=x['mass']<=x['limits'][1]
                  for view in views for row in view['tables'] for x in row['cells'].values()),
                  'Preserve every recorded nominal mass, including unavailable triggers.')
        local = kernel(aligned,'ambiguous')
        offset = {c:kernel([cross],c) for c in SIGNS}
        possible = all(k['status']=='feasible' for k in (local,*offset.values()))
        results[side] = dict(status='common_split_possible' if possible else 'unavailable',
                             source='intervals',original=first,aligned=local,cross=offset)
    return dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),study=read(data['declaration'])['parallax'],
                results=results,confidence=data['confidence'],tail=data['tail'],scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep both spatial results.')
    out = build(bind(path))
    save(target,out)
    print({k:v['status'] for k,v in out['results'].items()})
