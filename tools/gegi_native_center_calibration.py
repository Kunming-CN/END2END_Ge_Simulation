"""Build explicitly selected center templates through the normal native worker.

Fixed independent 500-keV point injections use all 34 electrodes and the pinned
cached fields. No transport, field solve or source-location selection is run.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sqlite3
import time

import numpy as np

import gegi_calibration_admission as admission
import gegi_campaign_response as response
import gegi_digital_readout as digital
import gegi_event_store as storage
import gegi_mixed_acquisition as mixed
import gegi_pulse_stream as pulse
import scenario_workflow as W

KIND='gegi_native_center_calibration_v1'
ENERGY_KEV=500.
DEFAULT_SCALES=W.ROOT/'.local/gegi-center-calibration.npz'
SOURCES=('tools/gegi_native_center_calibration.py','tools/gegi_calibration_admission.py',
         'tools/gegi_joint_calibration.py','tools/gegi_joint_two_site.py',
         'tools/gegi_pulse_stream.py','tools/gegi_digital_readout.py')


def prepare(output, cells, *, drift_cap_ns=1000., scales_from=DEFAULT_SCALES, holdout_depth_mm=()):
    import gegi_joint_calibration as calibration
    from gegi_joint_two_site import DEPTH_MM
    output=Path(output).resolve();cells=sorted(set(tuple(cell) for cell in cells))
    W.require(all(type(z) in (int,float) and np.isfinite(z) and DEPTH_MM[0]<z<DEPTH_MM[-1] and
                  z not in DEPTH_MM for z in holdout_depth_mm),
              'Independent control depths must lie inside the template grid and differ from its training nodes.')
    holdout_depth_mm=sorted(set(holdout_depth_mm))
    W.require(output.is_relative_to(W.ROOT/'.local') and output!=W.ROOT/'.local',
              'Calibration output must be a new project-local directory.')
    W.require(cells and all(len(cell)==2 and all(type(i) is int for i in cell) and
              1<=cell[0]<=16 and 18<=cell[1]<=33 for cell in cells),'Choose explicit X/Y strip cells.')
    mixed.validate_native_options(drift_cap_ns,True)
    old,_,_,old_sha=calibration.load(Path(scales_from))
    W.require(not output.exists() or not any(output.iterdir()),'Choose a new calibration directory; saved responses are preserved.')
    output.mkdir(parents=True,exist_ok=True)
    request=mixed.native_request(output,len(cells)*(len(DEPTH_MM)+len(holdout_depth_mm)),response_mode='native_signals_only_v1',
                                 drift_cap_ns=drift_cap_ns,corrected_native=True)
    plan={'kind':KIND,'cells':[list(cell) for cell in cells],'depth_mm':DEPTH_MM.tolist(),
        'holdout_depth_mm':holdout_depth_mm,
        'injection_energy_keV':ENERGY_KEV,'native_request_sha256':W.sha(request),
        'feature_scales':old['feature_scales'],
        'feature_scale_source':{'ref':Path(scales_from).resolve().relative_to(W.ROOT).as_posix(),'sha256':old_sha,
            'scope':'Existing fit residual scales only; native waveform templates are newly calculated.'},
        'source_sha256':{ref:W.sha(W.ROOT/ref) for ref in SOURCES},
        'scope':'Nominal model center templates for explicitly selected cells; no experimental validation or off-center calibration.'}
    mixed.candidates.write_new(output/'plan.json',plan)
    return plan


def injection_groups(plan, channels):
    geometry={row['id']:row for row in channels}
    W.require([row['id'] for row in channels]==list(range(1,35)), 'Calibration requires the exact 34-electrode census.')
    ordinal=0
    for role,depths in (('training',plan['depth_mm']),('holdout',plan.get('holdout_depth_mm',[]))):
        for cell in plan['cells']:
            for depth in depths:
                xyz=[geometry[cell[0]]['strip_center_mm'],geometry[cell[1]]['strip_center_mm'],depth]
                yield tuple(cell),depth,{'event_id':ordinal,'group_id':0,'primary_time_ns':0.,
                    'group_origin_time_ns':0.,'horizon_ns':100000.,'calibration_role':role,
                    'steps':[{'raw_row_index':0,'position_mm':xyz,'time_ns':0.,'energy_keV':plan['injection_energy_keV']}]}
                ordinal+=1


def qualify_cell(event, native, cell):
    if not digital.terminal_contacts_complete(event):
        return False
    endpoints=event['steps'][0]['endpoints']
    return (len(endpoints)==2 and
            any(row['species']=='hole' and row['contact_ids']==[cell[0]] for row in endpoints) and
            any(row['species']=='electron' and row['contact_ids']==[cell[1]] for row in endpoints) and
            native[cell[0]]['signed_induced_keV'][-1]>0 and native[cell[1]]['signed_induced_keV'][-1]<0)


def fit_depth(template, observed):
    """Global least squares on the existing piecewise-linear depth model, without truth."""
    from gegi_joint_two_site import DEPTH_MM, _interpolators
    center,_=_interpolators([template],slice(None),(False,))[0]
    trials=[]
    for lo,hi in zip(DEPTH_MM[:-1],DEPTH_MM[1:]):
        lower=center([lo])[0];direction=center([hi])[0]-lower
        denominator=float(np.sum(direction*direction))
        fraction=0. if denominator==0 else float(np.clip(np.sum((observed-lower)*direction)/denominator,0.,1.))
        residual=observed-lower-fraction*direction
        trials.append({'depth_mm':float(lo+fraction*(hi-lo)),'squared_residual':float(np.sum(residual*residual)),
                       'constant_interval_mm':[float(lo),float(hi)] if denominator==0 else None})
    best=min(trials,key=lambda row:row['squared_residual'])
    tied=[row for row in trials if row['squared_residual']==best['squared_residual']]
    ambiguous=any(row['constant_interval_mm'] is not None for row in tied) or len({row['depth_mm'] for row in tied})>1
    return {'status':'unknown_depth_ambiguity' if ambiguous else 'fitted',
        'reconstructed_depth_mm':None if ambiguous else best['depth_mm'],
        'waveform_rms_V_per_keV':float(np.sqrt(best['squared_residual']/observed.size)),
        'interval_minima':trials,'channel_count':34}


def checked_plan(output):
    output=Path(output).resolve();plan=W.read(output/'plan.json');request=W.read(output/'native-request.json')
    W.require(plan['kind']==KIND and W.sha(output/'native-request.json')==plan['native_request_sha256'] and
              all(W.sha(W.ROOT/ref)==digest for ref,digest in plan['source_sha256'].items()),
              'Calibration recipe or source changed; preserve the prepared inputs.')
    return output,plan,request


def checked_completion(output, filename):
    complete=output/filename
    if complete.exists():
        result=W.read(complete)
        W.require(result['plan_sha256']==W.sha(output/'plan.json') and
                  all(W.sha(output/ref)==digest for ref,digest in result['artifacts'].items()),
                  'Completed calibration artifacts changed.')
        return result
    return None


def collect(output):
    """Run only the native worker; this stage needs NumPy but never imports SciPy."""
    output,plan,request=checked_plan(output)
    prior=checked_completion(output,'native-complete.json')
    if prior is not None:return prior
    started=time.perf_counter();worker=response.ResidentWorker(output/'native-request.json',output/'native-spool')
    store_path=output/'native.sqlite';store=None
    try:
        ready=worker.start()
        W.require(ready['request_sha256']==plan['native_request_sha256'] and ready['new_field_solve'] is False and
                  ready['field_cache_sha256']==request['field_cache']['sha256'],
                  'Calibration did not load the exact requested field cache.')
        native_identity=admission.native_response_identity(request,field_precision_bits=ready['fields']['precision_bits'])
        W.require(ready['fields']['drift_precision_bits']==native_identity['drift_precision_bits'] and
                  ready['native_boundary_policy']['analytic_semiconductor_boundary']==native_identity['analytic_semiconductor_boundary'] and
                  all(ready['source_code_sha256'].get(name)==digest for name,digest in native_identity['source_sha256'].items()),
                  'Actual native arithmetic, boundary or producer differs from the calibration request.')
        W.write(output/'native-ready.json',ready)
        store=storage.Store(store_path,{'request_sha256':plan['native_request_sha256'],'plan_sha256':W.sha(output/'plan.json')},
                            create=not store_path.exists())
        channels=ready['channels'];counts=Counter();records=[]
        for cell,depth,group in injection_groups(plan,channels):
            saved=worker.process_group(group,store)
            _,native=store.read(group['event_id'],0,with_signals=True)
            valid=qualify_cell(saved,native,cell)
            counts['injections']+=1;counts['qualified' if valid else 'unavailable']+=1
            records.append({'event_id':group['event_id'],'cell':list(cell),'depth_mm':depth,'role':group['calibration_role'],
                            'status':saved['status'],'qualified':valid,'input_sha256':storage.sha(storage.encoded(group))})
        expected=list(range(len(plan['cells'])*(len(plan['depth_mm'])+len(plan.get('holdout_depth_mm',[])))))
        W.require(list(store.keys())==[(i,0) for i in expected], 'Independent injection census differs from its prepared recipe.')
        result={'kind':KIND,'status':'completed','plan_sha256':W.sha(output/'plan.json'),'counts':dict(counts),
            'records':records,'elapsed_seconds':time.perf_counter()-started,
            'native_response_identity':native_identity,'new_field_solve':False,'scope':plan['scope']}
        if store.db.execute('SELECT 1 FROM completion').fetchone() is None:
            store.seal({'plan_sha256':result['plan_sha256'],'counts':dict(counts),'records':records})
        store.close();store=None
        result['artifacts']={ref:W.sha(output/ref) for ref in ('native.sqlite','native-ready.json')}
        mixed.candidates.write_new(output/'native-complete.json',result)
        return result
    finally:
        if store is not None:store.close()
        worker.close()


def export(output):
    """Construct the portable fit archive from completed native records; no Julia."""
    import gegi_joint_calibration as calibration
    from gegi_joint_two_site import DEPTH_MM, VOLTAGE_NS, Template
    output,plan,request=checked_plan(output)
    prior=checked_completion(output,'COMPLETE.json')
    if prior is not None:return prior
    native_complete=checked_completion(output,'native-complete.json')
    W.require(native_complete is not None,'Collect the prepared native injections before exporting templates.')
    ready=W.read(output/'native-ready.json');channels=ready['channels']
    native_identity=native_complete['native_response_identity'];by_cell={};records=[];holdouts=[]
    store=storage.Store.__new__(storage.Store)
    store.path=output/'native.sqlite';store.db=sqlite3.connect(store.path.as_uri()+'?mode=ro',uri=True)
    try:
        for cell,depth,group in injection_groups(plan,channels):
            saved,native=store.read(group['event_id'],0,with_signals=True)
            valid=qualify_cell(saved,native,cell)
            records.append({'event_id':group['event_id'],'cell':list(cell),'depth_mm':depth,'role':group['calibration_role'],
                            'status':saved['status'],'qualified':valid,'input_sha256':storage.sha(storage.encoded(group))})
            if valid:
                prepared=pulse.prepare_native(native,channels,terminal_complete=True)
                voltage=pulse._sample_pulse(prepared,VOLTAGE_NS)/plan['injection_energy_keV']
            else:voltage=None
            if group['calibration_role']=='training':
                if valid:by_cell.setdefault(cell,{})[depth]=voltage
            else:holdouts.append((cell,voltage,records[-1]))
    finally:store.close()
    W.require(records==native_complete['records'],'Exported independent injection identities changed.')
    centers={row['id']:row['strip_center_mm'] for row in channels if not row['guard']}
    pitch=channels[1]['strip_center_mm']-channels[0]['strip_center_mm']
    templates={cell:Template(cell,tuple(centers[cid] for cid in cell),pitch,np.stack([grid[z] for z in DEPTH_MM]))
               for cell,grid in by_cell.items() if sorted(grid)==list(DEPTH_MM)}
    identity={key:native_identity[key] for key in calibration.FIELD_KEYS}
    identity.update(digital_profile_sha256=digital.PROFILE_SHA256,digital_timing_sha256=digital.TIMING_SHA256)
    path=output/'gegi-center-calibration.npz'
    provenance={'plan_sha256':W.sha(output/'plan.json'),'native_request_sha256':plan['native_request_sha256'],
                'native_ready_sha256':W.sha(output/'native-ready.json'),'injection_energy_keV':plan['injection_energy_keV'],
                'feature_scale_source':plan['feature_scale_source'],'source_sha256':plan['source_sha256'],'scope':plan['scope']}
    if path.exists():
        manifest,restored,content_sha,_=calibration.load(path)
        W.require(manifest['identity']==identity and manifest['provenance']==provenance and
                  manifest['channels']==channels and manifest['requested_cells']==plan['cells'] and
                  manifest['feature_scales']==plan['feature_scales'] and set(restored)==set(templates) and
                  all(np.array_equal(restored[cell].center_v_per_keV,template.center_v_per_keV) for cell,template in templates.items()),
                  'Interrupted calibration export differs from the retained native records.')
    else:
        manifest,content_sha=calibration.save(path,identity=identity,channels=channels,scales=plan['feature_scales'],
            requested=[tuple(cell) for cell in plan['cells']],templates=templates,native_response_identity=native_identity,provenance=provenance)
    loaded,_,_,_=calibration.load(path)
    W.require(admission.admit_center_native(request,loaded,field_precision_bits=identity['field_precision_bits'])==native_identity,
              'Exported center templates do not match the normal native request.')
    validation=[]
    for cell,voltage,record in holdouts:
        fitted=({'status':'unknown_native_response'} if voltage is None else
                {'status':'unknown_cell_calibration'} if cell not in templates else fit_depth(templates[cell],voltage))
        truth_depth=record['depth_mm']
        validation.append({**record,**fitted,'true_depth_mm':truth_depth,
            'depth_error_mm':fitted['reconstructed_depth_mm']-truth_depth if fitted['status']=='fitted' else None})
    errors=[row['depth_error_mm'] for row in validation if row['depth_error_mm'] is not None]
    holdout_validation={'requested':len(holdouts),'fitted':len(errors),'unknown':len(holdouts)-len(errors),
        'rms_error_mm':float(np.sqrt(np.mean(np.square(errors)))) if errors else None,
        'max_abs_error_mm':max(map(abs,errors)) if errors else None,'records':validation,
        'scope':'Independent nontraining depths; fixed known cell, injection energy and onset; all34 analog waveforms before noise/ADC. Truth depths score completed fits only. No off-center, event-selection or experimental validation.'}
    result={**native_complete,'calibrated_cells':loaded['calibrated_cells'],'missing_cells':loaded['missing_cells'],
            'training_injections':len(plan['cells'])*len(plan['depth_mm']),'holdout_validation':holdout_validation,
            'calibration_content_sha256':content_sha,'artifacts':{**native_complete['artifacts'],
                'native-complete.json':W.sha(output/'native-complete.json'),'gegi-center-calibration.npz':W.sha(path)}}
    mixed.candidates.write_new(output/'COMPLETE.json',result)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('prepare','collect','export'));parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cell',type=lambda value:tuple(map(int,value.split(':'))),action='append')
    parser.add_argument('--drift-cap-ns',type=float,default=1000.)
    parser.add_argument('--scales-from',type=Path,default=DEFAULT_SCALES)
    parser.add_argument('--holdout-depth-mm',type=float,action='append',default=[])
    args=parser.parse_args()
    result=(prepare(args.output,args.cell or [],drift_cap_ns=args.drift_cap_ns,scales_from=args.scales_from,
                    holdout_depth_mm=args.holdout_depth_mm)
            if args.action=='prepare' else collect(args.output) if args.action=='collect' else export(args.output))
    print(json.dumps({key:result[key] for key in ('kind','status','counts','cells','calibrated_cells','missing_cells') if key in result}))


if __name__=='__main__':main()
