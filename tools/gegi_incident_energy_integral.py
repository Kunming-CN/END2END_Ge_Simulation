"""Single upstream Compton integration on the original spatial and ADC draws.

For each ordered Ge triple the two post-scatter energies replace passive
volume. The incoming density already contains both angular Jacobians,
the source flux and the first active scatter. Conditional electronics
depend on the resulting energies and first-active clock, not the source.
"""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path

import numpy as np

import gegi_incident_energy_profile as energy
import gegi_incident_phase as phase

site=phase.measured
incident=site.incident
shared=site.shared
W=site.W
KIND='gegi_energy_incidence_integral_v1'
SCOPE=('Single upstream scattering in air or aluminium at fixed energy and angular rules, '
       'plus the original direct histories. Reuses every spatial draw, its full order density, '
       'the original phase and shared residual/noise. Conditional isolated photons only. '
       'No independent replication, spatial precision, source ranking or distance estimate.')


def _inputs(read,cfg):
    _,original=read(cfg['phase'])
    _,old=read(original['declaration'])
    _,scores=read(old['scores'])
    _,columns=read(scores['columns'])
    _,rule=read(columns['declaration'])
    _,incoming=read(columns['incidence'])
    draws,plan,spec=incident._inputs(old['prepared'],read)
    W.require(original['kind']==phase.KIND and original['scores']==old['scores']
              and original['prepared']==scores['prepared']==columns['prepared']==incoming['prepared']==old['prepared']
              and spec['time_reference']=='first_active' and spec['source_points']==original['source_points']
              and spec['selected_original_trigger_ids']==original['selected_original_trigger_ids']==cfg['selected_original_trigger_ids']
              and old['dependence']==original['dependence']=='isolated_independent_photons'
              and cfg['energy_order']==rule['energy_order'] and cfg['azimuth_points']==rule['azimuth_points'],
              'Use the same spatial proposal, full measured clock, energy order and original phase calculation.')
    return original,old,scores,columns,incoming,draws,plan,spec


def _groups(read,inputs):
    """Each original direct path supplies the spatial and line mass exactly once."""
    original,_,_,columns,incoming,draws,plan,spec=inputs
    groups={}
    for (key,event,path),row,term,col in zip(incident._terms(draws,plan,spec,read),
            original['rows'],incoming['terms'],columns['rows'],strict=True):
        if key['family']!='direct':
            continue
        W.require(all(row[k]==v for k,v in key.items()) and col['key']==key and term['index']==key['index']
                  and path['log_passive_q_per_mm3'] is None and path['status']=='pending_terminal'
                  and row.get('terminal') and term['prepared'] and path['first_active_absolute_ns']==term['first_active_absolute_ns'],
                  'Require a complete direct donor at the exact original sites and time.')
        k=(key['original_trigger_id'],key['sample_index'],tuple(key['order']),key['incident_keV'])
        group=groups.setdefault(k,dict(positions_mm=path['active_vertices_mm'],first_active_absolute_ns=term['first_active_absolute_ns'],
                                     direct_indices=[],original_trigger_id=k[0],order=list(k[2]),incident_keV=k[3]))
        W.require(group['positions_mm']==path['active_vertices_mm'] and group['first_active_absolute_ns']==term['first_active_absolute_ns'],
                  'Share analog histories only at identical ordered sites and onset.')
        group['direct_indices'].append(key['index'])
    for i,g in enumerate(groups.values()):
        W.require([original['rows'][j]['source_id'] for j in g['direct_indices']]==[p['id'] for p in spec['source_points']],
                  'Keep every original source at the common spatial draw.')
        yield dict(g,index=i)


def _nodes(last,order,log_mass=None):
    # The terminal operator uses only these three entries to build its energy rule.
    ev=dict(terminal_photoelectric=dict(incoming_keV=last),canonical_electron_rest_keV=energy.REST,
            absorption=dict(log_density_per_emitted_photon=log_mass))
    return site._nodes(dict(evaluation=ev),*np.polynomial.legendre.leggauss(order))


def prepare(declaration,output):
    read=site.studies._reader(W.ROOT)
    _,cfg=read(declaration)
    inputs=_inputs(read,cfg)
    plan=inputs[-2]
    W.require(cfg['kind']==KIND+'_prepare_declaration' and cfg['geometry']==plan['geometry_identity']['geometry'],
              'Declare the original geometry and spatial sample.')
    rates=site._materials(plan,cfg['passive_rates'])
    xs,ws=np.polynomial.legendre.leggauss(cfg['energy_order'])
    groups=[]
    required=set()
    for group in _groups(read,inputs):
        line=group['incident_keV']
        c=energy.photon.kinematics.first_compton_state(*group['positions_mm'],line)['first_scatter_cosine']
        pairs=[]
        for x,wx in zip(xs,ws,strict=True):
            for y,wy in zip(xs,ws,strict=True):
                pair=energy.incident_energy_pair(line,[(1.+x)/2.,(1.+y)/2.])
                W.require(pair['status']=='energy_pair','Keep the full interior energy rule.')
                first,v=pair['incoming_keV'],pair['middle_keV']
                last=v/(1.+v*(1.-c)/energy.REST)
                nodes=_nodes(last,cfg['energy_order'])
                required.update([line,first,v,last,*(n['outgoing_keV'] for n in nodes[1:])])
                pairs.append(dict(pair,unit_weight=float(wx*wy)/4.,last_keV=last,second_cosine=c,
                                  exit_energies_keV=[n['outgoing_keV'] for n in nodes[1:]]))
        groups.append(dict(group,pairs=pairs))
    missing=sorted(e for e in required if any(rates.rate_at(m,e) is None for m in ('G4_Al','G4_AIR','G4_Ge')))
    summary=dict(groups=len(groups),energy_pairs=sum(len(g['pairs']) for g in groups),
                 distinct_energies=len(required),missing_energies=len(missing),new_native=0,new_draws=0)
    shared.save(output,dict(kind=KIND+'_inputs',declaration=declaration,phase=cfg['phase'],groups=groups,
                            missing_energies_keV=missing,summary=summary,scope=SCOPE,
                            source_sha256={Path(f).name:W.sha(f) for f in (__file__,energy.__file__,site.__file__)}))
    return summary


def _downstream(pair,xyz,legs,geometry,rates,cfg):
    """From the first Ge outgoing sr to two further Ge volume elements."""
    v,last=pair['middle_keV'],pair['last_keV']
    second=rates.rate_at('G4_Ge',v)
    final=rates.rate_at('G4_Ge',last)
    W.require(second and final and second.compton_per_mm>0. and final.photoelectric_per_mm>0.,
              'Require the exact Ge scatter and absorption coefficients.')
    logs=[]
    paths=[]
    for left,right,leg,rate in zip(xyz[:-1],xyz[1:],legs,(second,final),strict=True):
        seg=leg['segment']
        W.require(seg['status']=='known' and leg['start_mm']==left and leg['end_mm']==right
                  and seg['geometry']==geometry.identity['geometry']
                  and seg['ge_segment_parameter_interval']==[0.,1.],
                  'Use the original internal Ge chords including both inverse squares.')
        length=seg['length_mm']
        depth=length*rate.total_per_mm
        logs.extend((-depth,-2.*math.log(length)))
        paths.append(dict(length_mm=length,optical_depth=depth))
    kn=site.photon.solid_angle_density_per_sr(v,pair['second_cosine'])
    logs.extend((math.log(second.compton_per_mm),math.log(kn),math.log(final.photoelectric_per_mm)))
    mass=math.fsum(logs)
    ev=dict(terminal_photoelectric=dict(incoming_keV=last,photoelectric_rate_per_mm=final.photoelectric_per_mm),
            active_vertices_mm=xyz,absorption=dict(log_density_per_emitted_photon=mass))
    nodes=_nodes(last,cfg['energy_order'],mass)
    W.require([r['outgoing_keV'] for r in nodes[1:]]==pair['exit_energies_keV'],
              'Keep the exact terminal energy rule.')
    for j,node in enumerate(nodes):
        if j:
            node=site._escape_node(node,dict(evaluation=ev),geometry,rates,cfg['azimuth_points'])
            nodes[j]=node
        line,first=pair['incident_keV'],pair['incoming_keV']
        deposits=[first-v,v-last,node['terminal_recoil_keV']]
        node.update(active_deposits_keV=deposits,passive_recoil_keV=line-first,
                    balance_keV=math.fsum([line,-(line-first),-node['outgoing_keV'],*(-d for d in deposits)]))
    return dict(internal_paths=paths,nodes=nodes,conditional_units='mm^-6 for absorption, mm^-6 keV^-1 for escape')


def _donor(group,inputs,reader,context,score_items,read):
    """Read the original noise once for all incoming energies and both sources."""
    original,_,_,columns,incoming,_,plan,spec=inputs
    i=group['direct_indices'][0]
    event=next(e for e in plan['events'] if e['original_trigger_id']==group['original_trigger_id'])
    obs,_,times=context
    col=columns['rows'][i]
    term=incoming['terms'][i]
    _,sample=read(original['rows'][i]['sample'])
    dt,shifts=phase._shifts(spec,event,sample,times)
    _,factor=read(score_items[i])
    _,branch=read(term['prepared'])
    bindings=factor['bindings']
    xyz=group['positions_mm']
    W.require(bindings['key']==col['key'] and bindings['columns']==col['columns'] and bindings['anchor']==event['anchor']
              and bindings['prepared']==term['prepared'] and xyz==branch['active_vertices_mm']
              and branch['passive_mm'] is None and event['trigger_time_ns']+sample['sampled_time_from_trigger_ns']
              ==term['first_active_absolute_ns']==bindings['first_active_absolute_ns']==group['first_active_absolute_ns'],
              'Keep the original direct noise donor and the actual first-active onset.')
    _,arrays=site._packet(col['columns'],dict(plan=columns['plan'],index=i,prepared=term['prepared']))
    donors=[]
    _,physical=read(factor['physical'])
    for row,node in zip(factor['rows'],physical['nodes'],strict=True):
        old=arrays['fixed_V']+node['terminal_recoil_keV']*arrays['last_V_per_keV']
        cond,analog=phase._input(row,obs,times,old)
        donors.append((row['bindings'],old,cond,analog))
    offsets=branch['history']['clock']['interaction_offsets_ns']
    sites=reader.plan['slots'][i]['sites']
    columns_V={}
    for shift in shifts:
        start=group['first_active_absolute_ns']+shift*dt
        pulse_columns=np.zeros((3,34,len(times)))
        for j,(point,site_record,delay) in enumerate(zip(xyz,sites,offsets,strict=True)):
            pulse,_=reader._site_pulse(site_record['basis_node_index'],i,j,point)
            elapsed=(times+event['trigger_time_ns'])-(start+delay)
            use=elapsed>=0.
            pulse_columns[j][:,use]=site.basis.pulse._sample_pulse(pulse,elapsed[use])/500.
        columns_V[shift]=start,pulse_columns
    return branch['evaluation']['legs'][1:],donors,columns_V


def _evaluate(marker,group,pair,spec,cfg,geometry,rates,context,selector,donor):
    transfers={p['id']:energy.weighted_incidence(geometry,rates,p['source_mm'],group['positions_mm'],
                                                pair,cfg['azimuth_points']) for p in spec['source_points']}
    data=dict(bindings=marker,transfers=transfers,summary=None,counts={},scores=[])
    codes={}
    if not any(t.get('weight',0.)>0. for t in transfers.values()):
        return data,codes
    legs,donors,columns=donor()
    downstream=_downstream(pair,group['positions_mm'],legs,geometry,rates,cfg)
    data['downstream']=downstream
    obs,metadata,_=context
    rows=[]
    for j,(node,original) in enumerate(zip(downstream['nodes'],donors,strict=True)):
        original_bind,old,prior,analog=original
        for shift,(start,A) in columns.items():
            bind=dict(marker,node=j,shift=shift,first_active_absolute_ns=start,original=original_bind)
            mean=sum(c*d for c,d in zip(A,node['active_deposits_keV'],strict=True))
            record,code=phase._contribution(mean,old,prior,analog,node,bind,metadata,selector,obs)
            name=f'codes_{j}_{shift}'
            codes[name]=code
            rows.append(record['row'])
            data['scores'].append(dict(record,bindings=bind,array=name))
    data['summary']=phase._average(rows,len(columns))
    data['counts']=dict(conditional_scores=len(rows),noise_uses=sum(r['declared_draws'] for r in rows),
                        selected=sum(r['selected'] for r in rows),unknown=sum(r['unknown'] for r in rows),
                        unknown_exit_rays=sum(len(n.get('unknown_indices',[])) for n in downstream['nodes']))
    return data,codes


def _append(rows,base,group,pair,k,packet,item):
    for direct in group['direct_indices']:
        source=base[direct]
        sid=source['source_id']
        transfer=packet['transfers'][sid]
        weight=transfer.get('weight')
        key=site.studies._pick(source,('sample','sample_index','incident_keV','original_trigger_id','source_id','order'))
        key.update(index=len(rows),family='upstream_energy',group=group['index'],pair=k,
                   direct_index=direct,log_outer_weight=None,transfer_status=transfer['status'],evidence=item)
        if weight is None or weight==0.:
            status='zero_'+transfer['status'] if weight==0. else transfer['status']
            rows.append(incident._interval(key,dict(status=status),None,None))
        else:
            key['log_outer_weight']=math.fsum([source['log_outer_weight'],math.log(weight),math.log(pair['unit_weight'])])
            rows.append(incident._interval(key,dict(status='known'),item,packet['summary']))


def run(declaration,output):
    read=site.studies._reader(W.ROOT)
    _,cfg=read(declaration)
    _,prepared=read(cfg['inputs'])
    _,prep=read(prepared['declaration'])
    inputs=_inputs(read,prep)
    original,old,scores,cols,_,_,plan,spec=inputs
    _,basis=read(cols['site_basis'])
    _,score_plan=read(scores['plan'])
    W.require(cfg['kind']==KIND+'_declaration' and prepared['kind']==KIND+'_inputs'
              and prepared['phase']==prep['phase'] and all(cfg[k]==prep[k] for k in ('energy_order','azimuth_points'))
              and cfg['passive_rates'][:len(prep['passive_rates'])]==prep['passive_rates']
              and score_plan['numpy_version']==np.__version__ and not (output/'COMPLETE.json').exists(),
              'Use the unchanged energy plan, all rate receipts and a fresh or incomplete calculation.')
    for module in ('gegi_known_history_context','gegi_adc_measurement_kernel','gegi_conditional_adc_selector',
                   'gegi_full_context_selection_mass','gegi_pulse_stream','gegi_digital_readout',
                   'gegi_photon_chain_basis_response','gegi_incident_terminal','gegi_passive_terminal_integral'):
        name='tools/'+module+'.py'
        W.require(score_plan['source_sha256'][name]==W.sha(W.ROOT/name),'Match the original noise and readout model.')
    geometry=site.escape.geometry.CanonicalMaterialPaths(W.ROOT,prep['geometry'])
    rates=site._materials(plan,cfg['passive_rates'])
    planfile=output/'plan.json'
    shared.save(planfile,dict(kind=KIND+'_plan',declaration=declaration,numpy_version=np.__version__,
        source_sha256={Path(f).name:W.sha(f) for f in (__file__,energy.__file__,phase.__file__,site.__file__,incident.__file__)},
        rate_identity=rates.identity,geometry=geometry.identity,scope=SCOPE))
    receipt=shared.binding(W.ROOT,planfile)
    contexts=site._observations(plan)
    selectors={k:phase.ConditionalSelector(meta,obs['native_channels']) for k,(obs,meta,_) in contexts.items()}
    score_items={s['index']:s['terminal'] for s in scores['factors']}
    base=original['rows']
    # Re-index only the combined array. Each original retains its own index.
    rows=[dict(r,index=i,direct_index=r['index']) for i,r in enumerate(r for r in base if r['family']=='direct')]
    totals=Counter(direct_reused=len(rows))
    with site.IncidentReader(W.ROOT,cols['site_basis'],basis['native_response_identity'],basis['native_channels']) as reader:
        reader._load_basis()
        for group,source in zip(prepared['groups'],_groups(read,inputs),strict=True):
            W.require(all(group[k]==v for k,v in source.items()) and len(group['pairs'])==cfg['energy_order']**2,
                      'Retain the exact issued input for each shared pair.')
            tid=group['original_trigger_id']
            cache=[]
            def donor():
                if not cache:
                    cache.append(_donor(group,inputs,reader,contexts[tid],score_items,read))
                return cache[0]
            for k,pair in enumerate(group['pairs']):
                idx=group['index']
                marker=dict(plan=receipt,group=idx,pair=k,direct_donor=score_items[group['direct_indices'][0]])
                path=output/'terms'/f'{idx}-{k}.npz'
                if path.exists():
                    packet,_=site._packet(shared.binding(W.ROOT,path),marker)
                else:
                    packet,codes=_evaluate(marker,group,pair,spec,cfg,geometry,rates,contexts[tid],selectors[tid],donor)
                    shared.save_npz(path,packet,**codes)
                _append(rows,base,group,pair,k,packet,shared.binding(W.ROOT,path))
                totals.update(packet['counts'])
                totals.update(t['status'] for t in packet['transfers'].values())
            print('group',group['index']+1,'/',len(prepared['groups']),dict(totals),flush=True)
    _,partition=read(old['observation_partition'])
    sources,summary=incident.summarize_paths(spec,plan,rows,partition)
    summary.update(counts=dict(totals),new_native=0,new_noise=0,new_spatial_draws=0,new_transport=0,
                   energy_pairs=prepared['summary']['energy_pairs'],source_ranking_available=False)
    shared.save(output/'COMPLETE.json',dict(kind=KIND,declaration=declaration,plan=receipt,phase=prep['phase'],
        sources=sources,summary=summary,rows=rows,status=summary['status'],source_model=spec['source_model'],
        selected_original_trigger_ids=spec['selected_original_trigger_ids'],source_points=spec['source_points'],
        dependence=old['dependence'],scope=SCOPE))
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--prepare',action='store_true')
    args=parser.parse_args()
    output=args.output.resolve()
    W.require(output.is_relative_to(W.ROOT/'.local'),'Save scientific results inside the project local area.')
    print((prepare if args.prepare else run)(shared.binding(W.ROOT,args.declaration.resolve()),output),flush=True)
