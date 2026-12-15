"""Invert whole-parent contact probabilities for a continuous isotope fraction."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
import zlib

from scipy.special import betaincinv

import gegi_prompt_mixed_position as prompt

model=prompt.model
W,bind,read,save=model.W,model.bind,model.read,model.save
KIND='gegi_strip_activity_profile_v1'
MARKS=['trigger']+[f'{face}1-{i}' for face in ('X','Y') for i in range(1,17)]+['guard17','guard34']


def marks(ids):
    contacts=set(ids)
    W.require(len(contacts)==len(ids) and contacts<=set(range(1,35)),'Keep the original contact IDs.')
    # A multi-strip card counts once in every prefix that intersects it.
    return [1]+[int(any(start<=j<start+k for j in contacts)) for start in (1,18)
                for k in range(1,17)]+[int(i in contacts) for i in (17,34)]


def census(n,events):
    rows=[marks(ids) for ids in events if ids is not None]
    return dict(parents=n,unknown=events.count(None),counts=list(map(sum,zip([0]*len(MARKS),*rows))))


def measured(base,obs,n):
    cards=[]
    path=model.bound(base['archive'])
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        for i,data in db.execute('SELECT trigger_id,record FROM triggers ORDER BY trigger_id'):
            item=json.loads(zlib.decompress(data))
            card=item['card'] if item['decision']=='candidate' else item['summary']
            ids=card['x_collecting_strips']+card['y_collecting_strips']+card['guard_contact_ids']
            cards.append(dict(id=i,decision=item['decision'],marked=model._marked(card),contacts=ids))
    W.require([{k:r[k] for k in ('id','decision','marked')} for r in cards]==obs['rows'],
              'Preserve the entire accepted roster, including noncandidates.')
    return census(n,[r['contacts'] for r in cards]),cards


def cobalt(ref):
    cfg=read(ref['declaration'])
    for dep in ref['dependencies']:
        model.bound(dep)
    rows=read(ref['readout'])['rows']
    W.require(cfg['phase_ns']==0. and cfg['noise_seed'] is None and cfg['trigger_profile']=='standard'
              and all(r['triggers'] in (0,1) and r['triggered']==bool(r['triggers']) for r in rows),
              'Require the isolated single-card cobalt experiment.')
    groups={}
    for key in ref['positions_mm']:
        subset=[r for r in rows if r['block']==key]
        a,b=(ref[k][key] for k in ('calibration','evaluation'))
        n=a['n']+b['n']
        W.require(len(subset)==len({r['id'] for r in subset})==a['positive']+b['positive']
                  and all(0<=r['id']<n for r in subset),'Keep every parent once in its original block.')
        groups[key]=census(n,[r['first_step_contacts'] for r in subset if r['triggered']])
    return groups


def cesium(src,tail,live):
    done=read(src['native'])
    plan=read(done['plan'])
    batch=read(plan['library'])
    W.require(batch['live_time_ns']==live and batch['census']==src['census'],
              'Use the complete archive and common stop time.')
    bank,unknown=prompt._bank(done,plan,batch,plan['native_channels'])
    rows=[]
    for i,groups in enumerate(bank):
        eligible=[(j,t,current) for j,(t,current) in enumerate(groups) if t<live]
        if not eligible:
            continue
        W.require(len(eligible)==1,'An extra early group requires a joint parent response.')
        j,t,current=eligible[0]
        row=dict(parent=i,group_index=j,delay_ns=t)
        if current is None:
            row.update(status='missing',identity=unknown[i,j])
        elif t>=tail:
            row.update(status='birth_dependent')
        else:
            times,codes=model.pulse.acquire([(current,t,1.)],phase_ns=0.,noise_seed=None)
            events=model.pulse.reconstruct(times,codes,trigger_profile='standard')['events']
            if len(events)==1:
                row.update(status='triggered',contacts=events[0]['step_contact_ids'])
            else:
                row.update(status='quiet' if not events else 'multiple',triggers=len(events))
        rows.append(row)
    W.require(len(rows)==src['census']['early'],'Retain all potentially early groups.')
    return rows


def bounds(sample,alpha,*,observed=False,fixed=False):
    # Given the time of the last birth, the first N-1 unsorted births
    # are iid. Remove either zero or one hit for the distinct last draw.
    n=sample['parents']-int(observed)
    intervals=[]
    for k in sample['counts']:
        low=max(0,k-int(observed))
        high=min(n,k+sample['unknown'])
        if fixed:
            intervals.append([low/n,high/n])
        else:
            intervals.append([0. if low==0 else float(betaincinv(low,n-low+1,alpha)),
                              1. if high==n else float(betaincinv(high+1,n-high,1-alpha))])
    return intervals


def project(data,cs,co):
    """Intersect two affine half-spaces per mark over the entire [0,1]."""
    lo,hi=0.,1.
    lower=upper=None
    for name,(a,b),(c,d),(e,f) in zip(MARKS,data,cs,co,strict=True):
        # c+(e-c)*x <= b and d+(f-d)*x >= a
        for slope,rhs in ((e-c,b-c),(d-f,d-a)):
            if slope==0:
                if rhs<0:
                    return dict(interval=None,incompatible_mark=name)
            elif slope>0 and rhs/slope<hi:
                hi,upper=rhs/slope,name
            elif slope<0 and rhs/slope>lo:
                lo,lower=rhs/slope,name
    return dict(interval=[lo,hi] if lo<=hi else None,lower_mark=lower,upper_mark=upper)


def compare(obs,cs,co,positions,confidence,fixed):
    # Union bound across marks and all uncertain populations. No
    # independence assumption for overlapping prefixes on the same card.
    alpha=(1-confidence)/(2*len(MARKS)*(1 if fixed else 2+len(co)))
    data=bounds(obs,alpha,observed=True)
    left=bounds(cs,alpha,fixed=fixed)
    right={key:bounds(group,alpha,fixed=fixed) for key,group in co.items()}
    profiles={k:project(data,left,r) for k,r in right.items()}
    keep=[k for k,r in profiles.items() if r['interval'] is not None]
    return dict(profiles=profiles,retained=keep,distance_set_mm=sorted({math.hypot(*positions[k]) for k in keep}),
                tail_alpha=alpha,observed_bounds=data,cesium_bounds=left,cobalt_bounds=right)


def run(declaration,folder):
    cfg=read(declaration)
    for item in cfg['inputs']:
        model.bound(item)
    src=read(cfg['prompt'])
    initial=read(cfg['mixed'])
    base=read(initial['declaration'])
    report=read(base['acquisition'])
    co=read(cfg['cobalt'])
    grid=co['positions_mm']
    ident=report['identity']
    n=ident['source_config']['stop']['parent_count']
    W.require(cfg['kind']==KIND+'_declaration' and cfg['marks']=='trigger_and_each_face_prefix_1_to_16_and_both_guards'
              and cfg['method']=='simultaneous_clopper_pearson_mixture_projection' and 0<cfg['confidence']<1
              and cfg['phase_ns']==0 and cfg['noise_seed'] is None and cfg['trigger_profile']=='standard'
              and n==report['source']['initial_parents'] and base['cobalt']==cfg['cobalt']
              and grid==src['positions_mm']==initial['positions_mm'] and src['kind']==prompt.KIND
              and read(read(read(src['declaration'])['activity'])['declaration'])['reference']==cfg['mixed']
              and not (folder/'COMPLETE.json').exists(),'Use the original declarations and response banks.')
    obs,cards=measured(base,initial['observed'],n)
    banks=cobalt(co)
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/'cesium.json'
    producer=bind(Path(__file__))
    if not path.exists():
        rows=cesium(src,ident['readout_tail_ns'],report['live_time_ns'])
        save(path,dict(declaration=declaration,producer=producer,rows=rows))
    stage=W.read(path)
    W.require(stage['declaration']==declaration and stage['producer']==producer
              and all(r['status']!='multiple' for r in stage['rows']),
              'Multiple triggers per parent require a different observation model.')
    cs=census(src['census']['parents'],[r.get('contacts') for r in stage['rows'] if r['status']!='quiet'])
    result=dict(kind=KIND,declaration=declaration,producer=producer,cesium_readout=bind(path),
                marks=MARKS,observed=obs,cards=cards,cesium=cs,cobalt=banks,positions_mm=grid,
                scope=cfg['scope'],status='isolated_parent_outer_sets',confidence=cfg['confidence'])
    for name,fixed in [('fixed_bank',True),('finite_calibration',False)]:
        result[name]=compare(obs,cs,banks,grid,cfg['confidence'],fixed)
        print(name,result[name]['profiles'])
    save(folder/'COMPLETE.json',result)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep private acquisition data under .local.')
    run(bind(args.declaration),folder)
