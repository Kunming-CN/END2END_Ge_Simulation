"""Measured two-cell escape response for an arbitrary external source.

At fixed cell centroids and measured deposits the first interaction
restricts the source to a cone. The exact factor multiplies delta(g)
in cosine. A separate first-order electronic-noise kernel in g is only
guidance. Neither quantity includes trigger selection or a source prior.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

import gegi_clustered_sensitivity as noise
import gegi_incident_hypotheses as hypotheses
import gegi_incident_terminal as site

W=noise.W
read=noise.read
bind=noise.bind
save=noise.clusters._save
KIND='gegi_clustered_escape_response_v1'
REST=hypotheses.ELECTRON_REST_KEV


def _inputs(cfg):
    sensitivity=read(cfg['sensitivity'])
    cones=read(sensitivity['geometry'])
    physical=read(cfg['physical_context_experiment'])['physical_inputs']
    ids=cfg['selected_original_trigger_ids']
    W.require(sensitivity['kind']==noise.KIND and cones['kind']==noise.clusters.KIND
              and sensitivity['selected_original_trigger_ids']==cones['selected_original_trigger_ids']==ids
              and ids==[m['original_trigger_id'] for m in sensitivity['metrics']]
              and ids==[e['original_trigger_id'] for e in cones['events']]
              and cfg['geometry']==physical['geometry'] and cones['domain']['origin_mm']==[0.,0.,0.],
              'Keep the measured profiles, source frame and canonical crystal.')
    return sensitivity,cones,physical


def _rates(cfg,physical,receipts):
    return site.escape.rates.ExactMaterialRates(W.ROOT,geometry_binding=cfg['geometry'],
        passive_receipts=receipts,ge_table_bindings=physical['rate_tables'])


def prepare(declaration,path):
    cfg=read(declaration)
    W.require(cfg['kind']==KIND+'_prepare','Declare measured two-cell response inputs.')
    _,cones,physical=_inputs(cfg)
    rates=_rates(cfg,physical,cfg['passive_rates'])
    required={}
    rows=[]
    for event in cones['events']:
        deposits=[c['energy_keV'] for c in event['clusters']]
        for k,b in enumerate(event['branches']):
            line=b['incident_keV']
            out=b['escape_keV']
            pair=hypotheses.two_scatter_escape(deposits,b['order'],line,out)
            row=dict(original_trigger_id=event['original_trigger_id'],branch_index=k,**pair)
            rows.append(row)
            if not pair['nominally_admissible']:
                row.update(status='physical_zero')
                continue
            if b['cone'] is None:
                row.update(status='unknown_geometry')
                continue
            row.update(status='prepared')
            middle=pair['scatters'][0]['outgoing_photon_keV']
            for e in (line,out):
                required.setdefault(e,set()).update(('G4_Ge','G4_Al','G4_AIR'))
            required.setdefault(middle,set()).add('G4_Ge')
    missing=[e for e in sorted(required) if any(rates.rate_at(m,e) is None for m in required[e])]
    save(path,dict(kind=KIND+'_inputs',declaration=declaration,branches=rows,
        energies=[dict(energy_keV=e,materials=sorted(required[e])) for e in sorted(required)],
        missing_energies_keV=missing,producer=bind(Path(__file__))))
    print('branches',len(rows),'energy keys',len(required),'missing',len(missing))


def _internal(event,item,geometry,rates,count):
    """Cache the source-independent part, including the final azimuth average."""
    if item['status']!='prepared':
        return item
    first,second=item['scatters']
    a,b=[event['clusters'][i]['position_mm'] for i in item['site_index_order']]
    internal=geometry.segment(a,b)
    part=dict(item,internal=internal)
    if internal['status']!='known' or internal['ge_segment_parameter_interval']!=[0.,1.]:
        return dict(part,status='unknown_internal_chord')
    line=first['incoming_photon_keV']
    mid=second['incoming_photon_keV']
    out=second['outgoing_photon_keV']
    rate=rates.rate_at('G4_Ge',mid)
    initial=rates.rate_at('G4_Ge',line)
    if not rate or not initial:
        return dict(part,status='unknown_Ge_rates')
    if rate.compton_per_mm==0 or initial.compton_per_mm==0:
        return dict(part,status='physical_zero')
    length=internal['length_mm']
    depth=length*rate.total_per_mm
    # The existing terminal operator replaces the final photoelectric
    # coefficient by the Compton energy density and outgoing survival.
    # Keep the intermediate absorption density separate from the result.
    first_kn=site.photon.solid_angle_density_per_sr(line,first['raw_cosine'])
    first_jac=REST/mid**2
    logbase=math.fsum([math.log(initial.compton_per_mm),math.log(first_kn),
        math.log(first_jac),-depth,-2*math.log(length),math.log(rate.photoelectric_per_mm)])
    ev=dict(terminal_photoelectric=dict(incoming_keV=mid,photoelectric_rate_per_mm=rate.photoelectric_per_mm),
            active_vertices_mm=[a,b],absorption=dict(log_density_per_emitted_photon=logbase))
    node=dict(scatter_cosine=second['raw_cosine'],outgoing_keV=out,jacobian_per_keV=REST/out**2)
    terminal=site._escape_node(node,dict(evaluation=ev),geometry,rates,count)
    part.update(status='unknown_exit' if terminal['unknown_indices'] else 'known',
        first_jacobian_per_keV=first_jac,first_kn_per_sr=first_kn,internal_optical_depth=depth,
        log_internal_coefficient=terminal.pop('log_density_per_emitted_photon'),
        log_internal_bounds=terminal.pop('log_density_bounds'),terminal=terminal,
        energy_balance_keV=math.fsum([line,-out,-first['deposited_keV'],-second['deposited_keV']]))
    return part


def response_at(source_mm,events,metrics,internal,geometry,rates):
    """Evaluate every branch independently of how the source point was chosen."""
    x=np.asarray(source_mm,float)
    W.require(geometry.source_admissible(x),'Use an external source in canonical world mm.')
    data={e['original_trigger_id']:(e,m) for e,m in zip(events,metrics,strict=True)}
    paths={}
    factors=[]
    for part in internal:
        tid,k=part['original_trigger_id'],part['branch_index']
        event,metric=data[tid]
        branch=event['branches'][k]
        row=dict(original_trigger_id=tid,branch_index=k,status=part['status'],
                 log_cosine_delta_coefficient=None,log_local_guide=None)
        factors.append(row)
        if part['status'] not in ('known','unknown_exit'):
            continue
        i=branch['order'][0]
        origin=event['clusters'][i]['position_mm']
        key=(tid,i)
        if key not in paths:
            paths[key]=geometry.segment(x,origin)
        leg=paths[key]
        row['path_index']=list(paths).index(key)
        if leg['status']!='known':
            row.update(status=leg['status'])
            continue
        tau=[]
        for material,length in leg['paths_mm'].items():
            if material=='vacuum' or length==0.:
                continue
            rate=rates.rate_at(material,branch['incident_keV'])
            if rate is None:
                row.update(status='unknown_incoming_rate')
                break
            tau.append(length*rate.total_per_mm)
        if row['status']=='unknown_incoming_rate':
            continue
        # Source emission is isotropic per emitted photon. The remaining
        # cosine delta uses the same sign as the measured cone derivative.
        length=leg['length_mm']
        logflux=-math.log(4*math.pi)-2*math.log(length)-math.fsum(tau)
        residual=float((x-origin)@branch['cone']['axis'])/length-part['scatters'][0]['raw_cosine']
        row.update(incoming_optical_depth=math.fsum(tau),cosine_residual=residual,
                   log_incoming_flux_per_mm2=logflux,log_coefficient_bounds=[
                       v+logflux if v is not None else None for v in part['log_internal_bounds']])
        if part['status']!='known':
            continue
        coefficient=logflux+part['log_internal_coefficient']
        row.update(log_cosine_delta_coefficient=coefficient)
        if metric['status']=='local_metric_available':
            _,variance=noise._constraint(x,event,branch,metric)
            if variance>0.:
                row.update(local_cosine_variance=variance,
                           log_local_guide=coefficient-.5*(residual**2/variance+math.log(math.tau*variance)))
    return dict(position_mm=x.tolist(),distance_mm=float(np.linalg.norm(x)),factors=factors,
                incoming_paths=[dict(original_trigger_id=t,first_cell=i,segment=p) for (t,i),p in paths.items()])


def run(declaration,output):
    cfg=read(declaration)
    inputs=read(cfg['inputs'])
    prep=read(inputs['declaration'])
    sensitivity,cones,physical=_inputs(prep)
    count=prep['azimuth_points']
    W.require(cfg['kind']==KIND+'_declaration' and inputs['kind']==KIND+'_inputs'
              and cfg['source_list']=='all_nominal_external_intersections'
              and cfg['passive_rates'][:len(prep['passive_rates'])]==prep['passive_rates']
              and type(count) is int and count>0 and not (output/'COMPLETE.json').exists(),
              'Retain the measured branches, original tables and declared angular rule.')
    rates=_rates(prep,physical,cfg['passive_rates'])
    geometry=site.escape.geometry.CanonicalMaterialPaths(W.ROOT,prep['geometry'])
    events=cones['events']
    pairs=[(e,k) for e in events for k in range(len(e['branches']))]
    W.require([(e['original_trigger_id'],k) for e,k in pairs]==[
              (row['original_trigger_id'],row['branch_index']) for row in inputs['branches']],
              'Keep every original line and order.')
    output.mkdir(parents=True,exist_ok=True)
    checkpoint=output/'internal.json'
    if not checkpoint.exists():
        parts=[_internal(e,item,geometry,rates,count) for (e,_),item in zip(pairs,inputs['branches'],strict=True)]
        save(checkpoint,dict(declaration=declaration,internal=parts,producer=bind(Path(__file__))))
    cached=W.read(checkpoint)
    W.require(cached['declaration']==declaration,'Use the declared secondary paths.')
    rows=[]
    for index,p in enumerate(cones['points']):
        value=response_at(p['real_mm'],events,sensitivity['metrics'],cached['internal'],geometry,rates)
        rows.append(dict(value,point_index=index))
    factors=[f for row in rows for f in row['factors']]
    summary=dict(points=len(rows),per_position=len(pairs),factors=len(factors),
        known=sum(f['status']=='known' for f in factors),physical_zero=sum(f['status']=='physical_zero' for f in factors),
        unknown=sum(f['status'] not in ('known','physical_zero') for f in factors),
        local_guides=sum(f['log_local_guide'] is not None for f in factors))
    save(output/'COMPLETE.json',dict(kind=KIND,declaration=declaration,internal=bind(checkpoint),
        sensitivity=prep['sensitivity'],geometry=sensitivity['geometry'],archive=cones['archive'],
        selected_original_trigger_ids=prep['selected_original_trigger_ids'],points=rows,summary=summary,
        status='conditional_escape_response_only',scope=cfg['scope'],electron_rest_keV=REST,
        coefficient_units='mm^-6 keV^-2 per emitted photon multiplying delta(cosine residual)',
        source_position_mm=None,source_distance_mm=None,confidence_interval_mm=None,
        producer=bind(Path(__file__)),dependencies=[bind(Path(m.__file__)) for m in
            (noise,hypotheses,site,site.photon,site.escape,site.escape.rates,site.escape.geometry)]))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','run'])
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    path=args.output.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local'),'Keep local scientific results under .local.')
    (prepare if args.action=='prepare' else run)(bind(args.declaration),path)
