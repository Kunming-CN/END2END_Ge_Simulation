"""Conditional site fits on measured continuous windows with free electronics states."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import product
from pathlib import Path

import numpy as np

import gegi_spatial_samples as samples
import gegi_spatial_sites as sites
from gegi_spatial_inputs import W, bind, bound, joint, read, save

KIND = 'gegi_spatial_stream_positions_v1'
digital = joint.digital
TAUS = (digital._TAU,digital._BANDWIDTH_TAU)
# Earlier completed currents contribute two arbitrary signed amplitudes per contact.
POLES = np.exp(-(joint.SAMPLE_NS[:,None]-joint.SAMPLE_NS[0])/np.asarray(TAUS))
RESIDUAL = np.linalg.qr(POLES,mode='complete')[0][:,2:]


def fit(cells,energies,templates,volts,lines):
    missing = [cell for cell in cells if cell not in templates]
    if missing:
        return dict(status='missing_center_template',missing_cells=missing)
    joint._check_adc(volts)
    n = len(cells)
    centers = joint._interpolators([templates[c] for c in cells],slice(None),(False,)*n)
    low,high = joint.DEPTH_MM[[0,-1]]
    bounds = ([low]*n+[joint.SHIFT_LIMIT_NS[0]],[high]*n+[joint.SHIFT_LIMIT_NS[1]])

    def difference(point):
        analog = sum(e*center([z])[0] for z,e,(center,_) in zip(point[:n],energies,centers,strict=True))
        return volts-joint.shifted_samples(analog,point[n])

    def residual(point):
        return ((difference(point)@RESIDUAL)/joint.NOISE_RMS_V).ravel()

    grid = (np.asarray((*z,t)) for z,t in product(product((-4.,0.,4.),repeat=n),(-15.,5.)))
    starts = sorted(grid,key=lambda p:np.linalg.norm(residual(p)))[:3]
    best,ties,diagnostics = joint._best_refinement(residual,starts,bounds,np.asarray([5.]*n+[20.]))

    def details(mode):
        delta = difference(mode.x)
        coeff = np.linalg.lstsq(POLES,delta.T,rcond=None)[0].T
        projected = delta-coeff@POLES.T
        W.require(np.allclose(projected,delta@RESIDUAL@RESIDUAL.T,rtol=1.e-10,atol=1.e-12),
                  'Explicit two-pole subtraction must match the profiled residual.')
        row = dict(site_energies_keV=energies,
                   site_positions_mm=[[*templates[c].origin_mm,float(z)] for c,z in zip(cells,mode.x[:n],strict=True)],
                   onset_relative_to_trigger_ns=float(mode.x[n]),optimizer_success=bool(mode.success),
                   boundary_parameters=[i for i,x in enumerate(mode.x)
                                        if min(x-bounds[0][i],bounds[1][i]-x)<=joint.BOUNDARY_TOLERANCE],
                   pole_amplitudes_V=coeff.tolist(),
                   projected_rms_V=float(np.sqrt(np.mean(projected**2))),
                   same_model_without_poles_rms_V=float(np.sqrt(np.mean(delta**2))))
        if n==2:
            sites.add_geometry(row,lines)
        return row

    return dict(status='scored' if best.success else 'optimizer_unconverged',optimizer=diagnostics,
                fit=details(best),sampled_near_ties=[details(m) for m in ties if m is not best])


def reconstruct(event,shared,codes,templates,lines):
    measured = event['measured']
    xs,ys = measured['x_collecting_strips'],measured['y_collecting_strips']
    shape = (len(xs),len(ys))
    row = dict(id=event['id'],window_span=event['window_span'],shape=shape,alternatives=[])
    if event['rejection'] is not None:
        return dict(row,status='rejected_rise')
    if event['window_status']!='captured':
        return dict(row,status='missing_window')
    if event['id'] in shared:
        return dict(row,status='shared_context_unresolved')
    if not measured['qualified']:
        return dict(row,status='unqualified_energy')
    if np.any((codes==digital._ADC_MIN)|(codes==digital._ADC_MAX)):
        return dict(row,status='rail_sample')
    if shape==(1,1):
        branches = [dict(kind='single',status='energy_qualified',cells=[(xs[0],ys[0])],
                         energies_keV=[measured['energy_keV']])]
    elif shape in ((1,2),(2,1),(2,2)):
        branches = list(sites.hypotheses(measured))
    else:
        return dict(row,status='outside_two_cell_model')
    row['alternatives'] = branches
    states = []
    for branch in branches:
        if branch['status']=='energy_qualified':
            branch['waveform'] = fit(branch['cells'],branch['energies_keV'],templates,codes*digital._LSB_V,lines)
            states.append(branch['waveform']['status'])
    if not states:
        return dict(row,status='no_qualified_allocation')
    return dict(row,status='conditional_positions' if all(r=='scored' for r in states) else 'incomplete_alternatives')


def measure(view,templates,lines):
    _,codes = samples.unpack(view)
    shared = {i for span in view['overlap'] if len(span['ids'])>1 for i in span['ids']}
    rows = []
    indices = np.asarray(view['indices'])
    for event in view['events']:
        a,b = indices.searchsorted(event['window_span'])
        rows.append(reconstruct(event,shared,codes[:,a:b],templates,lines))
    return dict(rows=rows,counts=Counter(r['status'] for r in rows),status=view['status'],
                committed=view['committed'],count=view['count'],input_watermark_ns=view['input_watermark_ns'])


def build(declaration):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    raw = read(cfg['samples'])
    manifest,templates,_,digest = sites.calibration.load(bound(cfg['center']))
    W.require(cfg['kind']==KIND+'_declaration' and raw['kind']==samples.KIND
              and raw['contact_ids']==list(digital.CONTACT_IDS) and raw['sample_period_ns']==digital._DT
              and raw['volts_per_code']==digital._LSB_V and cfg['center']['sha256']==digest
              and cfg['native_response_identity']==manifest['native_response_identity']
              and cfg['native_channels']==manifest['channels']
              and raw['digital_profile_sha256']==manifest['identity']['digital_profile_sha256']==digital.PROFILE_SHA256
              and raw['digital_timing_sha256']==manifest['identity']['digital_timing_sha256']==digital.TIMING_SHA256,
              'Match the measured channels, fields, calibration, timing and voltage scale.')
    settings = sites.incidence.hypotheses.configuration(cfg['lines_keV'])
    views = {k:measure(raw['views'][k],templates,settings['incident_energies_keV']) for k in samples.POSES}
    return dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),settings=settings,views=views,
                taus_ns=TAUS,sample_ns=joint.SAMPLE_NS.tolist(),profiled_coordinates_per_contact=RESIDUAL.shape[1],
                counts=sum((v['counts'] for v in views.values()),Counter()),scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',required=True,type=Path)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Use a fresh local position result.')
    result = build(bind(path))
    save(dest,result)
    print(result['counts'])
