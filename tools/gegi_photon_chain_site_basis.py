"""Declared independent 500keV site responses for atom or measured incidence slots.

Only collect starts one lazy existing cached-field native worker. Each stored
group has one deposition, so its all34 signed signal is a genuine site basis;
no aggregate chain signal is decomposed. Original continuous/atom indices,
all-atom zero proofs and unknown support remain separate from native status.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import signal
import threading
import time

import gegi_photon_chain_native as native

W=native.W
storage=native.storage
KIND='gegi_photon_chain_site_basis_v1'
DECLARATION_KIND=KIND+'_declaration'
INCIDENT_KIND='gegi_measured_incident_site_basis_v1'
STRIP_KIND='gegi_measured_strip_site_basis_v1'
PREPARATION_KIND='gegi_complete_atom_photon_chain_proposal_preparation_v1'
BASIS_ENERGY_KEV=500.
SCOPE=('Independent single-deposition native basis at every original finite site not excluded by an authenticated '
    'all-atom zero proof. Only the unchanged diffusion=false/self_repulsion=false model permits subsequent energy '
    'scaling at the same position. Later atom-specific energies and complete internal L/c/first-onset placement '
    'remain explicit. No target, atom choice, source/order selection, ADC, noise or source inference is evaluated.')

binding=native.binding
save=native.save


def bound(root,item,files=None):
    path=native.bound(root,item)
    if files is not None:
        W.require(item['ref'] not in files or files[item['ref']]==item,'Conflicting site-basis source bindings.')
        files[item['ref']]=deepcopy(item)
    return path


def sources(root):
    return {**native._sources(root),'tools/gegi_photon_chain_native.py':W.sha(native.__file__),
            'tools/'+Path(__file__).name:W.sha(__file__)}


def _node(positions, nodes, xyz, horizon, index, site_index, kind):
    key=tuple(xyz)
    if key not in positions:
        ordinal=len(nodes)
        positions[key]=ordinal
        group={'event_id':ordinal,'group_id':0,'primary_time_ns':0.,'group_origin_time_ns':0.,
            'horizon_ns':horizon,'site_basis_role':kind,'basis_node_index':ordinal,
            'steps':[{'raw_row_index':0,'position_mm':deepcopy(xyz),'time_ns':0.,'energy_keV':BASIS_ENERGY_KEV}]}
        nodes.append({'basis_node_index':ordinal,'position_mm':deepcopy(xyz),'group':group,
            'input_sha256':storage.sha(storage.encoded(group)),'original_indices':[]})
    ordinal=positions[key]
    nodes[ordinal]['original_indices'].append({'sample_index':index,'site_index':site_index})
    return ordinal


def _incident_plan(root, decl, files, horizon):
    """Index all ordered path terms, including physical zeros, without sampling."""
    import gegi_study_artifacts as studies

    def load(item):
        return W.read(bound(root,item,files))

    incidence=load(decl['preparation_result'])
    stage=load(incidence['declaration'])
    prepared=load(incidence['prepared'])
    original=load(prepared['plan'])
    config=original['configuration']
    ids=config['selected_original_trigger_ids']
    cfg=dict(original_trigger_ids=ids,source_model=config['source_model'],source_points=config['source_points'],
             acquisition=dict(candidate_archive=original['archive']))
    W.require(incidence['kind']==studies.INCIDENT_INPUTS and horizon==stage['horizon_ns'] and
              decl['native_request']==stage['native_request'] and
              studies._incident_identity(root,cfg,incidence,studies._reader(root))=='bound',
              'Retain every measured path, original horizon, native request and source binding.')
    request=load(stage['native_request'])
    geometry=original['geometry_identity']['geometry']
    contexts=[load(event['anchor']['full_context_prepared']) for event in original['events']]
    identity=contexts[0]['native_response_identity']
    W.require(all(ctx['native_response_identity']==identity for ctx in contexts) and
              native.admission.native_response_identity(request,field_precision_bits=identity['field_precision_bits'])==identity and
              identity['diffusion'] is False and identity['self_repulsion'] is False,
              'All original contexts must use the same independent-carrier native identity.')
    coordinates=native.bridge.coordinate_evidence({'bindings':{'geometry':geometry}},request)
    W.require(coordinates['status']=='verified_exact_identity' and coordinates['positions_copied_without_transform'] is True,
              'Use the proved identity between transport and drift positions.')
    for key in ('authority','native_deposit_implementation','existing_transport_extractor'):
        bound(root,coordinates[key],files)
    positions,nodes,slots={},[],[]
    for i,row in enumerate(incidence['terms']):
        slot=dict(term=row,sites=[])
        slots.append(slot)
        if 'prepared' not in row:
            continue
        branch=load(row['prepared'])
        if branch['status']!='known_chain_density' or not branch['native_input']['native_requestable']:
            continue
        history=branch['history']
        inputs=branch['native_input']
        group=inputs['group']
        vertices=branch['active_vertices_mm']
        offsets=history['clock']['interaction_offsets_ns']
        W.require(branch['geometry']==geometry and branch['horizon_ns']==horizon and
                  inputs['coordinate_evidence']==coordinates and inputs['clock']==history['clock'] and
                  group['steps']==history['native_steps_transport_world_mm'] and
                  group['event_id']==row['original_trigger_id'] and group['group_id']==i and
                  len(vertices)==len(offsets)==3 and offsets[0]==0.,
                  'Preserve active positions, order, original ID and the first-active clock.')
        for j,xyz in enumerate(vertices):
            W.require(len(xyz)==3 and all(math.isfinite(v) for v in xyz),'Require finite exact Ge coordinates.')
            ordinal=_node(positions,nodes,xyz,horizon,i,j,INCIDENT_KIND)
            slot['sites'].append(dict(site_index=j,position_mm=xyz,basis_node_index=ordinal))
    W.require(len(nodes)>0,'No known incident path requires a native response.')
    return dict(original_preparation_plan=incidence['plan'],geometry=geometry,slots=slots,nodes=nodes,
                target_family=dict(source_model=config['source_model'],source_points=config['source_points'],
                                   selected_original_trigger_ids=ids,site_count=3),
                original_stratum_denominator=config['proposal']['count_per_event'],
                native_response_identity=identity,coordinate_evidence=coordinates,
                incident_draws=incidence['prepared'],source_plan=prepared['plan'],
                incident_reader_sha256=W.sha(studies.__file__),
                scope='Independent Ge site signals for the full incidence census. The per-ID draw count is unchanged. '
                      'Term ordinals index paths, not independent observations. Only active vertices enter drift. '
                      'No source estimate, ADC likelihood or selection factor.')


def _strip_plan(root,decl,files,horizon):
    def load(item):
        return W.read(bound(root,item,files))
    bands=load(decl['preparation_result'])
    fp=load(bands['footprint'])
    request=load(decl['native_request'])
    reference=load(decl['reference'])
    identity=reference['native_response_identity']
    geometry=decl['geometry']
    coordinates=native.bridge.coordinate_evidence({'bindings':{'geometry':geometry}},request)
    W.require(bands['kind']=='gegi_strip_ray_bands_v1' and fp['kind']=='gegi_strip_footprint_v1'
              and bands['geometry']['geometry']==geometry==coordinates['geometry']
              and coordinates['status']=='verified_exact_identity' and coordinates['positions_copied_without_transform']
              and native.admission.native_response_identity(request,field_precision_bits=identity['field_precision_bits'])==identity
              and identity['diffusion'] is False and identity['self_repulsion'] is False,
              'Use the original crystal, identity transform and independent-carrier response.')
    for key in ('authority','native_deposit_implementation','existing_transport_extractor'):
        bound(root,coordinates[key],files)
    positions,nodes,slots={},[],[]
    events={e['id']:e for e in fp['events']}
    for ray in bands['rays']:
        for e in ray['events']:
            event=events[e['id']]
            for family in e['families']:
                if not family['pair_flag']:
                    continue
                part=load(event['parts'][family['assignment']])
                order=part['orders'][family['order']]
                path=order['views'][family['view']]
                W.require(part['id']==e['id'] and part['pair_flag'] and path['status']=='interior_witness',
                          'Use the original measured assignments and saved path positions.')
                slot=dict(id=e['id'],observation=event['observation'],view=family['view'],
                          assignment=family['assignment'],order=order['order'],pairs=part['pairs'],
                          offsets_ns=path['flight_from_first_ns'],sites=[])
                for j,(xyz,v) in enumerate(zip(path['propagated_mm'],order['vertices'],strict=True)):
                    index=_node(positions,nodes,xyz,horizon,len(slots),j,STRIP_KIND)
                    slot['sites'].append(dict(site_index=j,basis_node_index=index,position_mm=xyz,
                                              energy_keV=v['deposit_keV']))
                slots.append(slot)
    W.require(slots and len(slots)==sum(v['flagged_interior'] for e in events.values() for v in e['views'].values()),
              'Keep every measured-group witness including parallel incidence.')
    return dict(geometry=geometry,slots=slots,nodes=nodes,native_response_identity=identity,
                coordinate_evidence=coordinates,target_family=dict(original_ids=list(events),views=fp['views']),
                original_stratum_denominator=None,scope=decl['scope'])


def prepare(root,declaration_path,output):
    """Save all mappings and native groups; never start native or select atoms."""
    root,declaration_path,output=(Path(path).resolve() for path in (root,declaration_path,output))
    W.require(root==W.ROOT and declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local') and
              output!=root/'.local' and (not output.exists() or not any(output.iterdir())),
              'Declare a new independent project-local site-basis output; preserve previous scientific files.')
    declared=binding(root,declaration_path);decl=W.read(declaration_path);files={declared['ref']:declared}
    horizon=decl['horizon_ns']
    incident=decl.get('kind')==INCIDENT_KIND+'_declaration'
    strip=decl.get('kind')==STRIP_KIND+'_declaration'
    W.require((incident or strip or decl.get('kind')==DECLARATION_KIND) and type(horizon) in (int,float)
              and math.isfinite(horizon) and horizon>0.,'Declare the original preparation, request and positive horizon.')
    request_path=bound(root,decl['native_request'],files);request=W.read(request_path)
    W.require(request['event_id_policy']=='streaming_transport_driver_v1' and
              request['response_mode']=='native_signals_only_v1' and request['selection']['threads']==1 and
              request['numerics']['field_policy']=='reuse-only',
              'Use one existing streaming cached-field native-signals-only worker without a primary-count ceiling.')
    if incident or strip:
        details=(_strip_plan if strip else _incident_plan)(root,decl,files,horizon)
        bound(root,details['geometry'],files)
    else:
        prepared=W.read(bound(root,decl['preparation_result'],files))
        W.require(prepared['kind']==PREPARATION_KIND and prepared['status'] in
                  ('prepared_complete_atom_samples','unavailable_complete_atom_proposal_no_samples'),
                  'Use a real saved complete-current-original-atom preparation, not a fixed-selected-atom zero classification.')
        original_plan=W.read(bound(root,prepared['plan'],files));configuration=original_plan['configuration']
        original_decl=W.read(bound(root,prepared['declaration'],files));n=prepared['original_stratum_denominator']
        W.require(original_plan['kind']==PREPARATION_KIND+'_plan' and original_plan['declaration']==prepared['declaration'] and
                  original_decl==configuration and type(n) is int and n>0 and prepared['declared_draw_count']==n and
                  decl['native_request']==configuration['native_request'],
                  'Keep the original complete denominator, actual preparation and unchanged native request.')
        geometry=configuration['geometry'];bound(root,geometry,files)
    model_binding={'ref':request['model_ref'],'sha256':request['model_sha256']};bound(root,model_binding,files)
    bound(root,{'ref':request['profile_ref'],'sha256':request['profile_sha256']},files)
    for name in native.admission.SHARED_NATIVE+native.admission.BOUNDARY_NATIVE+('Manifest.toml','Project.toml'):
        ref='simulation/'+name;bound(root,{'ref':ref,'sha256':request['source_sha256'][ref]},files)
    if incident or strip:
        details['status']='prepared_site_basis_inputs'
        return _save_plan(root,output,request_path,request,declared,decl,files,STRIP_KIND if strip else INCIDENT_KIND,details)
    available=prepared['status']=='prepared_complete_atom_samples'
    family=deepcopy(prepared['target_family']);site_count=family['vertex_count']
    W.require(type(site_count) is int and site_count>=2 and sorted(family['interaction_order'])==list(range(site_count)),
              'Retain the explicitly declared site count and physical interaction order.')
    identity=coordinates=coordinate_error=None;slots=[];nodes=[];positions={}
    if available:
        model=W.read(bound(root,prepared['model'],files));identity=deepcopy(model['identity']['native_response_identity'])
        actual=native.admission.native_response_identity(request,field_precision_bits=identity['field_precision_bits'])
        W.require(actual==identity and actual['diffusion'] is False and actual['self_repulsion'] is False,
                  'Energy-linear site bases require the identical independent-carrier drift model with diffusion/self-repulsion disabled.')
        try:
            coordinates=native.bridge.coordinate_evidence({'bindings':{'geometry':geometry}},request)
            W.require(coordinates['status']=='verified_exact_identity' and coordinates['positions_copied_without_transform'] is True,
                      'Use the real proved transport/native coordinate identity; never guess a transform.')
            for key in ('authority','native_deposit_implementation','existing_transport_extractor'):
                bound(root,coordinates[key],files)
        except (ValueError,W.ControlError) as error:
            coordinate_error={'status':'unsupported_site_basis_coordinates','reason':str(error)}
        packet=W.read(bound(root,prepared['proposal_samples'],files))
        W.require(packet['plan']==prepared['plan'] and packet['declared_samples']==n and
                  len(packet['samples'])==len(prepared['records'])==prepared['retained_sample_count']==n,
                  'Keep every original continuous slot, not only the old selected atom or its known-positive histories.')
        for index,(spec,sample) in enumerate(zip(prepared['records'],packet['samples'],strict=True)):
            record=W.read(bound(root,spec['record'],files));atom=W.read(bound(root,spec['atom_proposal'],files))
            roster=atom['result'];u=sample['atom_uniform']
            expected={'plan':prepared['plan'],'proposal_samples':prepared['proposal_samples'],
                'sample_id':sample['sample_id'],'sample_index':index,'atom_seed':prepared['atom_seed'],'uniform':u}
            W.require(spec['sample_index']==sample['sample_index']==record['sample_index']==index and
                      record['kind']==PREPARATION_KIND+'_sample' and record['plan']==prepared['plan'] and
                      record['proposal_samples']==prepared['proposal_samples'] and record['proposal_draw']==sample and
                      record['target_family']==family and record['atom_proposal_binding']==spec['atom_proposal'] and
                      atom['kind']==PREPARATION_KIND+'_atom_selection' and atom['bindings']==expected and
                      roster['atom_policy']=='complete_atoms' and roster['uniform']==u,
                      'Bind every original slot and its complete-roster/all-atom proof; never inherit a selected-atom zero or target score.')
            all_zero=(roster['status']=='known_zero_cemetery' and roster.get('known_zero_support') is True and
                      roster.get('zero_target_cemetery') is True and roster.get('selected_identity') is None and
                      type(roster.get('support_evidence')) is dict and bool(roster['support_evidence']))
            free=sample['free_vector'];dimension=3*site_count+(family['branch']=='escape')+1
            finite=(type(free) is list and len(free)==dimension and
                    all(type(value) in (int,float) and math.isfinite(value) for value in free))
            slot={'sample_index':index,'sample_id':sample['sample_id'],'seed':sample['seed'],
                'source_record':deepcopy(spec['record']),'roster_binding':deepcopy(spec['atom_proposal']),
                'original_atom_proposal_status':roster['status'],'roster_complete':roster['roster_complete'],
                'all_atom_zero_proved':all_zero,'all_atom_zero_proof':deepcopy(roster) if all_zero else None,
                'original_free_vector':deepcopy(free),'first_interaction_onset_relative_ns':free[-1] if finite else None,
                'clock_contract':deepcopy(record['clock_contract']),
                'status':'not_requested_proved_all_atom_zero' if all_zero else
                         'unknown_continuous_coordinates' if not finite else
                         'unsupported_site_basis_coordinates' if coordinate_error is not None else
                         'unknown_atom_support_with_requested_site_bases' if not roster['roster_complete'] else 'site_bases_requested',
                'sites':[]}
            for site_index in range(site_count):
                xyz=free[3*site_index:3*site_index+3] if finite else None;node_index=None
                if not all_zero and finite and coordinate_error is None:
                    node_index=_node(positions,nodes,xyz,horizon,index,site_index,KIND)
                slot['sites'].append({'site_index':site_index,'physical_order_index':site_index,
                    'original_site_slot':family['interaction_order'][site_index],'position_mm':deepcopy(xyz),
                    'basis_node_index':node_index,'status':slot['status']})
            slots.append(slot)
    else:
        W.require(prepared['retained_sample_count']==0 and not prepared['records'],
                  'An unavailable proposal retains its original N without inventing continuous sites or zero waveforms.')
    return _save_plan(root,output,request_path,request,declared,decl,files,KIND,
        dict(status='prepared_site_basis_inputs' if available and coordinate_error is None else
             'unavailable_prepared_proposal' if not available else 'unsupported_site_basis_coordinates',
             original_preparation_plan=prepared['plan'],target_family=family,original_stratum_denominator=n,
             retained_continuous_slots=len(slots),proposal_seed=prepared['proposal_seed'],atom_seed=prepared['atom_seed'],
             onset_prior=prepared['onset_prior'],original_trigger_id=prepared['original_trigger_id'],
             geometry=geometry,native_response_identity=identity,coordinate_evidence=coordinates,coordinate_error=coordinate_error,
             slots=slots,nodes=nodes,original_selected_atom_target_or_score_reused=False,scope=SCOPE))


def _save_plan(root,output,request_path,request,declared,decl,files,kind,details):
    model_binding={'ref':request['model_ref'],'sha256':request['model_sha256']}
    identity=details['native_response_identity']
    output.mkdir(parents=True,exist_ok=True)
    with (output/'native-request.json').open('xb') as stream:stream.write(request_path.read_bytes())
    plan={**details,'kind':kind+'_plan','declaration':declared,'configuration':decl,'preparation_result':decl['preparation_result'],
        'native_request':binding(root,output/'native-request.json'),'original_native_request':decl['native_request'],
        'native_model':model_binding,'basis_energy_keV':BASIS_ENERGY_KEV,'horizon_ns':decl['horizon_ns'],
        'linearity_contract':{'kind':kind+'_independent_charge_energy_linearity','basis_energy_keV':BASIS_ENERGY_KEV,
            'native_diffusion':False,'native_self_repulsion':False,
            'native_deposit_implementation':{'ref':'simulation/gegi_response.jl',
                'sha256':request['source_sha256']['simulation/gegi_response.jl']},
            'native_response_identity':deepcopy(identity),
            'rule':'At the identical fixed position, scale the stored signed native response by E_deposit/500keV; apply each original path-specific internal L/c and first onset only during later composition.',
            'zero_energy_rule':'A zero-energy vertex remains in its energy/clock ledger but requires no drift or invented waveform.',
            'failure_rule':'A positive-energy site with unavailable native response makes that path response unknown; never substitute zero.',
            'source_to_first_flight_added':False,'energy_linearity_experimentally_validated':False},
        'deduplication_rule':'Exact saved finite position and identical native request only; every original index maps to the same successful or failed node.',
        'input_bindings':list(files.values()),'source_sha256':sources(root)}
    save(output/'plan.json',plan)
    return {'kind':kind,'status':plan['status'],'plan':binding(root,output/'plan.json'),
        'original_stratum_denominator':plan['original_stratum_denominator'],
        {KIND:'retained_continuous_slots',INCIDENT_KIND:'incident_terms',STRIP_KIND:'strip_paths'}[kind]:len(plan['slots']),
        'declared_native_basis_nodes':len(plan['nodes']),'new_native':0}


def checked(root,output):
    root,output=Path(root).resolve(),Path(output).resolve()
    W.require(root==W.ROOT and output.is_relative_to(root/'.local') and output!=root/'.local',
              'Use this explicit project-local site-basis preparation.')
    plan=W.read(output/'plan.json')
    W.require(plan['kind'] in (KIND+'_plan',INCIDENT_KIND+'_plan',STRIP_KIND+'_plan'),'Use the saved site-basis plan.')
    for item in plan['input_bindings']:bound(root,item)
    for ref,digest in plan['source_sha256'].items():bound(root,{'ref':ref,'sha256':digest})
    bound(root,plan['native_request'])
    return plan,binding(root,output/'plan.json')


def request_stop(root,output):
    root,output=Path(root).resolve(),Path(output).resolve();plan,item=checked(root,output)
    kind=plan['kind'].removesuffix('_plan')
    save(output/'STOP.json',{'kind':kind+'_stop','plan':item})
    return {'kind':kind,'status':'stop_requested','plan':item}


def _ready(plan,request,ready):
    actual=native._ready(request,ready,plan['native_request']['sha256'])
    W.require(actual==plan['native_response_identity'] and [row['id'] for row in ready['channels']]==list(range(1,35)) and
              all(row['wiring_factor']==(1 if row['id']<=17 else -1) for row in ready['channels']),
              'Retain every original electrode and fixed wiring; no fitted-cell acceptance cut is applied.')


def collect(root,output,*,resume=False,stop=None):
    """Resume committed successes/failures; process missing groups once, serially."""
    root,output=Path(root).resolve(),Path(output).resolve();plan,item=checked(root,output)
    kind=plan['kind'].removesuffix('_plan')
    marker=output/'STOP.json';complete_path=output/'COMPLETE.json'
    if marker.exists():
        W.require(W.read(marker)['plan']==item,'The stop marker belongs to another site-basis plan.')
        if resume:marker.unlink()
    if complete_path.exists():
        value=W.read(complete_path);W.require(value['plan']==item,'The saved site-basis completion changed its plan.')
        for artifact in value['artifacts'].values():bound(root,artifact)
        return value
    worker=store=None;ready=None;started=False;executed=0;records=[];load_seconds=0.;began=time.perf_counter()
    request=W.read(W.safe_path(root,plan['native_request']['ref']))
    try:
        if (output/'native-ready.json').exists():ready=W.read(output/'native-ready.json');_ready(plan,request,ready)
        path=output/'native.sqlite';store=storage.Store(path,{'plan_sha256':item['sha256'],
            'request_sha256':plan['native_request']['sha256']},create=not path.exists())
        for node in plan['nodes']:
            if marker.exists() or (stop is not None and stop()):
                return {'kind':kind,'status':'stopped_at_native_group_boundary','plan':item,'completed_basis_nodes':len(records)}
            group=node['group'];eid=group['event_id'];digest=node['input_sha256'];reused=store.has(eid,0,digest)
            if not reused:
                if worker is None:
                    worker=native.response.ResidentWorker(W.safe_path(root,plan['native_request']['ref']),output/'native-spool')
                    loading=time.perf_counter();actual_ready=worker.start();load_seconds+=time.perf_counter()-loading;started=True
                    _ready(plan,request,actual_ready)
                    if ready is None:ready=actual_ready;save(output/'native-ready.json',ready)
                    else:W.require(ready['channels']==actual_ready['channels'],'The resumed native basis channels changed.')
                worker.process_group(group,store);executed+=1
            W.require(ready is not None,'Committed native basis groups require their original readiness identity.')
            event,signals=store.read(eid,0,with_signals=True)
            W.require(event['input_group']==group and event['input_event_sha256']==digest,
                      'Read exactly the saved single-deposit 500keV/t0 basis group.')
            terminal=native.digital.terminal_contacts_complete(event);qualified=terminal and signals is not None;error=None
            if qualified:
                try:native.bridge.pulse.prepare_native(signals,ready['channels'],terminal_complete=True)
                except (ValueError,W.ControlError) as failure:qualified=False;error=str(failure)
            record={'basis_node_index':node['basis_node_index'],'event_id':eid,'group_id':0,'input_sha256':digest,
                'position_mm':node['position_mm'],'original_indices':node['original_indices'],'basis_energy_keV':BASIS_ENERGY_KEV,
                'native_status':event['status'],'native_qualified':qualified,'terminal_contacts_complete':terminal,
                'status':'available_site_basis' if qualified else 'unknown_site_basis','reused_saved_group':reused,
                **({'native_error':event['error']} if 'error' in event else {}),
                **({'qualification_error':error} if error is not None else {})}
            records.append(record);W.write(output/'native-progress.json',{'kind':kind+'_progress','plan':item,
                'records':records,'declared_basis_nodes':len(plan['nodes'])})
        expected=[(node['group']['event_id'],0) for node in plan['nodes']]
        W.require(list(store.keys())==expected,'Retain every declared basis node, including exact shared failures.')
        seal={'plan':item,'native_groups':[{'event_id':node['group']['event_id'],'group_id':0,'input_sha256':node['input_sha256']}
                                        for node in plan['nodes']]}
        if store.db.execute('SELECT 1 FROM completion').fetchone() is None:store.seal(seal)
        store.close();store=None
        if worker is not None:worker.close();worker=None
        artifacts={name:binding(root,output/name) for name in ('native.sqlite','native-ready.json','native-request.json','native-progress.json')
                   if (output/name).exists()}
        value={'kind':kind,'status':'completed_site_basis_collection' if plan['status']=='prepared_site_basis_inputs' else plan['status'],
            'plan':item,'preparation_result':plan['preparation_result'],'original_stratum_denominator':plan['original_stratum_denominator'],
            'target_family':plan['target_family'],'slots':plan['slots'],'basis_records':records,'store_seal':seal,
            'native_store':binding(root,path),'native_request':plan['native_request'],
            'native_ready':None if ready is None else binding(root,output/'native-ready.json'),
            'native_response_identity':plan['native_response_identity'],'native_channels':None if ready is None else ready['channels'],
            'coordinate_evidence':plan['coordinate_evidence'],'linearity_contract':plan['linearity_contract'],
            'native_qualified_basis_nodes':sum(row['native_qualified'] for row in records),
            'native_unknown_basis_nodes':sum(not row['native_qualified'] for row in records),
            'newly_executed_native_groups':executed,'reused_saved_native_groups':sum(row['reused_saved_group'] for row in records),
            'native_started':started,'new_field_solve':False,'load_seconds':load_seconds,'elapsed_seconds':time.perf_counter()-began,
            'new_transport':0,'new_target_evaluations':0,'new_adc_scores':0,'new_noise':0,'artifacts':artifacts,'scope':plan['scope']}
        save(complete_path,value);return value
    except BaseException as error:
        with (output/'failures.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps({'plan':item,'stage':'collect','error_type':type(error).__name__,'error':str(error)},allow_nan=False)+'\n')
        raise
    finally:
        if store is not None:store.close()
        if worker is not None:worker.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=('prepare','collect','stop'))
    parser.add_argument('--root',type=Path,default=W.ROOT);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--declaration',type=Path);parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    if args.stage=='prepare':
        W.require(args.declaration is not None,'Bind the independently declared site-basis preparation.')
        result=prepare(args.root,args.declaration,args.output)
    elif args.stage=='stop':result=request_stop(args.root,args.output)
    else:
        stop=threading.Event();previous=signal.signal(signal.SIGINT,lambda *_:stop.set())
        try:result=collect(args.root,args.output,resume=args.resume,stop=stop.is_set)
        finally:signal.signal(signal.SIGINT,previous)
    print(json.dumps({key:result[key] for key in ('kind','status','plan','newly_executed_native_groups','native_started') if key in result},allow_nan=False))


if __name__=='__main__':main()
