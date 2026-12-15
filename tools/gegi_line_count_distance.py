"""Position sets from isolated-photon rates or marks conditional on trigger.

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
POSITION='gegi_line_position_v1'
MARK='first_trigger_any_step_contact_1_through_8'


def fisher(a,n,b,m):
    """Sum the conditional hypergeometric probabilities no larger than observed."""
    total=a+b
    limit=math.comb(n,a)*math.comb(m,b)
    weights=(math.comb(n,i)*math.comb(m,total-i) for i in range(max(0,total-m),min(total,n)+1))
    return sum(w for w in weights if w<=limit)/math.comb(n+m,total)


def _outcomes(row,conditional):
    # Each missing response either fails to trigger, triggers without the
    # mark, or triggers with it. A mark always counts in its own denominator.
    for added in range(row['unknown']+1):
        triggers=row['triggered']+added
        if conditional:
            for marked in range(added+1):
                yield row['marked']+marked,triggers
        else:
            yield triggers,row['n']


def compare(exposure,references,confidence,*,conditional=False):
    """No test labels or transport metadata enter this function."""
    rows=[]
    for name,calibration in references.items():
        W.require(calibration.keys()==exposure.keys() and len(exposure)>0,'Match all spectral exposures.')
        results=[]
        for energy,obs in exposure.items():
            ref=calibration[energy]
            values=[fisher(a,n,b,m) for a,n in _outcomes(obs,conditional)
                    for b,m in _outcomes(ref,conditional)]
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
    if cfg.get('mark')==MARK and measured['events']:
        out['first_step_contacts']=measured['events'][0]['step_contact_ids']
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


def _split(original,batch,rows,marks=False):
    roster={p['id']:p['source_mm'] for p in original['grid']}
    calibration={key:{} for key in roster}
    evaluation={key:{} for key in roster}
    for case,block in zip(original['cases'],batch['blocks'],strict=True):
        sel=case['selection']
        site,=[key for key,pos in roster.items() if pos==sel['source_position_mm']]
        energy=str(sel['gamma_energy_keV'])
        pos={r['id']:r for r in rows if r['block']==case['id']}
        half=sel['primary_count']//2
        W.require(block['id']==case['id'] and block['primary_count']==2*half and energy not in calibration[site]
                  and len(pos)==block['groups'] and set(pos)=={e['event_id'] for e in read(block['records'])['positive']},
                  'Match the complete positive roster before assigning exact quiet zeros.')
        for offset,target in ((0,calibration),(half,evaluation)):
            group=[r for i,r in pos.items() if offset<=i<offset+half]
            values=[r['triggered'] for r in group]
            counts=dict(n=half,triggered=values.count(True),unknown=values.count(None))
            if marks:
                counts['marked']=sum(any(1<=contact<=8 for contact in r['first_step_contacts'])
                                     for r in group if r['triggered'])
            target[site][energy]=counts
    return roster,calibration,evaluation


def _evaluate(roster,calibration,evaluation,confidence,conditional=False):
    cases=[]
    for label,counts in evaluation.items():
        # The conditional test only uses trigger and mark counts and
        # unknown outcomes. Attach the benchmark label after inversion.
        result=compare(counts,calibration,confidence,conditional=conditional)
        support=result['possible_set']
        result.update(reference_id=label,counts=counts,covered=label in support,
            distance_set_mm=sorted({math.hypot(*roster[k]) for k in support}),
            unique_position_mm=roster[support[0]] if len(support)==1 and result['definite_set']==support else None)
        cases.append(result)
    return cases


def _extend(cfg,done,batch,original,confidence,folder,roster,calibration,evaluation):
    """Recover the previously unsaved contact mark on the original currents."""
    prior=read(cfg['reference'])
    old=read(prior['declaration'])
    before=read(prior['native'])
    old_batch=read(old['batch'])
    earlier=read(read(old_batch['declaration'])['original'])
    selections=[c['selection'] for exp in (original,earlier) for c in exp['cases']]
    W.require(prior['kind']==KIND and prior['confidence']==confidence
              and original['reference']==cfg['reference'] and cfg['mark']==MARK
              and batch['geometry']==old_batch['geometry']
              and done['native_response_identity']==before['native_response_identity']
              and len({sel['seed'] for sel in selections})==len(selections)
              and all(sel['source']==selections[0]['source'] for sel in selections),
              'Use independent blocks with the same geometry, readout and native model.')
    source=read(prior['readout'])
    path=folder/'reference-marks.json'
    if not path.exists():
        rows=_readout(dict(old,mark=MARK),read(old['native_plan']),before)
        W.require([{k:v for k,v in row.items() if k!='first_step_contacts'} for row in rows]==source['rows'],
                  'Original ADC hashes, flags, failures and decisions must match.')
        lines.save(path,dict(reference=cfg['reference'],mark=MARK,rows=rows,producer=bind(Path(__file__))))
    marks=W.read(path)
    W.require(marks['reference']==cfg['reference'] and marks['mark']==MARK,'Keep the original mark extraction.')
    other,cal,ev=_split(earlier,old_batch,marks['rows'],True)
    W.require(not roster.keys() & other.keys() and not set(map(tuple,roster.values())) & set(map(tuple,other.values())),
              'Each independent position needs a distinct name and coordinates.')
    roster.update(other)
    calibration.update(cal)
    evaluation.update(ev)
    return bind(path)


def run(declaration,completion,folder):
    cfg=read(declaration)
    done=read(completion)
    plan=read(cfg['native_plan'])
    batch=read(cfg['batch'])
    protocol=read(batch['declaration'])
    original=read(protocol['original'])
    confidence=protocol['confidence']
    spatial=cfg['kind']==POSITION+'_declaration'
    W.require((spatial or cfg['kind']==KIND+'_declaration') and 0.<confidence<1.
              and cfg['endpoint']=='at_least_one_coincident_trigger' and not (folder/'COMPLETE.json').exists(),
              'Keep the declared endpoint, exposures and result.')
    folder.mkdir(parents=True,exist_ok=True)
    adcfile=folder/'readout.json'
    if not adcfile.exists():
        rows=_readout(cfg,plan,done)
        lines.save(adcfile,dict(declaration=declaration,native=completion,rows=rows,producer=bind(Path(__file__))))
    saved=W.read(adcfile)
    W.require(saved['declaration']==declaration and saved['native']==completion,'Keep the original trigger decisions.')
    roster,calibration,evaluation=_split(original,batch,saved['rows'],spatial)
    if spatial:
        ref=_extend(cfg,done,batch,original,confidence,folder,roster,calibration,evaluation)
        stats={}
        analyses={}
        for key in ('known_exposure','conditional_on_trigger'):
            cases=_evaluate(roster,calibration,evaluation,confidence,key=='conditional_on_trigger')
            analyses[key]=cases
            stats[key]=dict(covered=sum(c['covered'] for c in cases),
                            unique=sum(c['unique_position_mm'] is not None for c in cases),
                            distances=sum(len(c['distance_set_mm'])==1 for c in cases))
        all_counts=[c for part in (calibration,evaluation) for counts in part.values() for c in counts.values()]
        totals={k:sum(c[k] for c in all_counts) for k in ('n','triggered','marked','unknown')}
        lines.save(folder/'COMPLETE.json',dict(kind=POSITION,declaration=declaration,native=completion,
            readout=bind(adcfile),reference_marks=ref,confidence=confidence,mark=MARK,
            calibration=calibration,positions_mm=roster,analyses=analyses,summary=stats,totals=totals,
            scope=cfg['scope'],status='isolated_finite_grid_only',producer=bind(Path(__file__)),
            dependencies=[bind(Path(m.__file__)) for m in (lines,pulse,pulse.D)]))
        print(totals,stats)
        return
    cases=_evaluate(roster,calibration,evaluation,confidence)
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
