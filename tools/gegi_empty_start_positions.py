"""Evaluate alternative complete parent libraries on common numerical marks.

The position-dependent histories are independent of the observation. The
integer mark in each empirical library is a quadrature coordinate. Equal
cardinality and uniform mark probabilities allow the original Palm law on
these coordinates to be used without identifying physical parents across
positions. No recorded hit or waveform is translated.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

import gegi_population_empty_start as start

W=start.W
shared=start.shared
population=start.palm.population
joint=start.joint
KIND='gegi_empty_start_positions_v1'


def _support(reader,last_time):
    support={}
    for sid,source in reader.sources.items():
        groups=[g['onset_from_parent_ns'] for p in source['measure']['parents'] for g in p['native_groups']]
        birth=source['specification']['parent_birth_interval_ns'][0]
        first=None if not groups else birth+min(groups)
        support[sid]=dict(groups=len(groups),first_possible_ns=first,
                          can_reach_window=bool(first is not None and first<=last_time))
    return support


def _mean(reader,roster,times,guided=None,marks=None,conditional=None):
    mean=np.zeros((34,len(times)))
    ledger=[]
    counts=dict(drawn_initial_parents=len(roster['parents']),zero_deposit_parents=0,
                nonzero_deposit_parents=0,all_groups_after_window=0)
    unknown=False
    for i,old in enumerate(roster['parents']):
        sid=old['source_id']
        mark=old['library_parent_id']
        origin=old['parent_birth_absolute_ns']
        if guided is not None and sid==guided.moving:
            key=marks[i]
            if conditional is not None and i in conditional.active:
                key=conditional.choose(i,old,key,mean)
            if key is None:
                counts['zero_deposit_parents']+=1
                continue
            counts['nonzero_deposit_parents']+=1
            if all(origin+delay>times[-1] for delay,_ in guided.atoms[key]['groups']):
                counts['all_groups_after_window']+=1
                continue
            known=guided.add(key,times,origin,mean)
            unknown |= not known
            ledger.append(dict(population_index=i,family=sid,original_mark=mark,library_parent_id=key,
                               source_parent_identity=[guided.id,key],origin_ns=origin,known=known))
            continue
        parent=reader.sources[sid]['measure']['parents'][mark]
        W.require(old['population_parent_id']==i and old['library_parent_mass']==parent['prior_mass']
                  and old['log_library_parent_mass']==parent['log_prior_mass']
                  and parent['association_status']=='complete_transport_parent_association',
                  'Keep each sampled ordinal on the complete normalized mark space.')
        if parent['deposition_status']=='zero_deposit':
            counts['zero_deposit_parents']+=1
            continue
        counts['nonzero_deposit_parents']+=1
        groups=parent['native_groups']
        if groups and all(origin+g['onset_from_parent_ns']>times[-1] for g in groups):
            counts['all_groups_after_window']+=1
            continue
        _,signal=reader.readers[sid].sample(parent,times,trigger_time_ns=0.,parent_onset_absolute_ns=origin)
        if signal is None:
            unknown=True
        else:
            mean+=signal
        ledger.append(dict(population_index=i,family=sid,library_parent_id=mark,
                           source_parent_identity=parent['source_parent_identity'],origin_ns=origin))
    return (None if unknown else mean),counts,ledger


def _compatible(base,reader,moving,point):
    W.require(reader.geometry==base['shared_geometry'] and len(base['sources'])==len(reader.public_sources),
              'Positions need the same detector, geometry, materials and physics.')
    for a,b in zip(base['sources'],reader.public_sources,strict=True):
        if a['id']!=moving:
            W.require(a==b,'The other population families must stay fixed.')
            continue
        W.require(a['source_contract']['id']==b['source_contract']['id'] and b['source_position_global_mm']==point
                  and all(a[k]==b[k] for k in ('id','initial_parent_count','parent_birth_definition',
                      'activity_Bq','parent_birth_interval_ns','initial_state','temporal_contract')),
                  'The moving isotope retains its complete mark count, activity and clocks.')


def run(binding,output,finalization=None):
    read=lambda ref:shared.read(W.ROOT,ref)
    cfg=read(binding)
    ref=read(cfg['reference'])
    base=read(ref['declaration'])
    old=read(base['projected_result'])
    original=read(old['plan'])
    grid=read(cfg['grid'])
    ids=ref['selected_original_trigger_ids']
    W.require(cfg['kind']==KIND+'_declaration' and ref['kind']==start.KIND and base['initial_daughter_count']==0
              and original['selected_original_trigger_ids']==ids==grid['selected_original_trigger_ids']
              and ref['archive']==original['archive'] and not (output/'COMPLETE.json').exists(),
              'Use the same observed group and an explicit empty initial inventory.')
    for name,digest in original['observed_cell_admission']['source_sha256'].items():
        W.require(W.sha(W.ROOT/name)==digest,'Retain the exact selector and ADC mapping.')
    obs=joint.load_observations(W.ROOT,original['archive'],ids,electronic_initial_state=original['electronic_initial_state'])
    W.require(obs['identity']==read(original['observation']),'Keep the original ADC and all absolute sample times.')
    times=obs['absolute_sample_times_ns']
    parent=read(ref['rows'][0]['new_parent_roster'])
    moving=cfg['moving_family']
    W.require(moving in [s['id'] for s in parent['sources']],'Name a single original source family.')
    meta=next(read(s['library']) for s in parent['sources'] if s['id']==moving)
    # Use the original native reference, including the channel order.
    native=read(old['rows'][0]['response'])['identity']['new_parent_response']
    W.require(meta['native_response_identity']==native['native_response_identity'],'Require the same drift and readout identity.')
    plan=output/'plan.json'
    producers=[__file__,start.__file__,population.__file__]
    batch=cfg.get('guided_native')
    if batch:
        import gegi_guided_cobalt_positions as guidance
        producers.extend([guidance.__file__,guidance.pulse.__file__])
    spec_marks=cfg.get('conditional_marks')
    if spec_marks:
        import gegi_conditional_cobalt_marks as conditional
        previous_study,windows=conditional.setup(cfg,original,obs)
        producers.extend([conditional.__file__,joint.kernel.__file__])
    response_spec=cfg.get('response_selection')
    if response_spec:
        import gegi_position_response_selection as selection_update
        marked,selectors=selection_update.setup(cfg,base,original,obs,native)
        producers.extend([selection_update.__file__,start.noise.__file__])
    if finalization is None:
        shared.save(plan,dict(kind=KIND+'_plan',declaration=binding,source_sha256={
            Path(f).name:W.sha(f) for f in producers}))
    else:
        completed=read(finalization)
        W.require(completed['plan']==shared.binding(W.ROOT,plan) and W.read(plan)['declaration']==binding
                  and completed['rows']==[shared.binding(W.ROOT,p) for p in sorted(output.glob('*/*/row.json'))],
                  'Finalize the same completed population rows and original plan.')
    receipt=shared.binding(W.ROOT,plan)
    alternatives=[]
    for entry,point in zip(cfg['positions'],grid['source_points'],strict=True):
        W.require(entry['id']==point['id'],'Retain the complete ordered source roster.')
        with population.PopulationResponseReader(W.ROOT,entry['model'],native['native_response_identity'],native['channels']) as reader:
            _compatible(parent,reader,moving,point['source_mm'])
            support=_support(reader,times[-1])
            guided=None
            if batch:
                guided=guidance.GuidedBank(batch,entry,reader.sources[moving],moving,native,times[-1])
                support[moving]=guided.support
            if spec_marks:
                baseline=next(a for a in previous_study['alternatives'] if a['source']==point)
                W.require(baseline['support']==support,'Preserve the full response and failure census.')
            if response_spec:
                source_result=next(a for a in marked['alternatives'] if a['source']==point)
                W.require(source_result['support']==support and
                          all(not v['can_reach_window'] for k,v in support.items() if k!=moving),
                          'The guided pulse ledger must cover every possible in-window family.')
            rows=[]
            for i,(record,spec,previous) in enumerate(zip(ref['rows'],original['rows'],old['rows'],strict=True)):
                W.require(record['id']==spec['id']==previous['id'] and record['original_selection']==previous['new_selection'],
                          'Retain the marginal Palm weight at its own original population and ADC draws.')
                folder=output/point['id']/str(i)
                file=folder/'row.json'
                if response_spec and not file.exists():
                    W.require(finalization is None,'Summary finalization cannot create missing populations.')
                    row=selection_update.update(source_result['rows'][i],previous,obs,guided,selectors,response_spec,folder,receipt)
                    shared.save(file,row)
                if not file.exists():
                    W.require(finalization is None,'Summary finalization cannot create missing populations.')
                    roster=read(record['new_parent_roster'])
                    W.require(roster['sources']==parent['sources'] and roster['population_model']==base['parent_model'],
                              'Match all complete empirical marks at the original activities.')
                    guide=conditional.MarkGuide(spec_marks,guided,obs,windows) if spec_marks else None
                    marks,aux=guided.marks(roster,conditional=guide) if guided else (None,None)
                    if guide:
                        prior=baseline['rows'][i]
                        origins=[p['parent_birth_absolute_ns'] for p in roster['parents']]
                        W.require(prior['original_roster']==record['new_parent_roster'] and prior['id']==record['id']
                                  and prior['mark_mapping']==aux and origins==sorted(origins)
                                  and all(p['population_parent_id']==j for j,p in enumerate(roster['parents'])),
                                  'Keep the original population and time order before conditional marking.')
                        if not guide.active:
                            row=dict(prior,plan=receipt,mark_mapping=guide.finish(aux),reused_adc=spec_marks['reference'])
                            shared.save(file,row)
                            rows.append(row)
                            continue
                    signal,counts,ledger=_mean(reader,roster,times,guided,marks,guide)
                    if guide:
                        aux=guide.finish(aux)
                    row=dict(plan=receipt,source_id=point['id'],id=record['id'],counts=counts,in_window=ledger,
                             original_roster=record['new_parent_roster'],log_importance_weight=record['log_importance_weight'])
                    if aux:
                        row.update(mark_mapping=aux,guided_native=batch)
                        row['log_importance_weight']+=aux['log_mark_correction']
                    if signal is None:
                        row.update(status='unknown_population')
                    elif guide and prior.get('mean_sha256')==joint.known._array_sha(signal):
                        row.update({k:prior[k] for k in ('status','mean_sha256','draws','log_numerator','log_selection',
                                   'log_unknown_selection_upper','initial_deaths_marginalized')},reused_adc=spec_marks['reference'])
                    else:
                        with np.load(shared.bound(W.ROOT,previous['mean']),allow_pickle=False) as packet:
                            donor=packet['mean_V']
                        selection=read(previous['new_selection'])
                        row.update(status='known',mean_sha256=joint.known._array_sha(signal),
                                   initial_deaths_marginalized=record['initial_deaths_marginalized'],
                                   **start._selected(spec,folder,obs,signal,selection,donor,old))
                    shared.save(file,row)
                row=W.read(file)
                W.require(row['plan']==receipt and row['id']==record['id'] and row['source_id']==point['id'],
                          'Keep each source and population checkpoint separate.')
                rows.append(row)
            if any(r['status']!='known' for r in rows):
                summary,moments=dict(status='unknown_population',log_ratio=None,
                    unknown_populations=[r['id'] for r in rows if r['status']!='known']),None
            else:
                summary,moments=start._aggregate(rows)
            summary.update(zero_empirical_signal=not any(v['can_reach_window'] for v in support.values()),
                           in_window_parents=sum(len(r['in_window']) for r in rows))
            if spec_marks:
                choices=[c for r in rows for c in r['mark_mapping']['conditional']['choices']]
                summary.update(conditional_arrivals=len(choices),reused_adc_rows=sum('reused_adc' in r for r in rows),
                    guided_zero=sum(c['selected_parent'] is None for c in choices),
                    guided_unknown=sum(not c['selected_known'] for c in choices),
                    guided_nonzero_by_id=[dict(original_trigger_id=tid,parents=sum(
                        c['original_trigger_id']==tid and c['selected_parent'] is not None and c['selected_known']
                        for c in choices)) for tid in ids])
            if guided and guided.unknown:
                summary.update(known_sample_log_ratio=summary.get('log_ratio'),log_ratio=None,
                               unknown_native_parents=guided.unknown,status='unknown_native_support')
            if response_spec:
                trials=[d for row in rows for d in row.get('draws',[])]
                summary.pop('reused_adc_rows',None)
                summary.pop('reused_cell_draws',None)
                summary.update(reused_noise_residuals=len(trials),reused_numerators=sum(row['status']=='known' for row in rows),
                    selected=sum(d['selected'] is True for d in trials),unknown_selection=sum(d['selected'] is None for d in trials),
                    new_selector_evaluations=sum(d['new_selector_evaluations'] for d in trials))
            alternatives.append(dict(source=point,model=entry['model'],support=support,summary=summary,
                                     paired_moments=moments,rows=rows))
            print(point['id'],summary,flush=True)
    status='unknown_native_support' if any(a['summary'].get('unknown_native_parents') for a in alternatives) else 'numerically_unresolved'
    report=dict(status=status,ranked=False,source_position_mm=None,source_distance_mm=None,
                uncertainty=None,zero_signal_libraries=[p['source']['id'] for p in alternatives if p['summary']['zero_empirical_signal']])
    shared.save(output/'COMPLETE.json',dict(kind=KIND,declaration=binding,plan=receipt,archive=ref['archive'],
        selected_original_trigger_ids=ids,moving_family=moving,alternatives=alternatives,
        source_points=grid['source_points'],summary=report,status=report['status'],last_sample_ns=float(times[-1]),
        new_native=0,new_transport=0,new_population_draws=0,new_noise=0,
        new_selector_evaluations=sum(a['summary'].get('new_selector_evaluations',0) for a in alternatives),
        finalization=finalization,summary_source_sha256=W.sha(__file__),
        scope=cfg['scope'] if batch else 'Coupled empirical marks on a shared clock. No physical exclusion from a finite all-zero library. No independent errors or calibrated localization.'))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--finalize',type=Path)
    args=parser.parse_args()
    output=args.output.resolve()
    W.require(output.is_relative_to(W.ROOT/'.local'),'Retain results under the local scientific tree.')
    finish=shared.binding(W.ROOT,args.finalize.resolve()) if args.finalize else None
    print(run(shared.binding(W.ROOT,args.declaration.resolve()),output,finish),flush=True)
