"""Estimate intra-strip coordinates from saved 34-contact windows and axial calibration."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import product
from pathlib import Path

import numpy as np
from scipy.optimize import lsq_linear

import gegi_blind_native as native
import gegi_joint_calibration as calibration
import gegi_spatial_inputs as inputs
from gegi_spatial_inputs import W, bind, bound, joint, pulse, read, save
from gegi_spatial_lateral_native import axes

KIND = 'gegi_spatial_axes_v1'
EXTENT = native.FRACTIONS[-1]


def corrections(cfg):
    """Keep only calibrated axial nodes. Never invent a response for a missing contact."""
    result = read(cfg['native'])
    plan = read(cfg['plan'])
    source = read(plan['declaration'])
    center = plan['center_calibration']
    manifest,templates,content,digest = calibration.load(bound(center))
    W.require(result['plan_sha256']==cfg['plan']['sha256'] and digest==center['sha256']
              and result['native_response_identity']==manifest['native_response_identity']
              and not result['new_field_solve'] and plan['injection_energy_keV']==native.ENERGY_KEV
              and tuple(native.DEPTHS)==tuple(joint.LATERAL_DEPTH_MM)
              and native.FRACTIONS==joint.LATERAL_FRACTION,'Use identical response, energy and interpolation axes.')
    prior,old,_,_ = calibration.load_lateral(bound(source['existing_lateral']),manifest,templates,content,digest)
    support = {}
    for cell in map(tuple,prior['supported_cells']):
        lateral = old[cell].lateral_correction_v_per_keV
        support[cell] = {(x,y,z):lateral[native.FRACTIONS.index(x),native.FRACTIONS.index(y),native.DEPTHS.index(z)]
                         for x,y,z in axes()}
    directory = bound(cfg['plan']).parent
    W.require(all(W.sha(directory/k)==v for k,v in result['artifacts'].items()),'Verify sealed native artifacts.')
    store = native.open_store(directory)
    missing = []
    try:
        for p,row in zip(plan['points'],result['records'],strict=True):
            cell = tuple(row['cell'])
            xyz = tuple(row['coordinates'])
            event,signals = store.read(row['event_id'],0,with_signals=True)
            W.require(all(p[k]==row[k] for k in p) and event['input_event_sha256']==row['input_sha256']
                      and row['qualified']==native.center.qualify_cell(event,signals,cell),
                      'Use the original axial coordinates, energy and qualification.')
            samples = support.setdefault(cell,{})
            W.require(xyz not in samples,'Do not replace a retained native point.')
            if not row['qualified']:
                missing.append(row['event_id'])
                continue
            current = pulse.prepare_native(signals,manifest['channels'],terminal_complete=True)
            voltage = pulse._sample_pulse(current,joint.VOLTAGE_NS)/native.ENERGY_KEV
            samples[xyz] = voltage-templates[cell].center_v_per_keV[int(xyz[2]-joint.DEPTH_MM[0])]
    finally:
        store.close()
    directions = [(a,0.) for a in (-EXTENT,EXTENT)]+[(0.,a) for a in (-EXTENT,EXTENT)]
    banks = {cell:[[samples[x,y,z] for z in native.DEPTHS] for x,y in directions]
             for cell,samples in support.items() if set(samples)==set(axes())}
    return templates,banks,missing,source


def sample(grid,z,onset):
    # Same linear depth and ADC interpolation as the measured center fit.
    axis = joint.DEPTH_MM if len(grid)==len(joint.DEPTH_MM) else joint.LATERAL_DEPTH_MM
    W.require(axis[0]<=z<=axis[-1],'Stay inside the calibrated depth interval.')
    j = min(int(np.searchsorted(axis,z,side='right'))-1,len(axis)-2)
    u = (z-axis[j])/(axis[j+1]-axis[j])
    a = joint.shifted_samples(grid[j],onset)
    b = joint.shifted_samples(grid[j+1],onset)
    return joint.remove_quiet_tail((1-u)*a+u*b)


def solve(residual,columns):
    """Enumerate the linear pieces for four signed offsets. Fit each with box constraints."""
    design = np.column_stack([a.ravel() for a in columns])
    target = residual.ravel()
    # Orthogonal reduction retains the minimizer and the same constant residual.
    q,r = np.linalg.qr(design,mode='reduced')
    y = q.T@target
    trials = []
    for signs in product((0,1),repeat=4):
        indices = [2*i+s for i,s in enumerate(signs)]
        result = lsq_linear(r[:,indices],y,bounds=(0.,1.),method='bvls')
        signed = np.where(np.array(signs),EXTENT,-EXTENT)*result.x
        diff = target-design[:,indices]@result.x
        trials.append(dict(offsets_pitch=signed.tolist(),rms_codes=float(np.sqrt(np.mean(diff**2))),
                           success=bool(result.success),rank=int(np.linalg.matrix_rank(r[:,indices])),
                           at_limit=(result.active_mask>0).tolist()))
    return trials


def refine(mode,cells,templates,banks,volts):
    if not mode['optimizer_success']:
        return dict(status='original_unconverged')
    if any(c not in banks for c in cells):
        return dict(status='incomplete_calibration')
    onset = mode['onset_relative_to_trigger_ns']
    residual = joint.remove_quiet_tail(volts)/joint.digital._LSB_V
    columns = []
    for cell,position,energy in zip(cells,mode['site_positions_mm'],mode['site_energies_keV'],strict=True):
        z = position[2]
        scale = energy/joint.digital._LSB_V
        W.require(tuple(position[:2])==tuple(templates[cell].origin_mm),'Require measured center initialization.')
        residual -= scale*sample(templates[cell].center_v_per_keV,z,onset)
        columns.extend(scale*sample(grid,z,onset) for grid in banks[cell])
    trials = solve(residual,columns)
    baseline = float(np.sqrt(np.mean(residual**2)))
    out = dict(initial_rms_codes=baseline,trials=trials)
    if not all(row['success'] for row in trials):
        return dict(out,status='solver_unresolved')
    best = min(range(len(trials)),key=lambda j:trials[j]['rms_codes'])
    fit = trials[best]
    W.require(fit['rms_codes']<=baseline+1e-8,'The original centers are an included feasible solution.')
    if fit['rank']<4:
        return dict(out,status='rank_deficient',best=best)
    positions = [list(p) for p in mode['site_positions_mm']]
    for j,c in enumerate(cells):
        for axis in (0,1):
            positions[j][axis] += templates[c].pitch_mm*fit['offsets_pitch'][2*j+axis]
    return dict(out,status='estimated',best=best,positions_mm=positions)


def measured(row,window,templates,banks):
    """No source coordinates, deposit ancestry or reference order enter this fit."""
    W.require(row['adc_sha256']==window['adc_sha256'],'Bind the unchanged measured ADC window.')
    volts = inputs.window_volts(window['measured'])
    joint._check_adc(volts)
    results = []
    for choice in row['alternatives']:
        waveform = choice.get('waveform',{})
        modes = []
        if 'fit' in waveform:
            cells = list(map(tuple,choice['cells']))
            for mode in [waveform['fit'],*waveform['sampled_near_ties']]:
                modes.append(refine(mode,cells,templates,banks,volts))
            if 'initial_rms_codes' in modes[0]:
                W.require(np.isclose(modes[0]['initial_rms_codes'],waveform['global_adc_rms_codes'],rtol=1e-10,atol=1e-8),
                          'Reproduce the original center residual before fitting within strips.')
        results.append(dict(cells=choice['cells'],modes=modes))
    return dict(parent=row['parent'],component=row['component'],block=row.get('block'),mass=row['mass'],
                adc_sha256=row['adc_sha256'],alternatives=results)

def build(declaration,folder):
    cfg = read(declaration)
    for item in cfg['software']:
        bound(item)
    W.require(cfg['kind']==KIND+'_declaration','Use the original lateral calibration.')
    templates,banks,missing,source = corrections(cfg)
    sites,archive = read(source['sites']),read(source['archive'])
    inputs_ref = read(sites['declaration'])['measurements']
    windows = read(inputs_ref)
    producer = bind(Path(__file__))
    summary,parts = Counter(),[]
    items = [(key,ref,windows['columns'][key]) for key,ref in sites['columns'].items()]
    items.extend((archive['key'],ref,None) for ref in archive['parts'])
    for index,(key,ref,aux) in enumerate(items):
        path = folder/f'part-{index:03d}.json'
        if not path.exists():
            previous = read(ref)
            original = {}
            if aux:
                collection = read(aux)
                W.require(previous['measurements']==aux,'Keep the original recorded centered fits.')
                original = {(part,r['parent']):r for part in ('direct','complement')
                            for r in collection[part]['positive'] if r['status']=='triggered'}
            rows,counts = [],Counter()
            for event in previous['rows']:
                if event['status']!='conditional_positions':
                    continue
                window = original[event['component'],event['parent']] if aux else event
                row = measured(event,window,templates,banks)
                counts['parents'] += 1
                outcomes = [m['status'] for opt in row['alternatives'] for m in opt['modes']]
                counts.update(outcomes)
                counts['all_estimated' if outcomes and set(outcomes)=={'estimated'} else 'partial_or_unknown'] += 1
                rows.append(row)
            save(path,dict(producer=producer,declaration=declaration,source=ref,key=key,rows=rows,counts=counts))
        part = W.read(path)
        W.require(part['declaration']==declaration and part['producer']==producer and part['source']==ref
                  and part['key']==key,'Resume only the original measurement column.')
        parts.append(bind(path))
        summary.update(part['counts'])
        print(index,part['counts']['parents'],part['counts'].get('estimated',0),flush=True)
    W.require(summary['parents']==sites['counts']['conditional_positions']+archive['counts']['conditional_positions'],
              'Keep every original fitted parent, including missing corrections.')
    return dict(kind=KIND,declaration=declaration,producer=producer,sites=source['sites'],archive=source['archive'],
                cells=sorted(banks),unavailable_native_ids=missing,parts=parts,counts=summary,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep all measured fits.')
    out = build(bind(path),path.parent)
    save(target,out)
    print(out['counts'],len(out['cells']),len(out['unavailable_native_ids']))
