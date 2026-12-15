"""Prepare/collect/export complete parent drift groups with the existing worker.

Preparation is metadata only. Collection explicitly launches one resident worker
against saved fields; original zero parents cause no native request. No two-site
injection adapter, source fit, transport, noise or score is used.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import time

import gegi_calibration_admission as admission
import gegi_campaign_response as response
import gegi_digital_readout as digital
import gegi_empirical_parent_history as measure
import gegi_event_store as storage
import gegi_mixed_acquisition as mixed
import gegi_physical_history_native as bridge
import scenario_workflow as W

KIND='gegi_complete_parent_native_groups_v1'


def binding(path):
    return bridge.binding(Path(path).resolve())


def bound(item):
    path=W.safe_path(W.ROOT,item['ref'])
    W.require(W.sha(path)==item['sha256'],'An original parent/native input changed: '+item['ref'])
    return path


def save(path,value):
    path=Path(path);body=storage.encoded(value)+b'\n'
    if path.exists():W.require(path.read_bytes()==body,'Preserve a different existing parent-native artifact: '+path.name)
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as stream:stream.write(body)


def _decay_batch(batch):
    """Share one worker across whole-parent blocks with distinct local IDs."""
    declared=W.read(bound(batch['declaration']))
    old=W.read(bound(declared['reference_library']))
    mixed_pose=declared.get('kind')=='gegi_cesium_pose_exposure_v1_schedule'
    timed=mixed_pose or declared.get('kind')=='gegi_poisson_pose_exposure_v1_schedule'
    clocks={r['id']:r['births_ns'] for r in declared['exposures']} if timed else {}
    parents=[]
    census={}
    for case,ref in zip(declared['cases'],batch['blocks'],strict=True):
        block=measure.load_measure(W.ROOT,ref)
        name=block['library_id']
        source=block['source_contract']
        W.require(name==case['id'] and name not in census and source['id']==old['source_id']
                  and source['position_global_mm']==case['source_mm'] and block['seed']==case['seed']
                  and block['initial_parent_count']==(len(clocks[name]) if timed else old['initial_parent_count'])
                  and block['model_contract']==old['model_contract']
                  and block['coordinate_transform']==old['coordinate_transform']
                  and block['provenance']['transport_inputs']['geometry.gdml']['sha256']
                  ==old['provenance']['transport_inputs']['geometry.gdml']['sha256'],
                  'Keep every independent decay block on the declared detector.')
        census[name]=block['census']
        offset=len(parents)
        for row in block['parents']:
            event=row['transport_event']
            event['transport_event_id']=event['event_id']
            if timed:
                row['parent_origin_absolute_ns']=clocks[name][event['event_id']]
            event['event_id']+=offset
            parents.append(row)
    result=dict(parents=parents,census=census,initial_parent_count=len(parents))
    if mixed_pose:
        W.require(old['source_id']=='cs137_point_decay_v1','Require the independent Cs137 parent input.')
        result['live_time_ns']=declared['live_time_ns']
        for entry in census.values():
            entry.update(in_window=0,after_window=0)
    return result,old


def prepare(output,library_binding,reference_full_binding):
    """Declare every original group and a field-reuse request, without a worker."""
    output=Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output!=W.ROOT/'.local' and
              not (output/'plan.json').exists() and not (output/'native-request.json').exists(),
              'Use a new project-local complete-parent native root.')
    library=W.read(bound(library_binding))
    guided=library.get('kind')=='gegi_guided_cobalt_v1_native_batch'
    isolated=library.get('kind')=='gegi_isolated_line_response_v1_batch'
    decay=library.get('kind')=='gegi_decay_position_v1_batch'
    holdout=library.get('kind')=='gegi_independent_mixed_cases_v1_batch'
    delay_bank=library.get('kind')=='gegi_cs_delay_bank_v1'
    cesium=delay_bank or library.get('kind')=='gegi_prompt_cesium_v1_batch'
    inventory=library.get('kind')=='gegi_initial_pose_inventory_v1_batch'
    if inventory:
        import gegi_pose_inventory as barium
        W.require(library['native_reference']==reference_full_binding,'Keep the same detector for initial daughters.')
        admitted,library=barium.native_batch(library)
    elif cesium:
        if delay_bank:
            import gegi_cs_delay_response as prompt
            template=W.read(bound(library['archive']))
        else:
            import gegi_prompt_cesium as prompt
            template=library
        W.require(template['native_reference']==reference_full_binding,'Keep the current mixed detector response.')
        admitted,library=prompt.native_batch(library)
    elif holdout:
        import gegi_mixed_case_readout as cases
        W.require(library['native_reference']==reference_full_binding,'Keep the independent case detector.')
        admitted,library=cases.native_batch(library)
    elif decay:
        W.require(library['native_reference']==reference_full_binding,'Use the original decay response.')
        admitted,library=_decay_batch(library)
    elif isolated:
        import gegi_isolated_line_response as lines
        W.require(library['native_reference']==reference_full_binding,'Keep the declared holdout response.')
        admitted,library=lines.native_batch(library)
    elif guided:
        import gegi_guided_cobalt as cobalt
        W.require(library['native_reference']==reference_full_binding,'Use the declared detector reference.')
        admitted,library=cobalt.native_batch(library)
    else:
        admitted=measure.load_measure(W.ROOT,library_binding)
    reference_path=bound(reference_full_binding);reference=W.read(reference_path)
    W.require(reference.get('kind')=='gegi_full_context_latent_integral_v1',
              'Bind the existing full-context native identity used by the target ADC model.')
    plan_ref=reference['prefix_ref']+'/plan.json'
    reference_plan_binding=next(item for item in reference['input_bindings'] if item['ref']==plan_ref)
    reference_plan=W.read(bound(reference_plan_binding))
    expected=reference['native_response_identity'];channels=reference_plan['native_channels']
    W.require(expected==reference_plan['native_response_identity'],'The reference full-context native identities differ.')
    geometry=library['provenance']['transport_inputs']['geometry.gdml']
    target_geometry=reference_plan['physical_inputs']['geometry']
    bound(geometry);bound(target_geometry)
    W.require(geometry['sha256']==target_geometry['sha256'] and
              library['model_contract']['model_sha256']==expected['model_sha256'],
              'The complete parent transport geometry/model differs from the declared ADC detector; do not move or relabel deposits.')
    groups=[]
    timed_cesium=decay and 'live_time_ns' in admitted
    for parent in admitted['parents']:
        if parent['deposition_status']=='zero_deposit':continue
        event=deepcopy(parent['transport_event'])
        # The saved steps already use the declared parent-relative ns clock.
        # Keep the physical vertex in provenance and make only this explicit
        # native working-origin conversion; no observed arrival is introduced.
        event['primary_time_ns']=0.
        for group in response.pulse_groups(event,parent['source_id'],{
            'source_library':deepcopy(library_binding),'source_parent_identity':parent['source_parent_identity'],
            'transport_parent_origin_absolute_ns':parent['parent_origin_absolute_ns'],
            'native_input_clock':'parent_relative_ns'}):
            original=next(item for item in parent['native_groups'] if item['original_group_id']==group['group_id'])
            W.require(storage.encoded(group['steps'])==storage.encoded(original['expected_transport_steps']) and
                group['group_origin_time_ns']==original['onset_from_parent_ns'],
                'The native request must preserve every original transport step and internal parent clock.')
            if holdout or cesium or timed_cesium or inventory:
                late=parent['parent_origin_absolute_ns']+group['group_origin_time_ns']>=admitted['live_time_ns']
                if timed_cesium:
                    counts=admitted['census'][parent['source_parent_identity'][0]]
                    counts['after_window' if late else 'in_window']+=1
                if late:
                    continue
            groups.append({'parent_id':parent['parent_id'],'source_parent_identity':parent['source_parent_identity'],
                'original_group_id':group['group_id'],'input_sha256':storage.sha(storage.encoded(group)),'group':group})
    output.mkdir(parents=True,exist_ok=True)
    request_path=mixed.native_request(output,admitted['initial_parent_count'],
        response_mode='native_signals_only_v1',event_id_policy=mixed.STREAMING_EVENT_ID_POLICY,
        drift_cap_ns=(expected['max_steps']-1)*expected['drift_dt_ns'],corrected_native=True)
    request=W.read(request_path)
    actual=admission.native_response_identity(request,field_precision_bits=expected['field_precision_bits'])
    W.require(actual==expected and request['numerics']['field_policy']=='reuse-only',
              'Reuse the exact declared native/field/arithmetic identity; no field solve is authorized.')
    coordinates=bridge.coordinate_evidence({'bindings':{'geometry':geometry}},request)
    W.require(coordinates['coordinate_transform']==library['coordinate_transform']==library['model_contract']['coordinate_transform'],
              'The complete-parent world/local coordinate convention differs from the current native authority.')
    plan={'kind':KIND,'library':deepcopy(library_binding),'reference_full':reference_full_binding,
        'reference_plan':reference_plan_binding,'reference_purpose':'Detector/native identity only; no observed ADC, fitted source or event selection changes the parent prior.',
        'initial_parent_count':admitted['initial_parent_count'],'census':admitted['census'],'groups':groups,
        'native_request':binding(request_path),'native_response_identity':expected,'native_channels':channels,
        'coordinate_evidence':coordinates,'transport_geometry':geometry,'target_geometry':target_geometry,
        'source_sha256':{'tools/'+Path(module.__file__).name:W.sha(module.__file__) for module in (measure,response,mixed)} |
            {'tools/'+Path(__file__).name:W.sha(__file__)},
        'zero_parent_policy':'Retain every zero parent and its positive 1/N mass; no native group is launched for zero input.',
        'scope':'All original parent groups without a site-count cut, energy/time/position change or source relocation. This new response calculation uses existing fields, not old native outputs.',
        'native_started':False}
    if guided:
        plan.update(importance_batch=True,
            zero_parent_policy='Keep all zeros with their original angular weights. No density is assigned by this worker.',
            scope='One store for the two complete weighted position libraries. Separate denominators and local parent IDs.')
        plan['source_sha256']['tools/gegi_guided_cobalt.py']=W.sha(cobalt.__file__)
    if inventory:
        W.require(len(groups)==sum(c['in_window'] for c in admitted['census'].values()),
                  'Preserve all initial daughter currents entering the window.')
        plan.update(initial_pose_inventory=True,live_time_ns=admitted['live_time_ns'],
                    zero_parent_policy='The census counts initial Ba137m deaths including all zeros per view.',
                    scope='Initial Ba137m inventory only. Keep the original decay vertex and internal clock.')
        plan['source_sha256']['tools/gegi_pose_inventory.py']=W.sha(barium.__file__)
    if holdout:
        plan.update(independent_mixed_cases=True,live_time_ns=admitted['live_time_ns'],
                    scope='Fresh independent cases with original parent clocks. Groups at or beyond the recording end stay in the transport census.')
        plan['source_sha256']['tools/gegi_mixed_case_readout.py']=W.sha(cases.__file__)
    if cesium:
        W.require(len(groups)==admitted['census']['early'],'Keep every potentially active cesium group.')
        plan.update(prompt_cesium=True,live_time_ns=admitted['live_time_ns'],
                    scope='Archived cesium parents before the end of a recording with empty initial inventory. All delayed groups remain in the complete census.')
        if delay_bank:
            plan.update(cs_delay_bank=True,scope='Cs families at B-minus and B-plus only. Keep separate per-pose denominators and all delayed deposits.')
        plan['source_sha256']['tools/'+Path(prompt.__file__).name]=W.sha(prompt.__file__)
    if decay:
        plan.update(decay_position_batch=True,
                    scope='Independent whole-parent position blocks. Preserve each block denominator and all descendants.')
    if timed_cesium:
        W.require(all(v['in_window']+v['after_window']==v['original_drift_groups']
                      for v in admitted['census'].values()),'Account for all delayed Cs137 groups.')
        plan.update(cesium_pose_batch=True,live_time_ns=admitted['live_time_ns'],
                    scope='All Cs137 parents at each view. Compute only currents starting before the readout end.')
    if isolated:
        plan.update(isolated_line_batch=True,
            zero_parent_policy='Keep every zero in its original position and line denominator.',
            scope='Isolated monoenergetic photons. Each position and line retains its own local IDs and exposure.')
        plan['source_sha256']['tools/gegi_isolated_line_response.py']=W.sha(lines.__file__)
    save(output/'plan.json',plan)
    return {'kind':KIND,'status':'prepared_not_collected','plan':binding(output/'plan.json'),
        'initial_parent_count':admitted['initial_parent_count'],'groups':len(groups),'census':admitted['census'],
        'native_request':binding(request_path),'native_response_identity':expected,'native_started':False}


def checked(output,*,require_current_producers=True):
    output=Path(output).resolve();plan=W.read(output/'plan.json')
    W.require(plan['kind']==KIND,'Use the declared complete-parent native plan.')
    for key in ('library','reference_full','reference_plan','native_request','transport_geometry','target_geometry'):bound(plan[key])
    if require_current_producers:
        for ref,digest in plan['source_sha256'].items():bound({'ref':ref,'sha256':digest})
    return output,plan


def collect(output):
    """Explicit worker call; each original group is a resumable transaction."""
    output,plan=checked(output);complete_path=output/'COMPLETE.json'
    if complete_path.exists():
        complete=W.read(complete_path)
        W.require(complete['plan']==binding(output/'plan.json') and
            all(W.sha(output/name)==digest for name,digest in complete['artifacts'].items()),
            'The completed parent-native artifacts changed.')
        return complete
    worker=store=None;records=[];started=time.perf_counter();new_groups=0
    try:
        if plan['groups']:
            worker=response.ResidentWorker(bound(plan['native_request']),output/'native-spool')
            ready=worker.start()
            actual=admission.native_response_identity(W.read(bound(plan['native_request'])),field_precision_bits=ready['fields']['precision_bits'])
            W.require(ready['new_field_solve'] is False and actual==plan['native_response_identity'] and
                ready['channels']==plan['native_channels'] and ready['field_cache_sha256']==actual['field_cache_sha256'],
                'The complete-parent worker must reuse the exact saved fields and native response.')
            W.write(output/'native-ready.json',ready)
            path=output/'native.sqlite'
            store=storage.Store(path,{'plan_sha256':W.sha(output/'plan.json'),
                'request_sha256':plan['native_request']['sha256']},create=not path.exists())
            for item in plan['groups']:
                group=item['group'];event_id=group['event_id'];group_id=group['group_id']
                reused=store.has(event_id,group_id,item['input_sha256']);event=worker.process_group(group,store)
                saved,signals=store.read(event_id,group_id,with_signals=True)
                W.require(saved['input_group']==group and saved['input_event_sha256']==item['input_sha256'],
                          'A complete original parent group changed in native storage.')
                qualified=digital.terminal_contacts_complete(saved) and signals is not None
                new_groups+=not reused
                record={'parent_id':item['parent_id'],'source_parent_identity':item['source_parent_identity'],
                    'original_group_id':item['original_group_id'],'event_id':event_id,'group_id':group_id,
                    'input_sha256':item['input_sha256'],'native_qualified':qualified,
                    'status':'native_qualified' if qualified else 'unknown_native_response','native_status':saved['status'],
                    'reused_saved_group':reused,**({'native_error':saved['error']} if 'error' in saved else {})}
                records.append(record)
                W.write(output/'progress.json',{'plan':binding(output/'plan.json'),'records':records,
                    'declared_groups':len(plan['groups']),'completed_groups':len(records)})
            W.require(list(store.keys())==sorted((item['group']['event_id'],item['group']['group_id']) for item in plan['groups']),
                      'Preserve every declared group, including native failures.')
            if store.db.execute('SELECT 1 FROM completion').fetchone() is None:
                store.seal({'plan_sha256':W.sha(output/'plan.json'),'records':records})
            store.close();store=None
        result={'kind':KIND,'status':'completed_with_unknown_parent_groups' if any(not row['native_qualified'] for row in records) else 'completed_native_groups',
            'plan':binding(output/'plan.json'),'initial_parent_count':plan['initial_parent_count'],'census':plan['census'],
            'records':records,'group_status_counts':dict(Counter(row['status'] for row in records)),
            'newly_executed_native_groups':new_groups,'native_started':bool(plan['groups']),'new_field_solve':False,
            'native_response_identity':plan['native_response_identity'],'elapsed_seconds':time.perf_counter()-started,
            'artifacts':{name:W.sha(output/name) for name in ('native-ready.json','native.sqlite') if (output/name).exists()}}
        save(complete_path,result);return result
    except BaseException as error:
        with (output/'failures.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps({'error_type':type(error).__name__,'error':str(error),'completed_groups':len(records)},allow_nan=False)+'\n')
        raise
    finally:
        if store is not None:store.close()
        if worker is not None:worker.close()


def export(output,library_output):
    """Attach completed bindings in a new library; original records stay unchanged."""
    output,plan=checked(output,require_current_producers=False);library_output=Path(library_output).resolve()
    W.require(not any(plan.get(k) for k in ('importance_batch','isolated_line_batch','decay_position_batch','independent_mixed_cases','prompt_cesium','initial_pose_inventory')),
              'Keep distinct position measures separate from a uniform parent library.')
    W.require(library_output.is_relative_to(W.ROOT/'.local') and library_output!=bound(plan['library']),
              'Export a new project-local native-bound library; preserve the original source declaration.')
    complete=W.read(output/'COMPLETE.json')
    W.require(complete['kind']==KIND and complete['plan']==binding(output/'plan.json') and
        all(W.sha(output/name)==digest for name,digest in complete['artifacts'].items()) and
        len(complete['records'])==len(plan['groups']) and complete['new_field_solve'] is False and
        complete['native_response_identity']==plan['native_response_identity'],
        'Complete and retain every declared native group before export.')
    request=W.read(bound(plan['native_request']))
    W.require(request['model_sha256']==plan['native_response_identity']['model_sha256']==
              W.sha(W.ROOT/request['model_ref']), 'The completed request must retain the original detector model bytes.')
    collector_sha=plan['source_sha256']['tools/'+Path(__file__).name]
    snapshot=output/'producer-snapshots'/Path(__file__).name
    if not snapshot.exists():
        W.require(W.sha(__file__)==collector_sha,
                  'Retain the actually executed collector source before exporting with a changed implementation.')
        snapshot.parent.mkdir(parents=True,exist_ok=True)
        with snapshot.open('xb') as stream:stream.write(Path(__file__).read_bytes())
    W.require(W.sha(snapshot)==collector_sha,'The preserved executed collector source differs from its original plan.')
    if plan['groups']:
        ready=W.read(output/'native-ready.json')
        actual=admission.native_response_identity(request,field_precision_bits=ready['fields']['precision_bits'])
        W.require(actual==plan['native_response_identity'] and ready['request_sha256']==plan['native_request']['sha256'] and
            ready['new_field_solve'] is False and ready['channels']==plan['native_channels'] and
            ready['field_cache_sha256']==actual['field_cache_sha256'],
            'The completed native readiness must retain its original request, model, channels and reused field identity.')
        with closing(sqlite3.connect((output/'native.sqlite').resolve().as_uri()+'?mode=ro',uri=True)) as db:
            identity=json.loads(db.execute('SELECT body FROM identity WHERE singleton=1').fetchone()[0])
            seal=json.loads(db.execute('SELECT body FROM completion WHERE singleton=1').fetchone()[0])
            W.require(identity=={'kind':storage.KIND,'identity':{'plan_sha256':W.sha(output/'plan.json'),
                'request_sha256':plan['native_request']['sha256']}} and
                seal=={'plan_sha256':W.sha(output/'plan.json'),'records':complete['records']},
                'The completed native store must retain the exact sealed plan/request/record identities.')
    W.require(all(all(record[key]==item[key] for key in ('parent_id','source_parent_identity','original_group_id','input_sha256')) and
                  record['event_id']==item['group']['event_id'] and record['group_id']==item['group']['group_id']
                  for record,item in zip(complete['records'],plan['groups'],strict=True)),
                  'The completed original native group roster differs from its sealed plan.')
    original=W.read(bound(plan['library']));records=[]
    with bound(original['records']).open(encoding='utf-8-sig') as stream:
        records=[json.loads(line) for line in stream]
    by_key={(row['parent_id'],row['original_group_id']):row for row in complete['records']}
    common=({'native_store':binding(output/'native.sqlite'),'native_request':deepcopy(plan['native_request']),
        'native_ready':binding(output/'native-ready.json')} if plan['groups'] else {})
    for parent in records:
        for group in parent['native_groups']:
            saved=by_key[parent['parent_id'],group['original_group_id']]
            group['native_binding']={**deepcopy(common),**{key:saved[key] for key in ('event_id','group_id','input_sha256')}}
    W.require(len(records)==plan['initial_parent_count'],'The exported response binding must retain every original parent, including zeros.')
    records_path=library_output.parent/'records.jsonl'
    body=b''.join(storage.encoded(row)+b'\n' for row in records)
    if records_path.exists():W.require(records_path.read_bytes()==body,'Preserve a different native-bound parent roster.')
    else:
        records_path.parent.mkdir(parents=True,exist_ok=True)
        with records_path.open('xb') as stream:stream.write(body)
    derived=deepcopy(original);derived['records']=binding(records_path)
    qualified=sum(row['native_qualified'] for row in complete['records'])
    unknown=len(by_key)-qualified
    unknown_parents={row['parent_id'] for row in complete['records'] if not row['native_qualified']}
    derived['status']=('complete_transport_library_zero_input' if not by_key else
        'complete_transport_library_with_unknown_native_groups' if unknown else 'complete_transport_library_native_qualified')
    derived['census'].update(native_bound_groups=len(by_key),native_qualified_groups=qualified,
        native_unknown_groups=unknown,native_unavailable_groups=unknown,native_missing_binding_groups=0,
        native_qualified_parents=original['census']['nonzero_parents']-len(unknown_parents),
        native_unknown_parents=len(unknown_parents))
    derived.update(native_bound_groups=len(by_key),native_qualified_groups=qualified,native_unknown_groups=unknown,
        native_response_identity=deepcopy(plan['native_response_identity']))
    derived['provenance']['parent_native_response']={'original_library':deepcopy(plan['library']),
        'plan':binding(output/'plan.json'),'completion':binding(output/'COMPLETE.json'),
        'native_response_identity':deepcopy(plan['native_response_identity']),
        'completed_collector_source_sha256':deepcopy(plan['source_sha256']),
        'completed_collector_snapshot':binding(snapshot),'export_producer':binding(__file__),
        'original_transport_and_internal_clocks_preserved':True}
    save(library_output,derived)
    return {'kind':KIND+'_library','library':binding(library_output),'initial_parent_count':len(records),
        'native_group_count':len(by_key),'unknown_native_groups':sum(not row['native_qualified'] for row in complete['records']),
        'original_library':plan['library'],'new_transport':0,'new_noise':0,'new_scores':0}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('prepare','collect','export'))
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--library',type=Path);parser.add_argument('--reference-full',type=Path)
    parser.add_argument('--library-output',type=Path)
    args=parser.parse_args()
    if args.stage=='prepare':
        W.require(args.library is not None and args.reference_full is not None,'Bind the independent full parent library and the existing detector reference.')
        result=prepare(args.output,binding(args.library),binding(args.reference_full))
    elif args.stage=='collect':
        with W.execution_lease(W.ROOT):result=collect(args.output)
    else:
        W.require(args.library_output is not None,'Name a new native-bound library output.')
        result=export(args.output,args.library_output)
    print(json.dumps(result,allow_nan=False))


if __name__=='__main__':
    main()
