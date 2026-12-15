"""Rotate measured interior paths along the original source rays, without refitting."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

from gegi_strip_footprint import W, bind, engine, read, save
from gegi_passive_chain_geometry import CanonicalMaterialPaths

KIND='gegi_strip_ray_bands_v1'


def union(bands):
    """Open intervals touching at an endpoint leave that point unresolved."""
    merged=[]
    for lo,hi in sorted(bands):
        if merged and lo<merged[-1][1]:
            merged[-1][1]=max(merged[-1][1],hi)
        elif lo<hi:
            merged.append([lo,hi])
    return merged


def intersection(left,right):
    return union([(max(a,c),min(b,d)) for a,b in left for c,d in right if max(a,c)<min(b,d)])


def sector(a,b,c):
    """Connected component of a*cos(t)+b*sin(t)<c containing t=0."""
    W.require(a<c,'The initial chain must have positive clearance.')
    r=math.hypot(a,b)
    if c>r:
        return -math.inf,math.inf
    # c > a >= -r, so the excluded closed arc is centered at atan2(b,a).
    alpha=math.acos(c/r)
    phase=math.atan2(b,a)%(2*math.pi)
    return phase+alpha-2*math.pi,phase-alpha


def family(path,center,half,source,parallel,ray,crystal,margin,domain):
    """Rotate the entire polyline about its first point in the incident plane."""
    sites=np.array(path['propagated_mm'])
    origin=sites[0]
    p=float(origin@ray)
    w=origin-p*ray
    h=float(np.linalg.norm(w))
    W.require(p<domain[0],'Use an exterior source beyond the first point.')
    if not h:
        return dict(band_mm=domain,rotation='constant')
    # Incoming direction is (-ray)*cos(phi) + (w/h)*sin(phi), tan(phi)=h/(r-p).
    phi=0. if parallel else math.atan2(h,np.linalg.norm(source)-p)
    axis=np.cross(-ray,w/h)
    axis/=np.linalg.norm(axis)
    lo,hi=-math.inf,math.inf
    limits=[None,None]
    normals,offsets=crystal
    faces=np.vstack([np.eye(3),-np.eye(3),normals])
    for i,(site,mid,width) in enumerate(zip(sites,center,half)):
        v=site-origin
        fixed=axis*(v@axis)
        a=faces@(v-fixed)
        b=faces@np.cross(axis,v)
        c=np.r_[mid+width,width-mid,offsets]-margin-faces@(origin+fixed)
        for j,terms in enumerate(zip(a,b,c)):
            low,high=sector(*terms)
            if low>lo:
                lo=low
                limits[1]=[i,j]
            if high<hi:
                hi=high
                limits[0]=[i,j]
    # phi strictly decreases with detector-centered radius. Clip the sector
    # before inversion, keeping finite source support separate from parallel.
    amin=math.atan2(h,domain[1]-p)
    amax=math.atan2(h,domain[0]-p)
    low_angle=max(amin,phi+lo)
    high_angle=min(amax,phi+hi)
    band=None
    if low_angle<high_angle:
        lower=domain[0] if high_angle==amax else p+h/math.tan(high_angle)
        upper=domain[1] if low_angle==amin else p+h/math.tan(low_angle)
        if lower<upper:
            band=[lower,upper]
    return dict(band_mm=band,rotation='rigid_about_first',axis=axis.tolist(),
                first_mm=origin.tolist(),phi_rad=phi,projection_mm=p,transverse_mm=h,
                limiting_vertex_face=limits)


def at_radius(family,sites,radius_mm):
    """Return the path in photon order for an interior radius."""
    lo,hi=family['band_mm']
    W.require(lo<radius_mm<hi,'Use the open family interval.')
    pts=np.array(sites)
    if family['rotation']=='constant':
        return pts
    axis=np.array(family['axis'])
    relative=pts-pts[0]
    fixed=(relative@axis)[:,None]*axis
    angle=math.atan2(family['transverse_mm'],radius_mm-family['projection_mm'])-family['phi_rad']
    return pts[0]+fixed+(relative-fixed)*math.cos(angle)+np.cross(axis,relative)*math.sin(angle)


def profiles(events,domain,flag):
    common=[domain]
    rows=[]
    for e in events:
        paths=[r for r in e['families'] if not flag or r['pair_flag']]
        bands=union([r['band_mm'] for r in paths if r['band_mm']])
        common=intersection(common,bands)
        rows.append(dict(id=e['id'],families=len(paths),bands_mm=bands,
                         parallel=any(r['view']==e['parallel_key'] for r in paths)))
    return dict(events=rows,common_mm=common,parallel=all(r['parallel'] for r in rows),
                full_open_domain=common==[domain])


def run(declaration,folder):
    cfg=read(declaration)
    fp=read(cfg['footprint'])
    original=read(fp['declaration'])
    for item in cfg['inputs']:
        engine.bound(W.ROOT,item)
    W.require(cfg['kind']==KIND+'_declaration' and not (folder/'COMPLETE.json').exists(),
              'Use the declared finite and parallel study once.')
    model=CanonicalMaterialPaths(W.ROOT,original['geometry'])
    rays=[]
    for limit,distant in fp['views'].items():
        if not distant['parallel']:
            continue
        views={k:v for k,v in fp['views'].items() if k==limit or v.get('parallel_key')==limit}
        direction=np.array(distant['source_mm'])
        direction/=np.linalg.norm(direction)
        finite=[v['source_mm'] for v in views.values() if not v['parallel']]
        nearest=min(finite,key=lambda p:math.hypot(*p))
        W.require(all(model.source_admissible(p) for p in finite),
                  'Use the original admissible source positions.')
        # For an outward ray through the origin the exterior clearance is
        # monotone. The remaining upper screen is the world-box constraint.
        domain=[math.hypot(*nearest),float((model.world_half_width_mm-1)/np.max(np.abs(direction)))]
        rows=[]
        for event in fp['events']:
            families=[]
            for index,ref in enumerate(event['parts']):
                part=read(ref)
                for j,order in enumerate(part['orders']):
                    slots=order['order']
                    for key,v in views.items():
                        path=order.get('views',{}).get(key)
                        if not path or path['status']!='interior_witness':
                            continue
                        f=family(path,np.array(part['center_mm'])[slots],np.array(part['half_mm'])[slots],
                                 v['source_mm'],v['parallel'],direction,model.crystal,fp['clearance_mm'],domain)
                        families.append(dict(assignment=index,order=j,view=key,pair_flag=part['pair_flag'],**f))
            rows.append(dict(id=event['id'],parallel_key=limit,families=families))
        ray=dict(unit=direction.tolist(),domain_mm=domain,events=rows,parallel_key=limit,
                 all_paths=profiles(rows,domain,False),group_rule=profiles(rows,domain,True))
        rays.append(ray)
        print(limit,ray['group_rule'],flush=True)
    count=sum(len(e['families']) for r in rays for e in r['events'])
    W.require(count==sum(v['interior'] for e in fp['events'] for v in e['views'].values()),
              'Account for every saved witness exactly once.')
    folder.mkdir(parents=True,exist_ok=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,
        footprint=cfg['footprint'],rays=rays,scope=cfg['scope'],families=count,geometry=model.identity,
        status='conditional_open_radial_families'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep radial paths under .local.')
    run(bind(args.declaration),folder)
