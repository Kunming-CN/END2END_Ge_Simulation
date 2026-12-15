"""Map archived Co photon steps to deposited charge after spatial measurements are frozen."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing, ExitStack
import gzip
import hashlib
import io
import math
from pathlib import Path
import sqlite3

import h5py
import numpy as np

from gegi_digital_readout import terminal_contacts_complete
from gegi_merged_native_charge import endpoint_collections
from gegi_spatial_inputs import W, bind, bound, model, open_store, read, save

KIND = 'gegi_spatial_history_v1'
AXES = ('xloc','yloc','zloc')
MATCH_MM = 1e-6  # Same post-step to birth tolerance as gegi_two_site_geometry_reference.


def selected(table,fields,parents):
    ids = table['evtid'][:]
    rows = np.flatnonzero(np.isin(ids,parents))
    arrays = [table[k][:][rows].tolist() for k in fields]
    for j,index in enumerate(rows.tolist()):
        yield int(ids[index]),index,dict(zip(fields,(a[j] for a in arrays),strict=True))


def raw_records(ref,n,parents,seal=None):
    """Use track birth and Ge STEP tables together, including zero-local-energy rows."""
    path = bound(ref)
    if seal:
        with gzip.open(path,'rb') as stream:
            data = stream.read()
        W.require(ref['sha256']==seal['sha256'] and len(data)==seal['original_bytes']
                  and hashlib.sha256(data).hexdigest()==seal['original_sha256'],'Keep the archived LH5 data.')
        path = io.BytesIO(data)
    with h5py.File(path,'r') as store:
        tr,ge = store['tracks'],store['stp/germanium']
        names = dict(zip(store['processes/procid'][:].tolist(),store['processes/name'].asstr()[:].tolist(),strict=True))
        xyz = tuple(axis+suffix for suffix in ('_pre','_post') for axis in AXES)
        for table,units in [(tr,dict.fromkeys(AXES,'m')|dict(time='ns',ekin='MeV')),
                            (ge,dict.fromkeys(xyz,'m')|dict(time='ns',edep='keV'))]:
            W.require(all(table[k].attrs['units'] in (v,v.encode()) for k,v in units.items()),
                      'Retain the raw position, energy and clock units.')
        W.require(int(store['number_of_simulated_events'][()])==n and len(set(parents))==len(parents)
                  and all(0<=i<n for i in parents),'Keep unique event-local parent IDs.')
        tracks,steps = defaultdict(dict),defaultdict(dict)
        common = ('trackid','parent_trackid','particle','time')
        for i,idx,t in selected(tr,(*common,'ekin','procid',*AXES),parents):
            tid = t['trackid']
            W.require(0<=t['parent_trackid']<tid and tid not in tracks[i],'Preserve the original track tree.')
            tracks[i][tid] = dict(parent=t['parent_trackid'],pdg=t['particle'],time_ns=t['time'],
                birth_mm=[1000*t[a] for a in AXES],energy_keV=1000*t['ekin'],raw=idx,process=names.get(t['procid']))
        for i,idx,g in selected(ge,(*common,'edep',*xyz),parents):
            tid = g['trackid']
            track = tracks[i][tid]
            W.require(g['particle']==track['pdg'] and g['parent_trackid']==track['parent'] and g['edep']>=0,
                      'Each Ge step must refer to its own track.')
            steps[i][idx] = dict(raw=idx,tid=tid,energy_keV=g['edep'],pre_ns=g['time'],
                                  pre_mm=[1000*g[a+'_pre'] for a in AXES],
                                  post_mm=[1000*g[a+'_post'] for a in AXES])
    return tracks,steps


def root_chain(tid,tracks,roots):
    chain = []
    while tid:
        chain.append(tid)
        if tid in roots:
            return tid,chain
        tid = tracks[tid]['parent']
    return None,chain


def trace(event,tracks,steps,lines,archived,contacts):
    """A charged track can deposit many times. Only a photon step can anchor an interaction."""
    cells = endpoint_collections(event,contacts)
    by_row = {i:[c['x_contact_id'],c['y_contact_id']] for c in cells for i in c['raw_row_indices']}
    metadata = event['input_group']['parent_event_metadata']
    roots = {}
    for tid,t in tracks.items():
        if t['pdg']!=22 or not (t['process']=='RadioactiveDecay' if archived else t['parent']==0):
            continue
        line = next((i for i,x in enumerate(lines) if x['window_keV'][0]<=t['energy_keV']<=x['window_keV'][1]),None)
        roots[tid] = dict(t,line=line,steps=[])
    if archived:
        # Co records include secondary gamma tracks in this historical field.
        photons = metadata['decay_photons']
        W.require({r['track_id'] for r in photons}=={i for i,t in tracks.items() if t['pdg']==22 and t['parent']}
                  and all(tracks[r['track_id']]['process']==r['creation_process'] and
                          tracks[r['track_id']]['raw']==r['raw_row_index'] for r in photons)
                  and set(roots)=={r['track_id'] for r in photons if r['creation_process']=='RadioactiveDecay'},
                  'Keep original decay and secondary photon identities distinct.')
    primary = {}
    other_photons = []
    for idx,g in steps.items():
        tid = g['tid']
        if tid in roots:
            primary[idx] = dict(g,children=[],deposits=[])
            roots[tid]['steps'].append(idx)
        elif tracks[tid]['pdg']==22:
            other_photons.append(g)
    for root in roots.values():
        root['steps'].sort(key=lambda i:(primary[i]['pre_ns'],i))
    matches = {}
    for child,t in tracks.items():
        if t['parent'] not in roots:
            continue
        ids = roots[t['parent']]['steps']
        possible = [i for i in ids if primary[i]['pre_ns']<=t['time_ns']
                    and math.dist(primary[i]['post_mm'],t['birth_mm'])<=MATCH_MM]
        matches[child] = possible
        if len(possible)==1:
            primary[possible[0]]['children'].append(dict(t,tid=child))
    ledger,unassigned = [],[]
    W.require(set(by_row)=={i for i,g in steps.items() if g['energy_keV']>0},
              'Every positive Ge step must have its original two terminal contacts.')
    for s in event['input_steps']:
        idx,tid = s['raw_row_index'],s['track_id']
        g = steps[idx]
        W.require(s['raw_table']=='stp/germanium' and tid==g['tid'] and s['particle_pdg']==tracks[tid]['pdg']
                  and math.isclose(g['energy_keV'],s['energy_keV'],rel_tol=1e-12)
                  and math.dist(s['post_position_mm'],g['post_mm'])<=MATCH_MM,
                  'The saved signal must have the same step ID, particle, endpoint and energy.')
        root,chain = root_chain(tid,tracks,roots)
        child = chain[-2] if root and len(chain)>1 else None
        anchors = [idx] if tid in roots else matches.get(child,[])
        anchor = anchors[0] if len(anchors)==1 else None
        reason = None
        if anchor is None:
            unassigned.append(idx)
            reason = 'other_origin' if not root else 'multiple_matches' if anchors else 'no_Ge_match'
        else:
            primary[anchor]['deposits'].append(idx)
        ledger.append(dict(raw=idx,tid=tid,root=root,child=child,origin=anchor,reason=reason,
                           secondary_photon=any(tracks[j]['pdg']==22 and j!=root for j in chain),
                           energy_keV=s['energy_keV'],cell=by_row[idx]))
    energy = {r['raw']:r['energy_keV'] for r in ledger}
    for step in primary.values():
        step['family_keV'] = math.fsum(energy[i] for i in step['deposits'])
    missing = math.fsum(energy[i] for i in unassigned)
    W.require(math.isclose(missing+math.fsum(x['family_keV'] for x in primary.values()),
                           event['truth_edep_keV'],rel_tol=1e-12,abs_tol=1e-7),
              'Close deposited energy with all unassigned contributions.')
    active = [i for v in roots.values() for i in v['steps'] if primary[i]['deposits']]
    return dict(roots=roots,primary_steps=primary,secondary_steps=other_photons,ledger=ledger,
                active=active,unassigned_keV=missing,total_keV=event['truth_edep_keV'],collections=cells)

def recover(selection,raw,n,bank,key,lines,contacts,seal=None):
    store,records = bank
    tracks,steps = raw_records(raw,n,[r['parent'] for r in selection],seal)
    rows = []
    counts = Counter()
    for item in selection:
        i = item['parent']
        meta = records[key,i]
        event,_ = store.read(meta['event_id'],meta['group_id'])
        group = event['input_group']
        W.require(group['source_parent_identity']==[key,i] and group['parent_event_metadata']['transport_event_id']==i
                  and event['input_event_sha256']==meta['input_sha256'] and terminal_contacts_complete(event),
                  'Keep the original particle history and terminal contacts on the same parent.')
        history = trace(event,tracks[i],steps[i],lines,seal is not None,contacts)
        families = {history['roots'][r['root']]['line'] for r in history['ledger'] if r['root'] is not None}
        W.require(({0,1}<=families)==item['both'],'Preserve the two-line deposit record.')
        active = [history['primary_steps'][idx] for idx in history['active']]
        counts['parents'] += 1
        counts['unassigned'] += history['unassigned_keV']>0
        counts['active'] += len(active)
        counts['no_local_deposit'] += sum(x['energy_keV']==0 for x in active)
        counts['steps'] += len(history['ledger'])
        rows.append(dict(item,event=meta['event_id'],input_sha256=meta['input_sha256'],history=history))
    return rows,counts


def build(declaration,folder):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    cas = read(cfg['cascade'])
    study = read(read(cas['declaration'])['parallax'])
    setup = read(study['declaration'])
    archive = read(setup['archive'])
    original = read(read(archive['declaration'])['marks'])
    native = read(original['native'])
    plan = read(native['plan'])
    contacts = {r['id']:r for r in plan['native_channels']}
    sites = read(setup['sites'])
    samples = read(read(sites['declaration'])['measurements'])
    response = read(read(samples['declaration'])['response'])
    rest = read(read(response['declaration'])['complement'])
    support = read(read(rest['declaration'])['support'])
    paired = read(read(support['paired'])['declaration'])
    contact = read(paired['contact_archive'])
    incidence = read(contact['incidence'])
    transform = plan['coordinate_evidence']['coordinate_transform']
    W.require(cfg['kind']==KIND+'_declaration' and cas['kind']=='gegi_spatial_cascade_v1'
              and contact['marks']==read(archive['declaration'])['marks'] and incidence['plan']==native['plan']
              and transform['rotation_local_to_global']==[[1,0,0],[0,1,0],[0,0,1]]
              and transform['translation_global_mm']==[0,0,0],'Use original detector-local geometry and archive.')
    producer = bind(Path(__file__))
    output,summary = [],Counter()

    def checkpoint(name,key,selection,raw,run):
        path = folder/(name+'.json')
        expected,program = declaration,producer
        if name in cfg.get('completed',{}):
            W.require(path==bound(cfg['completed'][name]),'Keep the original completed file.')
            expected = cfg['previous']
            initial = read(expected)
            W.require(initial['cascade']==cfg['cascade'] and initial['scope']==cfg['scope'],
                      'Reopen only the original input histories.')
            program = initial['software'][0]
        if not path.exists():
            rows,counts = run()
            save(path,dict(declaration=declaration,producer=producer,key=key,raw=raw,rows=rows,counts=counts))
        result = W.read(path)
        W.require(result['producer']==program and result['declaration']==expected and result['key']==key
                  and result['raw']==raw and [{k:r[k] for k in ('parent','component','mass','both','block')}
                                             for r in result['rows']]==selection,
                  'Resume only the original ordered parents and immutable measurement weights.')
        output.append(bind(path))
        summary.update(result['counts'])
        print(name,result['counts']['parents'],result['counts']['unassigned'],flush=True)

    guided = {}
    for ref in paired['transports']:
        for item in read(ref)['positions']:
            position = read(item)
            guided[position['id']] = position
    with ExitStack() as stack:
        stores = {name:open_store(stack,ref,plan) for name,ref in samples['native'].items()}
        for key,col in sorted(support['columns'].items()):
            for component,name in [('direct','pair-'+key),('complement','guided-'+key)]:
                selection = [r for r in cas['columns'][key]['rows'] if r['component']==component]
                if not selection:
                    continue
                pos = read(col['transport']) if component=='direct' else guided[name]
                run = read(pos['transport'])
                W.require(run['id']==pos['id']==name and pos['source_position_global_mm']==col['position_mm'],
                          'Preserve the source position and parent numbering.')
                bank, = [v for v in stores.values() if (name,selection[0]['parent']) in v[1]]
                checkpoint(name,key,selection,run['raw'],
                           lambda:recover(selection,run['raw'],pos['initial_parent_count'],bank,name,incidence['lines'],contacts))

    key = archive['key']
    for j,(item,ref) in enumerate(zip(incidence['parts'],native['blocks'],strict=True)):
        part,db = read(item),read(ref)
        block = part['block']
        selection = [r for r in cas['columns'][key]['rows'] if r['block']==j]
        W.require(j==db['index']==block['index'] and db['parents']==block['n'] and block==plan['blocks'][j],
                  'Preserve the original archive block.')
        def run_block():
            seal = read(block['original'])['archives']['transport/truth.lh5']
            path = bound(db['store'])
            with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as conn:
                store = object.__new__(model.counts.storage.Store)
                store.db,store.path = conn,path
                records = {tuple(r['source_parent_identity']):r for r in db['records']}
                return recover(selection,part['archive'],block['n'],(store,records),j,incidence['lines'],contacts,seal)
        checkpoint(f'archive-{j:03d}',key,selection,part['archive'],run_block)
    W.require(summary['parents']==sum(len(col['rows']) for col in cas['columns'].values()),
              'Keep every spatially comparable Co parent exactly once.')
    return dict(kind=KIND,declaration=declaration,producer=producer,parts=output,counts=summary,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Preserve every original measurement.')
    out = build(bind(path),path.parent)
    save(target,out)
    print(out['counts'])
