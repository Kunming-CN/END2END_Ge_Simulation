"""Use measured contacts to recover missing two-cell windows in the original Co archive."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
import sqlite3

import numpy as np

import gegi_spatial_inputs as inputs
import gegi_spatial_sites as sites
from gegi_spatial_inputs import W, bind, bound, joint, model, pulse, read, save


KIND = 'gegi_spatial_archive_v1'


def eligible(old):
    """The same measured domain as the seven columns, before reading currents."""
    if old['triggered'] is None:
        return 'unknown'
    if not old['triggered']:
        return 'quiet'
    ids = old['first_step_contacts']
    if old['energy_keV'] is None or 17 in ids or 34 in ids:
        return 'unqualified_energy'
    nx = sum(1<=i<=16 for i in ids)
    ny = sum(18<=i<=33 for i in ids)
    if (nx,ny)==(1,1):
        return 'single_measured_cell'
    if nx not in (1,2) or ny not in (1,2):
        return 'outside_two_cell_model'
    return 'eligible'


def recover(store,row,old,channels,neighbors,template):
    event,signals = store.read(row['event_id'],row['group_id'],with_signals=True)
    group = event['input_group']
    W.require(group['source_parent_identity']==row['source_parent_identity'] and
              event['input_event_sha256']==row['input_sha256'] and signals is not None and
              pulse.D.terminal_contacts_complete(event),'Keep the archived parent and signed current.')
    current = pulse.prepare_native(signals,channels,terminal_complete=True)
    t,codes = pulse.acquire([(current,group['group_origin_time_ns'],1.)],phase_ns=template['phase_ns'],noise_seed=None)
    W.require(len(t)==old['samples'] and inputs.selection._digest(np.asarray(codes,dtype='<i2').tobytes())==old['adc_sha256'],
              'Preserve the archived ADC digest.')
    data = pulse.reconstruct(t,codes,trigger_profile=template['trigger_profile'])
    first = data['events'][0]
    W.require(len(data['events'])==old['triggers'] and data['flags']==old['flags']
              and first['step_contact_ids']==old['first_step_contacts'] and first['trigger_time_ns']==old['trigger_ns'],
              'Preserve the original trigger time and strip census.')
    target = first['trigger_time_ns']+joint.SAMPLE_NS
    start = int(np.searchsorted(t,target[0]))
    stop = start+len(target)
    m = inputs.measure(first,codes[:,start:stop] if np.array_equal(t[start:stop],target) else None,neighbors)
    W.require(m['energy_keV']==old['energy_keV'] and m['energy_flags']==old['energy_flags'] and m['qualified'],
              'Keep the original face-energy measurement.')
    return m


def block(part,native,channels,template,templates,lines,denominator):
    db = bound(native['store'])
    neighbors = inputs.dual._strip_neighbors(channels)
    rows = []
    skipped = defaultdict(list)
    counts = Counter()
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as conn:
        store = object.__new__(model.counts.storage.Store)
        store.path,store.db = db,conn
        W.require(conn.execute('SELECT 1 FROM completion').fetchone(),'The archive block must be sealed.')
        for old,row in zip(part['rows'],native['records'],strict=True):
            W.require(row['source_parent_identity']==[old['block'],old['id']] and old['block']==native['index']
                      and row['event_id']==old['event_id']==native['offset']+old['id']
                      and row['native_qualified']==(old['triggered'] is not None)
                      and old['native_status']==row['native_status'],'Keep local and global archived identities.')
            status = eligible(old)
            if status!='eligible':
                skipped[status].append(old['id'])
                counts[status] += 1
                continue
            measured = recover(store,row,old,channels,neighbors,template)
            result = sites.reconstruct(measured,templates,lines)
            rows.append(dict(component='archive',parent=old['id'],block=old['block'],event_id=old['event_id'],
                             mass=1/denominator,adc_sha256=old['adc_sha256'],measured=measured,**result))
            counts[result['status']] += 1
    counts['silent'] = native['parents']-native['positive']
    W.require(sum(counts.values())==native['parents'] and counts['unknown']==native['positive']-native['qualified'],
              'Preserve non-triggering and unqualified parents in the denominator.')
    return dict(rows=rows,other_positive_ids=dict(skipped),counts=counts)


def build(declaration,folder):
    cfg = read(declaration)
    for link in cfg['software']:
        bound(link)
    marks = read(cfg['marks'])
    original = read(marks['declaration'])
    archive = read(marks['native'])
    plan = read(archive['plan'])
    template = read(original['template'])
    fitted = read(cfg['sites'])
    fitcfg = read(fitted['declaration'])
    measurement = read(fitcfg['measurements'])
    direct = read(read(measurement['native']['direct'])['plan'])
    manifest,templates,_,digest = sites.calibration.load(bound(fitcfg['center']))
    n = marks['column']['n']
    W.require(cfg['kind']==KIND+'_declaration' and fitted['producer']==bind(Path(sites.__file__))
              and measurement['producer']==bind(Path(inputs.__file__)) and fitcfg['center']['sha256']==digest
              and plan['native_response_identity']==manifest['native_response_identity']==direct['native_response_identity']
              and plan['native_channels']==manifest['channels']==direct['native_channels']
              and original['template']==read(measurement['declaration'])['template']
              and archive['plan']==original['plan'] and n==plan['parents'] and not archive['new_field_solve']
              and template['noise_seed'] is None and template['phase_ns']==0 and template['trigger_profile']=='standard',
              'Use the original matched Co archive and electronics.')
    counts,parts = Counter(),[]
    producer = bind(Path(__file__))
    total = 0
    for index,(ref,source) in enumerate(zip(marks['parts'],archive['blocks'],strict=True)):
        part,native = read(ref),read(source)
        W.require(part['native']==source and native['plan']==archive['plan'] and native['offset']==total
                  and native['index']==index,'Use consecutive physical archive blocks.')
        total += native['parents']
        target = folder/f'block-{index:03d}.json'
        if not target.exists():
            result = block(part,native,plan['native_channels'],template,templates,fitcfg['lines_keV'],n)
            save(target,dict(declaration=declaration,producer=producer,part=ref,**result))
        item = W.read(target)
        W.require(item['declaration']==declaration and item['producer']==producer and item['part']==ref,
                  'Resume only the bound spatial block.')
        counts.update(item['counts'])
        parts.append(bind(target))
        print(index,len(item['rows']),item['counts']['conditional_positions'],flush=True)
    W.require(sum(counts.values())==total==n and counts['unknown']==archive['unknown']
              and counts['quiet']+counts['silent']==marks['column']['quiet']
              and n-counts['unknown']-counts['silent']-counts['quiet']==marks['summary']['trigger'],
              'Use every original parent and all measured triggers exactly once.')
    return dict(kind=KIND,declaration=declaration,producer=producer,parts=parts,counts=counts,
                denominator=n,key=marks['position'],position_mm=plan['source_mm'],scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Preserve every original analysis.')
    out = build(bind(path),path.parent)
    save(target,out)
    print(out['counts'])
