"""Evaluate independent mixed-source recordings against frozen count pairs."""
from __future__ import annotations

import argparse
from contextlib import closing
import math
from pathlib import Path
import sqlite3

import gegi_independent_mixed_cases as cases
import gegi_mixed_position_readout as model

W,bind,read,save=cases.W,cases.bind,cases.read,cases.save


def native_batch(batch):
    cfg,_,report,templates=cases.inputs(batch['declaration'])
    live=report['live_time_ns']
    n=report['source']['initial_parents']
    layout=templates[0]
    geometry=layout['provenance']['transport_inputs']['geometry.gdml']['sha256']
    parents=[]
    census={}
    W.require(len(batch['blocks'])==2*len(cfg['cases']),'Keep both isotopes for each case.')
    for i,case in enumerate(cfg['cases']):
        times,cesium,_=model._clock(report,case['clock_seed'],0)
        for j,template in enumerate(templates):
            block=read(batch['blocks'][2*i+j])
            src=read(block['source'])
            order=[k for k,v in enumerate(cesium) if bool(v)==(j==0)]
            key=block['block']
            W.require(block['declaration']==batch['declaration'] and block['case_id']==case['case_id']
                      and block['ordinals']==order and src['initial_parent_count']==len(order)
                      and key==src['library_id'] and key not in census and src['source_id']==template['source_id']
                      and src['transport_inputs']['geometry.gdml']['sha256']==geometry
                      and read(src['transport_inputs']['prepared.json'])['model_contract']==layout['model_contract'],
                      'Match the isotope, detector, physical exposure and clock.')
            total=inside=0
            last=-1
            for r in block['events']:
                e=r['event']
                local=e['event_id']
                ordinal=r['ordinal']
                birth=float(times[ordinal])
                W.require(last<local<len(order) and order[local]==ordinal and e['steps']
                          and e['initial_primary_id']==local and e['source_id']==src['source_id'],
                          'Do not reorder or resample a held-out parent.')
                last=local
                e['transport_event_id']=local
                e['event_id']=n*i+ordinal
                steps={s['raw_row_index']:s for s in e['steps']}
                groups=[dict(original_group_id=g['group_id'],onset_from_parent_ns=g['origin_time_ns'],
                             expected_transport_steps=[steps[k] for k in g['row_indices']]) for g in e['pulse_groups']]
                total+=len(groups)
                active=sum(birth+g['onset_from_parent_ns']<live for g in groups)
                inside+=active
                if active:
                    parents.append(dict(parent_id=ordinal,source_parent_identity=[key,local],source_id=e['source_id'],
                        parent_origin_absolute_ns=birth,transport_event=e,native_groups=groups,
                        deposition_status='nonzero_deposit'))
            census[key]=dict(case_id=case['case_id'],parents=len(order),positive=len(block['events']),
                             zeros=len(order)-len(block['events']),in_window=inside,after_window=total-inside)
    parents.sort(key=lambda r:r['transport_event']['event_id'])
    return dict(initial_parent_count=n*len(cfg['cases']),parents=parents,census=census,live_time_ns=live),layout


def _record(case,items,store,layout,live):
    unknown=[r['source_parent_identity']+[r['group_id']] for r in items if not r['native_qualified']]
    if unknown:
        return dict(status='unavailable_native_history',unknown=unknown)
    signals=[]
    for r in items:
        event,native=store.read(r['event_id'],r['group_id'],with_signals=True)
        group=event['input_group']
        W.require(event['input_event_sha256']==r['input_sha256'] and group['source_parent_identity']==r['source_parent_identity']
                  and model.pulse.D.terminal_contacts_complete(event),'Keep all original terminal signals.')
        onset=group['transport_parent_origin_absolute_ns']+group['group_origin_time_ns']
        signals.append((onset,model.pulse.prepare_native(native,layout,terminal_complete=True)))
    counts=[0,0]
    neighbors=model.dual._strip_neighbors(layout)
    def observe(event,context):
        if context['readout_rejection_reason'] is None:
            card=model.dual._trigger_card(event,neighbors,geometry=layout)
            counts[0 if model._marked(card) else 1]+=1
    adc=model.stream.StreamingReadout(noise_seed=case['noise_seed'],on_readout_context=observe)
    for onset,signal in sorted(signals,key=lambda s:s[0]):
        adc.advance(onset)
        adc.push(signal,onset)
    stats=adc.finalize(live)
    W.require(sum(counts)==stats['accepted_trigger_count'],'Keep all measured trigger cards.')
    return dict(status='available',counts=counts,readout=stats)


def _score(observation,pairs):
    ranks={k:model._rank(observation,calibration) for k,calibration in pairs.items()}
    return dict(ranks=ranks,retained=[k for k,r in ranks.items() if r['upper_rank']>1])


def run(declaration,completion,folder):
    cfg,ref,report,_=cases.inputs(declaration)
    done=read(completion)
    plan=read(done['plan'])
    dbfile=model.bound(done['plan']).parent/'native.sqlite'
    W.require(plan['independent_mixed_cases'] and read(plan['library'])['declaration']==declaration
              and plan['live_time_ns']==report['live_time_ns'] and W.sha(dbfile)==done['artifacts']['native.sqlite']
              and not (folder/'COMPLETE.json').exists(),'Preserve the original holdout clock and response.')
    pairs={k:[read(x)['value']['counts'] for x in refs] for k,refs in ref['cases'].items()}
    W.require(all(len(v)==19 for v in pairs.values()),'Use all original reference count pairs.')
    grid=ref['positions_mm']
    folder.mkdir(parents=True,exist_ok=True)
    rows=[]
    with closing(sqlite3.connect(dbfile.as_uri()+'?mode=ro',uri=True)) as db:
        store=object.__new__(model.storage.Store)
        store.path,store.db=dbfile,db
        for i,case in enumerate(cfg['cases']):
            name=case['case_id']
            records=[r for r in done['records'] if plan['census'][r['source_parent_identity'][0]]['case_id']==name]
            W.require(len(records)==sum(c['in_window'] for c in plan['census'].values() if c['case_id']==name),
                      'Every in-window group needs an outcome.')
            path=folder/f'recording-{i}.json'
            if not path.exists():
                recording=_record(case,records,store,plan['native_channels'],plan['live_time_ns'])
                save(path,dict(declaration=declaration,native=completion,case_id=name,recording=recording,
                               producer=bind(Path(__file__))))
            saved=W.read(path)
            W.require(saved['case_id']==name and saved['declaration']==declaration and saved['native']==completion,
                      'Preserve the original physical observation.')
            observed=saved['recording']
            result=dict(case_id=name,recording=bind(path),status=observed['status'])
            if observed['status']=='available':
                result.update(_score(observed['counts'],pairs))
                radii=sorted({math.hypot(*grid[k]) for k in result['retained']})
                truth=case['configured_position']
                result.update(covered=truth in result['retained'],distance_set_mm=radii,
                              distance_covered=math.hypot(*grid[truth]) in radii,
                              unique=len(result['retained'])==1)
            result['configured_position']=case['configured_position']
            rows.append(result)
    summary=dict(cases=len(rows),unavailable=sum(r['status']!='available' for r in rows),
                 covered=sum(r.get('covered',False) for r in rows),
                 distance_covered=sum(r.get('distance_covered',False) for r in rows),
                 correct_unique=sum(r.get('unique',False) and r['covered'] for r in rows),
                 wrong_unique=sum(r.get('unique',False) and not r['covered'] for r in rows))
    save(folder/'COMPLETE.json',dict(kind=cases.KIND,declaration=declaration,native=completion,rows=rows,
         summary=summary,scope=cfg['scope'],producer=bind(Path(__file__))))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--native',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep independent cases in the scientific workspace.')
    run(bind(args.declaration),bind(args.native),folder)
