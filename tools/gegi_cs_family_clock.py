"""New Cs family arrivals paired to the existing Co and initial Ba training schedules."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from gegi_isolated_line_response import W,bind,read,save

KIND = 'gegi_cs_family_clock_v1'


def admission(groups,exposure,live):
    """Partition possible parent times once, even if multiple groups from one family arrive."""
    end = min(exposure,live-min(g['delay_ns'] for g in groups))
    missing = max((live-g['delay_ns'] for g in groups if not g['qualified']),default=0.)
    return min(end,max(0.,missing)),end


def histories(cfg,model):
    poses = [{},{},{}]
    exposure,live = model['exposure_ns'],model['live_ns']
    for name,ref in cfg['stores'].items():
        done = read(ref)
        plan = read(done['plan'])
        W.require(plan['native_response_identity']==done['native_response_identity']
                  and plan['reference_full']==cfg['reference'] and live<=plan['live_time_ns'],
                  'Use the calibrated detector and all currents needed for the new clock.')
        if name=='cs_a':
            W.require(plan['library']==read(model['bank'])['archive'],'Reuse the original A currents.')
        else:
            W.require(plan['library']==model['bank'],'B currents must match both additional frames.')
        for row,source in zip(done['records'],plan['groups'],strict=True):
            group = source['group']
            key = row['source_parent_identity']
            W.require(source['input_sha256']==row['input_sha256'] and source['source_parent_identity']==key
                      and group['transport_parent_origin_absolute_ns']==0.,'Preserve parent identity and time origin.')
            delay = group['group_origin_time_ns']
            if delay>=live:
                continue
            j = 0 if name=='cs_a' else plan['census']['blocks'][key[0]]['pose']
            poses[j].setdefault(tuple(key),[]).append(dict(store=name,event_id=row['event_id'],
                group_id=row['group_id'],parent=key,delay_ns=delay,input_sha256=row['input_sha256'],
                qualified=row['native_qualified'],status=row['native_status']))
    laws = []
    for parents,view in zip(poses,model['views'],strict=True):
        families = []
        for key,groups in sorted(parents.items()):
            lo,hi = admission(groups,exposure,live)
            families.append(dict(parent=list(key),unknown_until_ns=lo,end_ns=hi,groups=groups))
        available = math.fsum(f['end_ns']-f['unknown_until_ns'] for f in families)
        missing = math.fsum(f['unknown_until_ns'] for f in families)
        W.require(len(parents)==view['early'] and
                  math.isclose((available+missing)/(exposure*view['parents']),view['probability'],rel_tol=1e-13),
                  'Recover the complete integrated early-family probability in this frame.')
        scale = cfg['cs_Bq']*1e-9/view['parents']
        laws.append(dict(families=families,parents=view['parents'],mean_known=available*scale,
                         mean_unknown=missing*scale,no_unknown=math.exp(-missing*scale)))
    return laws


def arrivals(law,activity,live,rng):
    """Poisson thinning conditional on no unavailable current, keeping all siblings together."""
    rows = []
    for f in law['families']:
        a,b = f['unknown_until_ns'],f['end_ns']
        n = rng.poisson(activity*(b-a)*1e-9/law['parents'])
        for birth in rng.uniform(a,b,n):
            items = []
            for g in f['groups']:
                onset = float(birth)+g['delay_ns']
                if onset<live:
                    W.require(g['qualified'],'Never complete an unavailable family by dropping a sibling.')
                    items.append(dict(store=g['store'],event_id=g['event_id'],group_id=g['group_id'],
                                      birth_ns=float(birth),onset_ns=onset))
            W.require(items,'Keep each admitted family on the original time support.')
            rows.append(dict(parent=f['parent'],groups=items))
    return rows


def build(declaration):
    import numpy as np
    cfg = read(declaration)
    model = read(cfg['response'])
    paired = read(cfg['paired'])
    clock = read(paired['clock'])
    W.require(cfg['kind']==KIND+'_declaration' and cfg['producer']==bind(Path(__file__))
              and model['inventory']==clock['inventory'] and model['reference_Bq']==cfg['cs_Bq']
              and model['live_ns']==clock['live_ns'] and model['exposure_ns']==clock['exposure_ns']
              and not set(clock['stores']).intersection(cfg['stores']),'Keep the original paired clocks and rates.')
    laws = histories(cfg,model)
    schedules = []
    seen = set()
    for bank in paired['banks'].values():
        for item in bank['rows']:
            link = item['schedule']
            old = read(link)
            key = link['sha256']
            W.require(key not in seen and old['numpy']==np.__version__,'Use each training schedule once.')
            seen.add(key)
            rng = np.random.Generator(np.random.PCG64([cfg['seed'],int(key[:16],16)]))
            rows = arrivals(laws[bank['pose']],cfg['cs_Bq'],model['live_ns'],rng)
            schedules.append(dict(schedule=link,pose=bank['pose'],view=old['view'],replicate=item['replicate'],
                                  families=rows))
    return dict(kind=KIND,declaration=declaration,laws=laws,schedules=schedules,numpy=np.__version__)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'families.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Reuse existing schedules.')
    result = build(bind(path))
    save(dest,result)
    print('schedules',len(result['schedules']),'changed',sum(bool(v['families']) for v in result['schedules']))
