"""Build exclusive first-trigger response columns for isolated parent decays."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import sqlite3

import numpy as np
from scipy.special import betaincinv

import gegi_event_energy as energy
import gegi_initial_inventory_location as inventory
import gegi_line_count_distance as counts

W,read,bind,save=inventory.W,inventory.read,inventory.bind,inventory.save
bound=counts.lines.bound
pulse=counts.pulse
KIND='gegi_single_parent_matrix_v1'
CATEGORIES=('guard','missing','below','line','above')
INDICATORS=('trigger',*CATEGORIES)


def first_mark(template,plan,record,store,old,window):
    """Only the digest and first contacts survived the original isolated reduction."""
    event,signals=store.read(record['event_id'],record['group_id'],with_signals=True)
    group=event['input_group']
    W.require(record['native_qualified'] and signals is not None and pulse.D.terminal_contacts_complete(event)
              and group['source_parent_identity']==[old['block'],old['id']]
              and event['input_event_sha256']==record['input_sha256'],'Keep the exact signed charge group.')
    current=pulse.prepare_native(signals,plan['native_channels'],terminal_complete=True)
    time,codes=pulse.acquire([(current,group['group_origin_time_ns'],1.)],
                             phase_ns=template['phase_ns'],noise_seed=None)
    digest=counts.storage.sha(np.asarray(codes,dtype='<i2').tobytes())
    W.require(digest==old['adc_sha256'] and len(time)==old['samples'],'Original ADC identity changed.')
    data=pulse.reconstruct(time,codes,trigger_profile=template['trigger_profile'])
    first=data['events'][0]
    W.require(len(data['events'])==old['triggers'] and data['flags']==old['flags']
              and first['step_contact_ids']==old['first_step_contacts'],'Keep the original measured trigger.')
    info=energy.estimate_event_energy(first)
    value=info['energy_keV']
    if info['guard_contact_ids'] or 'guard_collection' in info['flags']:
        category='guard'
    elif value is None:
        category='missing'
    else:
        category='below' if value<window[0] else 'line' if value<window[1] else 'above'
    mask=sum(1<<(i-1) for i in first['step_contact_ids'])
    return dict(key=f'{category}/{mask:09x}',energy_keV=value,energy_flags=info['flags'],
                trigger_ns=first['trigger_time_ns'],adc_sha256=digest)


def restore(cfg,declaration,template,role,window,folder):
    old=read(cfg['readouts'][role])
    refs=cfg['completions'][role]
    W.require(old['native']==refs[-1],'Match the saved isolated readout and current store.')
    roster={(row['block'],row['id']):row for row in old['rows']}
    W.require(len(roster)==len(old['rows']),'Keep original parent identities distinct.')
    seen=set()
    parts=[]
    for i,item in enumerate(refs):
        output=folder/f'{role}-{i}.json'
        completion=read(item)
        plan=read(completion['plan'])
        by_id=defaultdict(list)
        for row in completion['records']:
            by_id[tuple(row['source_parent_identity'])].append(row)
        W.require(set(by_id)<=roster.keys() and not seen.intersection(by_id),
                  'Every current must map to one original parent.')
        seen.update(by_id)
        if not output.exists():
            file=bound(completion['plan']).parent/'native.sqlite'
            W.require(W.sha(file)==completion['artifacts']['native.sqlite']
                      and plan['native_response_identity']==completion['native_response_identity'],
                      'Use the original complete signed electrode responses.')
            rows=[]
            with closing(sqlite3.connect(file.as_uri()+'?mode=ro',uri=True)) as db:
                store=object.__new__(counts.storage.Store)
                store.db,store.path=db,file
                for key,group in by_id.items():
                    before=roster[key]
                    if before['triggered'] is not True:
                        continue
                    W.require(len(group)==1,'The isolated readout requires one original current group.')
                    mark=first_mark(template,plan,group[0],store,before,window)
                    rows.append(dict(block=key[0],id=key[1],**mark))
            save(output,dict(declaration=declaration,native=item,readout=cfg['readouts'][role],
                             extractor=bind(Path(__file__)),rows=rows))
        part=W.read(output)
        W.require(part['declaration']==declaration and part['native']==item and part['readout']==cfg['readouts'][role],
                  'Resume the declared response without replacing a measured mark.')
        for row in part['rows']:
            key=row['block'],row['id']
            parent=roster[key]
            W.require(parent['triggered'] is True and row['adc_sha256']==parent['adc_sha256']
                      and 'mark' not in parent,'Bind each recovered mark to its original codes.')
            parent['mark']=row['key']
        parts.append(bind(output))
        print(role,i,len(part['rows']),flush=True)
    W.require(seen==roster.keys() and all(('mark' in r)==bool(r['triggered']) for r in roster.values()),
              'Account for every original trigger and failure.')
    result=defaultdict(dict)
    for (key,j),row in roster.items():
        result[key][j]=row
    return result,parts


def column(rows,n,start=0):
    subset={i:r for i,r in rows.items() if start<=i<start+n}
    marks=Counter(r['mark'] for r in subset.values() if r['triggered'])
    unknown=[i for i,r in subset.items() if r['triggered'] is None]
    quiet=[i for i,r in subset.items() if r['triggered'] is False]
    zeros=n-len(subset)
    W.require(zeros>=0 and zeros+len(quiet)+len(unknown)+sum(marks.values())==n,
              'Preserve the all-parent denominator.')
    return dict(n=n,zero=zeros,quiet_ids=quiet,unknown_ids=unknown,marks=dict(marks),start=start)


def pool(columns):
    marks=Counter()
    for c in columns:
        marks.update(c['marks'])
    unknown=sum(len(c['unknown_ids']) for c in columns)
    quiet=sum(c['zero']+len(c['quiet_ids']) for c in columns)
    n=sum(c['n'] for c in columns)
    W.require(n==quiet+unknown+sum(marks.values()),'Close the parent outcome ledger.')
    return dict(n=n,quiet=quiet,unknown=unknown,marks=dict(marks))


def indicators(marks):
    result=Counter()
    for label,n in marks.items():
        result[label.split('/')[0]]+=n
    W.require(set(result)<=set(CATEGORIES),'Use the fixed exclusive outcome partition.')
    return {k:sum(marks.values()) if k=='trigger' else result[k] for k in INDICATORS}


def limits(column,tail):
    """Bonferroni-adjusted exact binomial intervals, including all unknown assignments."""
    n=column['n']
    unknown=column['unknown']
    def interval(k):
        hi=k+unknown
        return [float(betaincinv(k,n-k+1,tail)) if k else 0.,
                float(betaincinv(hi+1,n-hi,1-tail)) if hi<n else 1.]
    return {name:interval(k) for name,k in indicators(column['marks']).items()}


def design_rank(columns):
    """Rank of known trigger efficiencies. Natural denominators differ across poses."""
    basis={}
    for rows in zip(*columns,strict=True):
        for mark in sorted(set().union(*(row['marks'] for row in rows))):
            values=[Fraction(row['marks'].get(mark,0),row['n']) for row in rows]
            for j in range(len(values)):
                factor=values[j]
                if not factor:
                    continue
                if j not in basis:
                    basis[j]=[x/factor for x in values]
                    break
                values=[x-factor*y for x,y in zip(values,basis[j])]
            if len(basis)==len(columns):
                return len(basis)
    return len(basis)

def case_result(case,co,ba,observations,fixed,tail):
    ids=case['views']
    others=case['donors']
    W.require(all(v not in ids for group in others for v in group),'Keep background calibration disjoint.')
    background=[pool([ba[key] for key in group]) for group in others]
    mixed=[pool([observations[key],ba[key]]) for key in ids]
    for x,prior in zip(background+mixed,case['calibration']+case['observation'],strict=True):
        W.require(x['unknown']==prior['unknown'] and sum(x['marks'].values())==prior['marked']+prior['unmarked']
                  and x['n']==prior.get('n',x['n']),'Match the old total and original unresolved parents.')
    # Neither the number of emitted parents nor any component tags enter the fit data.
    observed=[dict(marks=x['marks'],unknown=x['unknown']) for x in mixed]
    blocks={k:[co[v] for v in keys] for k,keys in fixed['roster'].items()}
    ranks={k:design_rank([v,background]) for k,v in blocks.items()}
    pairs=[dict(points=[k,j],rank=design_rank([blocks[k],blocks[j],background]))
           for k,j in combinations(blocks,2)]
    return dict(case_id=case['case_id'],views=ids,donors=others,background=background,observation=observed,
                limits=[limits(v,tail) for v in background],rate_ranks=ranks,pair_ranks=pairs)


def run(declaration,folder):
    cfg=read(declaration)
    previous=read(cfg['inventory_location'])
    original=read(previous['declaration'])
    fixed=read(cfg['fixed'])
    template=read(fixed['declaration'])
    isolated=read(cfg['isolated'])
    inventory_result=read(previous['inventory'])
    schedule=read(inventory_result['schedule'])
    daughter=read(inventory_result['native'])
    line,=read(cfg['cesium'])['source_contract']['diagnostic_lines']
    for ref in cfg['inputs']:
        bound(ref)
    W.require(cfg['kind']==KIND+'_declaration' and original['fixed']==cfg['fixed']==isolated['fixed']
              and original['isolated']==cfg['isolated'] and previous['readout']==cfg['readouts']['barium']
              and template['cobalt']==cfg['cobalt'] and cfg['confidence']==previous['confidence']
              and template['noise_seed'] is None and template['phase_ns']==0 and template['trigger_profile']=='standard'
              and not (folder/'COMPLETE.json').exists(),'Use the original isolated design and readout.')
    folder.mkdir(parents=True,exist_ok=True)
    raw,parts={},{}
    for role in cfg['readouts']:
        raw[role],parts[role]=restore(cfg,declaration,template,role,line['window_keV'],folder)
    refs={**raw['cobalt'],**raw['offset']}
    W.require(len(refs)==len(raw['cobalt'])+len(raw['offset']) and set(refs)==fixed['calibration'].keys(),
              'Use all distinct calibration positions.')
    co,reserved={},{}
    for key,old in fixed['calibration'].items():
        n=old['n']
        second=fixed['evaluation'][key]
        W.require(all(0<=i<n+second['n'] for i in refs[key]),'Require original cobalt parent IDs.')
        for target,start,c in ((co,0,old),(reserved,n,second)):
            rawcol=column(refs[key],c['n'],start)
            block=pool([rawcol])
            W.require(c['triggered']==sum(block['marks'].values()) and c['unknown']==block['unknown']
                      and c['positive']+rawcol['zero']==c['n'],'Keep the original cobalt split.')
            target[key]=dict(block,ledger=rawcol)
    ba={schedule['views'][k]['view']:column(raw['barium'][k],v['deaths']) for k,v in daughter['census'].items()}
    obs={k:column(raw['observed'][k],v['n']) for k,v in isolated['census'].items()}
    W.require(ba.keys()==obs.keys() and len(ba)==len(schedule['views'])
              and all(v['after_window']==0 for v in daughter['census'].values()),
              'Retain every original exposure, including empty observations.')
    tail=(1-cfg['confidence'])/(2*(len(co)+len(fixed['poses']))*len(INDICATORS))
    cases=[case_result(case,co,ba,obs,fixed,tail) for case in previous['cases']]
    print([(c['case_id'],list(c['rate_ranks'].values()),[p['rank'] for p in c['pair_ranks']]) for c in cases])
    summary={k:dict(n=v['n'],quiet=v['quiet'],unknown=v['unknown'],**indicators(v['marks'])) for k,v in co.items()}
    save(folder/'COMPLETE.json',dict(kind=KIND,status='isolated_response_columns',declaration=declaration,
        producer=bind(Path(__file__)),inventory_location=cfg['inventory_location'],parts=parts,
        calibration=co,reserved=reserved,observed_ledger=obs,daughter_ledger=ba,cases=cases,summary=summary,
        limits={k:limits(v,tail) for k,v in co.items()},tail=tail,confidence=cfg['confidence'],line=line,
        exposure_seconds=previous['exposure_seconds'],poses=fixed['poses'],rotation=fixed['rotation_about_y_degrees'],
        roster=fixed['roster'],positions_mm=fixed['positions_mm'],local_positions_mm=fixed['local_positions_mm'],
        background_mm=inventory_result['cesium_world_mm'],scope=cfg['scope']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    root=args.output.resolve()
    W.require(root.is_relative_to(W.ROOT/'.local'),'Keep the parent matrix under .local.')
    run(bind(args.declaration),root)
