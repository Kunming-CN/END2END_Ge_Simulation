"""Joint direct Ge response of a complete at-rest cobalt emission population."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from gegi_guided_cobalt import W, bind, bound, save
from gegi_ideal_two_interaction_mass import ray_intervals
from gegi_passive_chain_geometry import CanonicalMaterialPaths
from gegi_passive_chain_rates import ExactMaterialRates
from gegi_passive_source import SourceModel

KIND = 'gegi_cobalt_direct_parent_v1'


def read(item):
    return W.read(bound(item))


def parent_counts(n, primary, p):
    """Probabilities of 0, 1 and at least 2 interacting photons in each decay."""
    out = np.zeros((n,3))
    out[:,0] = 1.
    if not len(primary):
        return out
    order = np.argsort(primary,kind='stable')
    ids = primary[order]
    start, count = np.unique(ids,return_index=True,return_counts=True)[1:]
    for j in range(count.max()):
        index = order[start[count>j]+j]
        i, prob = primary[index], p[index]
        # Each update includes at most one photon for each parent.
        zero, one = out[i,0], out[i,1]
        out[i,2] += one*prob
        out[i,1] = one*(1-prob)+zero*prob
        out[i,0] = zero*(1-prob)
    return out


def x_integral(edges, x, dx, chord, mu, survival, line):
    """Exact exponential flight integral within each nominal X interval."""
    delta = edges[None,1:-1]-x[:,None]
    split = np.divide(delta,dx[:,None],out=np.zeros_like(delta),where=dx[:,None]!=0)
    limits = np.sort(np.clip(split,0.,chord[:,None]),axis=1)
    cuts = np.column_stack((np.zeros(len(chord)),limits,chord))
    a, width = cuts[:,:-1], np.diff(cuts)
    weight = survival[:,None]*np.exp(-mu[:,None]*a)*(-np.expm1(-mu[:,None]*width))
    cell = np.searchsorted(edges[1:-1],x[:,None]+dx[:,None]*(a+width/2),side='right')
    return np.bincount((line[:,None]*18+cell).ravel(),weights=weight.ravel(),minlength=54).reshape(3,18)


class DirectParents:
    def __init__(self,cfg):
        self.model = CanonicalMaterialPaths(W.ROOT,cfg['geometry'])
        self.shield = SourceModel(self.model.asset,self.model.layout,{})
        rates = ExactMaterialRates(W.ROOT,geometry_binding=cfg['geometry'],
            passive_receipts=[cfg['rates']],ge_table_bindings=[cfg['ge_table']])
        self.energy = np.array(sorted(read(cfg['rates'])['energies_keV']))
        self.mu = np.array([[rates.rate_at(m,e).total_per_mm for m in ('G4_Ge','G4_Al','G4_AIR')]
                            for e in self.energy])
        self.rate_inputs = rates.identity['input_bindings']
        maps = read(cfg['maps'])
        self.edges = np.array(maps['grid']['xy_edges_mm'])
        self.positions = maps['positions_mm']
        self.origin = np.array(read(cfg['incidence'])['source_mm'])

    def block(self, rays, n):
        key = np.searchsorted(self.energy,rays['energy_keV'])
        W.require(np.all(key<len(self.energy)) and np.array_equal(self.energy[key],rays['energy_keV']),
                  'Require exact material data for every source photon energy.')
        direction = rays['momentum_MeV']/np.linalg.norm(rays['momentum_MeV'],axis=1)[:,None]
        return {k:self.response(p,rays,direction,self.mu[key],n) for k,p in self.positions.items()}

    def response(self, point, rays, direction, coefficients, n):
        W.require(self.model.source_admissible(point),'Expected an external source in detector coordinates.')
        shift = np.asarray(point)-self.origin
        if np.any(shift):
            birth = rays['position_mm']+shift
            start,chord = ray_intervals(self.model.crystal,birth,direction)
        else:
            birth = rays['position_mm']
            start,chord = rays['entry_mm'],rays['chord_mm']
        mask = chord>0.
        length = chord[mask]
        entry = birth[mask]+direction[mask]*start[mask,None]
        paths = self.shield.paths_mm(birth[mask],entry)
        ge,al,air = coefficients[mask].T
        aluminium = sum(paths[p['name']] for p in self.model.layout['parts'])
        survival = np.exp(-al*aluminium-air*paths['G4_AIR'])
        p = survival*(-np.expm1(-ge*length))
        counts = parent_counts(n,rays['primary'][mask],p)
        profile = x_integral(self.edges,entry[:,0],direction[mask,0],length,ge,survival,rays['line'][mask])
        W.require(np.all((p>=0)&(p<=1)) and np.allclose(counts.sum(axis=1),1.,rtol=1e-12,atol=0.)
                  and np.isclose(profile.sum(),p.sum(),rtol=1e-12,atol=0.),
                  'Direct photon and whole-parent probability ledgers must close.')
        return counts,profile


def run(declaration, folder):
    cfg = read(declaration)
    source = read(cfg['incidence'])
    matrix = read(cfg['matrix'])
    calibration = read(cfg['rate_declaration'])
    for item in cfg['inputs']+calibration['inputs']:
        bound(item)
    W.require(cfg['kind']==KIND+'_declaration' and cfg['maps']==source['maps'] and
              read(cfg['maps'])['sources']==cfg['matrix'] and calibration['incidence']==cfg['incidence']
              and read(cfg['rates'])['original_energy_file']['sha256']==calibration['energies']['sha256'],
              'Keep the full emission, matrix and material identity.')
    model = DirectParents(cfg)
    keys = list(model.positions)
    parts, prob = [], []
    totals = np.zeros((len(keys),3))
    profiles = np.zeros((len(keys),3,18))
    folder.mkdir(exist_ok=True,parents=True)
    offset = 0
    for i,item in enumerate(source['parts']):
        part = read(item)
        block = part['block']
        W.require(block['index']==i and block['offset']==offset,'Preserve the original population order.')
        offset += block['n']
        path = folder/f'block-{i:03d}.json'
        if not path.exists():
            with np.load(bound(part['rays']),allow_pickle=False) as data:
                output = model.block(dict(data),block['n'])
            target = path.with_suffix('.npz')
            with target.open('xb') as stream:
                np.savez_compressed(stream, counts=np.stack([output[k][0] for k in keys]),
                                    profile=np.stack([output[k][1] for k in keys]))
            save(path,dict(declaration=declaration,incidence=item,producer=bind(Path(__file__)),
                           keys=keys,probabilities=bind(target)))
        saved = W.read(path)
        W.require(saved['declaration']==declaration and saved['keys']==keys and saved['incidence']==item,
                  'Resume the same direct response blocks.')
        with np.load(bound(saved['probabilities']),allow_pickle=False) as data:
            counts = data['counts']
            totals += counts.sum(axis=1)
            profiles += data['profile']
            prob.append(counts[:,:,1:].sum(axis=2))
        parts.append(bind(path))
        print(i,offset,flush=True)
    n = source['summary']['parents']
    W.require(n==offset,'Missing a source parent.')
    # The same emission sample is shared across hypothetical locations.
    covariance = np.cov(np.concatenate(prob,axis=1),ddof=1)/n
    summary = {}
    for i,k in enumerate(keys):
        none,one,multiple = (totals[i]/n).tolist()
        summary[k] = dict(none=none,one=one,multiple=multiple,any=one+multiple,
                          sampling_se=float(np.sqrt(covariance[i,i])),
                          expected_photons=float(profiles[i].sum()/n),line_x=(profiles[i]/n).tolist())
    poses = {}
    for k,local in matrix['roster'].items():
        p = np.array([summary[name]['any'] for name in local])
        shares = p/p.sum()
        indices = [keys.index(name) for name in local]
        jac = (np.eye(len(p))-shares[:,None])/p.sum()
        cov = jac@covariance[np.ix_(indices,indices)]@jac.T
        poses[k] = dict(local=local,equal_time=shares.tolist(),covariance=cov.tolist())
    save(folder/'COMPLETE.json',dict(kind=KIND,status='direct_parent_response',producer=bind(Path(__file__)),
         declaration=declaration, incidence=cfg['incidence'], matrix=cfg['matrix'], rate_inputs=model.rate_inputs,
         keys=keys,positions_mm=model.positions,parents=n,parts=parts,summary=summary,poses=poses,
         covariance=covariance.tolist(),scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    run(bind(args.declaration.resolve()),args.output.resolve())
