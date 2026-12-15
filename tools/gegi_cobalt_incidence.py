"""Project the original Co-60 emission tracks, including silent parents."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import hashlib
import io
from pathlib import Path

import h5py
import numpy as np

from gegi_guided_cobalt import W, bind, bound, save
from gegi_ideal_two_interaction_mass import ray_intervals
from gegi_photon_continuation import ge_halfspaces_from_gdml

KIND = 'gegi_cobalt_incidence_v1'


def original_inputs(block):
    path = bound(block['original'])
    done = W.read(path)
    def ref(name):
        return dict(ref=(path.parent/name).relative_to(W.ROOT).as_posix(),
                    sha256=done['artifacts'][name]['sha256'])
    manifest = W.read(bound(ref('transport/stream/manifest.json')))
    archive = done['archives']['transport/truth.lh5']
    source = ref('transport/truth.lh5.gz')
    W.require(source['sha256']==archive['sha256'] and block['archive']==ref('transport/stream/events.jsonl.gz')
              and done['identity']['batch']['batch_index']==block['index']
              and manifest['primary_count']==manifest['counts']['initial_primaries']==block['n'],
              'Use the original archive and complete population.')
    return manifest, archive, source


def emissions(block, manifest, archive, source):
    """Read only photon births due to radioactive decay, excluding secondary gammas."""
    pid, = [p['procid'] for p in manifest['processes'] if p['name']=='RadioactiveDecay']
    with gzip.open(bound(source),'rb') as stream:
        raw = stream.read()
    W.require(len(raw)==archive['original_bytes'] and hashlib.sha256(raw).hexdigest()==archive['original_sha256'],
              'Original uncompressed track archive changed.')
    with h5py.File(io.BytesIO(raw),'r') as h:
        tracks = h['tracks']
        units = dict(ekin='MeV',px='MeV',py='MeV',pz='MeV',xloc='m',yloc='m',zloc='m',time='ns')
        W.require(int(h['number_of_simulated_events'][()])==block['n'] and
                  all(tracks[k].attrs['units'] in (v,v.encode()) for k,v in units.items()),
                  'Retain the track birth units and original sample size.')
        photon = (tracks['particle'][:]==22) & (tracks['parent_trackid'][:]!=0)
        W.require(np.count_nonzero(photon)==manifest['counts']['decay_photons'],
                  'The historical photon tally includes secondary photons.')
        rows = np.flatnonzero(photon & (tracks['procid'][:]==pid))
        cols = {k:tracks[k][:][rows] for k in (*units,'evtid','trackid','parent_trackid')}
    ids = cols['evtid']
    W.require(np.all((ids>=0)&(ids<block['n'])), 'Invalid original parent ID.')
    def vector(keys):
        return np.column_stack([cols[k] for k in keys])
    return dict(primary=ids, track=cols['trackid'], parent=cols['parent_trackid'], raw_row=rows,
                time_ns=cols['time'], energy_keV=cols['ekin']*1000.,
                position_mm=vector(('xloc','yloc','zloc'))*1000., momentum_MeV=vector(('px','py','pz')))


def project(rays, crystal, edges, lines):
    energy = rays['energy_keV']
    tag = np.zeros(len(energy), dtype=np.int8)
    for i,line in enumerate(lines,1):
        lo,hi = line['window_keV']
        mask = (energy>=lo)&(energy<=hi)
        W.require(not np.any(tag[mask]), 'Overlapping photon windows.')
        tag[mask] = i
    lengths = np.linalg.norm(rays['momentum_MeV'],axis=1)
    W.require(np.all(np.isfinite(lengths)&(lengths>0)), 'Unknown emission direction.')
    direction = rays['momentum_MeV']/lengths[:,None]
    start,chord = ray_intervals(crystal, rays['position_mm'], direction)
    hit = chord>0
    xy = rays['position_mm'][hit,:2]+direction[hit,:2]*start[hit,None]
    cell = np.full((len(energy),2), -1, dtype=np.int8)
    cell[hit] = np.searchsorted(edges[1:-1],xy,side='right')
    rays.update(line=tag, entry_mm=start, chord_mm=chord, entry_xy_bin=cell)


def census(rays, n):
    ids, labels = rays['primary'], rays['line']
    hits = rays['chord_mm']>0
    counts = np.bincount(ids, minlength=n)
    crossing = np.bincount(ids[hits], minlength=n)
    singles = [np.bincount(ids[labels==i],minlength=n)==1 for i in (1,2)]
    return dict(parents=n, photons=len(ids), no_emission=int(sum(counts==0)),
                both_windows_once=int(sum(singles[0]&singles[1])),
                first_window=int(sum(labels==1)), second_window=int(sum(labels==2)),
                other=int(sum(labels==0)), ray_misses=int(sum(crossing==0)),
                one_crossing=int(sum(crossing==1)), multiple_crossings=int(sum(crossing>1)))


def run(declaration, folder):
    cfg = W.read(bound(declaration))
    plan = W.read(bound(cfg['plan']))
    maps = W.read(bound(cfg['maps']))
    for item in cfg['inputs']:
        bound(item)
    W.require(cfg['kind']==KIND+'_declaration' and maps['geometry']['geometry']==cfg['geometry']
              and plan['source_id']=='co60_point_decay_v1', 'Use the bound Ge geometry and Co-60 transport.')
    crystal = ge_halfspaces_from_gdml(bound(cfg['geometry']))
    edges = np.array(maps['grid']['xy_edges_mm'])
    folder.mkdir(exist_ok=True, parents=True)
    parts, summary = [], Counter()
    for block in plan['blocks']:
        index = block['index']
        path = folder/f'block-{index:03d}.json'
        if not path.exists():
            manifest,archive,source = original_inputs(block)
            lines = manifest['source_contract']['diagnostic_lines']
            W.require(manifest['geometry_sha256']==cfg['geometry']['sha256'] and
                      [r['window_keV'] for r in lines]==[[1172,1175],[1331,1334]],
                      'Use the original diagnostic windows and Ge geometry.')
            data = emissions(block,manifest,archive,source)
            project(data,crystal,edges,lines)
            target = path.with_suffix('.npz')
            with target.open('xb') as stream:
                np.savez_compressed(stream,**data)
            save(path,dict(declaration=declaration, producer=bind(Path(__file__)), archive=source,
                           block=block, lines=lines, rays=bind(target), summary=census(data,block['n'])))
        part = W.read(path)
        W.require(part['declaration']==declaration and part['block']==block and
                  block['offset']==summary['parents'],'Resume only the same source and parent sequence.')
        bound(part['rays'])
        parts.append(bind(path))
        summary.update(part['summary'])
        print(index,summary['parents'],summary['photons'],flush=True)
    W.require(plan['parents']==summary['parents']==sum(summary[k] for k in
              ('ray_misses','one_crossing','multiple_crossings')), 'Close the complete parent ledger.')
    save(folder/'COMPLETE.json',dict(kind=KIND, status='completed', producer=bind(Path(__file__)),
         declaration=declaration, plan=cfg['plan'], maps=cfg['maps'], source_mm=plan['source_mm'],
         parts=parts, summary=dict(summary), lines=part['lines'], scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    run(bind(args.declaration.resolve()), args.output.resolve())
