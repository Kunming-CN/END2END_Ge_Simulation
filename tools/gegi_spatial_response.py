"""Calibrate the relation between measured cell pairs and archived photon interactions."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import math
from pathlib import Path

from gegi_spatial_history import MATCH_MM, W, bind, bound, read, save

KIND = 'gegi_spatial_response_v1'


def delta(a,b):
    return [x-y for x,y in zip(a,b,strict=True)]


def angle(source,first,second):
    """Opening angle at the first vertex, measured from the backward photon axis."""
    a,b = delta(source,first),delta(first,second)
    den = math.hypot(*a)*math.hypot(*b)
    if not den:
        return None
    dot = math.fsum(x*y for x,y in zip(a,b,strict=True))/den
    return math.degrees(math.acos(max(-1.,min(1.,dot))))


def geometry(source,alternative,points,estimated):
    a,b = points
    c,d = estimated
    exact = angle(source,a,b)
    shifted = angle(alternative,a,b)
    measured = angle(source,c,d)
    lateral = angle(source,[*c[:2],a[2]],[*d[:2],b[2]])
    depth = angle(source,[*a[:2],c[2]],[*b[:2],d[2]])
    if None in (exact,shifted,measured):
        return None
    return dict(opening_deg=exact,alternate_deg=shifted,measured_deg=measured,
                separation_mm=math.dist(a,b),position_error_mm=[math.dist(a,c),math.dist(b,d)],
                lever_deg=abs(exact-shifted),error_deg=abs(exact-measured),
                fixed_xy_error_deg=None if lateral is None else abs(exact-lateral),
                fitted_z_error_deg=None if depth is None else abs(exact-depth))


def classify(row,event,source,alternative):
    """Truth is used only to describe an already saved measurement."""
    h = row['history']
    out = {k:row[k] for k in ('component','parent','block','mass','both')}
    ids = h['active']
    origins = [h['primary_steps'][str(i)] for i in ids]
    tids = {g['tid'] for g in origins}
    cells = defaultdict(Counter)
    for step in h['ledger']:
        if step['origin'] is not None:
            cells[step['origin']][tuple(step['cell'])] += step['energy_keV']
    out.update(origins=len(ids),photons=len(tids),collections=len(h['collections']),
               secondary_keV=math.fsum(s['energy_keV'] for s in h['ledger'] if s['secondary_photon']),
               unassigned_keV=h['unassigned_keV'],adc_sha256=event['adc_sha256'])
    if h['unassigned_keV']:
        return dict(out,status='incomplete_ancestry')
    if len(tids)>1:
        return dict(out,status='multiple_photons')
    if len(origins)!=2:
        return dict(out,status='single_origin' if len(origins)==1 else 'multiple_origins')
    tid, = tids
    root = h['roots'][str(tid)]
    a,b = origins
    W.require(math.dist(source,root['birth_mm'])<=MATCH_MM,'Match detector-local source and transport frame.')
    names = [sorted({c['process'] or 'unknown' for c in g['children']}) for g in origins]
    out.update(track=tid,line=root['line'],processes=names,origin_rows=ids)
    if names[0]!=['compt'] or names[1] not in (['compt'],['phot']):
        return dict(out,status='other_or_unresolved_process')
    if (root['steps'][:2]!=ids or a['pre_ns']>=b['pre_ns']
            or math.dist(a['post_mm'],b['pre_mm'])>MATCH_MM):
        return dict(out,status='nonconsecutive_or_gap')
    if any(len(cells[i])!=1 for i in ids):
        return dict(out,status='split_collection')
    pair = [next(iter(cells[i])) for i in ids]
    if pair[0]==pair[1]:
        return dict(out,status='same_cell')
    out['ordered_cells'] = pair
    matches = [(i,branch) for i,branch in enumerate(event['alternatives'])
               if sorted(map(tuple,branch['cells']))==sorted(pair)]
    if len(matches)!=1:
        return dict(out,status='pair_absent_or_ambiguous')
    index,branch = matches[0]
    wf = branch.get('waveform',{})
    if 'fit' not in wf or not wf['fit']['optimizer_success']:
        return dict(out,status='pair_not_fitted')
    order = [branch['cells'].index(list(cell)) for cell in pair]
    points = [g['post_mm'] for g in origins]
    # Retain the original waveform optimum and every stored near tie.
    modes = []
    for mode in [wf['fit'],*wf['sampled_near_ties']]:
        positions = [mode['site_positions_mm'][j] for j in order]
        modes.append(geometry(source,alternative,points,positions))
    out.update(physical_points_mm=points,branch=index,order=order,mode_geometry=modes,
               adc_rms=wf['global_adc_rms_codes'])
    return dict(out,status='paired_geometry' if modes[0] else 'undefined_geometry')


def median(samples):
    if not samples:
        return None
    target = math.fsum(w for _,w in samples)/2
    cumulative = 0.
    for value,w in sorted(samples):
        cumulative += w
        if cumulative>=target:
            return value


def summarize(rows,reference):
    counts = Counter(r['status'] for r in rows)
    mass = {key:math.fsum(r['mass'] for r in rows if r['status']==key) for key in counts}
    selected = [r for r in rows if r['status']=='paired_geometry']
    known = reference['groups']['comparable']
    W.require(len(rows)==known['count'] and math.isclose(math.fsum(mass.values()),known['mass'],rel_tol=1e-12),
              'Keep the original source weights and all measured alternatives.')
    stats = {}
    for name in ('lever_deg','error_deg','fixed_xy_error_deg','fitted_z_error_deg','separation_mm'):
        samples = [(r['mode_geometry'][0][name],r['mass']) for r in selected if r['mode_geometry'][0][name] is not None]
        stats[name] = dict(n=len(samples),mass=math.fsum(w for _,w in samples),median=median(samples))
    return dict(counts=counts,mass=mass,comparable=known,trigger=reference['groups']['triggers'],
                unknown_mass=reference['unknown_mass'],paired=stats)


def build(declaration):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    histories = read(cfg['histories'])
    cascade = read(read(histories['declaration'])['cascade'])
    parallax = read(read(cascade['declaration'])['parallax'])
    original = read(parallax['declaration'])
    sites,archive = read(original['sites']),read(original['archive'])
    W.require(cfg['kind']==KIND+'_declaration' and histories['kind']=='gegi_spatial_history_v1',
              'Use the frozen spatial histories.')
    endpoints = {}
    for view in parallax['views']:
        for j,p in enumerate(view['projections'][:2]):
            key = p['column']
            pair = [view['local_mm'][j],view['local_mm'][1-j]]
            W.require(endpoints.setdefault(key,pair)==pair,'Preserve local endpoints under reversal.')
    originals = {key:{(r['component'],r['parent']):r for r in read(ref)['rows']}
                 for key,ref in sites['columns'].items()}
    columns = defaultdict(list)
    for ref in histories['parts']:
        chunk = read(ref)
        key = chunk['key']
        records = chunk['rows']
        if key==archive['key']:
            block, = {r['block'] for r in records}
            events = {(r['component'],r['parent']):r for r in read(archive['parts'][block])['rows']}
        else:
            events = originals[key]
        for record in records:
            r = events.pop((record['component'],record['parent']))
            W.require(r.get('block')==record['block'] and r['mass']==record['mass']
                      and r['status']=='conditional_positions','Keep the exact measured calibration row.')
            columns[key].append(classify(record,r,*endpoints[key]))
    result = {}
    W.require(columns.keys()==cascade['columns'].keys()==endpoints.keys(),'Preserve every position.')
    for key,rows in columns.items():
        W.require(len({(r['component'],r['block'],r['parent']) for r in rows})==len(rows),
                  'Retain one weight per original parent.')
        source,alternative = endpoints[key]
        result[key] = dict(source_mm=source,alternate_mm=alternative,rows=rows,
                           summary=summarize(rows,cascade['columns'][key]))
    return dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,columns=result,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep the original response.')
    out = build(bind(path))
    save(target,out)
    for key,column in out['columns'].items():
        summary = column['summary']
        print(key,summary['counts'].get('paired_geometry',0),[v['median'] for v in summary['paired'].values()])
