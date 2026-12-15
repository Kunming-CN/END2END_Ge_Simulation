"""Export unlabeled angular observations from independent isolated GeGI first triggers."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from pathlib import Path

import gegi_observation_export as observations
import gegi_spatial_archive as archive
import gegi_spatial_axes as axes
import gegi_spatial_endpoint as endpoint
from gegi_spatial_inputs import W, bind, bound, read, save

KIND = 'gegi_spatial_observation_v1'
inputs = archive.inputs


def setup(calibration):
    cal = read(calibration)
    marks = read(read(cal['declaration'])['angular'])
    inventory = read(read(read(marks['declaration'])['inventory_axes'])['declaration'])
    offsets = read(inventory['axes'])
    sites = read(offsets['sites'])
    site_cfg = read(sites['declaration'])
    windows = read(site_cfg['measurements'])
    frame = read(windows['declaration'])
    aligned = read(read(marks['source'])['aligned'])
    method = read(offsets['declaration'])
    W.require(cal['kind']==endpoint.response.KIND and cal['producer']==bind(Path(endpoint.response.__file__))
              and marks['producer']==bind(Path(endpoint.response.angular.__file__))
              and offsets['producer']==bind(Path(axes.__file__)) and sites['producer']==bind(Path(archive.sites.__file__))
              and windows['producer']==bind(Path(inputs.__file__))
              and site_cfg['center']==read(method['plan'])['center_calibration']==frame['center']
              and frame['template']==aligned['template'] and marks['lines_keV']==site_cfg['lines_keV'],
              'Keep the declared calibration and identical measurement operators.')
    plan = read(read(windows['native']['direct'])['plan'])
    return cal,aligned,method,plan,marks['lines_keV']


def windows(measurement,aligned,reference):
    """Use component IDs solely to recover and verify samples. Emit anonymous pose batches."""
    folder = bound(measurement).parent
    counts = observations.export(bound(measurement))
    data = read(measurement)
    transport = read(data['transport'])
    setup = read(transport['declaration'])
    template = read(aligned['template'])
    channels = reference['native_channels']
    neighbors = inputs.dual._strip_neighbors(channels)
    views = data['views']
    geometry = read(aligned['geometry'])
    W.require(setup['calibration']==aligned['geometry'] and setup['template']==aligned['template']
              and [r['id'] for r in setup['views']]==views and len(set(views))==3
              and all(set(views).isdisjoint(group) for group in geometry['donors'])
              and data['seconds']==read(geometry['matrix'])['exposure_seconds'],
              'Use the same pose order, detector, clock, and separate calibration donors.')
    by_view = {k:dict(unknown=0,other=0,windows=[]) for k in views}
    for component in ('co','ba'):
        native = data[component+'_native']
        plan = read(read(native)['plan'])
        W.require(plan['library']==transport['batches'][component] and
                  plan['reference_full']==transport['native_reference'],'Match measured inputs and exposure.')
        with ExitStack() as stack:
            store,groups = inputs.open_store(stack,native,reference)
            for (block,index),row in groups.items():
                first = W.read(folder/f"{component}-{row['event_id']}.json")['record']
                W.require([block,index]==[first['block'],first['id']] and first['native_status']==row['native_status']
                          and row['native_qualified']==(first['triggered'] is not None),'Use each measured current once.')
                view = by_view[block.removeprefix('ba-') if component=='ba' else block]
                if first['triggered'] is None:
                    view['unknown'] += 1
                elif first['triggered']:
                    if archive.eligible(first)=='eligible':
                        measured = archive.recover(store,row,first,channels,neighbors,template)
                        view['windows'].append(dict(adc_sha256=first['adc_sha256'],measured=measured))
                    else:
                        view['other'] += 1
    for pose,v in zip(observations.control.POSES,by_view.values(),strict=True):
        other = counts['views'][pose]
        W.require(other['unknown']==v['unknown'] and len(other['triggers'])==v['other']+len(v['windows']),
                  'Reproduce the original first-trigger and unknown counts before fitting.')
        v['windows'].sort(key=W.encoded)
    return dict(seconds=data['seconds'],views=list(by_view.values()))


def reconstruct(window,templates,banks,lines):
    """Apply the fixed energy and timing model without parent labels or reference order."""
    fit = archive.sites.reconstruct(window['measured'],templates,lines)
    event = dict(fit,adc_sha256=window['adc_sha256'])
    correction = None
    if fit['status']=='conditional_positions':
        anonymous = dict(event,component='observed',parent=None,mass=1.)
        correction = axes.measured(anonymous,window,templates,banks)
    return endpoint.response.angular.measured(event,correction,lines)


def encode(cal,batches,templates,banks,lines,calibration):
    views,details = [],[]
    for j,view in enumerate(batches['views']):
        labels = [dict.fromkeys(endpoint.MODELS,'other') for _ in range(view['other'])]
        records = []
        for window in view['windows']:
            mark = reconstruct(window,templates,banks,lines)
            labels.append(endpoint.patterns(cal,j,mark))
            records.append(dict(adc_sha256=window['adc_sha256'],mark=mark))
        views.append(dict(unknown=view['unknown'],patterns=sorted(labels,key=W.encoded)))
        details.append(dict(other=view['other'],records=records))
    raw = dict(kind=endpoint.KIND+'_observation',calibration_sha256=calibration['sha256'],
               seconds=batches['seconds'],views=views)
    return raw,details


def build(declaration,folder):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    W.require(cfg['kind']==KIND+'_declaration','Supply the separate isolated measurement and calibration.')
    cal,aligned,method,reference,lines = setup(cfg['calibration'])
    batches = windows(cfg['measurement'],aligned,reference)
    templates,banks = {},{}
    if any(v['windows'] for v in batches['views']):
        templates,banks,_,_ = axes.corrections(method)
    raw,details = encode(cal,batches,templates,banks,lines,cfg['calibration'])
    result = save(folder/'observation.json',raw)
    return dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),observation=result,
                details=details,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep isolated results local.')
    result = build(bind(path),path.parent)
    save(target,result)
    print(result['observation']['sha256'])
