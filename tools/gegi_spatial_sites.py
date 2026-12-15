"""Measured two-cell positions and conditional finite-vertex cones from isolated ADC windows."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import gegi_adc_topology as topology
import gegi_candidate_shared_topology as shared
import gegi_digital_pairs as pairs
import gegi_incident_geometry as incidence
import gegi_joint_calibration as calibration
import gegi_spatial_inputs as inputs
from gegi_spatial_inputs import W, bind, bound, joint, read, save

KIND = 'gegi_spatial_sites_v1'


def hypotheses(measured):
    """Keep the measured pairings, including the reasons an allocation is unavailable."""
    xs,ys = measured['x_collecting_strips'],measured['y_collecting_strips']
    shape = len(xs),len(ys)
    collectors = measured['collectors']
    if shape in shared.SHARED_SHAPES:
        allocation = shared.split_energy(measured,collectors)
        yield dict(kind='shared',status=allocation['status'],cells=allocation['cells'],
                   shared_contact_id=allocation['shared_contact_id'],energies_keV=allocation['site_energies_keV'])
    elif shape==(2,2):
        hits = {x['contact_id']:x['slow_energy_keV'] for x in collectors}
        for pairing in pairs.energy_pairings(xs,ys,hits):
            sites = pairing['sites']
            yield dict(kind='distinct',index=pairing['index'],
                       status='energy_qualified' if pairing['energy_compatible'] else 'energy_incompatible',
                       cells=[(s['x_contact_id'],s['y_contact_id']) for s in sites],
                       energies_keV=[s['energy_keV'] for s in sites],
                       face_differences_keV=[s['x_minus_y_energy_keV'] for s in sites])


def add_geometry(fit,lines):
    """Store every fitted mode. Never infer an isotope or first interaction."""
    if not fit['optimizer_success']:
        return
    energies = fit['site_energies_keV']
    positions = fit['site_positions_mm']
    sites = [dict(energy_keV=e,position_mm=p) for e,p in zip(energies,positions,strict=True)]
    geometry = incidence.escape_geometry(energies,lines,positions)
    for order in geometry['observed_sum_full_absorption_orders']:
        i,j = order['site_index_order']
        order['cone'] = shared.compton.cone(sites[i],sites[j])
    fit['geometry'] = geometry


def reconstruct(measured,templates,lines):
    """This interface receives only electronics observables and the fixed calibration."""
    shape = [len(measured[k+'_collecting_strips']) for k in ('x','y')]
    out = dict(shape=shape,alternatives=[])
    if not measured['qualified']:
        return dict(out,status='unqualified_energy')
    if shape==[1,1]:
        return dict(out,status='single_measured_cell')
    if max(shape)>2 or min(shape)<1:
        return dict(out,status='outside_two_cell_model')
    if 'window_sha256' not in measured:
        return dict(out,status='missing_window')
    volts = inputs.window_volts(measured)
    joint._check_adc(volts)
    for branch in hypotheses(measured):
        if branch['status']=='energy_qualified':
            fit = topology.fit_flow(branch['cells'],templates,volts,energies=branch['energies_keV'])
            if 'fit' in fit:
                for mode in [fit['fit'],*fit['sampled_near_ties']]:
                    add_geometry(mode,lines)
            branch['waveform'] = fit
        out['alternatives'].append(branch)
    status = [a['waveform']['status'] for a in out['alternatives'] if 'waveform' in a]
    if not status:
        return dict(out,status='no_qualified_allocation')
    if all(s=='scored' for s in status):
        return dict(out,status='conditional_positions')
    return dict(out,status='incomplete_alternatives')


def measure_column(column,templates,lines):
    counts = Counter()
    rows = []
    for component in ('direct','complement'):
        for event in column[component]['positive']:
            if event['status']!='triggered':
                continue
            result = reconstruct(event['measured'],templates,lines)
            counts[result['status']] += 1
            rows.append(dict(component=component,parent=event['parent'],adc_sha256=event['adc_sha256'],
                             mass=event['mass'],**result))
    W.require(len(rows)==column['counts']['triggered'],'Retain every original first trigger once.')
    return dict(rows=rows,counts=counts)


def build(declaration,folder):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    data = read(cfg['measurements'])
    original = read(data['declaration'])
    manifest,templates,_,digest = calibration.load(bound(cfg['center']))
    plan = read(read(data['native']['direct'])['plan'])
    identity = plan['native_response_identity']
    expected = dict({k:identity[k] for k in calibration.FIELD_KEYS},
                    digital_timing_sha256=joint.digital.TIMING_SHA256,digital_profile_sha256=joint.digital.PROFILE_SHA256)
    W.require(cfg['kind']==KIND+'_declaration' and data['kind']==inputs.KIND
              and data['producer']==bind(Path(inputs.__file__)) and original['center']==cfg['center']
              and manifest['native_response_identity']==identity and manifest['identity']==expected
              and manifest['channels']==plan['native_channels'] and digest==cfg['center']['sha256']
              and data['sample_ns']==joint.SAMPLE_NS.tolist() and data['volts_per_code']==joint.digital._LSB_V
              and data['contact_ids']==list(joint.digital.CONTACT_IDS),
              'Match the exact field, charge model, ADC clock, geometry and calibration.')
    settings = incidence.hypotheses.configuration(cfg['lines_keV'])
    producer = bind(Path(__file__))
    columns,counts = {},Counter()
    for key,ref in data['columns'].items():
        path = folder/('sites-'+key+'.json')
        if not path.exists():
            result = measure_column(read(ref),templates,settings['incident_energies_keV'])
            save(path,dict(declaration=declaration,producer=producer,measurements=ref,**result))
        item = W.read(path)
        W.require(item['declaration']==declaration and item['measurements']==ref and item['producer']==producer,
                  'Use the original measured column, hypotheses and templates.')
        columns[key] = bind(path)
        counts.update(item['counts'])
        print(key,item['counts'],flush=True)
    W.require(sum(counts.values())==data['counts']['triggered'],'Keep every response in the denominator.')
    return dict(kind=KIND,declaration=declaration,producer=producer,settings=settings,columns=columns,
                counts=counts,calibrated_cells=len(templates),scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',required=True,type=Path)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Use a fresh local site result.')
    result = build(bind(path),path.parent)
    save(dest,result)
    print(result['counts'])
