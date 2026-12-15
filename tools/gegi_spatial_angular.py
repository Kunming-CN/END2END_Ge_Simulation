"""Measured Compton alternatives and their signed angular residuals for finite or parallel sources."""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path

from gegi_incident_hypotheses import evaluate
from gegi_spatial_parallax import calibration
from gegi_spatial_inputs import W, bind, bound, read, save

KIND = 'gegi_spatial_angular_v1'
MODELS = ('center','transverse')


def direction(a,b):
    d = [x-y for x,y in zip(a,b,strict=True)]
    n = math.hypot(*d)
    return [x/n for x in d] if n else None


def opening(point,first,second,*,parallel=False):
    """Point is either detector-local mm or a vector toward a source at infinity."""
    sight = direction(point,[0.,0.,0.] if parallel else first)
    axis = direction(first,second)
    if not axis or not sight:
        return None
    dot = math.fsum(x*y for x,y in zip(sight,axis,strict=True))
    return math.degrees(math.acos(max(-1.,min(1.,dot))))


def orders(energies,lines):
    # This stage sees only the measured cell energies and the fixed line hypotheses.
    geometry = evaluate(energies,lines)
    cases = [('sum',geometry['observed_sum_full_absorption_orders'])]
    cases.extend((h['incident_energy_keV'],h['two_resolved_scatter_escape_orders'])
                 for h in geometry['incident_line_hypotheses'])
    for hypothesis,variants in cases:
        for item in variants:
            scatters = [item['first_scatter']] if hypothesis=='sum' else item['scatters']
            ok = all(s['nominally_admissible'] for s in scatters)
            if hypothesis!='sum':
                W.require(ok==item['nominally_admissible'],'Use both scatter constraints for escape.')
            yield dict(incident=hypothesis,order=list(item['site_index_order']),
                       raw_cosines=[s['raw_cosine'] for s in scatters],
                       half_angle_deg=scatters[0]['scatter_angle_deg'] if ok else None)


def measured(event,correction,lines):
    """No calibration position, photon track, physical label or source identity is an input."""
    status = event['status']
    W.require((correction is not None)==(status=='conditional_positions'),
              'Match all original conditional fits and only those fits.')
    choices = event['alternatives']
    if correction:
        W.require(correction['adc_sha256']==event['adc_sha256'] and len(correction['alternatives'])==len(choices),
                  'Match the original measured samples and pairing roster.')
    modes,branches = [],[]
    for i,choice in enumerate(choices):
        wf = choice.get('waveform',{})
        branch = dict(cells=choice['cells'],energy_status=choice['status'],fit_status=wf.get('status'))
        branches.append(branch)
        original = [wf['fit'],*wf['sampled_near_ties']] if 'fit' in wf else []
        if correction:
            revised = correction['alternatives'][i]
            W.require(revised['cells']==choice['cells'] and len(revised['modes'])==len(original),
                      'Pair the same cells and all fitted alternatives.')
        for j,old in enumerate(original):
            new = revised['modes'][j] if correction else dict(status='unavailable')
            positions = old['site_positions_mm'] if old['optimizer_success'] else None
            moved = new.get('positions_mm')
            if moved:
                W.require(positions and [v[2] for v in moved]==[p[2] for p in positions],
                          'The axial correction cannot change depth or order.')
            trial = new['trials'][new['best']] if moved else None
            energies = old['site_energies_keV']
            modes.append(dict(branch=i,mode=j,energies_keV=energies,onset_ns=old['onset_relative_to_trigger_ns'],
                              center=positions,transverse=moved,center_success=old['optimizer_success'],
                              transverse_status=new['status'],at_limit=trial['at_limit'] if trial else None,
                              orders=list(orders(energies,lines))))
    return dict(status=status,branches=branches,modes=modes)


def residuals(mark,point,model,*,parallel=False):
    """One entry per alternative, in the original pairing / mode / line / order sequence."""
    W.require(model in MODELS and len(point)==3 and all(math.isfinite(x) for x in point)
              and (not parallel or math.hypot(*point)>0),'Supply one position or a nonzero parallel direction.')
    for mode in mark['modes']:
        pair = mode[model]
        for item in mode['orders']:
            i,j = item['order']
            value = opening(point,pair[i],pair[j],parallel=parallel) if pair else None
            theta = item['half_angle_deg']
            yield dict(branch=mode['branch'],mode=mode['mode'],incident=item['incident'],first=i,
                       opening_deg=value,half_angle_deg=theta,
                       residual_deg=None if value is None or theta is None else value-theta)


def availability(mark,model):
    if mark['status']!='conditional_positions':
        return mark['status']
    if any(m[model] is None for m in mark['modes']):
        return 'incomplete_mode'
    if any(m[model][0]==m[model][1] for m in mark['modes']):
        return 'coincident_sites'
    return ('angular' if any(q['half_angle_deg'] is not None for m in mark['modes'] for q in m['orders'])
            else 'kinematically_empty')


def identity(row):
    return row['component'],row.get('block'),row['parent']


def join(events,offsets,lines,weight):
    index = {identity(r):r for r in offsets}
    W.require(len(index)==len(offsets),'Keep unique original transverse parents.')
    rows = []
    for r in events:
        key = identity(r)
        correction = index.pop(key,None)
        mass = r['mass'] if weight is None else weight
        W.require(not correction or correction['mass']==mass,'Keep each original parent weight.')
        mark = measured(r,correction,lines)
        states = {k:availability(mark,k) for k in MODELS}
        rows.append(dict(id=list(key),adc_sha256=r['adc_sha256'],mass=mass,states=states,**mark))
    W.require(not index,'No fitted measurement may be left behind.')
    return rows


def summarize(column,rows):
    counts = Counter(parents=len(rows),triggers=column['triggered'])
    totals = {}
    W.require(len({tuple(row['id']) for row in rows})==len(rows),'Keep each measured parent once.')
    for row in rows:
        counts['modes'] += len(row['modes'])
        for mode in row['modes']:
            counts['alternatives'] += len(mode['orders'])
            counts['admissible'] += sum(q['half_angle_deg'] is not None for q in mode['orders'])
    rest = counts['triggers']-counts['parents']
    remainder = column['trigger']-math.fsum(r['mass'] for r in rows)
    W.require(rest>=0 and ((not rest and abs(remainder)<1e-14) or (rest and remainder>0 and
              math.isclose(remainder,rest/column['n']))),'Reconcile trigger mass with both strata and all other triggers.')
    for model in MODELS:
        states = Counter(r['states'][model] for r in rows)
        mass = {state:math.fsum(r['mass'] for r in rows if r['states'][model]==state) for state in states}
        if rest:
            states['other_trigger'],mass['other_trigger'] = rest,remainder
        W.require(sum(states.values())==counts['triggers'] and math.isclose(math.fsum(mass.values()),column['trigger']),
                  'Count a measured parent once per position model.')
        totals[model] = dict(counts=states,mass=mass)
        counts[model] = states['angular']
    return dict(counts=counts,trigger_mass=column['trigger'],unknown_mass=column['unknown'],models=totals)


def build(declaration,folder):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    initial = read(cfg['inventory_axes'])
    previous = read(initial['declaration'])
    axes = read(previous['axes'])
    links = dict(sites=axes['sites'],archive=axes['archive'],background=previous['background'])
    bg = read(links['background'])
    W.require(cfg['kind']==KIND+'_declaration' and initial['donors']==bg['donors'],
              'Use the same isolated first-trigger columns for both spatial models.')
    source,geometry,locations,cobalt,background = calibration(links)
    sites,archive = read(links['sites']),read(links['archive'])
    lines = sites['settings']['incident_energies_keV']
    source_ref = read(bg['declaration'])['source']
    inputs = list(sites['columns'].items())+[(archive['key'],p) for p in archive['parts']]
    offsets = {key:[] for key in cobalt}
    for link,(key,ref) in zip(axes['parts'],inputs,strict=True):
        part = read(link)
        W.require(part['source']==ref and part['key']==key,'Preserve the exact centered and transverse pair.')
        offsets[key].extend(part['rows'])
    columns = dict(cobalt)
    bg_keys = []
    for j,col in enumerate(background):
        key = f'ba{j}'
        bg_keys.append(key)
        columns[key] = col
        offsets[key] = [r for donor in col['key'] for r in initial['columns'][donor]['rows']]
    totals,results = Counter(),{}
    producer = bind(Path(__file__))
    for i,(key,col) in enumerate(columns.items()):
        path = folder/f'column-{i:02d}.json'
        if not path.exists():
            rows = join(col['rows'],offsets[key],lines,1/col['n'] if key in bg_keys else None)
            save(path,dict(key=key,declaration=declaration,producer=producer,rows=rows))
        part = W.read(path)
        W.require(part['key']==key and part['producer']==producer and part['declaration']==declaration
                  and len(part['rows'])==len(col['rows']),'Resume only the original measured column.')
        report = summarize(col,part['rows'])
        totals.update(report['counts'])
        results[key] = dict(part=bind(path),**report)
    return dict(kind=KIND,producer=producer,declaration=declaration,columns=results,counts=totals,
                source=source_ref,roster=source['roster'],locations_mm=locations,background=bg_keys,
                poses_mm=geometry['poses_mm'],rotation_y_deg=geometry['rotation_y_deg'],
                lines_keV=lines,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep the original angular responses.')
    result = build(bind(path),path.parent)
    save(target,result)
    print(result['counts'])
