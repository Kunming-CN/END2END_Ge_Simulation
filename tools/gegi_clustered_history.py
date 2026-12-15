"""Causal shared-clock voltage response of a fixed set of measured signals.

Each saved population is a separate, fixed additive background. In a given
window its earlier part includes groups starting strictly before that window.
The earlier part is a decomposition only. The full background, including
overlapping pulses, stays intact for the physical voltage calculation.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from itertools import product
import json
import math
from pathlib import Path

import numpy as np

import gegi_clustered_readout as cells
import gegi_pulse_stream as pulse

W=cells.W
F=cells.F
read=cells.read
bind=cells.bind
files=cells.inputs.files
digital=pulse.D
SIGMA=cells.measured.chain.SIGMA_V
KIND='gegi_clustered_history_v1'


def _path(binding):
    return cells.fit.bound(W.ROOT,binding)


def _pulse(store,row,channels):
    event,signals=store.read(row['event_id'],row['group_id'],with_signals=True)
    group=event['input_group']
    W.require(F.storage.sha(F.storage.encoded(group))==row['input_sha256']
              and signals is not None and digital.terminal_contacts_complete(event),
              'Use a complete original current, including all signed contacts.')
    return group,pulse.prepare_native(signals,channels,terminal_complete=True)


def _clock(obs,measured):
    clock=obs['shared_clock_and_adc_operator']
    times=np.array(obs['union_sample_indices'],float)*clock['sample_period_ns']+clock['adc_phase_ns']
    W.require(clock['sample_period_ns']==digital._DT and clock['volts_per_code']==digital._LSB_V
              and files._array_sha(times)==obs['absolute_sample_times_ns_sha256']
              and np.all(np.diff(times)>0.),'Keep the measured absolute clock and ADC scale.')
    codes=np.zeros(obs['full_shape'],dtype='<i2')
    assigned=np.zeros(times.size,bool)
    windows=[]
    for e,c in zip(obs['events'],measured['events'],strict=True):
        fit=read(c['profile'])
        plan=read(fit['plan'])
        idx=np.array(e['union_columns'])
        rel=times[idx]-e['trigger_time_ns']
        W.require(not assigned[idx].any() and e['original_trigger_id']==c['original_trigger_id']==fit['original_trigger_id']
                  and e['original_archive_adc_sha256']==plan['observation_identity']['original_archive_adc_sha256']
                  and plan['sigma_V']==SIGMA and rel.tolist()==plan['sample_times_ns'],
                  'This projection uses the original disjoint full windows and clocks.')
        with np.load(_path(plan['observation']),allow_pickle=False) as data:
            codes[:,idx]=data['full_adc_codes']
        assigned[idx]=True
        windows.append((idx,rel,e,c,plan))
    W.require(assigned.all() and F.storage.sha(codes.tobytes())==obs['union_adc_codes_sha256'],
              'The full observation must reproduce every original code once.')
    return times,codes,windows


def _columns(measured,windows,times):
    # Original columns are exact in their trigger-relative clocks. Extend
    # only to missing times. Subtract the trigger before the relative delay.
    out=[]
    layout=[]
    groups=read(measured['artifacts']['forward-progress.json'])['groups']
    for idx,rel,e,c,plan in windows:
        channels=plan['native_channels']
        signals=[]
        for cell in c['cells']:
            original=len(cell['positive_slots'])==1
            ledger=read(c['profile']) if original else measured
            root=_path(ledger['artifacts']['native.sqlite']).parent
            rows=measured['native_reuse']['old_hits'] if original else groups
            row,=[r for r in rows if r['cell']==cell['cell'] and r['position_mm']==cell['position_mm']
                  and (not original or r['source_ref']==root.relative_to(W.ROOT).as_posix())]
            with closing(F.native.open_store(root)) as store:
                group,p=_pulse(store,row,channels)
            step,=group['steps']
            W.require(group['cell']==cell['cell'] and step['position_mm']==cell['position_mm']
                      and step['time_ns']==0. and step['energy_keV']==plan['injection_energy_keV'],
                      'Use the exact saved native site and energy.')
            signals.append(p)
        for order in c['orders']:
            W.require(order['status']=='available','Missing voltage columns cannot be zero-filled.')
            with np.load(_path(order['columns']),allow_pickle=False) as pack:
                columns=pack['volts_per_keV']
            for k,(i,delay) in enumerate(zip(order['order'],order['arrival_ns'],strict=True)):
                p=signals[i]
                elapsed=(times-e['trigger_time_ns'])-delay
                extra=elapsed>=0.
                extra[idx]=False
                work=np.zeros((34,len(times)))
                work[:,idx]=columns[:,:,k]
                work[:,extra]=pulse._sample_pulse(p,elapsed[extra])/plan['injection_energy_keV']
                layout.append(dict(index=len(out),original_trigger_id=c['original_trigger_id'],order=order['order'],
                    cell_index=i,onset_relative_ns=delay,columns=order['columns'],
                    other_samples=int(extra.sum()),other_driven_samples=int(np.count_nonzero(extra & (elapsed<p.time_ns[-1]))),
                    other_peak_V_per_keV=float(np.max(np.abs(work[:,extra]),initial=0.))))
                out.append(work)
    return np.stack(out,axis=-1),layout


def _histories(result,windows,times):
    cfg=read(result['declaration'])
    native=read(cfg['guided_native'])
    plan=read(native['plan'])
    root=_path(native['plan']).parent
    W.require(W.sha(root/'native.sqlite')==native['artifacts']['native.sqlite']
              and all(plan['native_channels']==p['native_channels']
                      and native['native_response_identity']==p['native_response_identity'] for *_,p in windows),
              'Use the original parent pulses on the measured channels.')
    cache={}
    with closing(F.native.open_store(root)) as store:
        for alt in result['alternatives']:
            sid=alt['source']['id']
            W.require(all(not support['can_reach_window'] for family,support in alt['support'].items()
                          if family!=result['moving_family']),'The moving family must cover every relevant pulse.')
            for row in alt['rows']:
                W.require(row['source_id']==sid and row['status']=='known' and row['guided_native']==cfg['guided_native'],
                          'The conditional readout needs the actual complete saved sum.')
                with np.load(_path(row['mean']),allow_pickle=False) as data:
                    full=data['mean_V']
                W.require(files._array_sha(full)==row['mean_sha256'],'Retain the exact complete voltage sum.')
                parents=set()
                groups=[]
                for parent in row['in_window']:
                    identity=parent['source_parent_identity']
                    ordinal=parent['population_index']
                    W.require(ordinal not in parents and parent['known'] and identity==[sid,parent['library_parent_id']],
                              'Count the original occurrence once, including repeated library marks.')
                    parents.add(ordinal)
                    key=tuple(identity)
                    if key not in cache:
                        cache[key]=[]
                        for record in native['records']:
                            if record['source_parent_identity']==identity:
                                group,p=_pulse(store,record,plan['native_channels'])
                                cache[key].append((group['group_origin_time_ns'],p))
                    W.require(cache[key],'A nonzero history requires its original current.')
                    for delay,p in cache[key]:
                        groups.append((ordinal,parent['origin_ns']+delay,p))
                early=np.zeros_like(full)
                breakdown=[]
                for idx,rel,e,c,profile in windows:
                    t=times[idx]
                    tail,ongoing,local=[],[],[]
                    for ordinal,onset,p in groups:
                        if onset<t[0]:
                            (tail if onset+p.time_ns[-1]<=t[0] else ongoing).append(ordinal)
                        elif onset<=t[-1]:
                            local.append(ordinal)
                    if not local:
                        early[:,idx]=full[:,idx]
                    elif tail or ongoing:
                        for _,onset,p in groups:
                            if onset<t[0]:
                                early[:,idx]+=pulse._sample_pulse(p,t-onset)
                    breakdown.append(dict(original_trigger_id=e['original_trigger_id'],terminal_before_window=tail,
                        earlier_with_native_support=ongoing,starts_in_window=local))
                yield dict(source_id=sid,id=row['id'],mean=row['mean'],windows=breakdown),early,full


def _project(values,windows):
    result=np.empty_like(values)
    for idx,t,*_ in windows:
        result[:,idx]=cells.measured.projection.project_two(values[:,idx],t)
    return result


def _rms(a):
    return float(np.linalg.norm(a)/math.sqrt(a.size))


def _reduce(design,observed,histories):
    # One right-hand side per complete fixed history. QR retains cross
    # terms even if two pulses share samples or labels across windows.
    m=observed.size
    raw=np.column_stack([design.reshape(m,-1),histories.reshape(m,-1),-observed.ravel()])/SIGMA
    return np.linalg.qr(raw,mode='r')


def _lower_bounds(R,m,windows,layout,history_count):
    choices=[[(o['order'],[v['index'] for v in layout if v['original_trigger_id']==c['original_trigger_id']
                             and v['order']==o['order']]) for o in c['orders']] for _,_,_,c,_ in windows]
    rows=[]
    for combo in product(*choices):
        use=[j for _,cols in combo for j in cols]
        X=R[:,use]
        targets=-R[:,[-1]]-R[:,len(layout):len(layout)+history_count]
        energies,_,rank,_=np.linalg.lstsq(X,targets,rcond=None)
        rows.append(dict(orders=[o for o,_ in combo],rank=int(rank),
            unrestricted_rms=(np.linalg.norm(X@energies-targets,axis=0)/math.sqrt(m)).tolist()))
    return rows


def run(declaration,folder):
    cfg=read(declaration)
    obs=read(cfg['observation'])
    measured=read(cfg['readout'])
    backgrounds=read(cfg['backgrounds'])
    ids=cfg['selected_original_trigger_ids']
    W.require(cfg['kind']==KIND+'_declaration' and measured['kind']==cells.KIND
              and obs['archive']==measured['archive']==backgrounds['archive']
              and ids==obs['selected_original_trigger_ids']==measured['selected_original_trigger_ids']==backgrounds['selected_original_trigger_ids']
              and not (folder/'COMPLETE.json').exists(),'Bind one saved group and the original ADC union.')
    folder.mkdir(parents=True,exist_ok=True)
    times,codes,windows=_clock(obs,measured)
    observed=codes*digital._LSB_V
    path=folder/'union.npz'
    if not path.exists():
        design,layout=_columns(measured,windows,times)
        rows,early,full=zip(*_histories(backgrounds,windows,times),strict=True)
        files.save_npz(path,dict(declaration=declaration,layout=layout,histories=rows,producer=bind(Path(__file__))),
            sample_times_ns=times,volts_per_keV=design,earlier_V=np.stack(early,axis=2),background_V=np.stack(full,axis=2))
    with np.load(path,allow_pickle=False) as data:
        meta=json.loads(data['metadata_utf8'].tobytes())
        W.require(meta['declaration']==declaration and np.array_equal(data['sample_times_ns'],times),
                  'Use the declared absolute sample grid.')
        design=data['volts_per_keV']
        early=data['earlier_V']
        full=data['background_V']
    layout=meta['layout']
    rows=meta['histories']
    projected=_project(design,windows)
    Y=_project(observed,windows)
    H=_project(full,windows)
    B=_project(early,windows)
    for h,row in enumerate(rows):
        for (idx,t,e,c,_),info in zip(windows,row['windows'],strict=True):
            prefix=t<c['first_positive_ns']
            pre=cells.measured.projection.project_two((observed[:,idx]-early[:,idx,h])[:,prefix],t[prefix])
            info.update(earlier_raw_rms=_rms(early[:,idx,h]/SIGMA),
                        earlier_projected_rms=_rms(B[:,idx,h]/SIGMA),full_projected_rms=_rms(H[:,idx,h]/SIGMA),
                        prefix_samples=int(prefix.sum()),prefix_with_earlier_rms=_rms(pre/SIGMA))
    qr=folder/'joint.npz'
    if not qr.exists():
        files.save_npz(qr,dict(declaration=declaration,union=bind(path),columns='signal columns, full histories, negative data'),
            raw=_reduce(design,observed,full),projected=_reduce(projected,Y,H),
            earlier_projected=_reduce(projected,Y,B))
    with np.load(qr,allow_pickle=False) as pack:
        meta=json.loads(pack['metadata_utf8'].tobytes())
        W.require(meta['union']==bind(path) and meta['declaration']==declaration,'Keep one coherent signal layout.')
        bounds={k:_lower_bounds(pack[k],observed.size,windows,layout,len(rows))
                for k in ('raw','projected','earlier_projected')}
    # The zero-background projected bound is already sealed per window
    # and order. Use it only when later windows are entirely free decay.
    if not any(l['other_driven_samples'] for l in layout):
        for row in bounds['earlier_projected']:
            total=math.fsum(c['sample_count']*next(o['unrestricted_rms'] for o in c['orders']
                if o['order']==order)**2 for (_,_,_,c,_),order in zip(windows,row['orders'],strict=True))
            row['zero_background_rms']=math.sqrt(total/observed.size)
    all_windows=[w for row in rows for w in row['windows']]
    summary=dict(backgrounds=len(rows),windows=len(all_windows),sample_codes=int(codes.size),
        signal_columns=len(layout),order_combinations=len(bounds['raw']),
        earlier_support_windows=sum(bool(w['earlier_with_native_support']) for w in all_windows),
        overlapping_windows=sum(bool(w['starts_in_window']) for w in all_windows),
        max_earlier_raw_rms=max(w['earlier_raw_rms'] for w in all_windows),
        max_earlier_projected_rms=max(w['earlier_projected_rms'] for w in all_windows))
    cells.fit.save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,readout=cfg['readout'],
        backgrounds=cfg['backgrounds'],observation=cfg['observation'],archive=obs['archive'],
        selected_original_trigger_ids=ids,union=bind(path),qr=bind(qr),layout=layout,histories=rows,
        summary=summary,conditional_bounds=bounds,noise_sigma_V=SIGMA,status='conditional_shared_voltage_only',
        scope=cfg['scope'],new_noise=0,new_native=0,new_population_draws=0,new_selector_evaluations=0,
        source_position_mm=None,source_distance_mm=None,confidence_interval_mm=None,
        producer=bind(Path(__file__)),source_sha256={Path(m.__file__).name:W.sha(m.__file__)
            for m in (pulse,digital,cells,cells.measured.projection,files)}))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep the union in the local scientific tree.')
    run(bind(args.declaration),folder)
