"""Collect only missing on-axis displacements for the measured strip cells."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

import gegi_blind_native as native
import scenario_workflow as W

KIND = 'gegi_spatial_lateral_native_v1'


def bound(ref):
    path = (W.ROOT/ref['ref']).resolve()
    W.require(path.is_relative_to(W.ROOT) and W.sha(path)==ref['sha256'],'Keep the original calibration inputs.')
    return path


def read(ref):
    return W.read(bound(ref))


def axes():
    for x in native.FRACTIONS:
        for y in native.FRACTIONS:
            if (x==0.)!=(y==0.):
                for z in native.DEPTHS:
                    yield x,y,z


def prepare(path):
    cfg = W.read(path)
    for ref in cfg['software']:
        bound(ref)
    W.require(cfg['kind']==KIND+'_declaration','Use the measured lateral calibration declaration.')
    fitted = read(cfg['sites'])
    settings = read(fitted['declaration'])
    center = settings['center']
    with np.load(bound(center),allow_pickle=False) as data:
        manifest = json.loads(data['manifest_utf8'].tobytes())
    previous = read(cfg['existing'])
    base = read(cfg['existing_plan'])
    W.require(previous['plan_sha256']==cfg['existing_plan']['sha256'] and base['center_calibration']==center
              and base['injection_energy_keV']==native.ENERGY_KEV
              and previous['native_response_identity']==manifest['native_response_identity'],
              'Keep the same corrected center, drift settings and injection energy.')
    archive = read(cfg['archive'])
    W.require(read(archive['declaration'])['sites']==cfg['sites'],'Use the same archived spatial measurement.')
    original = {tuple(r['cell']) for r in previous['records'] if r['role']=='training'}
    present = {(tuple(r['cell']),tuple(r['coordinates'])) for r in previous['records'] if r['role']=='training'}
    cells = set()
    coverage = Counter()
    for ref in [*fitted['columns'].values(),*archive['parts']]:
        for row in read(ref)['rows']:
            if row['status']!='conditional_positions':
                continue
            pairs = [list(map(tuple,c['cells'])) for c in row['alternatives'] if 'fit' in c.get('waveform',{})]
            cells.update(cell for pair in pairs for cell in pair)
            coverage[str(max(sum(c in original for c in pair) for pair in pairs))] += 1
    W.require(cells<=set(map(tuple,manifest['calibrated_cells'])),'Use only measured, calibrated crossings.')
    points = [dict(role='training',cell=list(cell),coordinates=list(point)) for cell in sorted(cells)
              for point in axes() if (cell,point) not in present]
    W.require(points and len(points)==cfg['missing_groups'],'The measured support or stored coverage changed.')
    output = path.parent/'native'
    output.mkdir()
    request = native.mixed.native_request(output,len(points),response_mode='native_signals_only_v1',
                                        drift_cap_ns=1000.,corrected_native=True)
    active = native.admission.native_response_identity(W.read(request),
                        field_precision_bits=manifest['native_response_identity']['field_precision_bits'])
    W.require(active==previous['native_response_identity'],'The cached field and native solver must match.')
    plan = dict(kind=native.KIND,points=points,injection_energy_keV=native.ENERGY_KEV,center_calibration=center,
                native_request_sha256=W.sha(request),source_sha256={p.name:W.sha(p) for p in
                (Path(native.__file__),Path(__file__))},scope=cfg['scope'],coverage_before=dict(coverage),
                declaration=dict(ref=path.relative_to(W.ROOT).as_posix(),sha256=W.sha(path)),
                measured_cells=[list(c) for c in sorted(cells)])
    native.mixed.candidates.write_new(output/'plan.json',plan)
    return dict(groups=len(points),reuse=len(cells)*len(list(axes()))-len(points),coverage=coverage)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('prepare','collect'))
    parser.add_argument('--declaration',type=Path,required=True)
    args = parser.parse_args()
    path = args.declaration.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local'),'Keep the native calibration under .local.')
    if args.stage=='prepare':
        print(prepare(path))
    else:
        folder = path.parent/'native'
        W.require(bound(W.read(folder/'plan.json')['declaration'])==path,'Keep the frozen lateral plan.')
        result = native.collect(folder)
        print(result['counts'],result['elapsed_seconds'])
