"""Score frozen waveform-only transverse estimates on the unchanged two-site calibration subset."""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path

from gegi_spatial_response import W, bind, bound, geometry, median, read, save

KIND = 'gegi_spatial_axis_result_v1'


def score(row,measurement,source,alternate):
    W.require(row['mass']==measurement['mass'] and row['adc_sha256']==measurement['adc_sha256'],
              'Keep the paired original signal and parent weight.')
    branch = measurement['alternatives'][row['branch']]
    order = row['order']
    W.require([branch['cells'][j] for j in order]==row['ordered_cells']
              and len(branch['modes'])==len(row['mode_geometry']),'Use every original branch mode in the reference order.')
    results = []
    for mode,previous in zip(branch['modes'],row['mode_geometry'],strict=True):
        record = dict(status=mode['status'])
        if mode['status']=='estimated' and previous:
            points = [mode['positions_mm'][j] for j in order]
            current = geometry(source,alternate,row['physical_points_mm'],points)
            if not current:
                record['status'] = 'undefined_geometry'
            else:
                fit = mode['trials'][mode['best']]
                W.require(current['lever_deg']==previous['lever_deg']
                          and current['fitted_z_error_deg']==previous['fitted_z_error_deg'],
                          'Hold the physical geometry and fitted depths fixed.')
                record.update(before_deg=previous['error_deg'],after_deg=current['error_deg'],
                              before_xy_deg=previous['fixed_xy_error_deg'],after_xy_deg=current['fixed_xy_error_deg'],
                              shift_deg=previous['lever_deg'],before_codes=mode['initial_rms_codes'],
                              after_codes=fit['rms_codes'],boundary=any(fit['at_limit']))
        elif not previous:
            record['status'] = 'missing_original_geometry'
        results.append(record)
    return dict(component=row['component'],block=row['block'],parent=row['parent'],mass=row['mass'],modes=results)


def summarize(rows):
    outcomes = Counter()
    weights = Counter()
    samples = [r['modes'][0]|{'mass':r['mass']} for r in rows]
    known = []
    for r in samples:
        status = r['status']
        if status=='estimated':
            known.append(r)
            status = 'improved' if r['after_deg']<r['before_deg'] else 'worse' if r['after_deg']>r['before_deg'] else 'equal'
        outcomes[status] += 1
        weights[status] += r['mass']
    def value(k):
        return median([(r[k],r['mass']) for r in known if r[k] is not None])
    medians = {k:value(k) for k in ('shift_deg','before_deg','after_deg','before_xy_deg','after_xy_deg',
                                    'before_codes','after_codes')}
    return dict(n=len(rows),estimated=len(known),boundary=sum(r['boundary'] for r in known),
                counts=outcomes,mass=weights,estimated_mass=math.fsum(r['mass'] for r in known),
                medians=medians)

def build(declaration):
    cfg = read(declaration)
    for item in cfg['software']:
        bound(item)
    fitted,reference = read(cfg['axes']),read(cfg['reference'])
    histories = read(read(reference['declaration'])['histories'])
    cascade = read(read(histories['declaration'])['cascade'])
    study = read(read(cascade['declaration'])['parallax'])
    scope = read(study['declaration'])
    W.require(cfg['kind']==KIND+'_declaration' and fitted['kind']=='gegi_spatial_axes_v1'
              and fitted['sites']==scope['sites'] and fitted['archive']==scope['archive'],
              'Keep the frozen measurements and reference columns.')
    selected = {}
    for key,column in reference['columns'].items():
        for r in column['rows']:
            if r['status']=='paired_geometry':
                selected[key,r['component'],r['block'],r['parent']] = r
    results = {k:[] for k in reference['columns']}
    for link in fitted['parts']:
        part = read(link)
        key = part['key']
        col = reference['columns'][key]
        for r in part['rows']:
            old = selected.pop((key,r['component'],r['block'],r['parent']),None)
            if old is not None:
                results[key].append(score(old,r,col['source_mm'],col['alternate_mm']))
    W.require(not selected,'Retain all reference pairs.')
    columns = {}
    for key,rows in results.items():
        summary = summarize(rows)
        baseline = reference['columns'][key]['summary']
        W.require(summary['n']==baseline['counts'].get('paired_geometry',0)
                  and math.isclose(math.fsum(summary['mass'].values()),baseline['mass'].get('paired_geometry',0.)),
                  'Preserve reference counts, unavailable cases and physical weights.')
        columns[key] = dict(summary=summary,rows=rows)
    return dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,columns=columns,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep every original response.')
    out = build(bind(path))
    save(target,out)
    for k,col in out['columns'].items():
        v = col['summary']
        print(k,v['estimated'],v['boundary'],v['medians']['before_deg'],v['medians']['after_deg'])
