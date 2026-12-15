"""New parents only, using the marginal of a saved Palm inventory proposal.

Removing an initial daughter family does not remove daughters generated
by new parents. The measured ADC and its admissibility are unchanged.
The whole sampled ADC cell, rather than a density at its analogue draw,
is reweighted from the actual old conditional proposal.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

import numpy as np

import gegi_population_importance as palm
import gegi_population_projected_noise as noise
import gegi_paired_log_moments as paired
import gegi_photon_chain_integral_runner as shared

joint=noise.joint
W=joint.W
KIND='gegi_population_empty_start_v1'
SCOPE=('Fixed library positions and activities. Initially empty daughters. Each new parent retains all '
       'products on its recorded clock. Original finite ADC windows and anchor selection. '
       'Shared population and noise samples, with unresolved integration and empirical library errors. '
       'No source assignment, fitted position or calibrated uncertainty.')


def _palm_weight(model,weight):
    """Integrate away initial inventory marks in dQ/dP, then invert.

    A guide choosing the removed family leaves no extra new-parent point
    with that component's original mass. Disjoint group supports let us
    sum this mass and the retained unlabelled Palm terms per group.
    """
    by_mark=defaultdict(list)
    for row in weight['rows']:
        if row['family_kind']=='new_parent':
            by_mark[row['family_id'],row['library_parent_id']].append(row)
    groups=[]
    for group in model.groups:
        omitted=[]
        terms=[]
        for component in group['components']:
            guide,mass=component['guide'],component['mass']
            if not mass:
                continue
            kind,family=guide['key']
            if kind=='initial_inventory':
                omitted.append(mass)
                continue
            W.require(kind=='new_parent','Require a complete new-parent plus initial inventory measure.')
            lo,hi=guide['absolute_bounds_ns']
            for row in by_mark[family,guide['mark']]:
                t=row['time_absolute_ns']
                if lo<=t<=hi:
                    terms.append(math.log(mass)+palm.onset.log_q(guide['model'],t-guide['shift'])
                                 -row['log_prior_intensity_per_ns'])
        absent=math.fsum(omitted)
        log_r=palm._logsum(terms+([math.log(absent)] if absent else []))
        groups.append(dict(original_trigger_id=group['spec']['original_trigger_id'],log_R=log_r,
                           no_retained_insertion_mass=absent,retained_contributions=len(terms)))
    logs=[math.log(model.epsilon)]
    if all(g['log_R'] is not None for g in groups):
        logs.append(math.log1p(-model.epsilon)+math.fsum(g['log_R'] for g in groups))
    return -palm._logsum(logs),groups


def _cell(codes,mean):
    return float(joint.kernel.adc_log_probabilities(codes,mean).sum())


def _selected(row,folder,observation,mean,saved,old,plan):
    """Importance sample on complete integer cells of the original ADC union.

    The old mixture label is shared by the *whole* union. Sum the two
    full-array probabilities. Keep the original noise denominator even
    for rejected draws or repeated visits to the exact observed cell.
    """
    codes=observation['codes']
    proposal=saved['proposal']
    mass=plan['floor_mass']
    count=plan['noise_draws_per_population']
    guide=noise.projected_mean(old,codes,adc_lsb_V=joint.digital._LSB_V)
    W.require(proposal['kind']==noise.PROPOSAL_KIND and proposal['floor_mass']==mass
              and proposal['physical_mean_V_sha256']==joint.known._array_sha(old)
              and proposal['guide_mean_V_sha256']==joint.known._array_sha(guide)
              and proposal['noise_sigma_V']==joint.kernel.SIGMA_V
              and count==len(saved['rows'])==saved['declared_draws']==saved['evaluated_draws'],
              'Retain both old conditional mixture centres and the complete draw denominator.')
    exact=_cell(codes,mean)
    contributions=[exact]
    unknown=[]
    draws=[]
    for i,d in enumerate(saved['rows']):
        with np.load(shared.bound(W.ROOT,d['draw']),allow_pickle=False) as archive:
            trial=archive['codes']
            meta=json.loads(archive['metadata_utf8'].tobytes())
        same=bool(np.array_equal(trial,codes))
        take=d['selected_at_all_original_anchors']
        W.require(meta['population_id']==row['id'] and meta['plan']==saved['plan']
                  and d['draw_ordinal']==i and meta['row']['selected_at_all_original_anchors'] is take
                  and joint._codes_sha(trial)==d['union_adc_codes_sha256']==meta['row']['union_adc_codes_sha256']
                  and same==d['same_observed_cell'] and (not same or take is True),
                  'Use only the original quantized cells with their own fixed-anchor decisions.')
        entry=dict(draw=d['draw'],ordinal=i,selected=take,observed_cell=same)
        if not same and take is not False:
            logq=palm._logsum([math.log(mass)+_cell(trial,old),math.log1p(-mass)+_cell(trial,guide)])
            logp=_cell(trial,mean)
            entry.update(log_target=logp,log_proposal=logq)
            (unknown if take is None else contributions).append(logp-logq-math.log(count))
        draws.append(entry)
    return dict(log_numerator=exact,log_selection=palm._logsum(contributions),
                log_unknown_selection_upper=palm._logsum(unknown),draws=draws)


def _one(spec,original,plan,obs,model,folder,receipt):
    source=spec['source_row']
    W.require(original['id']==source['id']==spec['id'] and original['population_roster']==source['population_roster']
              and original['weight']==source['weight'] and original['response']==source['response']
              and original['mean']==source['mean'],'Keep each saved population and all noise inputs together.')
    prior=shared.read(W.ROOT,original['response'])['identity']
    parent=prior['new_parent_response']
    roster=shared.read(W.ROOT,source['population_roster'])
    weights=shared.read(W.ROOT,source['weight'])
    W.require(parent['population_model']==model.target['parent_population'] and parent['population_roster']==roster['new_parent_roster']
              and weights['proposal']==model.binding and weights['population_roster']==prior['population_roster']==source['population_roster']
              and weights['proposal_scheme']==palm.PALM_SCHEME and weights['palm_epsilon']==model.epsilon
              and parent['absolute_sample_times_ns_sha256']==obs['identity']['absolute_sample_times_ns_sha256']
              and parent['trigger_time_ns']==0. and parent['clock']=='acquisition_absolute_ns',
              'Project only a complete saved Palm pattern at the same origin and measured time lattice.')
    counts=parent['counts']
    W.require(sum(r['family_kind']=='new_parent' for r in weights['rows'])==counts['drawn_initial_parents'],
              'Every new parent is retained, including the complete zero-mark population.')
    logw,groups=_palm_weight(model,weights)
    # Only a hash of the original parent subtotal was persisted. Recover
    # the vector additively from its own sealed response library.
    filename=folder/'parent-mean.npz'
    if not filename.exists():
        reconstructed,mean=palm.population.sample_roster(W.ROOT,parent['population_model'],parent['population_roster'],
            obs['absolute_sample_times_ns'],trigger_time_ns=0.,native_response_identity=parent['native_response_identity'],
            channels=parent['channels'])
        W.require(reconstructed['identity']['mean_V_sha256']==parent['mean_V_sha256'] and mean is not None,
                  'Require the exact previously recorded new-parent subtotal before changing the target.')
        shared.save_npz(filename,dict(plan=receipt,id=spec['id'],source=original['response']),mean_V=mean)
    with np.load(filename,allow_pickle=False) as packet:
        mean=packet['mean_V']
    W.require(joint.known._array_sha(mean)==parent['mean_V_sha256'],'The new-parent subtotal changed.')
    saved=shared.read(W.ROOT,original['new_selection'])
    with np.load(shared.bound(W.ROOT,source['mean']),allow_pickle=False) as packet:
        old=packet['mean_V']
    W.require(saved['id']==spec['id'] and saved['source_row']==source and saved['plan']==plan['plan']
              and prior['mean_V_sha256']==joint.known._array_sha(old),'Use the actual projected noise proposal of the old population.')
    scores=_selected(spec,folder,obs,mean,saved,old,plan)
    return dict(id=spec['id'],plan=receipt,old_response=source['response'],new_parent_roster=parent['population_roster'],
                mean=shared.binding(W.ROOT,filename),counts=counts,initial_deaths_marginalized=len(roster['initial_daughters']),
                log_importance_weight=logw,palm_groups=groups,original_selection=original['new_selection'],**scores)


def _aggregate(rows):
    n=len(rows)
    a=[r['log_importance_weight']+r['log_numerator'] for r in rows]
    b=[r['log_importance_weight']+r['log_selection'] for r in rows]
    unknown=[r['id'] for r in rows if r['log_unknown_selection_upper'] is not None]
    extra=[r['log_importance_weight']+r['log_unknown_selection_upper'] for r in rows if r['log_unknown_selection_upper'] is not None]
    moments=paired.paired_log_moments(a,b,count=n,unknown_population_ids=unknown)
    def ess(values):
        v=max(values)
        w=[math.exp(t-v) for t in values]
        return math.fsum(w)**2/math.fsum(t*t for t in w)
    num,den=palm._logsum(a)-math.log(n),palm._logsum(b)-math.log(n)
    return dict(status='unknown_selection' if unknown else 'numerically_unresolved',population_count=n,
        retained_parents=sum(r['counts']['drawn_initial_parents'] for r in rows),
        retained_zero=sum(r['counts']['zero_deposit_parents'] for r in rows),
        marginalized_initial_deaths=sum(r['initial_deaths_marginalized'] for r in rows),
        reused_cell_draws=sum(len(r['draws']) for r in rows),log_numerator=num,log_selection=den,
        unknown_populations=unknown,log_selection_upper=palm._logsum(b+extra)-math.log(n),
        log_ratio=None if unknown else num-den,numerator_ess=ess(a),selection_ess=ess(b),
        source_position_mm=None,source_distance_mm=None,uncertainty=None),moments


def run(declaration,output):
    cfg=shared.read(W.ROOT,declaration)
    saved=shared.read(W.ROOT,cfg['projected_result'])
    plan=shared.read(W.ROOT,saved['plan'])
    model=palm.ImportanceModel(W.ROOT,plan['proposal'])
    ids=cfg['original_ids']
    admission=plan['observed_cell_admission']
    W.require(cfg['kind']==KIND+'_declaration' and cfg['initial_daughter_count']==0 and model.palm
              and model.target['parent_population']==cfg['parent_model']
              and saved['kind']=='gegi_saved_population_projected_noise_v1'
              and plan['target_population']==model.declaration['target_population']==saved['target_population']
              and ids==saved['selected_original_trigger_ids']==plan['selected_original_trigger_ids']
              and saved['population_count']==plan['population_count']==len(saved['rows'])
              and saved['observed_cell_admission']==admission and admission['observed_union_selected_at_all_original_anchors'] is True
              and saved['noise_proposal_kind']==noise.PROPOSAL_KIND and not (output/'COMPLETE.json').exists(),
              'Use a sealed projected population with a known admitted cell and an explicit empty startup target.')
    for name,digest in admission['source_sha256'].items():
        W.require(W.sha(W.ROOT/name)==digest,'The conditional measurement or selector has changed.')
    obs=joint.load_observations(W.ROOT,plan['archive'],ids,electronic_initial_state=plan['electronic_initial_state'])
    W.require(obs['identity']==shared.read(W.ROOT,plan['observation']) and
              joint._codes_sha(obs['codes'])==admission['union_adc_codes_sha256'],'Match the original accepted union.')
    path=output/'plan.json'
    shared.save(path,dict(kind=KIND+'_plan',declaration=declaration,projection_plan=saved['plan'],
                          source_sha256={Path(f).name:W.sha(f) for f in (__file__,palm.__file__,noise.__file__,joint.__file__)}))
    receipt=shared.binding(W.ROOT,path)
    rows=[]
    for i,(spec,original) in enumerate(zip(plan['rows'],saved['rows'],strict=True)):
        folder=output/str(i)
        file=folder/'row.json'
        if not file.exists():
            row=_one(spec,original,saved,obs,model,folder,receipt)
            shared.save(file,row)
        row=W.read(file)
        W.require(row['id']==spec['id'] and row['plan']==receipt,'Keep the original population ordinal and plan.')
        rows.append(row)
        print(spec['id'],row['counts'],flush=True)
    summary,moments=_aggregate(rows)
    families=[f for f in plan['source_families'] if f['family_kind']=='new_parent']
    result=dict(kind=KIND,plan=receipt,declaration=declaration,summary=summary,paired_moments=moments,
                status=summary['status'],selected_original_trigger_ids=ids,archive=plan['archive'],
                source_families=families,rows=rows,scope=SCOPE,new_native=0,new_transport=0,new_population_draws=0,
                new_noise=0,new_selector_evaluations=0,new_numerator_scores=len(rows))
    shared.save(output/'COMPLETE.json',result)
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    output=args.output.resolve()
    W.require(output.is_relative_to(W.ROOT/'.local'),'Keep the derived model in the local scientific tree.')
    print(run(shared.binding(W.ROOT,args.declaration.resolve()),output),flush=True)
