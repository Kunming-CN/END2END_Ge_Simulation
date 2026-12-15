"""Marginalize the whole-period part of a uniform first-active onset.

Condition on the sampled phase, sites and original residual/noise realizations.
The physical time window must span integral ADC periods. Only translate the
continuous signal. Observed codes, sample indices and anchor never move.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

import numpy as np

import gegi_incident_terminal as measured
from gegi_conditional_adc_selector import ConditionalSelector
from gegi_full_context_selection_mass import anchor_event

incident = measured.incident
terminal = measured.terminal
shared = measured.shared
basis = measured.basis
W = measured.W
KIND = 'gegi_measured_incident_phase_v1'
SCOPE = ('Exact finite average over whole-period onset offsets at each original phase. '
         'Retain each noise realization at its original ADC time. Shifts are dependent conditional '
         'terms, never additional independent histories. Continuous phase, position and terminal '
         'quadrature errors remain unresolved. No fitted arrival or source identification.')


def _shifts(spec, event, sample, times):
    lo,hi = spec['uniform_time_from_trigger_ns']
    dt = float(times[1]-times[0])
    v = sample['sampled_time_from_trigger_ns']
    W.require(spec['time_reference']=='first_active' and lo<=v<hi and dt>0. and
              np.all(np.diff(times)==dt) and lo==event['anchor']['onset_support_ns'][0],
              'Require a uniform first-active time with the original pre support and an exact ADC lattice.')
    count = round((hi-lo)/dt)
    cell = math.floor((v-lo)/dt)
    shifts = list(range(-cell,count-cell))
    W.require(count>=2 and count*dt==hi-lo and 0 in shifts and all(lo<=v+j*dt<hi for j in shifts),
              'Cover every and only whole-period offset of the declared continuous phase.')
    return dt,shifts


def _translated(reader, event, term, index, arrays, shifts, dt, times):
    """Reuse each existing knot. A negative shift can expose extra tail samples."""
    W.require(max(abs(j) for j in shifts)<len(times),'The declared lattice exceeds this ADC support.')
    history = shared.read(W.ROOT,term['prepared'])
    first = term['first_active_absolute_ns']
    offsets = history['history']['clock']['interaction_offsets_ns']
    W.require(all((first+j*dt)+t==(first+t)+j*dt for j in shifts for t in offsets),
              'Signal translation would change the representation of an internal clock.')
    width = -min(shifts)
    fixed,last = arrays['fixed_V'],arrays['last_V_per_keV']
    if width:
        tail = times[-1]+dt*np.arange(1,width+1)
        _,extra,unit = reader.columns(index,dict(event,sample_times_from_reference_ns=tail.tolist()),history)
        fixed = np.concatenate([fixed,extra],axis=1)
        last = np.concatenate([last,unit],axis=1)
    result = {}
    for j in shifts:
        start = -j
        if j>0:
            W.require(event['trigger_time_ns']+times[j-1] < first+j*dt,
                      'A delayed history needs a positive signal before the saved window.')
            result[j] = tuple(np.pad(v[:,:len(times)-j],((0,0),(j,0))) for v in (fixed,last))
        else:
            result[j] = tuple(v[:,start:start+len(times)] for v in (fixed,last))
    return result


def _input(row, obs, times, old):
    prior = shared.read(W.ROOT,row['conditional'])
    cond = prior['conditional']
    contract = cond['conditioning']
    identity = contract['chain_response_identity']
    marker = row['bindings']
    with np.load(shared.bound(W.ROOT,row['noise']),allow_pickle=False) as data:
        saved = json.loads(data['metadata_utf8'].tobytes())
        analog = data['analog_V'].copy()
    W.require(saved['bindings']==prior['bindings']==marker and saved['draw']['conditioning']==contract
              and saved['draw']['seed']==marker['noise_seed'] and len(analog)==row['declared_draws']
              and identity['mean_V_sha256']==marker['mean_V_sha256']==basis._array_sha(old)
              and identity['trigger_time_ns']==obs['trigger_time_ns'] and identity['channels']==obs['native_channels']
              and identity['archive_adc_sha256']==obs['original_archive_adc_sha256']
              and identity['archive_record_sha256']==obs['original_archive_record_sha256']
              and identity['sample_times_from_trigger_ns']==times.tolist()
              and contract['pre_signal_indices']==obs['pre_indices'] and np.all(old[:,obs['pre_indices']]==0.),
              'Reuse only the exact saved analog draws and pre evidence from this history and ADC context.')
    return cond,analog


def _contribution(mean, old, original, analog, node, bindings, metadata, selector, obs):
    contract = original['conditioning']
    identity = dict(contract['chain_response_identity'],mean_V_sha256=basis._array_sha(mean),bindings=bindings)
    W.require(np.all(mean[:,obs['pre_indices']]==0.) and np.isfinite(mean).all(),
              'Whole-period marginalization requires identical zero pre signals.')
    receipt = dict(kind=measured.IncidentContext.response_kind,status='available_chain_response',identity=identity)
    engine = measured.IncidentContext(receipt,mean,metadata,onset_support_ns=contract['onset_support_ns'],
        quadrature_orders=tuple(contract['quadrature_orders']),quadrature_log_tolerance=contract['quadrature_log_tolerance'])
    W.require(all(engine.contract[k]==v for k,v in contract.items()
                  if k not in ('chain_response_identity','implementation_contract_sha256')),
              'The calibrated ADC, codes, pre-window and response model must be unchanged.')
    # Exactly the same pre data and offsets leave the residual posterior unchanged.
    model = engine._engine
    for c,contact in enumerate(original['per_contact']):
        key = (model.codes[c,model.pre].tobytes(),mean[c,model.pre].tobytes())
        model._pre_integral_cache[key] = contact['pre_signal_integral']
    conditional = engine.log_likelihood()
    W.require(conditional['pre_evidence']==original['pre_evidence'],'Keep the same pre-factor in both lanes.')
    # The saved analog data already include the residual poles and Gaussian noise.
    # Keep the pre analog samples exactly. Quantize the new post means once.
    translated = analog.copy()
    translated[:,:,model.post] = (analog[:,:,model.post]-old[:,model.post])+mean[:,model.post]
    codes = basis.digital._digitize(translated)[0]
    decisions = [selector.evaluate(code) for code in codes]
    labels = [anchor_event(d,obs['anchor_index']) for d in decisions]
    row = terminal._interval(node,node['width_keV'],conditional,len(labels),labels.count(True),labels.count(None))
    return dict(row=row,conditional=conditional,decisions=decisions,anchor_outcomes=labels),codes


def _average(rows, count):
    weighted = []
    for row in rows:
        term = dict(row)
        for lane in ('log_numerator','log_selection'):
            term[lane] = [v-math.log(count) if v is not None else None for v in row[lane]]
        weighted.append(term)
    return terminal.summarize(weighted)

def _term(folder, key, term, col, columns, reader, event, context, selector, item, receipt, dt, shifts):
    index = key['index']
    marker = dict(plan=receipt,source=item,index=index,period_ns=dt,offsets=shifts)
    file = folder/'phase.json'
    if file.exists():
        saved = W.read(file)
        W.require(saved['bindings']==marker,'The previous phase terms belong to another plan.')
        shared.bound(W.ROOT,saved['evidence'])
        return shared.binding(W.ROOT,file),saved
    value = shared.read(W.ROOT,item)
    bindings = value['bindings']
    W.require(bindings['key']==key==col['key'] and bindings['columns']==col['columns']
              and bindings['prepared']==term['prepared'] and bindings['anchor']==event['anchor']
              and term['first_active_absolute_ns']==bindings['first_active_absolute_ns'],
              'Original path and site columns must agree with the scored terminal factor.')
    evidence = folder/'evidence.npz'
    if not evidence.exists():
        physical = shared.read(W.ROOT,value['physical'])
        W.require(physical['bindings']==bindings, 'Reuse the bound physical ledger and angular weights.')
        obs,metadata,times = context
        _,arrays = measured._packet(col['columns'],dict(plan=columns['plan'],index=index,prepared=term['prepared']))
        shifted = _translated(reader,event,term,index,arrays,shifts,dt,times)
        nodes,outputs,codes = [],[],{}
        for n,(row,node) in enumerate(zip(value['rows'],physical['nodes'],strict=True)):
            energy = node['terminal_recoil_keV']
            old = shifted[0][0]+energy*shifted[0][1]
            prior,analog = _input(row,obs,times,old)
            rows = []
            for j in shifts:
                bind = dict(marker,node=n,shift=j,original=row['bindings'],
                            first_active_absolute_ns=term['first_active_absolute_ns']+j*dt)
                if j==0:
                    rows.append(dict(row,shift=j))
                    continue
                mean = shifted[j][0]+energy*shifted[j][1]
                if np.array_equal(old,mean):
                    rows.append(dict(row,shift=j,reused_identical_mean=True))
                    continue
                record,code = _contribution(mean,old,prior,analog,node,bind,metadata,selector,obs)
                name = f'codes_{n}_{j}'
                codes[name] = code
                outputs.append(dict(record,bindings=bind,array=name))
                rows.append(dict(record['row'],shift=j))
            nodes.extend(rows)
        shared.save_npz(evidence,dict(bindings=marker,rows=nodes,outputs=outputs),**codes)
    evidence_item = shared.binding(W.ROOT,evidence)
    info,_ = measured._packet(evidence_item,marker)
    rows = info['rows']
    W.require(len(rows)==len(shifts)*len(value['rows']), 'Keep every original and translated outcome.')
    saved = dict(kind=KIND+'_factor',bindings=marker,evidence=evidence_item,summary=_average(rows,len(shifts)),
                 counts=dict(new_full_scores=len(info['outputs']),new_decisions=sum(len(r['decisions']) for r in info['outputs']),
                     selected=sum(r['selected'] for r in rows),unknown=sum(r['unknown'] for r in rows),
                     noise_uses=sum(r['declared_draws'] for r in rows),
                     unknown_numerators=sum(r['numerator_unknown'] for r in rows)))
    shared.save(file,saved)
    return shared.binding(W.ROOT,file),saved


def run(declaration, output):
    root = W.ROOT
    read = measured.studies._reader(root)
    _,cfg = read(declaration)
    _,baseline = read(cfg['original'])
    _,combined = read(baseline['declaration'])
    _,scores = read(cfg['scores'])
    _,score_plan = read(scores['plan'])
    _,columns = read(scores['columns'])
    _,incoming = read(columns['incidence'])
    _,site = read(columns['site_basis'])
    draws,plan,spec = incident._inputs(cfg['prepared'],read)
    W.require(cfg['kind']==KIND+'_declaration' and baseline['kind']==incident.KIND
              and cfg['dependence'] in ('retain_dependence','isolated_independent_photons')
              and baseline['dependence']==combined['dependence']=='retain_dependence'
              and baseline['prepared']==scores['prepared']==columns['prepared']==incoming['prepared']==cfg['prepared']
              and baseline['summary'].get('position_guidance')==incoming['summary'].get('position_guidance')==plan.get('position_guidance')
              and scores['kind']==measured.KIND and combined['factors']==scores['factors']
              and scores['plan']['sha256'] and score_plan['numpy_version']==np.__version__,
              'Require the complete declared terminal scores and the same unconditioned group of original IDs.')
    partition = None
    if cfg['dependence']=='isolated_independent_photons':
        partition = shared.read(root,cfg['observation_partition'])
    for module in ('gegi_known_history_context.py','gegi_adc_measurement_kernel.py','gegi_conditional_adc_selector.py',
                   'gegi_full_context_selection_mass.py','gegi_pulse_stream.py','gegi_digital_readout.py',
                   'gegi_photon_chain_basis_response.py','gegi_incident_terminal.py','gegi_passive_terminal_integral.py'):
        W.require(score_plan['source_sha256']['tools/'+module]==W.sha(root/'tools'/module),
                  'Reuse the identical ADC, pulse, conditional noise and selection model.')
    planfile = output/'plan.json'
    W.require(planfile.exists() or not output.exists() or not any(output.iterdir()),'Preserve unrelated phase results.')
    shared.save(planfile,dict(kind=KIND+'_plan',declaration=declaration,numpy_version=np.__version__,
        source_sha256={Path(mod).name:W.sha(mod) for mod in (__file__,incident.__file__,measured.__file__)},
        score_plan=scores['plan'],scope=SCOPE))
    receipt = shared.binding(root,planfile)
    contexts = measured._observations(plan)
    selectors = {k:ConditionalSelector(metadata,obs['native_channels']) for k,(obs,metadata,_) in contexts.items()}
    rows,totals = [],Counter()
    with measured.IncidentReader(root,columns['site_basis'],site['native_response_identity'],site['native_channels']) as reader:
        reader._load_basis()
        for record,term,col,old in zip(incident._terms(draws,plan,spec,read),incoming['terms'],columns['rows'],
                                       baseline['rows'],strict=True):
            key,event,path = record
            _,sample = read(key['sample'])
            index,tid = key['index'],key['original_trigger_id']
            W.require(all(old[k]==v for k,v in key.items()) and term['index']==index and col['key']==key,
                      'Retain the exact original spatial proposal, phase index, order and line weights.')
            item = old.get('terminal')
            if item is None:
                rows.append(incident._interval(key,path,None,None))
                continue
            dt,shifts = _shifts(spec,event,sample,contexts[tid][2])
            W.require(event['trigger_time_ns']+sample['sampled_time_from_trigger_ns']==term['first_active_absolute_ns'],
                      'Apply the sampled first active onset once.')
            saved,result = _term(output/'terms'/str(index),key,term,col,columns,reader,event,contexts[tid],
                                 selectors[tid],item,receipt,dt,shifts)
            rows.append(incident._interval(key,path,saved,result['summary']))
            totals.update(result['counts'])
    sources,summary = incident.summarize_paths(spec,plan,rows,partition)
    summary.update(counts=dict(totals),new_native=0,new_noise=0,old_noise_reused=True,
                   continuous_phase_error=None,original_outer_count_unchanged=True)
    shared.save(output/'COMPLETE.json',dict(kind=KIND,plan=receipt,declaration=declaration,prepared=cfg['prepared'],
        original=cfg['original'],scores=cfg['scores'],sources=sources,summary=summary,rows=rows,status=summary['status'],
        selected_original_trigger_ids=spec['selected_original_trigger_ids'],source_model=spec['source_model'],
        source_points=spec['source_points'],dependence=cfg['dependence'],scope=SCOPE))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    path,output = args.declaration.resolve(),args.output.resolve()
    W.require(path.is_relative_to(W.ROOT) and output.is_relative_to(W.ROOT/'.local') and output!=W.ROOT/'.local',
              'Use a local source and local phase output directory.')
    print(json.dumps(run(shared.binding(W.ROOT,path),output),allow_nan=False))


if __name__=='__main__':
    main()
