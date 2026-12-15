"""Transport original whole Co-60 decays in the direct two-line intersection stratum."""
from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import sys

import h5py
import numpy as np

import gegi_cobalt_incidence as incidence
import gegi_direct_pair_stratum as partition
import gegi_guided_cobalt as guide
from gegi_isolated_line_response import W, bind, bound, read, save


def leaves(part, wanted):
    """Read only selected decay trees. Keep their original momenta without reorientation."""
    manifest,archive,source = incidence.original_inputs(part['block'])
    W.require(source==part['archive'],'Use the same parent tracks that generated the paired rays.')
    decay, = [p['procid'] for p in manifest['processes'] if p['name']=='RadioactiveDecay']
    with gzip.open(bound(source),'rb') as stream:
        raw = stream.read()
    W.require(hashlib.sha256(raw).hexdigest()==archive['original_sha256'],'Keep the complete original particle table.')
    rows = defaultdict(list)
    with h5py.File(io.BytesIO(raw),'r') as f:
        tracks = f['tracks']
        keys = ('evtid','trackid','parent_trackid','particle','procid','time','ekin','px','py','pz')
        take = np.flatnonzero(np.isin(tracks['evtid'][:],sorted(wanted)) & (tracks['procid'][:]==decay))
        cols = [tracks[k][:][take].tolist() for k in keys]
        for index,values in zip(take.tolist(),zip(*cols,strict=True),strict=True):
            r = dict(zip(keys,values))
            rows[r['evtid']].append(dict(track_id=r['trackid'],parent_track_id=r['parent_trackid'],
                raw_row_index=index,pdg=r['particle'],time_ns=r['time'],energy_MeV=r['ekin'],
                momentum_MeV_c=[r['px'],r['py'],r['pz']]))
    with np.load(bound(part['rays']),allow_pickle=False) as rays:
        roots = defaultdict(dict)
        for i,tid,line,row in zip(*(rays[k].tolist() for k in ('primary','track','line','raw_row')),strict=True):
            if i in wanted:
                roots[i][tid] = (line,row)
    for i in sorted(wanted):
        tree = sorted(rows[i],key=lambda r:r['track_id'])
        parents = {r['parent_track_id'] for r in tree}
        seen = {1}
        for r in tree:
            W.require(r['parent_track_id'] in seen and r['track_id'] not in seen and r['time_ns']==0.,
                      'Only complete prompt nuclear decay trees can use the leaf generator.')
            seen.add(r['track_id'])
            r['propagate'] = r['track_id'] not in parents
        photons = {r['track_id']:r['raw_row_index'] for r in tree if r['pdg']==22}
        W.require(photons=={tid:rawrow for tid,(_,rawrow) in roots[i].items()}
                  and sorted(label for label,_ in roots[i].values())==[1,2]
                  and sorted(r['pdg'] for r in tree if r['propagate'])==[-12,11,22,22,1000280600],
                  'Keep the original beta, antineutrino, photons and recoiling Ni ion together.')
    return {i:sorted(v,key=lambda r:r['track_id']) for i,v in rows.items()}


def prepare(folder):
    ref = bind(folder/'intersections.json')
    geometry = read(ref)
    cfg = read(geometry['declaration'])
    archive = read(cfg['incidence'])
    W.require(geometry['producer']==bind(Path(partition.__file__)) and not (folder/'prepared.json').exists(),
              'Use the complete frozen partition exactly once.')
    requested = defaultdict(set)
    for row in geometry['columns'].values():
        for block,i in row['archive'][:row['selected']]:
            requested[block].add(i)
    catalog = {}
    producer = bind(Path(__file__))
    cache = folder/'trees'
    cache.mkdir(exist_ok=True)
    for item in archive['parts']:
        part = read(item)
        block = part['block']['index']
        if block not in requested:
            continue
        target = cache/f'{block:03d}.json'
        if not target.exists():
            trees = leaves(part,requested[block])
            save(target,dict(partition=ref,part=item,trees={str(i):t for i,t in trees.items()}))
        entry = W.read(target)
        W.require(entry['partition']==ref and entry['part']==item and set(map(int,entry['trees']))==requested[block],
                  'Resume the same intersection population.')
        catalog[block] = entry['trees']
        print('block',block,len(entry['trees']),flush=True)
    roster = []
    for item in cfg['positions']:
        col = geometry['columns'][item['bank']]
        meta = read(item['reference'])
        n = col['selected']
        W.require(n>0 and meta['source_position_global_mm']==col['position_mm']
                  and meta['files_sha256']['geometry.gdml']==item['geometry']['sha256']==cfg['geometry']['sha256']
                  and meta['files_sha256']['run.mac']==item['macro']['sha256'],'Use the matched position template.')
        out = folder/item['id']
        out.mkdir(exist_ok=True)
        parents,primaries = [],[]
        for j,(block,i) in enumerate(col['archive'][:n]):
            tree = catalog[block][str(i)]
            particles = [r for r in tree if r['propagate']]
            parents.append(dict(parent_id=j,original_identity=[block,i],particles=tree,
                                proposal=dict(component='archive_both_intersections',target_over_proposal=col['mass'])))
            primaries.append(' '.join(map(str,[j,len(particles),*item['position_mm'],0])))
            primaries.extend(' '.join(map(str,[p['pdg'],p['energy_MeV'],*p['momentum_MeV_c']])) for p in particles)
        prefix,marker,_ = bound(item['macro']).read_text().partition('/RMG/Generator/Select GPS')
        W.require(marker and 'RandomEngine JamesRandom' in prefix,'Keep the original radiation physics.')
        prefix = prefix.replace('RandomEngine JamesRandom','RandomEngine '+cfg['engine'])
        macro = prefix[prefix.index('/RMG/Manager/'):]+'/RMG/Generator/Select UserDefined\n/run/beamOn '+str(n)+'\n'
        bodies = {'parents.jsonl':b''.join(W.encoded(row)+b'\n' for row in parents),
                  'emissions.dat':('\n'.join(primaries)+'\n').encode(),'run.mac':macro.encode(),
                  'geometry.gdml':bound(item['geometry']).read_bytes()}
        for name,data in bodies.items():
            path = out/name
            if not path.exists():
                with path.open('xb') as stream:
                    stream.write(data)
            W.require(path.read_bytes()==data,'Keep the original emitted particles and matched geometry.')
        roster.append(dict(id=item['id'],n=n,mass=col['mass'],inputs={k:bind(out/k) for k in bodies}))
    save(folder/'prepared.json',dict(kind=partition.KIND+'_prepared',declaration=geometry['declaration'],
         partition=ref,generator=bind(W.ROOT/'transport/gegi_emission_generator.cc'),adapter=producer,positions=roster))


def export(folder):
    sys.path.insert(0,str(W.ROOT/'transport'))
    import gegi_source as physical
    prepared = bind(folder/'prepared.json')
    plan = read(prepared)
    cfg = read(plan['declaration'])
    columns = read(plan['partition'])['columns']
    targets = []
    for entry,item in zip(plan['positions'],cfg['positions'],strict=True):
        out = folder/entry['id']
        tr = bind(out/'transport.json')
        run = read(tr)
        meta = read(item['reference'])
        col = columns[item['bank']]
        W.require(run['status']=='complete' and run['prepared']==prepared and run['id']==item['id']
                  and entry['n']==col['selected'] and 'Using MTwistEngine' in bound(run['log']).read_text(),
                  'Use the exact forward inputs and original radiation engine.')
        # The position template supplies the detector. This conditional
        # transport contains exactly the selected archive parents.
        with bound(entry['inputs']['parents.jsonl']).open('rb') as stream:
            histories = [json.loads(row) for row in stream]
        roots,records = [],[]
        events = physical.events(bound(run['raw']),dict(meta,primary_count=len(histories)),
                                 native_empty_uid_aliases=True,primary_track_reader=guide._reader(histories,roots))
        for i,(event,h) in enumerate(zip(events,histories,strict=True)):
            W.require(event['event_id']==i==h['parent_id'] and h['original_identity']==col['archive'][i]
                      and h['proposal']['target_over_proposal']==col['mass'],'Keep the complete selected parent sequence.')
            trace = {k:event[k] for k in ('event_id','initial_primary_id','global_decay_id','source_id','vertex',
                     'energy_keV','truth_edep_keV','material_energy_keV','steps','pulse_groups')}
            trace['primaries'] = list(roots)
            trace['decay_track_by_primary_track'] = {str(j):p['track_id'] for j,p in
                    enumerate((p for p in h['particles'] if p['propagate']),1)}
            records.append(dict(parent_id=i,original_identity=h['original_identity'],
                                target_over_proposal=col['mass'],transport_event=trace))
        n = len(records)
        hits = sum(bool(r['transport_event']['steps']) for r in records)
        groups = sum(len(r['transport_event']['pulse_groups']) for r in records)
        W.require(n==entry['n'] and hits==groups,'Keep all zeros and a single physical group per positive decay.')
        rows = out/'deposits.jsonl'
        data = b''.join(W.encoded(r)+b'\n' for r in records)
        if not rows.exists():
            with rows.open('xb') as stream:
                stream.write(data)
        W.require(rows.read_bytes()==data,'Keep original deposited energies and parent clocks.')
        target = out/'deposits.json'
        value = dict(kind=guide.KIND+'_deposits',id=entry['id'],records=bind(rows),transport=tr,
                     emissions=entry['inputs']['parents.jsonl'],reference=item['reference'],geometry=item['geometry'],
                     initial_parent_count=n,partition=plan['partition'],exporter=bind(Path(__file__)),
                     source_position_global_mm=item['position_mm'],census=dict(initial_parents=n,groups=groups,
                     zero_parents=n-hits,nonzero_parents=hits,hit_probability_estimate=hits*col['weight']))
        if not target.exists():
            save(target,value)
        W.require(W.read(target)==value,'Resume the original conditional transport.')
        targets.append(bind(target))
        print(entry['id'],n,hits,flush=True)
    save(folder/'transport-complete.json',dict(kind=guide.KIND+'_transport_result',prepared=prepared,
         positions=targets,partition=plan['partition'],scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('prepare','propagate','export'))
    parser.add_argument('folder',type=Path)
    args = parser.parse_args()
    root = args.folder.resolve()
    W.require(root.is_relative_to(W.ROOT/'.local') and not (root/'transport-complete.json').exists(),
              'Keep original emission inputs and outputs local.')
    {'prepare':prepare,'propagate':guide.propagate,'export':export}[args.stage](root)
