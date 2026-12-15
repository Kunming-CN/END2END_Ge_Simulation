"""Compare saved finite and parallel strip paths to original ADC windows."""
from __future__ import annotations

import argparse
import math
from pathlib import Path
import sqlite3

import numpy as np
from scipy.optimize import minimize_scalar

import gegi_candidate_storage as candidates
import gegi_clustered_history as shared
import gegi_full_context_proposal as projection
import gegi_photon_chain_site_basis as basis
from gegi_photon_chain_fit import SIGMA_V
from gegi_ordered_line_geometry import W, bind, engine, read, save
from gegi_pulse_stream import _sample_pulse

KIND='gegi_strip_pulses_v1'


def measured(archive,slot):
    event=candidates.load_candidate(archive,slot['id'])
    meta=event['context']
    codes=meta['adc_codes']
    obs=read(slot['observation'])['observation']
    times=(np.arange(meta['first_sample_index'],meta['stop_sample_index'])*meta['sample_period_ns']
           +meta['adc_phase_ns']-event['trigger_time_ns'])
    W.require(slot['id']==obs['original_trigger_id']==event['trigger_id']
              and event['trigger_time_ns']==obs['trigger_time_ns']
              and candidates._digest(codes.tobytes())==obs['archive_adc_sha256']
              and meta['contact_ids']==list(range(1,35)) and meta['sample_period_ns']==shared.digital._DT
              and meta['volts_per_code']==shared.digital._LSB_V and codes.shape==(34,len(times))
              and np.all((codes>shared.digital._ADC_MIN)&(codes<shared.digital._ADC_MAX)),
              'Use the original electrode order, clock and unrailed codes.')
    return times,codes*meta['volts_per_code']


def combine(pairs):
    # Orthonormal rows retain nominal independent noise variance. Keep both
    # guard contacts and every electrode outside the multi-strip groups.
    groups=[row[key] for row in pairs for key in ('x','y') if len(row[key])>1]
    retained=[i for i in range(1,35) if not any(i in g for g in groups)]
    matrix=np.eye(34)
    return np.vstack([matrix[np.array(retained)-1]]+[
        matrix[np.array(g)-1].sum(axis=0)/math.sqrt(len(g)) for g in groups])


def compare(slot,times,observed,pulses,interval):
    nodes=[r['basis_node_index'] for r in slot['sites']]
    row=dict(id=slot['id'],view=slot['view'],assignment=slot['assignment'],order=slot['order'],
             basis_nodes=nodes,unknown_nodes=[i for i in nodes if i not in pulses])
    if row['unknown_nodes']:
        return dict(row,status='unknown_native')
    group=combine(slot['pairs'])

    def residual(onset):
        model=np.zeros_like(observed)
        for site,delay in zip(slot['sites'],slot['offsets_ns'],strict=True):
            age=times-(onset+delay)
            use=age>=0.
            model[:,use]+=_sample_pulse(pulses[site['basis_node_index']],age[use])*(
                site['energy_keV']/basis.BASIS_ENERGY_KEV)
        full=projection.project_two(model-observed,times)/SIGMA_V
        return full,group@full

    def objective(t):
        return float(np.mean(residual(t)[1]**2))

    result=minimize_scalar(objective,bounds=interval,method='bounded')
    row.update(search_message=str(result.message),evaluations=int(result.nfev))
    if not result.success or not math.isfinite(result.fun):
        return dict(row,status='unresolved_onset')
    # Keep the closed interval endpoints and the scalar search result.
    t=min([*interval,float(result.x)],key=objective)
    full,grouped=residual(t)
    return dict(row,status='conditional_effective_point',first_onset_ns=t,
                group_channels=group.shape[0],full_channels=full.shape[0],samples=full.shape[1],
                full_rms=float(np.sqrt(np.mean(full**2))),group_rms=float(np.sqrt(np.mean(grouped**2))),
                endpoint=t in interval)


def run(declaration,completion,folder):
    cfg=read(declaration)
    native=read(completion)
    plan=read(native['plan'])
    archive=engine.bound(W.ROOT,cfg['archive'])
    W.require(cfg['kind']==basis.STRIP_KIND+'_declaration' and plan['declaration']==declaration
              and native['kind']==basis.STRIP_KIND and native['status']=='completed_site_basis_collection'
              and plan['slots']==native['slots'] and native['preparation_result']==cfg['preparation_result']
              and native['linearity_contract']['basis_energy_keV']==basis.BASIS_ENERGY_KEV
              and not (folder/'COMPLETE.json').exists(),'Use the sealed original strip basis once.')
    store=object.__new__(basis.storage.Store)
    store.path=engine.bound(W.ROOT,native['native_store'])
    store.db=sqlite3.connect(store.path.resolve().as_uri()+'?mode=ro',uri=True)
    pulses={}
    try:
        for node,row in zip(plan['nodes'],native['basis_records'],strict=True):
            W.require(row['basis_node_index']==node['basis_node_index'] and row['input_sha256']==node['input_sha256'],
                      'Retain every original basis and failure.')
            if row['native_qualified']:
                data,pulse=shared._pulse(store,row,native['native_channels'])
                W.require(data==node['group'],'Use the exact saved charge deposition.')
                pulses[node['basis_node_index']]=pulse
    finally:
        store.close()
    cards={}
    results=[]
    for slot in native['slots']:
        tid=slot['id']
        if tid not in cards:
            cards[tid]=measured(archive,slot)
        results.append(compare(slot,*cards[tid],pulses,cfg['onset_ns']))
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=bind(Path(__file__)),scope=cfg['scope'],
        native=completion,declaration=declaration,bands=cfg['preparation_result'],archive=cfg['archive'],
        original_ids=list(cards),qualified=len(pulses),unknown=native['native_unknown_basis_nodes'],
        onset_ns=cfg['onset_ns'],sigma_V=SIGMA_V,paths=results,views=plan['target_family']['views'],
        status='conditional_strip_waveform_comparison'))
    for r in results:
        print(r['id'],r['view'],r['order'],r.get('group_rms'),r.get('full_rms'),r['unknown_nodes'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--native',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep measured waveforms under .local.')
    run(bind(args.declaration),bind(args.native),folder)
