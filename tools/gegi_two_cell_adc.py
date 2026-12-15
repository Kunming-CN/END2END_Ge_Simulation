"""Exact integer readout and fixed-anchor selection for fixed pulse additions.

Different photon lines can have the same ordered deposits, arrival times
and channels. Only the electronic response is shared. Their transport
factors and physical source laws are not merged.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

import gegi_position_response_selection as selection

W=selection.W
shared=selection.shared
joint=selection.joint
start=selection.start
read=selection._read
KIND='gegi_measured_two_cell_adc_v1'


def classes(union):
    groups={}
    for i,p in enumerate(union['points']):
        order=tuple(e['branches'][k]['order_index'] for e,k in zip(union['events'],p['branch_indices'],strict=True))
        groups.setdefault(order,[]).append(i)
    for order,points in groups.items():
        template=[e['orders'][k] for e,k in zip(union['events'],order,strict=True)]
        W.require(all(r['status']=='quadratic' and min(r['deposits_keV'])>0. for r in template),
                  'Use the exact positive peak deposits for these order classes.')
        yield dict(order_indices=list(order),point_indices=points,
            columns=[i for o in template for i in o['columns']],
            energies_keV=[e for o in template for e in o['deposits_keV']])


def _donors(donor,obs,alpha):
    for pop in donor['rows']:
        history=read(pop['new_selection'])
        with np.load(shared.bound(W.ROOT,pop['mean']),allow_pickle=False) as pack:
            original=pack['mean_V']
            W.require(np.array_equal(pack['absolute_sample_times_ns'],obs['absolute_sample_times_ns']),
                      'Retain the original ADC sample clock.')
        guide=start.noise.projected_mean(original,obs['codes'],adc_lsb_V=joint.digital._LSB_V)
        proposal=history['proposal']
        W.require(history['id']==pop['id'] and history['plan']==donor['plan']
                  and history['declared_draws']==len(history['rows'])
                  and proposal['kind']==start.noise.PROPOSAL_KIND and proposal['floor_mass']==alpha
                  and proposal['noise_sigma_V']==joint.kernel.SIGMA_V
                  and proposal['physical_mean_V_sha256']==joint.known._array_sha(original)
                  and proposal['guide_mean_V_sha256']==joint.known._array_sha(guide),
                  'Use the archived residuals under their actual population centres and mixture.')
        yield history,original,guide


def _score(row,mean,donor,observed,selectors,alpha):
    history,old,old_guide=donor
    guide=start.noise.projected_mean(mean,observed,adc_lsb_V=joint.digital._LSB_V)
    count=history['declared_draws']
    lognum=start._cell(observed,mean)
    known=[lognum]
    unknown=[]
    draws=[]
    for saved,old_trial in zip(history['rows'],row['draws'],strict=True):
        W.require(saved['draw']==old_trial['draw'],'Retain each original residual and mixture label.')
        trial,_=selection._translate(saved,mean,guide,old,old_guide,observed,selectors,alpha,count)
        W.require(trial['residual_sha256']==old_trial['residual_sha256'],'Preserve the full joint Gaussian residual.')
        if 'log_contribution' in trial:
            (known if trial['selected'] else unknown).append(trial['log_contribution'])
        draws.append(trial)
    return dict(id=row['id'],source_id=row['source_id'],background=row['mean'],
                counts=row['counts'],initial_deaths_marginalized=row['initial_deaths_marginalized'],
                log_importance_weight=row['log_importance_weight'],log_numerator=lognum,
                log_selection=start.palm._logsum(known),log_unknown_selection_upper=start.palm._logsum(unknown),
                mean_sha256=joint.known._array_sha(mean),draws=draws)


def run(declaration,folder):
    cfg=read(declaration)
    union=read(cfg['union'])
    histories=read(cfg['history'])
    backgrounds=read(cfg['backgrounds'])
    donor=read(cfg['donor'])
    plan=read(donor['plan'])
    spec=read(backgrounds['declaration'])['response_selection']
    ids=cfg['selected_original_trigger_ids']
    alpha=spec['noise_floor']
    W.require(cfg['kind']==KIND+'_declaration' and union['history']==cfg['history']
              and histories['backgrounds']==cfg['backgrounds'] and spec['projected_result']==cfg['donor']
              and histories['observation']==plan['observation'] and ids==union['selected_original_trigger_ids']==plan['selected_original_trigger_ids']
              and alpha==plan['floor_mass']
              and plan['observed_cell_admission']['observed_union_selected_at_all_original_anchors'] is True
              and not (folder/'COMPLETE.json').exists(),'Bind measured template, original fixed selector and noise law.')
    for name,digest in plan['observed_cell_admission']['source_sha256'].items():
        W.require(W.sha(W.ROOT/name)==digest,'Keep the admitted selector and digitizer.')
    obs=joint.load_observations(W.ROOT,plan['archive'],ids,electronic_initial_state=plan['electronic_initial_state'])
    W.require(obs['identity']==read(histories['observation']),'Keep all pre frames and the original code union.')
    channels=read(donor['rows'][0]['response'])['identity']['new_parent_response']['channels']
    selectors=[(w,joint.ConditionalSelector(w['metadata'],channels)) for w in obs['windows']]
    # No generator is replayed. Validate the archived centres, labels and
    # each residual by its actual bytes, as in the position-specific run.
    donors=list(_donors(donor,obs,alpha))
    with np.load(shared.bound(W.ROOT,union['basis']),allow_pickle=False) as pack:
        columns=pack['volts_per_keV']
    with np.load(shared.bound(W.ROOT,histories['union']),allow_pickle=False) as pack:
        full=pack['background_V']
        W.require(np.array_equal(pack['sample_times_ns'],obs['absolute_sample_times_ns']),
                  'Preserve absolute history indices.')
    groups=[]
    folder.mkdir(parents=True,exist_ok=True)
    for index,group in enumerate(classes(union)):
        signal=columns[:,:,group['columns']]@group['energies_keV']
        group.update(signal_sha256=joint.known._array_sha(signal),alternatives=[])
        h=0
        for alt in backgrounds['alternatives']:
            rows=[]
            receipts=[]
            for row,noise in zip(alt['rows'],donors,strict=True):
                base=full[:,:,h]
                W.require(row['id']==noise[0]['id'] and row['mean']==histories['histories'][h]['mean']
                          and joint.known._array_sha(base)==row['mean_sha256'],
                          'Apply each saved population once at its own weight and ordinal.')
                path=folder/f'group-{index}-history-{h}.json'
                if not path.exists():
                    result=_score(row,base+signal,noise,obs['codes'],selectors,alpha)
                    shared.save(path,dict(declaration=declaration,signal_sha256=group['signal_sha256'],result=result))
                saved=W.read(path)
                W.require(saved['declaration']==declaration and saved['signal_sha256']==group['signal_sha256']
                          and saved['result']['background']==row['mean'],'Preserve every completed fixed-signal score.')
                rows.append(saved['result'])
                receipts.append(shared.binding(W.ROOT,path))
                h+=1
            summary,moments=start._aggregate(rows)
            trials=[t for r in rows for t in r['draws']]
            summary.pop('reused_cell_draws')
            summary.update(reused_residuals=len(trials),selected=sum(t['selected'] is True for t in trials),
                rejected=sum(t['selected'] is False for t in trials),unknown=sum(t['selected'] is None for t in trials),
                new_selector_evaluations=sum(t['new_selector_evaluations'] for t in trials))
            missing=alt['support'][backgrounds['moving_family']]['unknown_parent_ids']
            if missing:
                summary.update(status='unknown_native_support',unknown_native_parents=missing,
                               known_sample_log_ratio=summary['log_ratio'],log_ratio=None)
            group['alternatives'].append(dict(background_source_id=alt['source']['id'],rows=receipts,
                                              summary=summary,paired_moments=moments))
        groups.append(group)
        print(index,len(group['point_indices']),[a['summary']['selected'] for a in group['alternatives']],flush=True)
    results=[a['summary'] for g in groups for a in g['alternatives']]
    summary=dict(template_count=len(groups),points=len(union['points']),scores=sum(a['population_count'] for a in results),
                 residual_uses=sum(a['reused_residuals'] for a in results),
                 selector_evaluations=sum(a['new_selector_evaluations'] for a in results),
                 unresolved_original_trigger_ids=union['summary']['unresolved_original_trigger_ids'])
    shared.save(folder/'COMPLETE.json',dict(kind=KIND,status='conditional_injected_response_only',
        declaration=declaration,archive=plan['archive'],selected_original_trigger_ids=ids,groups=groups,summary=summary,
        donor_numpy_version=plan['numpy_version'],numpy_version=np.__version__,
        new_noise=0,new_native=0,new_transport=0,new_population_draws=0,scope=cfg['scope'],
        source_position_mm=None,source_distance_mm=None,confidence_interval_mm=None,
        source_sha256={Path(p).name:W.sha(p) for p in (__file__,start.__file__,selection.__file__,joint.kernel.__file__)}))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Use the local calculation tree.')
    run(shared.binding(W.ROOT,args.declaration.resolve()),folder)
