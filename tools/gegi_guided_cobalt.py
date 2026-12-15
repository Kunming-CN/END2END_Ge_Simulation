"""Whole-decay angular importance sampling for Co-60 point sources.

The at-rest model has no external orientation. Conditional on the intrinsic
decay shape, the hardest emitted gamma has a uniform direction and the
remaining rotation about it is uniform. Map its two angular coordinates
to the proposal and carry its roll with a single proper rotation. No old
transport secondary, energy deposit, candidate or native signal is rotated.
"""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import product
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import time

import scenario_workflow as W

KIND = 'gegi_guided_cobalt_v1'
MOMENTUM = ('px', 'py', 'pz')


def bind(path):
    return dict(ref=path.resolve().relative_to(W.ROOT).as_posix(), sha256=W.sha(path))


def bound(item):
    path = W.safe_path(W.ROOT, item['ref'])
    W.require(W.sha(path) == item['sha256'], 'Changed emission input: '+item['ref'])
    return path


def save(path, data):
    with path.open('xb') as stream:
        stream.write(W.encoded(data)+b'\n')
    return bind(path)


def _frame(u):
    # Rows along the selected gamma, its polar tangent and its azimuth tangent.
    x, y, z = u
    s = math.hypot(y, z)
    cphi, sphi = (y/s, z/s) if s else (1., 0.)
    return u, (-s, x*cphi, x*sphi), (0., -sphi, cphi)


def _dot(a, b):
    return math.fsum(x*y for x, y in zip(a, b, strict=True))


def _unit(p):
    length = math.hypot(*p)
    W.require(length > 0 and math.isfinite(length), 'Missing emission direction.')
    return tuple(x/length for x in p)


def orient(p, half_y, half_z, isotropic):
    """A mixture from two original uniform coordinates, with full q per sr."""
    old = _unit(p)
    u = (1.+old[0])/2
    phi = math.atan2(old[2], old[1])
    if u < isotropic:
        mode = 'sphere'
        x = 2*u/isotropic-1
        sine = math.sqrt((1-x)*(1+x))
        new = x, sine*math.cos(phi), sine*math.sin(phi)
    else:
        mode = 'slopes'
        new = _unit((1., half_y*(2*(u-isotropic)/(1-isotropic)-1), half_z*phi/math.pi))
    x, y, z = new
    # dOmega = x^3 d(y/x) d(z/x). Count both mixture components in the overlap.
    inside = x > 0 and abs(y) <= half_y*x and abs(z) <= half_z*x
    W.require(inside or mode == 'sphere', 'Slope outside its proposal rectangle.')
    rectangle = 1/(4*half_y*half_z*x**3) if inside else 0.
    q = isotropic/(4*math.pi)+(1-isotropic)*rectangle
    # R = F_new^T F_old maps old to new, preserving the conditional roll.
    rotation = [[_dot(i, j) for j in zip(*_frame(old))] for i in zip(*_frame(new))]
    return dict(component=mode, direction=new, rotation=rotation, q_per_sr=q,
                slope_density_per_sr=rectangle, target_over_proposal=1/(4*math.pi*q))


def projection(source, bounds):
    """Enclose the perspective projection of the Ge box in local slopes."""
    frame = _frame(_unit([-s for s in source]))
    vertices = []
    for corner in product(*zip(bounds[::2], bounds[1::2], strict=True)):
        ray = [v-s for v,s in zip(corner, source, strict=True)]
        x,y,z = (_dot(axis,ray) for axis in frame)
        W.require(x>0, 'The complete crystal must lie ahead of the source plane.')
        vertices.append((abs(y/x),abs(z/x)))
    return frame, tuple(map(max,zip(*vertices)))


def offaxis(photons, index, frame, slopes, isotropic):
    """Balance hard and soft gamma guides over an even number of parents.

    Each guide is a density on the orientation of the complete decay.
    Both densities are evaluated at that same orientation before weighting.
    For one photon the two guides coincide.
    """
    ordered = sorted(photons,key=lambda t:-t['ekin'])
    W.require(len(ordered) in (1,2),'Require the original one- or two-gamma branches.')
    anchor = ordered[index%len(ordered)]
    local = orient([anchor[k] for k in MOMENTUM], *slopes, isotropic)
    a,b = slopes
    densities = []
    for photon in ordered:
        p = [photon[k] for k in MOMENTUM]
        x,y,z = _unit([_dot(axis,p) for axis in local['rotation']])
        inside = x>0 and abs(y)<=a*x and abs(z)<=b*x
        densities.append(1/(4*a*b*x**3) if inside else 0.)
    rectangle = math.fsum(densities)/len(densities)
    q = isotropic/(4*math.pi)+(1-isotropic)*rectangle
    # Convert the entire rotation into detector coordinates with F^T.
    rotation = [[_dot(axis,col) for col in zip(*local['rotation'])] for axis in zip(*frame)]
    return anchor, dict(component=local['component'],rotation=rotation,
                        direction=[_dot(axis,local['direction']) for axis in zip(*frame)],
                        gamma_slope_densities_per_sr=densities,slope_density_per_sr=rectangle,
                        q_per_sr=q,target_over_proposal=1/(4*math.pi*q))


def emissions(row, library, index, slopes, isotropic, frame=None):
    event = row['transport_event']
    tracks = {item['trackid']: item for item in event['tracks']}
    root = tracks[1]
    W.require(row['source_parent_identity'] == [library['library_id'], index] and
              event['event_id'] == row['parent_id'] == index and len(tracks) == len(event['tracks'])
              and root['particle'] == 1000270600 and root['parent_trackid'] == 0 and root['ekin'] == 0,
              'Use every original at-rest Co-60 parent in its original order.')
    chain = [root]
    # Follow the ion tree, never the all-descendant photon diagnostic.
    ion = root
    for depth in range(3):
        children = [item for item in tracks.values() if item['parent_trackid'] == ion['trackid']]
        particles = sorted(t['particle'] for t in children)
        W.require((particles == [-12, 11, 1000280609] if depth == 0 else
                   particles in ([22, 1000280609], [22, 1000280600])) and
                  all(t['procid'] == 6403 and t['time'] == row['parent_origin_absolute_ns'] == 0 and
                      all(t[k] == root[k] for k in ('xloc','yloc','zloc')) for t in children),
                  'Require a complete prompt, co-located Co-60 decay tree.')
        chain.extend(children)
        ion = next(t for t in children if t['particle'] > 1000000000)
        if ion['particle'] == 1000280600:
            break
    W.require(ion['particle'] == 1000280600, 'Missing terminal nickel ion.')
    photons = [t for t in chain if t['particle'] == 22]
    decay_ids = {t['track_id'] for t in event['decay_photons'] if t['creation_process'] == 'RadioactiveDecay'}
    W.require(decay_ids == {t['trackid'] for t in photons}, 'Lost nuclear gamma ancestry.')
    if frame is None:
        anchor = max(photons, key=lambda tr: tr['ekin'])
        proposal = orient([anchor[k] for k in MOMENTUM], *slopes, isotropic)
    else:
        anchor,proposal = offaxis(photons,index,frame,slopes,isotropic)
    parents = {t['parent_trackid'] for t in chain}
    particles = []
    for t in chain:
        p = [t[k] for k in MOMENTUM]
        rotated = [_dot(axis, p) for axis in proposal['rotation']]
        particles.append(dict(track_id=t['trackid'], parent_track_id=t['parent_trackid'],
                              raw_row_index=t['raw_row_index'], pdg=t['particle'], time_ns=t['time'],
                              energy_MeV=t['ekin'], momentum_MeV_c=rotated, propagate=t['trackid'] not in parents))
    return dict(parent_id=index, original_identity=row['source_parent_identity'],
                guide_track_id=anchor['trackid'], photon_count=len(photons),
                proposal=proposal, particles=particles)


def prepare(folder):
    cfg = W.read(folder/'declaration.json')
    lib = W.read(bound(cfg['source']))
    grid = W.read(bound(cfg['grid']))
    mixture = cfg['isotropic_fraction']
    guided = cfg.get('orientation')=='balanced_offaxis'
    if guided:
        W.require(cfg['parents']%2==0,'Both photon guides need equal allocations.')
    W.require(cfg['kind'] == KIND+'_declaration' and 0 < mixture < 1 and
              lib['source_id'] == 'co60_point_decay_v1' and lib['initial_parent_count'] == cfg['parents']
              and cfg['engine'] == 'MTwist' and cfg['seed'] == lib['seed'] and
              lib['coordinate_transform']['rotation_local_to_global'] == [[1,0,0],[0,1,0],[0,0,1]]
              and lib['coordinate_transform']['translation_global_mm'] == [0,0,0],
              'Use the declared at-rest bank and canonical detector frame.')
    xmin, xmax, ymin, ymax, zmin, zmax = lib['model_contract']['bounds_mm']
    records = bound(lib['records'])
    roster = []
    if guided:
        poses = {r['id']:r for r in grid['cases']}
        points = [poses[r['bank']] for r in cfg['positions']]
    else:
        points = grid['source_points']
    for point, item in zip(points, cfg['positions'], strict=True):
        meta = W.read(bound(item['reference']))
        source = point['source_mm']
        distance = xmin-source[0]
        paired = (item['id']=='guided-'+point['id'] and meta['seed']==point['seed'] if guided else
                  item['id']==point['id'] and source[1:]==[0,0] and ymin==-ymax and zmin==-zmax
                  and distance>0 and meta['seed']==cfg['seed'])
        W.require(paired and meta['model_contract'] == lib['model_contract']
                  and meta['coordinate_transform'] == lib['coordinate_transform']
                  and source == meta['source_position_global_mm'] and meta['primary_count'] == cfg['parents']
                  and all(meta['files_sha256'][name] == item[key]['sha256']
                          for name, key in (('geometry.gdml','geometry'), ('run.mac','macro'))),
                  'Keep the paired position, crystal, parent denominator and transport settings.')
        out = folder/item['id']
        out.mkdir()
        frame,slopes = (projection(source,lib['model_contract']['bounds_mm']) if guided
                        else (None,(ymax/distance,zmax/distance)))
        counts = Counter()
        weights = []
        with records.open('rb') as rows, (out/'parents.jsonl').open('xb') as log, (out/'emissions.dat').open('x') as data:
            for i, line in enumerate(rows):
                history = emissions(json.loads(line), lib, i, slopes, mixture, frame)
                log.write(W.encoded(history)+b'\n')
                leaves = [t for t in history['particles'] if t['propagate']]
                print(i, len(leaves), *source, 0, file=data)
                for leaf in leaves:
                    print(leaf['pdg'], leaf['energy_MeV'], *leaf['momentum_MeV_c'], file=data)
                proposal = history['proposal']
                weights.append(proposal['target_over_proposal'])
                counts[proposal['component']] += 1
                counts['photons'] += history['photon_count']
                counts['leaves'] += len(leaves)
        W.require(len(weights) == cfg['parents'], 'Incomplete parent input.')
        shutil.copyfile(bound(item['geometry']), out/'geometry.gdml')
        prefix, generator, _ = bound(item['macro']).read_text().partition('/RMG/Generator/Select GPS')
        W.require(generator and 'RandomEngine JamesRandom' in prefix, 'Use the registered remage physics.')
        macro = prefix.replace('RandomEngine JamesRandom', 'RandomEngine '+cfg['engine'])
        macro = '# Prompt correlated Co60 leaves\n'+macro[macro.index('/RMG/Manager/'):]
        macro += '/RMG/Generator/Select UserDefined\n/run/beamOn '+str(cfg['parents'])+'\n'
        with (out/'run.mac').open('x', newline='\n') as stream:
            stream.write(macro)
        roster.append(dict(id=item['id'], half_slopes=slopes, counts=dict(counts),
                           mean_weight=math.fsum(weights)/len(weights),
                           inputs={name:bind(out/name) for name in ('parents.jsonl','emissions.dat','geometry.gdml','run.mac')}))
    return save(folder/'prepared.json',dict(kind=KIND+'_prepared', declaration=bind(folder/'declaration.json'),
                generator=bind(W.ROOT/'transport/gegi_emission_generator.cc'), adapter=bind(Path(__file__)), positions=roster))


def propagate(folder):
    import sys
    sys.path.insert(0, str(W.ROOT/'transport'))
    import gegi_source as physical
    plan = W.read(folder/'prepared.json')
    cfg = W.read(bound(plan['declaration']))
    receipt_path = bound(cfg['build']) if 'build' in cfg else folder/'build/build.json'
    build = W.read(receipt_path)
    binary = (receipt_path.parent/'gegi-emissions').resolve()
    W.require(build['status'] == 'complete' and build['source_sha256'] == plan['generator']['sha256']
              and W.sha(binary) == build['executable_sha256'], 'Use the declared serial emission generator.')
    for entry, item in zip(plan['positions'], cfg['positions'], strict=True):
        out = folder/entry['id']
        for ref in entry['inputs'].values():
            bound(ref)
        receipt = out/'transport.json'
        if receipt.exists():
            prior = W.read(receipt)
            W.require(prior['status'] == 'complete' and prior['prepared'] == bind(folder/'prepared.json'),
                      'Preserve the existing attempt.')
            bound(prior['raw'])
            continue
        meta = W.read(bound(item['reference']))
        W.require(meta['runtime']['prefix'] == sys.prefix and not (out/'truth.lh5').exists(),
                  'Use the existing locked transport environment and preserve prior raw outputs.')
        cmd = physical.command(meta)
        cmd[0] = str(binary)
        cmd.remove('--flat-output')  # Python wrapper option, native remage already emits flat tables.
        t0 = time.monotonic()
        result = dict(kind=KIND+'_transport', prepared=bind(folder/'prepared.json'), build=bind(receipt_path),
                      id=entry['id'], command=cmd, status='failed', runner=bind(Path(__file__)))
        with (out/'transport.log').open('x') as log:
            result['returncode'] = subprocess.run(cmd, cwd=out, stdout=log, stderr=subprocess.STDOUT).returncode
        result.update(seconds=time.monotonic()-t0, log=bind(out/'transport.log'))
        if (out/'truth.lh5').exists():
            result['raw'] = bind(out/'truth.lh5')
        if result['returncode'] == 0 and 'raw' in result and not re.search(
                physical.DIAGNOSTIC, (out/'transport.log').read_text(errors='replace'), re.I):
            result['status'] = 'complete'
        save(receipt, result)
        print(entry['id'], result['status'], result['seconds'], flush=True)
        W.require(result['status'] == 'complete', 'Preserve the failed run and its log.')


def _reader(histories, roots):
    def read_tracks(rows, names, meta):
        W.require(len(rows['vtx']) == 1, 'Require one emission vertex per complete parent.')
        v = rows['vtx'][0]
        emitted = histories[v['evtid']]
        leaves = [t for t in emitted['particles'] if t['propagate']]
        primaries = rows['particles']
        pos = meta['source_position_global_mm']
        by_id = {t['trackid']:t for t in rows['tracks']}
        W.require(v['n_part'] == len(leaves) == len(primaries) and v['time'] == 0 and
                  emitted['parent_id'] == v['evtid'] and len(by_id) == len(rows['tracks']) and
                  all(abs(1000*v[a]-b) < 1e-9 for a,b in zip(('xloc','yloc','zloc'),pos,strict=True)),
                  'Preserve the complete prompt emission vertex and position in mm.')
        for i, (particle, leaf) in enumerate(zip(primaries, leaves, strict=True), 1):
            tr = by_id[i]
            # remage 1.1.0 numbers particles within this one vertex from zero.
            W.require(tr['parent_trackid'] == 0 and tr['time'] == leaf['time_ns'] and particle['vertexid'] == i-1
                      and all(tr[k] == v[k] for k in ('xloc','yloc','zloc')),
                      'Keep the original prompt emission clock and primary track.')
            for actual in (particle, tr):
                W.require(actual['particle'] == leaf['pdg'] and
                          math.isclose(actual['ekin'],leaf['energy_MeV'],rel_tol=1e-12,abs_tol=1e-12) and
                          all(math.isclose(actual[k],p,rel_tol=1e-10,abs_tol=1e-12)
                              for k,p in zip(MOMENTUM,leaf['momentum_MeV_c'],strict=True)),
                          f"Changed primary particle at parent {v['evtid']} track {i}.")
        for tid,t in by_id.items():
            parent = t['parent_trackid']
            W.require((1 <= tid <= len(leaves)) if not parent else
                      parent in by_id and parent < tid and t['procid'] in names and t['time'] >= by_id[parent]['time'],
                      'Incomplete or inconsistent descendant ancestry.')
        roots[:] = primaries
        return by_id
    return read_tracks


def export(folder):
    """Bind the complete decay tree to fresh descendants by event and primary index."""
    import sys
    sys.path.insert(0, str(W.ROOT/'transport'))
    import gegi_source as physical
    plan = W.read(folder/'prepared.json')
    cfg = W.read(bound(plan['declaration']))
    summaries = []
    for entry, item in zip(plan['positions'],cfg['positions'],strict=True):
        out = folder/entry['id']
        run = W.read(out/'transport.json')
        meta = W.read(bound(item['reference']))
        W.require(run['status']=='complete' and run['prepared']==bind(folder/'prepared.json')
                  and run['id']==entry['id']==item['id'] and 'Using MTwistEngine' in bound(run['log']).read_text(),
                  'Use the completed paired raw transport and actual proposed primary inputs.')
        with bound(entry['inputs']['parents.jsonl']).open('rb') as lines:
            histories = [json.loads(line) for line in lines]
        weights, records, roots = [], [], []
        raw = physical.events(bound(run['raw']),meta,native_empty_uid_aliases=True,
                              primary_track_reader=_reader(histories,roots))
        for i,(event,history) in enumerate(zip(raw,histories,strict=True)):
            W.require(event['event_id']==history['parent_id']==i, 'Retain every ordinal and zero.')
            # events() provides a single-primary diagnostic. Here every leaf is a primary,
            # and actual nuclear lines come from the bound decay tree only.
            trace = {k:event[k] for k in ('event_id','initial_primary_id','global_decay_id','source_id',
                     'vertex','energy_keV','truth_edep_keV','material_energy_keV','steps','pulse_groups')}
            trace['primaries'] = list(roots)
            trace['decay_track_by_primary_track'] = {str(j):tr['track_id'] for j,tr in
                    enumerate((t for t in history['particles'] if t['propagate']),1)}
            weight = history['proposal']['target_over_proposal']
            weights.append(weight if event['steps'] else 0.)
            records.append(dict(parent_id=i,original_identity=history['original_identity'],
                                target_over_proposal=weight,transport_event=trace))
        n = cfg['parents']
        W.require(len(records)==n, 'Retain the original parent denominator.')
        total = math.fsum(weights)
        hits = sum(w>0 for w in weights)
        hit_mass = total/n
        values = dict(initial_parents=n,nonzero_parents=hits,zero_parents=n-hits,
                      positive_ge_rows=sum(len(row['transport_event']['steps']) for row in records),
                      groups=sum(len(row['transport_event']['pulse_groups']) for row in records),
                      hit_probability_estimate=hit_mass,
                      hit_weight_ess=total**2/math.fsum(w*w for w in weights) if total else None,
                      maximum_hit_share=max(weights)/total if total else None,
                      hit_standard_error=math.sqrt(math.fsum((w-hit_mass)**2 for w in weights)/(n*(n-1))))
        path = out/'deposits.jsonl'
        with path.open('xb') as stream:
            for row in records:
                stream.write(W.encoded(row)+b'\n')
        info = dict(kind=KIND+'_deposits', id=entry['id'], records=bind(path),transport=bind(out/'transport.json'),
                    emissions=entry['inputs']['parents.jsonl'],reference=item['reference'],geometry=item['geometry'],
                    initial_parent_count=n,source_position_global_mm=meta['source_position_global_mm'],
                    census=values,reader=bind(Path(physical.__file__)),exporter=bind(Path(__file__)))
        summaries.append(save(out/'deposits.json',info))
        print(entry['id'],values,flush=True)
    save(folder/'transport-complete.json',dict(kind=KIND+'_transport_result',prepared=bind(folder/'prepared.json'),
         positions=summaries,scope='Coupled numerical weighted probability of any positive Ge deposit per parent. '
         'Original denominator. No measured trigger, selection efficiency, distance or precision claim.'))


def native_batch(declaration):
    """Join positions for one worker only. Keep two separate importance measures."""
    result = W.read(bound(declaration['transport']))
    W.require(result['kind']==KIND+'_transport_result', 'Require completed emission transport.')
    parents, census = [], {}
    geometry = model = None
    for ref in result['positions']:
        position = W.read(bound(ref))
        meta = W.read(bound(position['reference']))
        run = W.read(bound(position['transport']))
        W.require(run['prepared']==result['prepared'] and run['id']==position['id'] and
                  position['id'] not in census and position['kind']==KIND+'_deposits',
                  'Bind both original guided positions and transport files.')
        if geometry is None:
            geometry, model = position['geometry'], meta['model_contract']
        W.require(position['geometry']['sha256']==geometry['sha256'] and model==meta['model_contract'],
                  'Only one detector may share the response worker.')
        census[position['id']] = position['census']
        first = len(parents)
        with bound(position['records']).open('rb') as stream:
            for i,line in enumerate(stream):
                row = json.loads(line)
                event = row['transport_event']
                W.require(row['parent_id']==event['event_id']==event['initial_primary_id']==i
                          and event['vertex']['time']==0 and row['target_over_proposal']>0,
                          'Keep the original weighted parent and time.')
                # The store key is unique across positions. Physical IDs remain local.
                event['transport_position_id'] = position['id']
                event['transport_event_id'] = i
                event['event_id'] = first+i
                steps = {s['raw_row_index']:s for s in event['steps']}
                groups = [dict(original_group_id=g['group_id'],onset_from_parent_ns=g['origin_time_ns'],
                               expected_transport_steps=[steps[j] for j in g['row_indices']])
                          for g in event['pulse_groups']]
                parents.append(dict(parent_id=i,source_parent_identity=[position['id'],i],
                                    source_id=event['source_id'],parent_origin_absolute_ns=0,
                                    transport_event=event,native_groups=groups,
                                    deposition_status='nonzero_deposit' if steps else 'zero_deposit'))
        W.require(len(parents)-first==position['initial_parent_count'] and
                  sum(len(p['native_groups']) for p in parents[first:])==position['census']['groups'],
                  'Preserve every original parent and pulse group.')
    W.require({k:v['groups'] for k,v in census.items()}==declaration['group_counts'],
              'The complete batch must match its declared per-position counts.')
    return (dict(parents=parents,census=census,initial_parent_count=len(parents)),
            dict(provenance={'transport_inputs':{'geometry.gdml':geometry}},
                 model_contract=model,coordinate_transform=model['coordinate_transform']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['prepare','propagate','export'])
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    folder = args.directory.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'), 'Use the project-local declared operation.')
    if args.stage == 'prepare':
        print(prepare(folder))
    elif args.stage == 'propagate':
        propagate(folder)
    else:
        export(folder)
