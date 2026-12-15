"""Two-ray range response anchored to the original whole-decay probabilities."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from gegi_first_interaction_map import DirectResponse
from gegi_guided_cobalt import W, bind, bound, save

KIND = 'gegi_pose_range_response_v1'


def read(ref):
    return W.read(bound(ref))


def local(source, origin, angle):
    W.require(angle in (0,180),'Use the three registered rotations about Y.')
    sign = 1 if angle==0 else -1
    return [(s-o)*f for s,o,f in zip(source,origin,(sign,1,sign),strict=True)]


def run(declaration,folder):
    cfg = read(declaration)
    maps = read(cfg['maps'])
    parent = read(cfg['direct'])
    matrix = read(parent['matrix'])
    for item in cfg['inputs']:
        bound(item)
    W.require(cfg['kind']==KIND+'_declaration' and maps['sources']==parent['matrix']
              and read(parent['declaration'])['maps']==cfg['maps'] and maps['poses_mm']==matrix['poses']
              and maps['rotation_y_deg']==matrix['rotation'] and cfg['lines_keV']==[1173.228,1332.492],
              'Keep the original pose convention, line energies and endpoint probabilities.')
    model = DirectResponse(dict(read(maps['declaration']),lines_keV=cfg['lines_keV']))
    W.require(model.grid==maps['grid'],'Use the saved crystal quadrature.')
    folder.mkdir(parents=True,exist_ok=True)
    positions = {tuple(p):k for k,p in maps['positions_mm'].items()}
    cache,parts = {},[]

    def response(point):
        key = tuple(point)
        if key not in cache:
            if key in positions:
                rows = maps['rows'][positions[key]]
            else:
                path = folder/f'local-{len(parts):03d}.json'
                if not path.exists():
                    rows = model.response(point)
                    save(path,dict(declaration=declaration,position_mm=point,rows=rows))
                item = W.read(path)
                W.require(item['declaration']==declaration and item['position_mm']==point,
                          'Resume only the original interior map.')
                rows = item['rows']
                parts.append(bind(path))
            by_energy = {r['energy_keV']:r['total'] for r in rows}
            cache[key] = [by_energy[e] for e in cfg['lines_keV']]
        return cache[key]

    profiles = {}
    for side,sign in [('left',-1),('right',1)]:
        endpoints = [next(k for k,v in matrix['positions_mm'].items() if v==[sign*d,0,d])
                     for d in cfg['axis_endpoints_mm']]
        lo,hi = cfg['axis_endpoints_mm']
        # The midpoint is shared by the aligned views. The axis spacing
        # cannot exceed one pitch and reflected coordinates share a map.
        segments = 2*math.ceil((hi-lo)/(2*maps['grid']['pitch_mm']))
        profile = []
        for step in range(segments+1):
            d = lo+(hi-lo)*step/segments
            source = [sign*d,0,d]
            points = [local(source,p,a) for p,a in zip(matrix['poses'],matrix['rotation'],strict=True)]
            lines = [response(p) for p in points]
            profile.append(dict(source_mm=source,distance_mm=math.hypot(*source),local_mm=points,
                                direct_by_line=lines,expected_photons=list(map(math.fsum,lines))))
        factors = []
        for node,k in zip((profile[0],profile[-1]),endpoints,strict=True):
            ids = matrix['roster'][k]
            W.require(node['local_mm']==[maps['positions_mm'][i] for i in ids],
                      'Preserve every endpoint in detector coordinates.')
            factors.append([parent['summary'][i]['any']/mass for i,mass in
                            zip(ids,node['expected_photons'],strict=True)])
        for step,node in enumerate(profile):
            u = step/segments
            if step in (0,segments):
                ids = matrix['roster'][endpoints[int(u)]]
                offsets = [parent['summary'][i]['any'] for i in ids]
            else:
                offsets = [mass*((1-u)*a+u*b) for mass,a,b in
                           zip(node['expected_photons'],*factors,strict=True)]
            W.require(all(0<p<=1 for p in offsets),'Invalid interpolated direct response.')
            node.update(offsets=offsets,equal_time=[v/math.fsum(offsets) for v in offsets])
        profiles[side] = dict(endpoints=endpoints,endpoint_factors=factors,nodes=profile)
        print(side,len(profile),len(parts),flush=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='conditional_two_ray_response',
         declaration=declaration,producer=bind(Path(__file__)),matrix=parent['matrix'],maps=cfg['maps'],
         direct=cfg['direct'],profiles=profiles,parts=parts,lines_keV=cfg['lines_keV'],scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    run(bind(args.declaration),args.output.resolve())
