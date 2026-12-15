"""Apply the same measured two-cell reduction to the initial Ba inventory."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

from gegi_spatial_archive import W, bind, bound, eligible, inputs, read, recover, save, sites

KIND = 'gegi_spatial_background_v1'


def build(declaration):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    fitted = read(cfg['sites'])
    settings = read(fitted['declaration'])
    measurements = read(settings['measurements'])
    template_ref = read(measurements['declaration'])['template']
    template = read(template_ref)
    source = read(cfg['source'])
    aligned = read(source['aligned'])
    geom = read(aligned['geometry'])
    matrix = read(geom['matrix'])
    initial = read(matrix['inventory_location'])
    inventory = read(initial['inventory'])
    schedule = read(inventory['schedule'])
    current = read(inventory['native'])
    old = read(initial['readout'])
    ref, = matrix['parts']['barium']
    marked = read(ref)
    manifest,templates,_,digest = sites.calibration.load(bound(settings['center']))
    plan = read(current['plan'])
    W.require(cfg['kind']==KIND+'_declaration' and fitted['producer']==bind(Path(sites.__file__))
              and measurements['producer']==bind(Path(inputs.__file__)) and settings['center']['sha256']==digest
              and manifest['channels']==plan['native_channels']
              and manifest['native_response_identity']==plan['native_response_identity']
              and marked['native']==old['native']==inventory['native'] and marked['readout']==initial['readout']
              and marked['declaration']==matrix['declaration'] and source['donors']==geom['donors']
              and read(read(matrix['declaration'])['fixed'])['declaration']==template_ref==aligned['template']
              and template['noise_seed'] is None and template['phase_ns']==0 and template['trigger_profile']=='standard',
              'Use the original Ba inventory, Ge response and isolated readout.')
    neighbors = inputs.dual._strip_neighbors(manifest['channels'])
    energies = {(r['block'],r['id']):r for r in marked['rows']}
    by_view = {}
    counts = Counter()
    for block,census in current['census'].items():
        view = schedule['views'][block]['view']
        n = census['deaths']
        W.require(n==source['ba'][view]['n']==census['zeros']+census['positive'] and view not in by_view,
                  'Preserve every initial Ba death and its own exposure.')
        by_view[view] = dict(block=block,denominator=n,rows=[],counts=Counter(silent=census['zeros']),other_positive=[])
    W.require(by_view.keys()==source['ba'].keys()=={v for group in source['donors'] for v in group}
              and len(energies)==len(marked['rows']),'Keep the fixed donor groups and measured energies.')
    with ExitStack() as stack:
        store,groups = inputs.open_store(stack,inventory['native'],plan)
        for first in old['rows']:
            block,parent = first['block'],first['id']
            col = by_view[schedule['views'][block]['view']]
            row = groups.pop((block,parent))
            W.require(first['native_status']==row['native_status']
                      and row['native_qualified']==(first['triggered'] is not None),'Preserve all unresolved currents.')
            if first['triggered']:
                energy = energies.pop((block,parent))
                W.require(first['adc_sha256']==energy['adc_sha256'],'Input waveform differs from energy calibration.')
                first = dict(first,**energy)
            status = eligible(first)
            if status=='eligible':
                measured = recover(store,row,first,manifest['channels'],neighbors,template)
                result = sites.reconstruct(measured,templates,settings['lines_keV'])
                status = result['status']
                col['rows'].append(dict(component='inventory',parent=parent,block=block,event_id=row['event_id'],
                                        adc_sha256=first['adc_sha256'],measured=measured,**result))
            else:
                col['other_positive'].append([parent,status])
            col['counts'][status] += 1
        W.require(not groups and not energies,'A native group or a measured energy was lost.')
    for key,col in by_view.items():
        c = col['counts']
        n = col['denominator']
        prior = source['ba'][key]
        W.require(sum(c.values())==n and c['unknown']==prior['unknown']
                  and n-c['silent']-c['quiet']-c['unknown']==len(prior['marks']),
                  'Preserve all first triggers and unresolved outcomes.')
        counts.update(c)
    return dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),counts=counts,
                columns=by_view,donors=source['donors'],scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep original initial-inventory results.')
    out = build(bind(path))
    save(target,out)
    print(out['counts'])
