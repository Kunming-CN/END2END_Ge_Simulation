"""Uncollided photon sensitivity in the canonical Ge crystal, per emitted photon."""
import argparse
import math
from pathlib import Path

import numpy as np

from gegi_guided_cobalt import W, bind, bound, save
from gegi_imaging import PITCH_MM
from gegi_passive_chain_geometry import CanonicalMaterialPaths
from gegi_passive_chain_rates import ExactMaterialRates
from gegi_passive_source import SourceModel

KIND = 'gegi_first_interaction_map_v1'


def _clip(vertices, normal, offset):
    """Keep the part of one ordered polygon inside a crystal halfspace."""
    clipped = []
    for a, b in zip(vertices, vertices[1:]+vertices[:1]):
        da, db = offset-normal@a, offset-normal@b
        if da >= 0:
            clipped.append(a)
        if (da < 0) != (db < 0):
            clipped.append(a+(b-a)*(da/(da-db)))
    return clipped


def volume_rule(crystal, order):
    normals, offsets = crystal
    z = normals[:, 2]
    lower, upper = -min(offsets[z == -1]), min(offsets[z == 1])
    sides = list(zip(normals[z == 0, :2], offsets[z == 0]))
    radius = min(offsets[normals[:, 0] == 1])
    edges = np.r_[-radius, PITCH_MM*np.arange(-8, 9), radius]
    x, w = np.polynomial.legendre.leggauss(order)
    u, v, t = (a.ravel() for a in np.meshgrid(*[(1+x)/2]*3, indexing='ij'))
    weight = np.einsum('i,j,k->ijk', w, w, w).ravel()*(1-u)*(upper-lower)/8
    xyz, weights, cells = [], [], []
    for i, (x0, x1) in enumerate(zip(edges, edges[1:])):
        for j, (y0, y1) in enumerate(zip(edges, edges[1:])):
            poly = list(np.array([[x0,y0], [x1,y0], [x1,y1], [x0,y1]]))
            for n, d in sides:
                poly = _clip(poly, n, d)
            for k in range(2, len(poly)):
                a = poly[0]
                b, c = poly[k-1]-a, poly[k]-a
                jac = abs(b[0]*c[1]-b[1]*c[0])
                if jac == 0:
                    continue
                xy = a+u[:, None]*b+((1-u)*v)[:, None]*c
                xyz.append(np.column_stack((xy, lower+(upper-lower)*t)))
                weights.append(weight*jac)
                cells.append(np.full(len(t), i*18+j))
    weights = np.concatenate(weights)
    # Intersection of two 90 mm squares with a relative 45 degree rotation.
    volume = 2*(math.sqrt(2)-1)*(2*radius)**2*(upper-lower)
    W.require(math.isclose(float(weights.sum()), volume, rel_tol=1e-12),
              'The nominal pitch regions must include the entire crystal.')
    grid = dict(xy_edges_mm=edges.tolist(), z_mm=[lower, upper], order=order,
                nodes=len(weights), volume_mm3=float(weights.sum()), pitch_mm=PITCH_MM,
                axes='[x][y] in increasing world mm. Outer bins cover the crystal periphery. '
                     'Each probability includes its clipped volume and full depth.')
    return np.concatenate(xyz), weights, np.concatenate(cells), grid


class DirectResponse:
    """Evaluate continuous source coordinates with exact saved line energies."""
    def __init__(self, cfg):
        self.model = CanonicalMaterialPaths(W.ROOT, cfg['geometry'])
        rates = ExactMaterialRates(W.ROOT, geometry_binding=cfg['geometry'],
            passive_receipts=[cfg['passive'], cfg['new_rates']], ge_table_bindings=[cfg['ge_table']])
        self.lines = {}
        for energy in cfg['lines_keV']:
            ge, al, air = (rates.rate_at(m, energy) for m in ('G4_Ge','G4_Al','G4_AIR'))
            W.require(None not in (ge, al, air), f'Missing exact material coefficient for {energy} keV.')
            self.lines[energy] = ge, al.total_per_mm, air.total_per_mm
        self.shield = SourceModel(self.model.asset, self.model.layout, {})
        self.points, self.weights, self.cells, self.grid = volume_rule(self.model.crystal, cfg['order'])
        self.inputs = rates.identity['input_bindings']

    def response(self, source_mm):
        W.require(self.model.source_admissible(source_mm), 'Use an exterior source in the canonical world.')
        source = np.asarray(source_mm, float)
        normals, offsets = self.model.crystal
        masses = {e: np.zeros(18*18) for e in self.lines}
        for start in range(0, len(self.points), 16384):
            index = slice(start, start+16384)
            points = self.points[index]
            delta = points-source
            distance = np.linalg.norm(delta, axis=1)
            reverse = -delta/distance[:, None]
            slopes = reverse@normals.T
            margins = offsets-points@normals.T
            # Walk back from each interior point to its first Ge boundary.
            ge_mm = np.min(np.divide(margins, slopes, out=np.full_like(slopes, np.inf),
                                     where=slopes > 0), axis=1)
            W.require(np.all((ge_mm > 0) & (ge_mm < distance)), 'Invalid interior Ge flight.')
            paths = self.shield.paths_mm(source, points+reverse*ge_mm[:, None])
            al_mm = sum(paths[p['name']] for p in self.model.layout['parts'])
            air_mm = paths['G4_AIR']
            flux = self.weights[index]/(4*math.pi*distance**2)
            for energy, (ge, al, air) in self.lines.items():
                depth = ge.total_per_mm*ge_mm+al*al_mm+air*air_mm
                mass = flux*ge.total_per_mm*np.exp(-depth)
                masses[energy] += np.bincount(self.cells[index], weights=mass, minlength=18*18)
        result = []
        for energy, values in masses.items():
            total = float(values.sum())
            W.require(0 < total <= 1 and np.all(values >= 0), 'Invalid first-flight probability.')
            ge = self.lines[energy][0]
            photo = total*ge.photoelectric_per_mm/ge.total_per_mm
            compton = total*ge.compton_per_mm/ge.total_per_mm
            result.append(dict(energy_keV=energy, total=total, photoelectric=photo, compton=compton,
                               rayleigh_and_pair=total-photo-compton, cells=values.reshape(18,18).tolist()))
        return result


def archive_reference(cfg, positions):
    campaign = W.read(bound(cfg['campaign']))
    bound(cfg['campaign_plan'])
    W.require(campaign['plan_sha256'] == cfg['campaign_plan']['sha256'], 'Wrong campaign plan.')
    comparisons = []
    for group, x in [('gamma-left', -40.), ('gamma-right', 40.)]:
        position = [x, 0., 40.]
        key, = [name for name, p in positions.items() if p == position]
        n = hits = 0
        seeds = []
        for i, item in enumerate(cfg['archive'][group]):
            path = bound(item)
            done = W.read(path)
            identity = done['identity']
            batch = identity['batch']
            W.require(identity['source_group'] == group and batch['batch_index'] == i and
                      batch['global_initial_offset'] == n and
                      campaign['chunks'][str(identity['chunk_index'])] == item['sha256'],
                      'Keep the original group, order and full photon population.')
            def artifact(name):
                ref = (path.parent/name).relative_to(W.ROOT).as_posix()
                return W.read(bound(dict(ref=ref, sha256=done['artifacts'][name]['sha256'])))
            src = artifact('transport/prepared.json')['source_contract']
            manifest = artifact('transport/stream/manifest.json')
            events = manifest['event_storage']
            W.require(src['id'] == 'gegi_mono_gamma_v1' and src['particle'] == 'gamma' and
                      src['angular_policy'] == 'isotropic_4pi' and src['distribution'] == 'point' and
                      src['particles_per_primary'] == 1 and src['energy_keV'] == 662. and
                      src['time_ns'] == 0 and src['position_global_mm'] == position and
                      manifest['geometry_sha256'] == cfg['geometry']['sha256'] and
                      events['initial_primaries'] == events['efficiency_denominator'] == batch['primary_count']
                      == events['zero_deposit_primaries']+events['nonzero_primaries'],
                      'The archived source, geometry or denominator differs.')
            seeds.append(batch['radiation_seed'])
            n += batch['primary_count']
            hits += events['nonzero_primaries']
        tally = campaign['groups'][group]
        W.require(n == tally['initial_primaries'] and hits == tally['nonzero_primaries'] and
                  n-hits == tally['zero_deposit_primaries'], 'Incomplete monoenergetic archive.')
        p = hits/n
        comparisons.append(dict(group=group, key=key, energy_keV=662., emitted=n, nonzero=hits,
                                zero=n-hits, fraction=p, binomial_se=math.sqrt(p*(1-p)/n), seeds=seeds))
    return comparisons


def run(declaration, output):
    cfg = W.read(declaration)
    W.require(cfg['kind'] == KIND+'_declaration' and cfg['order'] == 8 and
              cfg['lines_keV'] == [661.657, 662., 1173.228, 1332.492], 'Use the declared lines and volume rule.')
    bound(cfg['rate_declaration'])
    matrix = W.read(bound(cfg['sources']))
    positions = matrix['positions_mm'] | matrix['local_positions_mm']
    comparison = archive_reference(cfg, positions)
    model = DirectResponse(cfg)
    output.mkdir(parents=True, exist_ok=True)
    rows = {key:model.response(p) for key, p in positions.items()}
    for row in comparison:
        row['direct'] = next(x['total'] for x in rows[row['key']] if x['energy_keV'] == row['energy_keV'])
    profiles = []
    for key, local in matrix['roster'].items():
        for i, energy in enumerate(cfg['lines_keV']):
            mass = [rows[k][i]['total'] for k in local]
            profiles.append(dict(key=key, energy_keV=energy, local=local, mass=mass,
                                 equal_exposure_fraction=[x/math.fsum(mass) for x in mass]))
    result = dict(kind=KIND, status='completed', declaration=bind(declaration), sources=cfg['sources'],
                  geometry=model.model.identity, rate_inputs=model.inputs, grid=model.grid, rows=rows,
                  positions_mm=positions, poses_mm=matrix['poses'], rotation_y_deg=matrix['rotation'],
                  profiles=profiles, comparison=comparison, scope=cfg['scope'], producer=bind(Path(__file__)))
    save(output/'COMPLETE.json', result)
    for c in comparison:
        print(c['group'], c['nonzero'], c['emitted'], c['fraction'], c['binomial_se'], c['direct'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    run(args.declaration.resolve(), args.output.resolve())
