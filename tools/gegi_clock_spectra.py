"""Continuous spectral templates under the original mixed parent-count stop."""
from __future__ import annotations

import argparse
from pathlib import Path

import gegi_continuous_spectra as spectra
import gegi_prompt_mixed_position as prompt

model=prompt.model
W,read,bind,save=model.W,model.read,model.bind,model.save
KIND='gegi_clock_spectra_v1'


def schedule(report,activity,base,cfg,folder,declaration):
    path=folder/'schedule.json'
    if not path.exists():
        # Use one paired set of isotope uniforms for both assignments.
        # The last birth stays at T_N. The other N-1 times are order statistics.
        source=report['identity']['source_config']
        W.require(source['stop']['mode']=='count'
                  and source['initial_state']['policy']=='new_parent_decays_empty_daughters_at_start'
                  and [r['id'] for r in source['sources']]==['cs137_point_decay_v1','co60_point_decay_v1'],
                  'Preserve the physical source order and initial state.')
        n=source['stop']['parent_count']
        last=report['live_time_ns']-report['identity']['readout_tail_ns']
        rng=model.np.random.Generator(model.np.random.PCG64([cfg['random_seed'],0]))
        times=model.np.append(model.np.sort(rng.uniform(0.,last,n-1)),last)
        labels=rng.random(n)
        u=rng.random(n)
        save(path,dict(declaration=declaration,times_ns=times.tolist(),labels=labels.tolist(),
             parent_uniforms=u.tolist(),rates_Bq=activity['activities_Bq'],numpy_version=model.np.__version__))
    data=W.read(path)
    W.require(data['declaration']==declaration and data['rates_Bq']==activity['activities_Bq']
              and len(data['times_ns'])==report['source']['initial_parents']
              and data['times_ns'][-1]==report['live_time_ns']-report['identity']['readout_tail_ns']
              and base['acquisition']==read(read(cfg['spectra'])['single'])['report'],
              'Use the original stopping time and empty initial inventory.')
    return bind(path),data


def simulate(data,rates,bank,unknown,cobalt,layout,noise,live):
    items=[]
    missing=[]
    zeros=late=cs_births=0
    for ordinal,(t,q,u) in enumerate(zip(data['times_ns'],data['labels'],data['parent_uniforms'],strict=True)):
        cs=q<rates[0]/sum(rates)
        cs_births+=cs
        library=bank if cs else cobalt
        parent=int(u*len(library))
        zeros+=not library[parent]
        for j,(delay,signal) in enumerate(library[parent]):
            onset=t+delay
            if onset>=live:
                late+=1
            elif signal is None:
                missing.append(dict(ordinal=ordinal,parent=parent,onset_ns=onset,reason=unknown[parent,j]))
            else:
                items.append((onset,ordinal,signal))
    stop=min([live]+[r['onset_ns'] for r in missing])
    cards=[]
    neighbors=model.dual._strip_neighbors(layout)
    def observe(event,context):
        if context['readout_rejection_reason'] is None:
            card=model.dual._trigger_card(event,neighbors,geometry=layout)
            keys=('trigger_time_ns','rise_end_ns','x_collecting_strips','y_collecting_strips',
                  'guard_contact_ids','x_sum_keV','y_sum_keV','energy_keV','flags','event_energy_flags')
            cards.append(dict(id=context['readout_trigger_id'],candidate=bool(model.selection.candidate_decision(card)[0]),
                              **{k:card[k] for k in keys}))
    adc=model.stream.StreamingReadout(noise_seed=noise,on_readout_context=observe)
    for t,_,signal in sorted(items,key=lambda r:r[:2]):
        if t>=stop:
            break
        adc.advance(t)
        adc.push(signal,t)
    stats=adc.advance(stop) if missing else adc.finalize(live)
    W.require(len(cards)==stats['accepted_trigger_count'],'Keep every accepted trigger.')
    return dict(cards=cards,missing=missing,summary=spectra.spectrum(cards),readout=stats,
                checkpoint=adc.checkpoint() if missing else None,cesium_parents=cs_births,
                zero_parents=zeros,late_groups=late,status=stats['status'])


def run(declaration,folder):
    cfg=read(declaration)
    for item in cfg['inputs']:
        model.bound(item)
    measured=read(cfg['spectra'])
    original=read(measured['single'])
    activity=read(cfg['activity'])
    base=read(read(read(activity['declaration'])['reference'])['declaration'])
    report=read(base['acquisition'])
    early=read(cfg['prompt'])
    done=read(early['native'])
    plan=read(done['plan'])
    batch=read(plan['library'])
    live=report['live_time_ns']
    W.require(cfg['kind']==KIND+'_declaration' and read(early['declaration'])['activity']==cfg['activity']
              and original['archive']==base['archive'] and original['report']==base['acquisition']
              and report['readout']['producer_sha256']==model.stream.PRODUCER_SHA256
              and batch['live_time_ns']==live and done['native_response_identity']==read(read(base['cobalt'])['native'])['native_response_identity']
              and not (folder/'COMPLETE.json').exists(),'Retain the detector, duration and single-view observation.')
    folder.mkdir(parents=True,exist_ok=True)
    clock,data=schedule(report,activity,base,cfg,folder,declaration)
    _,banks,layout,grid=model._banks(base)
    bank,unknown=prompt._bank(done,plan,batch,layout)
    producer=bind(Path(__file__))
    rows={}
    for assignment,rates in data['rates_Bq'].items():
        records={}
        for key,cobalt in banks.items():
            path=folder/(assignment+'-'+key+'.json')
            identity=dict(assignment=assignment,point=key,clock=clock,producer=producer)
            if not path.exists():
                value=simulate(data,rates,bank,unknown,cobalt,layout,cfg['noise_seed'],live)
                save(path,dict(**identity,recording=value))
            row=W.read(path)
            W.require(all(row[k]==v for k,v in identity.items()),'Resume the saved paired template.')
            rec=row['recording']
            score=None if rec['missing'] else spectra.difference(original['summary'],rec['summary'])
            records[key]=dict(record=bind(path),gap=score,summary=rec['summary'],status=rec['status'])
            print(assignment,key,rec['status'],len(rec['cards']),score,flush=True)
        gaps=[r['gap'] for r in records.values()]
        best=None if None in gaps else [k for k,r in records.items() if r['gap']==min(gaps)]
        rows[assignment]=dict(rates_Bq=rates,records=records,closest=best,
            distances_mm=None if best is None else sorted({spectra.math.hypot(*grid[k]) for k in best}))
    save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,producer=producer,clock=clock,
         spectra=cfg['spectra'],original=original['summary'],positions_mm=grid,assignments=rows,
         divisor=len(original['summary']['histogram']['counts'])+2,scope=cfg['scope'],status='paired_count_stop_spectra'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep trigger cards under .local.')
    run(bind(args.declaration),folder)
