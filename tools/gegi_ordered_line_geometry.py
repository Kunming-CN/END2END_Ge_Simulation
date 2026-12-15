"""All-order Compton geometry for measured finite-site center states."""
from __future__ import annotations

import argparse
from itertools import permutations
import math
from pathlib import Path

from gegi_imaging import ELECTRON_REST_KEV
from gegi_photon_chain_embedding import C_MM_PER_NS
from gegi_measured_line_topologies import W,engine,read

KIND='gegi_ordered_line_geometry_v1'


def bind(path):
    return engine.binding(W.ROOT,path.resolve())


def save(path,value):
    body=W.encoded(value)+b'\n'
    with path.open('xb') as stream:
        stream.write(body)
    return bind(path)


def delta(a,b):
    return [x-y for x,y in zip(a,b,strict=True)]


def unit(v):
    length=math.hypot(*v)
    W.require(length>0 and math.isfinite(length),'Require distinct finite spatial points.')
    return [x/length for x in v]


def angle(a,b):
    # Both arguments are unit vectors. The half-angle form also works
    # near parallel or antiparallel incidence without clipping a cosine.
    return math.degrees(2*math.atan2(math.hypot(*delta(a,b)),math.hypot(*(x+y for x,y in zip(a,b,strict=True)))))


def ledger(energies,order):
    """The outgoing photon carries the sum of every later deposit."""
    e=[energies[i] for i in order]
    rows=[]
    for i,loss in enumerate(e):
        incoming=math.fsum(e[i:])
        outgoing=math.fsum(e[i+1:])
        scatter=outgoing>0
        cosine=1-ELECTRON_REST_KEV*(1/outgoing-1/incoming) if scatter else None
        nominal=math.degrees(math.acos(cosine)) if scatter and -1<=cosine<=1 else None
        rows.append(dict(slot=order[i],incoming_keV=incoming,deposit_keV=loss,outgoing_keV=outgoing,
                         cosine=cosine,angle_deg=nominal,interaction='scatter' if scatter else 'absorb'))
    return dict(order=order,vertices=rows,
                unsupported=[i for i,r in enumerate(rows[:-1]) if r['angle_deg'] is None])


def geometry(kin,locations,grid):
    sites=[locations[i] for i in kin['order']]
    legs=[delta(v,u) for u,v in zip(sites,sites[1:])]
    lengths=[math.hypot(*d) for d in legs]
    offsets=[math.fsum(lengths[:i])/C_MM_PER_NS for i in range(len(sites))]
    result=dict(leg_mm=lengths,flight_from_first_ns=offsets)
    if kin['unsupported']:
        return dict(result,status='unsupported_free_electron_angles')
    if not all(lengths):
        return dict(result,status='unknown_coincident_vertices')
    directions=[unit(d) for d in legs]
    internal=[]
    for i in range(1,len(directions)):
        actual=angle(directions[i-1],directions[i])
        internal.append(dict(vertex=i,geometric_deg=actual,residual_deg=actual-kin['vertices'][i]['angle_deg']))
    floor=max(abs(r['residual_deg']) for r in internal)
    vertex=sites[0]
    # The first cone points back toward the possible source.
    axis=[-x for x in directions[0]]
    opening=kin['vertices'][0]['angle_deg']
    finite={}
    for key,source in grid.items():
        ray=delta(source,vertex)
        first=angle(unit(ray),axis)-opening
        parallel=angle(unit(source),axis)-opening
        finite[key]=dict(source_to_first_ns=math.hypot(*ray)/C_MM_PER_NS,
                         residual_deg=first,parallel_residual_deg=parallel,
                         parallax_deg=first-parallel,max_abs_deg=max(floor,abs(first)),
                         parallel_max_abs_deg=max(floor,abs(parallel)))
    return dict(result,status='conditional_geometry',internal=internal,internal_max_deg=floor,
                first_cone=dict(vertex_mm=vertex,axis=axis,half_angle_deg=opening),sources=finite)


def cover(event,pair,grid,archive):
    saved=read(pair['initialization'])
    observation=read(saved['observation'])
    plan=read(saved['plan'])
    obs=observation['observation']
    cells=pair['cells']
    W.require(saved['original_trigger_id']==event['id']==obs['original_trigger_id']
              and saved['observation']==event['topology']['observation']
              and plan['candidate_archive']==archive and saved['hypothesis']['cells']==cells,
              'Keep the measured candidate, ordered slots and original full ADC.')
    charges={r['contact_id']:r['slow_energy_keV'] for r in obs['measured_collectors']}
    energies=[(charges[x]+charges[y])/2 for x,y in cells]
    W.require(energies==saved['hypothesis']['energies_keV'] and all(e>0 for e in energies)
              and [charges[x]-charges[y] for x,y in cells]==pair['x_minus_y_keV']
              and math.isclose(math.fsum(energies),event['energy_keV'],rel_tol=1e-14,abs_tol=0.),
              'Require the complete measured energy ledger without line substitution.')
    orders=[ledger(energies,o) for o in permutations(range(len(cells)))]
    states=[]
    for index,alt in enumerate(saved['initialization']['alternatives']):
        W.require(alt['cells']==cells and len(alt['positions_mm'])==len(cells),'Retain each original site.')
        points=alt['positions_mm']
        states.append(dict(index=index,positions_mm=points,template_energies_keV=alt['energies_keV'],
            template_chi2=alt['objective_chi2'],optimizer_success=alt['optimizer_success'],
            common_onset_from_trigger_ns=alt['onset_relative_to_trigger_ns'],
            paths=[geometry(k,points,grid) for k in orders]))
    return dict(cells=cells,energies_keV=energies,x_minus_y_keV=pair['x_minus_y_keV'],
                trigger_time_ns=obs['trigger_time_ns'],orders=orders,states=states,
                unknown_reasons=pair['unknown_reasons'],initialization=pair['initialization'])


def profile(e,parts):
    total=valid=unsupported=missing=0
    best={}
    floor=None
    unavailable=[]
    for i,part in enumerate(parts):
        row=read(part)
        if not row['states'] or row['unknown_reasons']:
            unavailable.append(dict(cover=i,cells=row['cells'],reasons=row['unknown_reasons']))
            if not row['states']:
                missing+=len(row['orders'])
        for state in row['states']:
            for j,path in enumerate(state['paths']):
                total+=1
                if path['status']!='conditional_geometry':
                    unsupported+=int(path['status']=='unsupported_free_electron_angles')
                    continue
                valid+=1
                ref=dict(cover=i,state=state['index'],order=j)
                if floor is None or path['internal_max_deg']<floor['gap_deg']:
                    floor=dict(**ref,gap_deg=path['internal_max_deg'])
                for key,v in path['sources'].items():
                    result=best.setdefault(key,{})
                    for field in ('max_abs_deg','parallel_max_abs_deg'):
                        if field not in result or v[field]<result[field]['gap_deg']:
                            result[field]=dict(**ref,gap_deg=v[field])
    return dict(id=e['id'],covers=parts,known_paths=total,admissible=valid,unsupported=unsupported,
                unresolved_paths=total-valid-unsupported,missing_orders=missing,unavailable=unavailable,
                internal_minimum=floor,profiles=best)


def run(declaration,folder):
    cfg=read(declaration)
    top=read(cfg['topologies'])
    single=read(top['single'])
    grid=read(cfg['fixed'])['positions_mm']
    for ref in cfg['inputs']:
        engine.bound(W.ROOT,ref)
    W.require(cfg['kind']==KIND+'_declaration' and cfg['hypothesis']=='measured_sum_absorption'
              and cfg['energy']=='paired_strip_face_average' and cfg['centers']=='all_stored_basin_positions'
              and read(cfg['missing_cell_native'])['counts'].get('qualified',0)==0
              and not (folder/'COMPLETE.json').exists(),'Use the declared conditional model and saved observations.')
    folder.mkdir(parents=True,exist_ok=True)
    identity=dict(producer=bind(Path(__file__)),declaration=declaration)
    events=[]
    for event in top['events']:
        if 'topology' not in event:
            continue
        parts=[]
        for i,pair in enumerate(event['topology']['pairs']):
            path=folder/f"trigger-{event['id']}-cover-{i}.json"
            if not path.exists():
                save(path,dict(**identity,**cover(event,pair,grid,single['archive'])))
            item=W.read(path)
            W.require(all(item[k]==v for k,v in identity.items()) and item['initialization']==pair['initialization'],
                      'Resume the original cover and all retained states.')
            parts.append(bind(path))
        entry=profile(event,parts)
        events.append(entry)
        print(entry['id'],entry['known_paths'],entry['admissible'],entry['missing_orders'],entry['internal_minimum'])
    common={}
    for key in grid:
        if events and all(key in e['profiles'] for e in events):
            common[key]={name:max(e['profiles'][key][name]['gap_deg'] for e in events)
                         for name in ('max_abs_deg','parallel_max_abs_deg')}
    save(folder/'COMPLETE.json',dict(kind=KIND,**identity,topologies=cfg['topologies'],positions_mm=grid,
         events=events,common=common,electron_rest_keV=ELECTRON_REST_KEV,speed_mm_per_ns=C_MM_PER_NS,
         summary_only=[r['id'] for r in top['events'] if r['windows'] and not r['candidate']],
         clock='Cumulative flight starts at zero at the first site. Onset is saved guidance. Source flight stays separate.',
         scope=cfg['scope'],status='conditional_measured_center_geometry'))
    print(common)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep geometry calculations under .local.')
    run(bind(args.declaration),folder)
