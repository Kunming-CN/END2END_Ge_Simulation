"""Joint electronic response to adding Co on the same initial Ba and noise clock."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

import gegi_spatial_activity as activity
from gegi_continuous_source_clock import W,bind,bound,read,save

KIND = 'gegi_spatial_paired_response_v1'


def values(record):
    v = record['values']
    W.require(len(v)==5 and sum(v)==record['accepted'] and all(type(n) is int and n>=0 for n in v),
              'Keep all five measured totals including triggers without usable angles.')
    return v


def pair(entry,control,points):
    """One Ba-only response and four signed vectors per shared schedule."""
    measured = read(control['angular'])
    block = read(measured['block'])
    W.require(control['schedule']==entry['schedule']==block['schedule'] and block['role']=='training'
              and block['pose']==entry['pose'] and block['replicate']==entry['replicate']==control['replicate']
              and block['recordings']=={k:v['record'] for k,v in entry['points'].items()},
              'Pair all positions on their original training clock.')
    base = values(control['result'])
    changes,counts = [],[]
    for point in points:
        ref = entry['points'][point]
        row = measured['records'][ref['record']['sha256']]
        delta = [y-b for y,b in zip(values(row),base,strict=True)]
        W.require(ref['co'] or (not any(delta) and control['record']==ref['record']),
                  'The identical no-Co trace must give zero change in every measured class.')
        changes.append(delta)
        counts.append(ref['co'])
    return dict(schedule=entry['schedule'],replicate=entry['replicate'],background=base,
                changes=changes,ba=entry['ba'],co=counts)


def vectors(rows):
    base = np.asarray([r['background'] for r in rows])
    change = np.asarray([r['changes'] for r in rows])
    return base,change,base[:,None,:]+change


def slopes(rows):
    """Derivatives of the mean full record with respect to log activities at the training law."""
    base,change,total = vectors(rows)
    co = np.asarray([r['co'] for r in rows],float)
    ba = np.asarray([r['ba'] for r in rows],float)
    # Poisson score = arrival count minus its mean. The independent Ba-only
    # response has exactly zero Co derivative. Use unbiased sample covariances.
    dco = np.einsum('np,npk->pk',co-co.mean(axis=0),change)
    dba = np.einsum('n,npk->pk',ba-ba.mean(),total)
    blank = (ba-ba.mean())@base
    return np.r_[blank,dco.ravel(),dba.ravel()]/(len(rows)-1)


def moments(rows):
    """Retain within-schedule covariance. The four positions are never independent replicates."""
    n = len(rows)
    base,change,total = vectors(rows)
    x = np.column_stack((base,change.reshape(n,-1)))
    cov = np.cov(x,rowvar=False,ddof=1)
    # Check both marginal and cross-position covariances after restoring the common background.
    maps = np.column_stack((np.tile(np.eye(5),(change.shape[1],1)),np.eye(x.shape[1]-5)))
    W.require(np.array_equal(x@maps.T,total.reshape(n,-1)) and
              np.allclose(maps@cov@maps.T,np.cov(total.reshape(n,-1),rowvar=False),atol=1e-12,rtol=1e-12),
              'Recompose the original clocks and covariance from signed changes.')
    derivative = slopes(rows)
    # Keep the shared blank and both derivatives together when deleting one schedule.
    leave = np.asarray([slopes(rows[:i]+rows[i+1:]) for i in range(n)])
    centered = leave-leave.mean(axis=0)
    return dict(mean=x.mean(axis=0).tolist(),record_covariance=cov.tolist(),
                log_rate_derivatives=derivative.tolist(),
                derivative_jackknife_covariance=((n-1)/n*centered.T@centered).tolist(),
                negative_cells=(change<0).sum(axis=0).tolist(),
                decreased_total=(change.sum(axis=2)<0).sum(axis=0).tolist(),
                unchanged=np.all(change==0,axis=2).sum(axis=0).tolist(),
                zero_co=(np.asarray([r['co'] for r in rows])==0).sum(axis=0).tolist())


def build(declaration):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    source,blank = read(cfg['activity']),read(cfg['background'])
    clock = read(source['clock'])
    protocol = read(read(source['declaration'])['split'])
    W.require(cfg['kind']==KIND+'_declaration' and source['kind']==activity.KIND
              and read(blank['declaration'])['activity']==cfg['activity']
              and blank['parts'].keys()==source['groups'].keys(),'Use the paired initial inventory only.')
    points = sorted(clock['positions_mm'])
    banks = {}
    seen = set()
    for key,group in source['groups'].items():
        view = clock['views'][key]
        W.require(key!=f"{protocol['reserved_cohort']}-{view['pose']}" and not view['observation']['open']
                  and len(group)==protocol['replicates'],'Use every complete training schedule and no held data.')
        rows = []
        for entry,link in zip(group,blank['parts'][key],strict=True):
            control = read(link)
            uid = entry['schedule']['sha256']
            W.require(uid not in seen and control['view']==key and control['declaration']==blank['declaration'],
                      'Each clock must be present exactly once.')
            seen.add(uid)
            rows.append(pair(entry,control,points))
        banks[key] = dict(pose=view['pose'],donors=view['donors'],rows=rows,**moments(rows))
        print(key,len(rows),banks[key]['unchanged'],flush=True)
    W.require(len(seen)==source['summary']['schedules'],'Retain every training unit.')
    return dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,clock=source['clock'],
                rates_per_s=source['rates_per_s'],labels=blank['labels'],points=points,
                positions_mm=clock['positions_mm'],banks=banks,
                response_order=['background','changes_by_point'],
                derivative_order=['background_log_ba','mixed_log_co_by_point','mixed_log_ba_by_point'],
                scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Use a fresh local response file.')
    save(dest,build(bind(path)))
