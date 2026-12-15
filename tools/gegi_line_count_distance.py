"""Distance sets from isolated-photon trigger counts at known exposure.

Each reference energy has a disjoint calibration block. The test block
enters as counts alone. Invert an exact two-sided test of equal rates
per line and retain every possible completion of missing decisions.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import math
from pathlib import Path
import sqlite3

import numpy as np

import gegi_event_store as storage
import gegi_isolated_line_response as lines
import gegi_pulse_stream as pulse

W,read,bind=lines.W,lines.read,lines.bind
KIND='gegi_line_count_distance_v1'


def fisher(a,n,b,m):
    """Sum the conditional hypergeometric probabilities no larger than observed."""
    total=a+b
    limit=math.comb(n,a)*math.comb(m,b)
    weights=(math.comb(n,i)*math.comb(m,total-i) for i in range(max(0,total-m),min(total,n)+1))
    return sum(w for w in weights if w<=limit)/math.comb(n+m,total)


def compare(exposure,references,confidence):
    """No test labels or transport metadata enter this function."""
    rows=[]
    for name,calibration in references.items():
        W.require(calibration.keys()==exposure.keys() and len(exposure)>0,'Match all spectral exposures.')
        results=[]
        for energy,obs in exposure.items():
            ref=calibration[energy]
            values=[fisher(obs['triggered']+i,obs['n'],ref['triggered']+j,ref['n'])
                    for i in range(obs['unknown']+1) for j in range(ref['unknown']+1)]
            results.append(dict(line_keV=float(energy),p_bounds=[min(values),max(values)]))
        adjusted=[min(1.,len(results)*min(v['p_bounds'][i] for v in results)) for i in (0,1)]
        rows.append(dict(candidate=name,lines=results,adjusted_p_bounds=adjusted,
                         possible=adjusted[1]>1.-confidence,certain=adjusted[0]>1.-confidence))
    return dict(comparisons=rows,possible_set=[r['candidate'] for r in rows if r['possible']],
                definite_set=[r['candidate'] for r in rows if r['certain']])


def _adc(cfg,plan,row,store):
    block,i=row['source_parent_identity']
    out=dict(block=block,id=i,native_status=row['native_status'],triggered=None)
    if not row['native_qualified']:
        return out
    event,signals=store.read(row['event_id'],row['group_id'],with_signals=True)
    group=event['input_group']
    W.require(group['source_parent_identity']==[block,i] and event['input_event_sha256']==row['input_sha256']
              and signals is not None and pulse.D.terminal_contacts_complete(event),
              'Use the actual original group and all signed terminal currents.')
    current=pulse.prepare_native(signals,plan['native_channels'],terminal_complete=True)
    time,codes=pulse.acquire([(current,group['group_origin_time_ns'],1.)],
                              phase_ns=cfg['phase_ns'],noise_seed=cfg['noise_seed'])
    measured=pulse.reconstruct(time,codes,trigger_profile=cfg['trigger_profile'])
    return dict(out,triggered=bool(measured['events']),triggers=len(measured['events']),
                flags=measured['flags'],adc_sha256=storage.sha(np.asarray(codes,dtype='<i2').tobytes()),
                samples=len(time))


def _readout(cfg,plan,done):
    file=lines.bound(done['plan']).parent/'native.sqlite'
    W.require(W.sha(file)==done['artifacts']['native.sqlite'] and done['plan']==cfg['native_plan']
              and done['native_response_identity']==plan['native_response_identity']
              and cfg['noise_seed'] is None and cfg['trigger_profile']=='standard' and cfg['phase_ns']==0.
              and plan['library']==cfg['batch'] and plan['isolated_line_batch'],
              'Use the declared zero-noise, isolated-photon ADC model.')
    with closing(sqlite3.connect(file.as_uri()+'?mode=ro',uri=True)) as db:
        store=object.__new__(storage.Store)
        store.path,store.db=file,db
        rows=[_adc(cfg,plan,r,store) for r in done['records']]
    W.require(len(rows)==len(plan['groups']) and
              [g['source_parent_identity'] for g in plan['groups']]==[[r['block'],r['id']] for r in rows],
              'Every nonzero event including failures must have a decision.')
    return rows


def run(declaration,completion,folder):
    cfg=read(declaration)
    done=read(completion)
    plan=read(cfg['native_plan'])
    batch=read(cfg['batch'])
    protocol=read(batch['declaration'])
    original=read(protocol['original'])
    confidence=protocol['confidence']
    W.require(cfg['kind']==KIND+'_declaration' and 0.<confidence<1.
              and cfg['endpoint']=='at_least_one_coincident_trigger' and not (folder/'COMPLETE.json').exists(),
              'Keep the declared endpoint, exposures and result.')
    folder.mkdir(parents=True,exist_ok=True)
    adcfile=folder/'readout.json'
    if not adcfile.exists():
        rows=_readout(cfg,plan,done)
        lines.save(adcfile,dict(declaration=declaration,native=completion,rows=rows,producer=bind(Path(__file__))))
    saved=W.read(adcfile)
    W.require(saved['declaration']==declaration and saved['native']==completion,'Keep the original trigger decisions.')
    roster={p['id']:p['source_mm'] for p in original['grid']}
    calibration={key:{} for key in roster}
    evaluation={key:{} for key in roster}
    for case,block in zip(original['cases'],batch['blocks'],strict=True):
        sel=case['selection']
        site,=[key for key,pos in roster.items() if pos==sel['source_position_mm']]
        energy=str(sel['gamma_energy_keV'])
        pos={r['id']:r['triggered'] for r in saved['rows'] if r['block']==case['id']}
        half=sel['primary_count']//2
        W.require(block['id']==case['id'] and block['primary_count']==2*half and energy not in calibration[site]
                  and len(pos)==block['groups'] and set(pos)=={e['event_id'] for e in read(block['records'])['positive']},
                  'Match the complete positive roster before assigning exact quiet zeros.')
        for offset,target in ((0,calibration),(half,evaluation)):
            values=[pos.get(i,False) for i in range(offset,offset+half)]
            target[site][energy]=dict(n=half,triggered=values.count(True),unknown=values.count(None))
    cases=[]
    for label,counts in evaluation.items():
        result=compare(counts,calibration,confidence)
        support=result['possible_set']
        result.update(reference_id=label,counts=counts,covered=label in support,
            distance_set_mm=sorted({math.hypot(*roster[k]) for k in support}),
            unique_position_mm=roster[support[0]] if len(support)==1 and result['definite_set']==support else None)
        cases.append(result)
    summary=dict(primaries=plan['initial_parent_count'],positive=len(saved['rows']),
                 triggered=sum(r['triggered'] is True for r in saved['rows']),
                 unknown=sum(r['triggered'] is None for r in saved['rows']),cases=len(cases),
                 unique=sum(c['unique_position_mm'] is not None for c in cases),covered=sum(c['covered'] for c in cases))
    lines.save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,native=completion,readout=bind(adcfile),
        confidence=confidence,calibration=calibration,positions_mm=roster,cases=cases,summary=summary,
        scope=cfg['scope'],status='isolated_known_exposure_only',producer=bind(Path(__file__)),
        dependencies=[bind(Path(m.__file__)) for m in (lines,pulse,pulse.D)]))
    print(summary,[(c['reference_id'],c['distance_set_mm']) for c in cases])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--native',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    target=args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local'),'Keep the response in the scientific workspace.')
    run(bind(args.declaration),bind(args.native),target)
