"""Translate archived Gaussian residuals onto a new complete population.

The proposal label is shared by the full ADC union. The actual proposal
on integer codes is a mixture of products of bin masses. Score the observed
cell exactly once, then include only selected cells outside it over the
original draw denominator. Every original anchor keeps its own covariates.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

import gegi_population_empty_start as start

shared=start.shared
joint=start.joint
W=start.W
KIND='gegi_position_response_selection_v1'


def _read(ref):
    return shared.read(W.ROOT,ref)


def setup(cfg,base,original,obs,native):
    spec=cfg['response_selection']
    ref=_read(spec['reference'])
    previous=_read(ref['declaration'])
    W.require(spec['kind']==KIND and 'response_selection' not in previous and
              all(cfg[k]==previous[k] for k in ('positions','reference','grid','moving_family','guided_native','conditional_marks'))
              and spec['projected_result']==base['projected_result']
              and spec['noise_floor']==original['floor_mass'] and ref['archive']==original['archive']
              and original['observed_cell_admission']['observed_union_selected_at_all_original_anchors'] is True
              and original['observed_cell_admission']['union_adc_codes_sha256']==joint._codes_sha(obs['codes']),
              'Bind the same complete populations, fixed-anchor admission and noise law.')
    selectors=[(w,joint.ConditionalSelector(w['metadata'],native['channels'])) for w in obs['windows']]
    return ref,selectors


def _translate(saved,center,guide,old,old_guide,observed,selectors,alpha,count):
    draw=saved['draw']
    label=saved['mixture_uniform']>=alpha
    with np.load(shared.bound(W.ROOT,draw),allow_pickle=False) as packet:
        meta=json.loads(packet['metadata_utf8'].tobytes())
        original=packet['codes']
        residual=packet['analog_volts']-(old_guide if label else old)
    W.require(meta['row']=={k:v for k,v in saved.items() if k!='draw'}
              and saved['proposal_component']==('face_sum_projected_gaussian' if label else 'original_gaussian')
              and joint._codes_sha(original)==saved['union_adc_codes_sha256']
              and residual.shape==center.shape and np.isfinite(residual).all(),
              'Use the actual archived mixture label and residual over the full ADC union.')
    codes=joint.digital._digitize((guide if label else center)+residual)[0].astype('<i2')
    flags=[]
    events=[]
    calls=0
    for (window,selector),previous in zip(selectors,saved['events'],strict=True):
        event=window['event']
        idx=window['union_columns']
        W.require(event['original_trigger_id']==previous['original_trigger_id']
                  and event['anchor_index']==previous['anchor_index'],'Preserve each original anchor.')
        unchanged=bool(np.array_equal(codes[:,idx],original[:,idx]))
        if unchanged:
            flag=previous['selected_at_original_anchor']
        elif np.array_equal(codes[:,idx],observed[:,idx]):
            flag=True
        else:
            report=selector.evaluate(codes[:,idx])
            flag=joint.anchor_event(report,event['anchor_index'])
            calls+=1
        flags.append(flag)
        events.append(dict(original_trigger_id=event['original_trigger_id'],anchor_index=event['anchor_index'],
                           selected=flag,unchanged_codes=unchanged))
    take=False if False in flags else None if None in flags else True
    same=bool(np.array_equal(codes,observed))
    W.require(not same or take is True,'An admitted observed cell must be retained.')
    row=dict(ordinal=saved['draw_ordinal'],draw=draw,proposal_component=saved['proposal_component'],
             donor_population=meta['population_id'],donor_plan=meta['plan'],events=events,
             observed_cell=same,selected=take,union_adc_codes_sha256=joint._codes_sha(codes),
             new_selector_evaluations=calls,residual_sha256=joint.known._array_sha(residual))
    if not same and take is not False:
        logp=start._cell(codes,center)
        logg=start._cell(codes,guide)
        logq=start.palm._logsum([math.log(alpha)+logp,math.log1p(-alpha)+logg])
        row.update(log_target=logp,log_proposal=logq,log_contribution=logp-logq-math.log(count))
    return row,codes


def update(previous,source,obs,bank,selectors,spec,folder,receipt):
    W.require(previous['id']==source['id'] and previous['source_id']==bank.id,
              'Keep the original population paired with the same source.')
    row=dict(previous,plan=receipt,response_selection=spec['reference'])
    row.pop('reused_adc',None)
    if previous['status']!='known':
        return row
    path=folder/'mean.npz'
    times=obs['absolute_sample_times_ns']
    if not path.exists():
        # The original result retained the ledger and a byte hash of its mean.
        mean=np.zeros_like(obs['codes'],dtype=float)
        for p in previous['in_window']:
            W.require(p['family']==bank.moving and p['known']
                      and p['source_parent_identity']==[bank.id,p['library_parent_id']]
                      and bank.add(p['library_parent_id'],times,p['origin_ns'],mean),
                      'Recover complete stored pulses only. A missing contribution cannot become zero.')
        W.require(joint.known._array_sha(mean)==previous['mean_sha256'],'The saved voltage ledger must close exactly.')
        shared.save_npz(path,dict(plan=receipt,id=row['id'],source=bank.id),mean_V=mean)
    with np.load(path,allow_pickle=False) as packet:
        mean=packet['mean_V']
    W.require(joint.known._array_sha(mean)==previous['mean_sha256'],'Retain the entire original waveform.')
    row['mean']=shared.binding(W.ROOT,path)
    selection=_read(source['new_selection'])
    proposal=selection['proposal']
    alpha=spec['noise_floor']
    observed=obs['codes']
    with np.load(shared.bound(W.ROOT,source['mean']),allow_pickle=False) as packet:
        old=packet['mean_V']
        W.require(np.array_equal(packet['absolute_sample_times_ns'],times),'Keep the original union clock.')
    guide=start.noise.projected_mean(mean,observed,adc_lsb_V=joint.digital._LSB_V)
    old_guide=start.noise.projected_mean(old,observed,adc_lsb_V=joint.digital._LSB_V)
    count=selection['declared_draws']
    W.require(selection['id']==row['id'] and count==len(selection['rows'])==len(previous['draws'])
              and proposal['kind']==start.noise.PROPOSAL_KIND and proposal['floor_mass']==alpha
              and proposal['noise_sigma_V']==joint.kernel.SIGMA_V
              and proposal['physical_mean_V_sha256']==joint.known._array_sha(old)
              and proposal['guide_mean_V_sha256']==joint.known._array_sha(old_guide),
              'Recover the response-specific centers and original full-space mixture.')
    contributions=[previous['log_numerator']]
    unknown=[]
    draws=[]
    for i,saved in enumerate(selection['rows']):
        path=folder/f'cell-{i}.npz'
        if not path.exists():
            trial,codes=_translate(saved,mean,guide,old,old_guide,observed,selectors,alpha,count)
            shared.save_npz(path,dict(plan=receipt,source=bank.id,trial=trial),codes=codes)
        with np.load(path,allow_pickle=False) as packet:
            data=json.loads(packet['metadata_utf8'].tobytes())
            trial=data['trial']
            W.require(data['plan']==receipt and data['source']==bank.id and trial['donor_population']==row['id']
                      and trial['donor_plan']==selection['plan'] and trial['ordinal']==i
                      and trial['draw']==saved['draw']==previous['draws'][i]['draw']
                      and trial['union_adc_codes_sha256']==joint._codes_sha(packet['codes']),
                      'Retain the exact donor, position, clock and original draw ordinal.')
        if 'log_contribution' in trial:
            (contributions if trial['selected'] else unknown).append(trial['log_contribution'])
        draws.append(dict(trial,cell=shared.binding(W.ROOT,path)))
    row.update(draws=draws,log_selection=start.palm._logsum(contributions),
               log_unknown_selection_upper=start.palm._logsum(unknown),
               guide_mean_sha256=joint.known._array_sha(guide))
    return row
