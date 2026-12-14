"""All measured incident terms with competing absorption and outgoing photon energy.

At fixed physical positions only the last active deposit varies with outgoing
energy. Sample the other sites and the last site's independent unit response
once. Apply readout and selection separately to each complete analog history.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

import numpy as np

import gegi_incident_path_integral as incident
import gegi_passive_escape_energy as escape
import gegi_photon_chain_basis_response as basis
import gegi_photon_continuation as photon

W = incident.W
terminal = incident.terminal
shared = incident.shared
studies = incident.studies
SITE = 'gegi_measured_incident_site_basis_v1'
KIND = 'gegi_measured_incident_terminals_v1'
SCOPE = ('Three active sites, direct or one passive scatter. Absorption and terminal Compton escape '
         'share the same incoming history. Fixed quadrature, nominal independent-carrier analog model. '
         'No inferred multiplicity, inter-trigger independence, precision, source position or coverage.')


class IncidentReader(basis.BasisResponseReader):
    def _load_basis(self):
        if self._basis_loaded:
            return
        complete = self.complete = self._read(self.complete_binding)
        plan = self.plan = self._read(complete['plan'])
        incoming = self.prepared = self._read(complete['preparation_result'])
        draws = self._read(incoming['prepared'])
        original = self._read(draws['plan'])
        W.require(complete['kind'] == SITE and complete['status'] == 'completed_site_basis_collection'
                  and plan['kind'] == SITE+'_plan' and incoming['kind'] == studies.INCIDENT_INPUTS
                  and plan['original_preparation_plan'] == incoming['plan']
                  and plan['incident_draws'] == incoming['prepared'] and plan['source_plan'] == draws['plan']
                  and all(plan[k] == complete[k] for k in ('slots','linearity_contract','target_family',
                      'preparation_result','native_request','coordinate_evidence','original_stratum_denominator'))
                  and [s['term'] for s in plan['slots']] == incoming['terms']
                  and plan['original_stratum_denominator'] == original['configuration']['proposal']['count_per_event'],
                  'Bind the real incident site collection and every original term, including zeros and failures.')
        self._load_store(SITE, len(incoming['terms']))

    def columns(self, index, event, branch):
        """Return the actual earlier deposited signal and last-site volts per keV."""
        slot = self.plan['slots'][index]
        row = slot['term']
        history = branch['history']
        times = np.array(event['sample_times_from_reference_ns']) + event['trigger_time_ns']
        active = [v for v in history['ledger']['vertices'] if v['role']=='active']
        offsets = history['clock']['interaction_offsets_ns']
        W.require(branch['branch']=='absorption' and branch['native_request']==self.plan['original_native_request']
                  and branch['native_input']['coordinate_evidence']==self.plan['coordinate_evidence']
                  and row['index']==index and row['original_trigger_id']==event['original_trigger_id']
                  and len(active)==len(slot['sites'])==len(offsets)==3 and offsets[0]==0.
                  and active[-1]['deposited_energy_keV']==branch['evaluation']['terminal_photoelectric']['incoming_keV'],
                  'Require matching active sites, absorption ledger, clock and native source.')
        fixed, last = np.zeros((2,34,len(times)))
        components = []
        for j,(site,v,delay) in enumerate(zip(slot['sites'],active,offsets,strict=True)):
            energy = v['deposited_energy_keV']
            W.require(site['site_index']==v['active_vertex_index']==j and
                      site['position_mm']==branch['active_vertices_mm'][j]==v['position_mm']
                      and v['time_from_first_active_interaction_ns']==delay and math.isfinite(energy) and energy>=0.,
                      'Preserve exact active order, energy and internal flight offsets.')
            onset = row['first_active_absolute_ns']+delay
            components.append(dict(site=site, absolute_ns=onset, absorption_deposit_keV=energy))
            if energy==0.:
                continue
            pulse,_ = self._site_pulse(site['basis_node_index'], index, j, site['position_mm'])
            use = times>=onset
            values = basis.pulse._sample_pulse(pulse,times[use]-onset)
            if j==2:
                last[:,use] = values/500.
            else:
                fixed[:,use] += (energy/500.)*values
        W.require(np.isfinite(fixed).all() and np.isfinite(last).all(), 'Nonfinite incident analog response.')
        return components, fixed, last


def _nodes(branch, points, weights):
    ev = branch['evaluation']
    energy = ev['terminal_photoelectric']['incoming_keV']
    mass = ev['canonical_electron_rest_keV']
    lo = energy/(1.+2.*energy/mass)
    half = .5*(energy-lo)
    density = ev['absorption']['log_density_per_emitted_photon']
    result = [dict(branch='absorption',outgoing_keV=0.,terminal_recoil_keV=energy,width_keV=None,
                   log_density_per_emitted_photon=density,log_density_bounds=[density,density])]
    for x,w in zip(points,weights,strict=True):
        out = lo+half*(1.+float(x))
        mu = 1.-mass*(1./out-1./energy)
        W.require(lo<out<energy and -1.<mu<1. and w>0., 'Invalid interior outgoing energy quadrature.')
        result.append(dict(branch='escape',outgoing_keV=out,width_keV=half*float(w),
                           terminal_recoil_keV=energy-out,scatter_cosine=mu,jacobian_per_keV=mass/out**2))
    return result


def _materials(plan, receipts):
    physical = shared.read(W.ROOT,plan['configuration']['physical_context_experiment'])['physical_inputs']
    return escape.rates.ExactMaterialRates(W.ROOT,geometry_binding=physical['geometry'],
        passive_receipts=receipts,ge_table_bindings=physical['rate_tables'])


def _observations(plan):
    contexts = {}
    for event in plan['events']:
        obs,metadata,times,files = terminal.observation(event['anchor'])
        W.require(obs['archive']==plan['archive'] and obs['trigger_time_ns']==event['trigger_time_ns']
                  and obs['anchor_index']==event['anchor_index'] and obs['pre_indices']==event['pre_indices']
                  and times.tolist()==event['sample_times_from_reference_ns']
                  and obs['original_archive_adc_sha256']==event['archive_adc_sha256']
                  and obs['original_archive_record_sha256']==event['archive_record_sha256']
                  and list(files.values())==event['observation_inputs'],
                  'Preserve original trigger clocks, admissions, ADC records and pre frames.')
        contexts[event['original_trigger_id']] = obs,metadata,times
    return contexts


def _begin(declaration, output, stage):
    spec = shared.read(W.ROOT,declaration)
    W.require(spec['kind']==KIND+'_'+stage+'_declaration','Use the matching declared terminal stage.')
    modules = {**shared.sources(W.ROOT),**basis._sources()}
    for mod in (incident, terminal, studies, escape, escape.rates, escape.geometry, photon):
        modules['tools/'+Path(mod.__file__).name] = W.sha(mod.__file__)
    modules['tools/'+Path(__file__).name] = W.sha(__file__)
    path = output/'plan.json'
    W.require(path.exists() or not output.exists() or not any(output.iterdir()),'Preserve existing terminal files.')
    shared.save(path,dict(kind=KIND+'_'+stage+'_plan',declaration=declaration,
                          source_sha256=modules,numpy_version=np.__version__))
    return spec, shared.binding(W.ROOT,path)


def _packet(item, expected):
    with np.load(shared.bound(W.ROOT,item),allow_pickle=False) as data:
        info = json.loads(data['metadata_utf8'].tobytes())
        W.require(info['bindings']==expected, 'Different term, source, clock or plan in terminal checkpoint.')
        arrays = {key:data[key] for key in data.files if key!='metadata_utf8'}
    return info, arrays


def prepare(declaration, output):
    cfg,receipt = _begin(declaration,output,'prepare')
    read = studies._reader(W.ROOT)
    _,saved = read(cfg['site_basis'])
    _,incoming = read(saved['preparation_result'])
    _,stage = read(incoming['declaration'])
    draws,plan,spec = incident._inputs(incoming['prepared'],read)
    order = cfg['energy_order']
    W.require(type(order) is int and order>=2 and type(cfg['azimuth_points']) is int and cfg['azimuth_points']>=2,
              'Declare an outgoing-energy Gauss rule and a periodic azimuth sum.')
    contexts = _observations(plan)
    coefficients = _materials(plan,stage['passive_rates'])
    points,weights = np.polynomial.legendre.leggauss(order)
    rows,missing = [],set()
    with IncidentReader(W.ROOT,cfg['site_basis'],saved['native_response_identity'],saved['native_channels']) as reader:
        reader._load_basis()
        for record,term,slot in zip(incident._terms(draws,plan,spec,read),incoming['terms'],saved['slots'],strict=True):
            key,event,path = record
            index = key['index']
            obs = contexts[key['original_trigger_id']][0]
            W.require(index==term['index'] and term['original_trigger_id']==key['original_trigger_id']
                      and term['source_id']==key['source_id'] and obs['native_response_identity']==reader.native_identity
                      and obs['native_channels']==reader.channels,'Keep original path and all 34 calibrated channels.')
            row = dict(key=key,status=term['status'])
            rows.append(row)
            if not slot['sites']:
                continue
            branch = shared.read(W.ROOT,term['prepared'])
            W.require(term['first_active_absolute_ns']==path['first_active_absolute_ns']
                      and branch['incident_keV']==key['incident_keV']
                      and all(branch[k]==path[k] for k in ('active_vertices_mm','passive_mm','source_mm','source_id')),
                      'Never substitute another order, time, source or line.')
            file = output/'columns'/f'{index}.npz'
            bindings = dict(plan=receipt,index=index,prepared=term['prepared'])
            if not file.exists():
                try:
                    components,fixed,last = reader.columns(index,event,branch)
                except basis.chain_response.ChainResponseUnavailable as exc:
                    shared.save_npz(file,dict(bindings=bindings,status='unknown_site_signal',reason=str(exc)))
                else:
                    nodes = _nodes(branch,points,weights)
                    shared.save_npz(file,dict(bindings=bindings,status='available_analog_columns',components=components,
                        nodes=nodes),fixed_V=fixed,last_V_per_keV=last)
            row['columns'] = shared.binding(W.ROOT,file)
            info,_ = _packet(row['columns'],bindings)
            row['status'] = info['status']
            for node in info.get('nodes',[])[1:]:
                energy = node['outgoing_keV']
                if any(coefficients.rate_at(mat,energy) is None for mat in ('G4_Al','G4_Ge','G4_AIR')):
                    missing.add(energy)
    summary = dict(status='completed_incident_columns',terms=len(rows),statuses=dict(Counter(r['status'] for r in rows)),
                   missing_energies=len(missing),energy_order=order,azimuth_points=cfg['azimuth_points'],
                   new_native=0,new_adc=0,new_noise=0)
    shared.save(output/'COMPLETE.json',dict(kind=KIND+'_columns',declaration=declaration,plan=receipt,rows=rows,
        incidence=saved['preparation_result'],site_basis=cfg['site_basis'],prepared=incoming['prepared'],
        missing_energies_keV=sorted(missing),summary=summary,scope=SCOPE))
    return summary


class IncidentContext(basis.BasisChainHistoryContext):
    response_kind = KIND+'_analog_response'
    scope = SCOPE
    input_role = 'One complete incident path with its own terminal recoil and original pre frames. Extra trial is zero.'
    residual_role = 'Residual homogeneous contribution only, excluding the entire incident path.'


def _escape_node(node, branch, geometry, coefficients, count):
    """Replace the final photoelectric factor with dP/(dV dE_out), integrating only azimuth."""
    ev = branch['evaluation']
    last = ev['terminal_photoelectric']
    incoming = last['incoming_keV']
    rate = coefficients.rate_at('G4_Ge',incoming)
    W.require(rate is not None and rate.photoelectric_per_mm==last['photoelectric_rate_per_mm']>0.
              and rate.compton_per_mm>0., 'Require both exact final Ge interaction coefficients.')
    point = np.array(ev['active_vertices_mm'][-1])
    axis = point - ev['active_vertices_mm'][-2]
    axis /= np.linalg.norm(axis)
    lateral = np.cross(axis,np.eye(3)[np.argmin(abs(axis))])
    lateral /= np.linalg.norm(lateral)
    mu = node['scatter_cosine']
    initial = mu*axis + math.sqrt(1.-mu*mu)*lateral
    rays = []
    for i,u in enumerate(escape._rotations(axis,initial,count)):
        ray = escape._exit(geometry,coefficients,point,u,node['outgoing_keV'])
        ray.update(index=i,direction=u.tolist())
        rays.append(ray)
    logs = [r['log_survival'] for r in rays if r['status']=='known']
    unknown = [r['index'] for r in rays if r['status']!='known']
    base = math.fsum([ev['absorption']['log_density_per_emitted_photon'],-math.log(rate.photoelectric_per_mm),
        math.log(rate.compton_per_mm),math.log(photon.solid_angle_density_per_sr(incoming,mu)),
        math.log(math.tau),math.log(node['jacobian_per_keV'])])
    low = base+escape._logmean(logs,count) if logs else None
    high = base+escape._logmean(logs+[0.]*len(unknown),count)
    return dict(node,incoming_axis=axis.tolist(),unknown_indices=unknown,rays=rays,
                log_density_bounds=[low,high],log_density_per_emitted_photon=None if unknown else low)


def _physical(folder, bindings, info, branch, geometry, coefficients, count):
    file = folder/'physical.json'
    if not file.exists():
        nodes = []
        ledger = branch['history']['ledger']
        for node in info['nodes']:
            if node['branch']=='escape':
                node = _escape_node(node,branch,geometry,coefficients,count)
            out = node['outgoing_keV']
            active = ledger['active_deposited_keV']-out
            residual = math.fsum([ledger['incident_keV'],-active,-ledger['passive_deposited_keV'],-out])
            nodes.append(dict(node,active_deposited_keV=active,passive_deposited_keV=ledger['passive_deposited_keV'],
                              energy_balance_residual_keV=residual))
        shared.save(file,dict(bindings=bindings,nodes=nodes))
    saved = W.read(file)
    W.require(saved['bindings']==bindings and len(saved['nodes'])==len(info['nodes']),
              'Preserve all angular paths and both terminal contributions.')
    return saved['nodes'],shared.binding(W.ROOT,file)


def _score_node(folder, bindings, event, context, selector, cfg, node, arrays, seed):
    obs,metadata,times = context
    mean = arrays['fixed_V']+node['terminal_recoil_keV']*arrays['last_V_per_keV']
    W.require(list(mean.shape)==obs['full_shape'] and np.isfinite(mean).all(),'Use the full finite analog mean.')
    trigger = obs['trigger_time_ns']
    identity = dict(kind=IncidentContext.response_kind,bindings=bindings,trigger_time_ns=trigger,
        original_trigger_id=event['original_trigger_id'],channels=obs['native_channels'],
        native_response_identity=obs['native_response_identity'],sample_times_from_trigger_ns=times.tolist(),
        sample_times_from_trigger_ns_sha256=basis._array_sha(times),absolute_sample_times_ns_sha256=basis._array_sha(times+trigger),
        full_shape=list(mean.shape),mean_V_sha256=basis._array_sha(mean),unavailable_components=[],
        archive_adc_sha256=event['archive_adc_sha256'],archive_record_sha256=event['archive_record_sha256'])
    receipt = dict(kind=IncidentContext.response_kind,status='available_chain_response',identity=identity)
    engine = IncidentContext(receipt,mean,metadata,onset_support_ns=event['anchor']['onset_support_ns'],
        quadrature_orders=tuple(cfg['quadrature_orders']),quadrature_log_tolerance=cfg['quadrature_log_tolerance'])
    marker = dict(bindings,noise_seed=seed,mean_V_sha256=identity['mean_V_sha256'])
    path = folder/'conditional.json'
    if not path.exists():
        shared.save(path,dict(bindings=marker,conditional=engine.log_likelihood()))
    saved = W.read(path)
    conditional = saved['conditional']
    W.require(saved['bindings']==marker and conditional['conditioning']==engine.contract,
              'Keep the original conditional evidence with its full analog history.')
    m = cfg['draws_per_node']
    noise,decisions,k,u = terminal._selection(folder,marker,conditional,engine,selector,obs['anchor_index'],mean,m,m)
    row = terminal._interval(node,node['width_keV'],conditional,m,k,u)
    row.update(bindings=marker,conditional=shared.binding(W.ROOT,path),noise=noise,decisions=decisions,
               conditional_status=conditional['status'],unknown_azimuths=node.get('unknown_indices',[]))
    return row


def score(declaration, output):
    from gegi_conditional_adc_selector import ConditionalSelector

    root = W.ROOT
    cfg,receipt = _begin(declaration,output,'score')
    read = studies._reader(root)
    _,columns = read(cfg['columns'])
    _,prep = read(columns['declaration'])
    _,incoming = read(columns['incidence'])
    _,stage = read(incoming['declaration'])
    draws,plan,spec = incident._inputs(columns['prepared'],read)
    order,count = prep['energy_order'],prep['azimuth_points']
    start = cfg['first_noise_seed']
    W.require(columns['kind']==KIND+'_columns' and prep['site_basis']==columns['site_basis']
              and incoming['prepared']==columns['prepared']==cfg['prepared']
              and all(r in cfg['passive_rates'] for r in stage['passive_rates'])
              and type(cfg['draws_per_node']) is int and cfg['draws_per_node']>0 and type(start) is int
              and 0<=start and start+(order+1)*len(columns['rows'])<=2**64,
              'Bind the saved analog columns, all original coefficients and a distinct noise stream per node.')
    contexts = _observations(plan)
    selectors = {k:ConditionalSelector(metadata,obs['native_channels']) for k,(obs,metadata,_) in contexts.items()}
    geometry = escape.geometry.CanonicalMaterialPaths(root,plan['geometry_identity']['geometry'])
    coefficients = _materials(plan,cfg['passive_rates'])
    factors = []
    totals = Counter()
    for record,term,col in zip(incident._terms(draws,plan,spec,read),incoming['terms'],columns['rows'],strict=True):
        key,event,path = record
        index,tid = key['index'],key['original_trigger_id']
        W.require(col['key']==key and term['index']==index and term['original_trigger_id']==tid
                  and selectors[tid].clock.sample_time_ns(event['anchor_index'])==event['trigger_time_ns'],
                  'Use the same original index, source, anchor clock and incident weight.')
        if col['status']!='available_analog_columns':
            totals[col['status']] += 1
            continue
        folder = output/'terms'/str(index)
        file = folder/'factor.json'
        bindings = dict(plan=receipt,key=key,columns=col['columns'],prepared=term['prepared'],anchor=event['anchor'],
                        first_active_absolute_ns=term['first_active_absolute_ns'])
        if not file.exists():
            info,arrays = _packet(col['columns'],dict(plan=columns['plan'],index=index,prepared=term['prepared']))
            branch = shared.read(root,term['prepared'])
            W.require(branch['geometry_identity']==geometry.identity and len(info['nodes'])==order+1
                      and term['first_active_absolute_ns']==path['first_active_absolute_ns']
                      and branch['passive_rates']==stage['passive_rates'],
                      'Retain the actual incoming geometry, clock, absorption and ordered outgoing energies.')
            nodes,physical = _physical(folder,bindings,info,branch,geometry,coefficients,count)
            contributions = []
            for j,node in enumerate(nodes):
                node_binding = dict(plan=receipt,physical=physical,columns=col['columns'],index=index,node_index=j)
                seed = start+(order+1)*index+j
                contributions.append(_score_node(folder/str(j),node_binding,event,contexts[tid],selectors[tid],
                                                 cfg,node,arrays,seed))
            shared.save(file,dict(kind=KIND+'_factor',bindings=bindings,physical=physical,rows=contributions,
                                  summary=terminal.summarize(contributions)))
        value = W.read(file)
        W.require(value['bindings']==bindings and len(value['rows'])==order+1,'Different terminal factor in checkpoint.')
        factors.append(dict(index=index,terminal=shared.binding(root,file)))
        for row in value['rows']:
            totals[row['branch']] += 1
            totals['adc_'+row['conditional_status']] += 1
            totals['selected'] += row['selected']
            totals['selection_unknown'] += row['unknown']
            totals['rejected'] += row['declared_draws']-row['selected']-row['unknown']
            totals['unknown_azimuths'] += len(row['unknown_azimuths'])
    summary = dict(status='completed_incident_terminal_scores',terms=len(columns['rows']),factors=len(factors),
                   counts=dict(totals),new_native=0,new_transport=0)
    shared.save(output/'COMPLETE.json',dict(kind=KIND,declaration=declaration,plan=receipt,prepared=columns['prepared'],
        columns=cfg['columns'],factors=factors,summary=summary,scope=SCOPE))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    stages = dict(prepare=prepare,score=score)
    parser.add_argument('stage',choices=stages)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    root = W.ROOT
    source,output = args.declaration.resolve(),args.output.resolve()
    W.require(source.is_relative_to(root) and output.is_relative_to(root/'.local') and output!=root/'.local',
              'Use a local declaration and local output directory.')
    result = stages[args.stage](shared.binding(root,source),output)
    print(json.dumps(result,allow_nan=False))


if __name__=='__main__':
    main()
