"""Recover measured strip amplitudes and short ADC windows for isolated Co responses."""
from __future__ import annotations

import argparse
from base64 import b64encode, b64decode
from collections import Counter
from contextlib import ExitStack, closing
import math
from pathlib import Path
import sqlite3
import zlib

import numpy as np

import gegi_archive_cobalt_marks as archive
import gegi_candidate_storage as selection
import gegi_candidate_shared_topology as topology
import gegi_dual_source as dual
import gegi_joint_two_site as joint
from gegi_isolated_line_response import W, bind, bound, read, save

KIND = 'gegi_spatial_inputs_v1'
model = archive.model
pulse = model.pulse


def open_store(stack,ref,reference):
    done = read(ref)
    plan = read(done['plan'])
    db = bound(done['plan']).parent/'native.sqlite'
    W.require(done['native_response_identity']==plan['native_response_identity']==reference['native_response_identity']
              and plan['native_channels']==reference['native_channels']
              and W.sha(db)==done['artifacts']['native.sqlite'],'Use the sealed Ge currents and detector geometry.')
    store = object.__new__(model.counts.storage.Store)
    store.path = db
    store.db = stack.enter_context(closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)))
    rows = {tuple(r['source_parent_identity']):r for r in done['records']}
    W.require(len(rows)==len(done['records']),'Keep distinct native groups for all positive parents.')
    return store,rows


def window_volts(measured):
    data = zlib.decompress(b64decode(measured['adc_i16_zlib']))
    W.require(selection._digest(data)==measured['window_sha256'],'The measured all-contact window changed.')
    return np.frombuffer(data,dtype='<i2').reshape(34,len(joint.SAMPLE_NS))*joint.digital._LSB_V


def measure(first,codes,neighbors):
    """No transport identities, photon labels or truth coordinates enter this operation."""
    info = model.energy.estimate_event_energy(first)
    card = dual._trigger_card(first,neighbors)
    keep,reason = selection.candidate_decision(card)
    values = topology.shared_collectors(card,first,neighbors)
    items = {r['contact_id']:r for r in first['channels']}
    for c in values:
        c['flags'] = items[c['contact_id']]['flags']
    out = dict(collectors=values,candidate=keep,decision=reason,energy_keV=info['energy_keV'],
               energy_flags=info['flags'],x_sum_keV=info['x_sum_keV'],y_sum_keV=info['y_sum_keV'],
               x_collecting_strips=info['x_contact_ids'],y_collecting_strips=info['y_contact_ids'],
               guard_contact_ids=info['guard_contact_ids'],rise_end_ns=first['rise_end_ns'])
    out['qualified'] = (out['energy_keV'] is not None and not out['guard_contact_ids'] and
                        all(r['slow_energy_keV'] is not None and math.isfinite(r['slow_energy_keV'])
                            and r['slow_energy_keV']>=5. for r in values))
    if codes is not None:
        data = np.asarray(codes,dtype='<i2',order='C').tobytes()
        out.update(adc_i16_zlib=b64encode(zlib.compress(data)).decode('ascii'),window_sha256=selection._digest(data))
    return out


def recover(ref,source,stores,channels,template,neighbors,key):
    item = read(ref)
    old = item['record']
    parent = (old['block'],old['id'])
    W.require(old['block']==('pair-' if source=='direct' else 'guided-')+key,'Keep the declared column.')
    store,rows = stores[source]
    row = rows[parent]
    W.require(row['event_id']==old['event_id'] and row['native_status']==old['native_status']
              and (old['triggered'] is None)==(not row['native_qualified']),
              'Preserve unresolved parent currents and original event IDs.')
    out = dict(original=ref,mass=item['mass'],parent=old['id'],event_id=old['event_id'],
               status={None:'unknown',False:'quiet',True:'triggered'}[old['triggered']])
    if not old['triggered']:
        return out
    event,signals = store.read(row['event_id'],row['group_id'],with_signals=True)
    group = event['input_group']
    W.require(group['source_parent_identity']==list(parent) and event['input_event_sha256']==row['input_sha256']
              and pulse.D.terminal_contacts_complete(event) and signals is not None,'Match the original native input.')
    current = pulse.prepare_native(signals,channels,terminal_complete=True)
    times,codes = pulse.acquire([(current,group['group_origin_time_ns'],1.)],phase_ns=template['phase_ns'],noise_seed=None)
    W.require(len(times)==old['samples'] and selection._digest(np.asarray(codes,dtype='<i2').tobytes())==old['adc_sha256'],
              'The isolated ADC record changed. Preserve the original readout.')
    data = pulse.reconstruct(times,codes,trigger_profile=template['trigger_profile'])
    first = data['events'][0]
    W.require(len(data['events'])==old['triggers'] and data['flags']==old['flags']
              and first['step_contact_ids']==old['first_step_contacts'] and first['trigger_time_ns']==old['trigger_ns'],
              'Keep the original first trigger and strip census.')
    start = int(np.searchsorted(times,old['trigger_ns']+joint.SAMPLE_NS[0]))
    stop = start+len(joint.SAMPLE_NS)
    captured = np.array_equal(times[start:stop],old['trigger_ns']+joint.SAMPLE_NS)
    measured = measure(first,codes[:,start:stop] if captured else None,neighbors)
    W.require(measured['energy_keV']==old['energy_keV'] and measured['energy_flags']==old['energy_flags'],
              'The original measured energy qualification changed.')
    return dict(out,measured=measured,adc_sha256=old['adc_sha256'],trigger_ns=old['trigger_ns'])


def column(key,resp,part,paired,rest,stores,channels,template,neighbors):
    split = part['columns'][key]
    guide = paired['ledgers'][key]
    masked = set(split['guided'])
    weight = split['weight']
    direct = [recover(ref,'direct',stores,channels,template,neighbors,key) for ref in resp['records'][key]]
    source, = [name for name,(_,rows) in stores.items() if any(block=='guided-'+key for block,_ in rows)]
    outside = []
    for entry in guide['positive']:
        parent = entry['parent']
        if parent not in masked:
            row = recover(entry['measured'],source,stores,channels,template,neighbors,key)
            W.require(row['parent']==parent and row['mass']==guide['weights'][parent]/len(guide['weights'])==entry['mass']
                      and row['status']==entry['outcome'],'Preserve each complementary parent and its weight.')
            outside.append(row)
    def validate(rows,ids,summary):
        parents = [v['parent'] for v in rows]
        W.require(len(set(parents))==len(rows) and set(parents)<=ids,'Keep positive and silent parents distinct.')
        triggers = [v for v in rows if v['status']=='triggered']
        W.require([r['parent'] for r in triggers]==summary['ids'],'Keep the frozen first-trigger roster.')
        return dict(positive=rows,silent=sorted(ids-set(parents)))
    a = validate(direct,set(range(split['selected'])),resp['direct'][key])
    b = validate(outside,set(range(len(guide['weights'])))-masked,rest['columns'][key])
    rows = direct+outside
    W.require(len(split['archive'])>=split['selected'] and math.isclose(weight*split['selected'],split['mass']) and all(v['mass']==weight for v in direct)
              and len(a['silent'])==resp['summary'][key]['zeros']
              and all(math.isclose(math.fsum(v['mass'] for v in rows if v['status']==k),resp['summary'][key][field],
                                   rel_tol=1e-13) for k,field in [('triggered','total_mass'),('unknown','total_missing')]),
              'Preserve the complete weighted response and missing mass.')
    counts = Counter(v['status'] for v in rows)
    counts['silent'] = len(a['silent'])+len(b['silent'])
    counts['masked'] = len(masked)
    for v in rows:
        if v['status']=='triggered':
            m = v['measured']
            counts['window'] += 'window_sha256' in m
            counts['qualified'] += m['qualified']
            counts['candidate'] += m['candidate']
    return dict(direct=dict(a,denominator=part['parents'],eligible=len(split['archive']),
                            ordinals=split['archive'][:split['selected']],weight=weight),
                complement=dict(b,denominator=len(guide['weights']),importance_weights=guide['weights'],masked=sorted(masked)),
                counts=counts)


def build(declaration,folder):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    resp = read(cfg['response'])
    base = read(resp['declaration'])
    rest = read(base['complement'])
    support = read(read(rest['declaration'])['support'])
    part = read(support['partition'])
    paired = read(support['paired'])
    inputs = read(paired['declaration'])
    template = read(cfg['template'])
    plan = read(base['plan'])
    channels = plan['native_channels']
    neighbors = dual._strip_neighbors(channels)
    W.require(cfg['kind']==KIND+'_declaration' and resp['kind']=='gegi_direct_pair_response_v1'
              and template['phase_ns']==0 and template['noise_seed'] is None and template['trigger_profile']=='standard'
              and read(read(inputs['aligned'])['declaration'])['template']==cfg['template']
              and set(resp['records'])==set(part['columns'])==set(rest['columns']),
              'Use the declared joint isolated response and the original electronics.')
    producer = bind(Path(__file__))
    output,counts = {},Counter()
    with ExitStack() as stack:
        refs = {k:read(inputs[k])['native'] for k in ('aligned','cross')}
        cross = read(inputs['cross'])
        prior = read(read(cross['response'])['declaration'])
        original = read(prior['guided'])
        refs['offaxis'] = read(original['clock'])['stores']['offaxis']
        refs['direct'] = base['native']
        stores = {k:open_store(stack,v,plan) for k,v in refs.items()}
        for key in sorted(resp['records']):
            path = folder/('column-'+key+'.json')
            if key in cfg.get('completed_columns',{}):
                ref = cfg['completed_columns'][key]
                item = read(ref)
                W.require(bound(ref)==path and item['key']==key and item['declaration']==cfg['previous']
                          and item['producer']['sha256']==cfg['original_program']['sha256']
                          and read(cfg['previous'])['response']==cfg['response'],
                          'Keep the bound earlier column and its original response.')
                output[key] = ref
                counts.update(item['counts'])
                continue
            if not path.exists():
                result = column(key,resp,part,paired,rest,stores,channels,template,neighbors)
                save(path,dict(key=key,declaration=declaration,producer=producer,**result))
            item = W.read(path)
            W.require(item['key']==key and item['declaration']==declaration and item['producer']==producer,
                      'Resume only the original spatial inputs.')
            output[key] = bind(path)
            counts.update(item['counts'])
            print(key,item['counts'],flush=True)
    return dict(kind=KIND,declaration=declaration,producer=producer,native=refs,columns=output,counts=counts,
                sample_ns=joint.SAMPLE_NS.tolist(),volts_per_code=joint.digital._LSB_V,
                contact_ids=list(joint.digital.CONTACT_IDS),scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',required=True,type=Path)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Use a separate local spatial input folder.')
    result = build(bind(path),path.parent)
    save(dest,result)
    print(result['counts'])
