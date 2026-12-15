"""Predict additional measured windows on a fixed list of source rays.

The originating records stay separate. Each other retained alternative
gives two ordered voltage quadratics. A finite point changes the first
recoil through parallax. The parallel limit uses the same central ray.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

import gegi_candidate_storage as storage
import gegi_two_cell_union as cells

W,read,bind=cells.W,cells.read,cells.bind
native=cells.native
shared=cells.shared
KIND='gegi_two_cell_predictions_v1'


def _mode(alt,times,target,nodes):
    xyz=alt['positions_mm']
    onset=alt['onset_relative_to_trigger_ns']
    event={k:alt[k] for k in ('cells','positions_mm','model_compatible','boundaries','optimization_status')}
    event.update(first_active_ns=onset,code_count=target.size,orders=[])
    needed=[dict(cell=c,position_mm=x) for c,x in zip(alt['cells'],xyz,strict=True)]
    missing=nodes.missing(needed)
    if len(needed)!=2 or missing or not math.dist(*xyz):
        return dict(event,status='unavailable_ordered_pair',missing=missing)
    nodes.load(needed)
    flight=math.dist(*xyz)/native.C_MM_PER_NS
    for order in ([0,1],[1,0]):
        columns=np.stack([nodes(xyz[i],alt['cells'][i],onset+j*flight) for j,i in enumerate(order)],axis=2)
        design=shared.cells.measured.projection.project_two(columns,times).reshape(-1,2)/shared.SIGMA
        event['orders'].append(dict(cells._order(design,target),order=order))
    return dict(event,status='conditional_modes',flight_ns=flight)


def _record(item,archive,reference):
    binding=item['result']
    path=shared._path(binding)
    doc=W.read(path)
    tid=item['original_trigger_id']
    W.require(tid==binding['original_trigger_id']==doc['original_trigger_id']
              and doc['status']==item['fit_status'],'Use the original fit and measured ID.')
    out=dict(original_trigger_id=tid,reconstruction=binding,fit_status=doc['status'],modes=[],nodes=[])
    modes=doc['fit'].get('alternatives') or []
    if not modes:
        return dict(out,status='no_measured_alternative')
    record=storage.load_candidate(archive,tid)
    meta=record['context']
    codes=meta['adc_codes']
    times=(np.arange(meta['first_sample_index'],meta['stop_sample_index'])*meta['sample_period_ns']
           +meta['adc_phase_ns']-record['trigger_time_ns'])
    inputs=native.Inputs(W.ROOT)
    root=path.parent/'native'
    done=inputs.read(root/'COMPLETE.json',doc['bindings']['native_complete_sha256'])
    run=inputs.read(root/'RUN_COMPLETE.json',done['native_run_sha256'])
    plan=inputs.read(root/'plan.json',done['plan_sha256'])
    nodes=native.SavedResponses(times)
    ready=native._catalog(inputs,nodes,root,run['artifacts'],qualified_only=True)
    W.require(doc['method']=='native_refined' and plan['original_trigger_id']==record['trigger_id']==tid
              and done['fit_status']==doc['status'] and run['plan_sha256']==done['plan_sha256']
              and plan['native_response_identity']==item['native_response_identity']==reference
              and [c['id'] for c in ready['channels']]==meta['contact_ids']==list(range(1,35))
              and storage._digest(codes.tobytes())==doc['observation']['archive_adc_sha256']
              and meta['volts_per_code']==shared.digital._LSB_V and meta['sample_period_ns']==shared.digital._DT,
              'Use full original signed ADC and matching direct-native sites.')
    target=shared.cells.measured.projection.project_two(codes*meta['volts_per_code'],times).ravel()/shared.SIGMA
    return dict(out,status='conditional_only',original_adc_sha256=doc['observation']['archive_adc_sha256'],
                modes=[_mode(a,times,target,nodes) for a in modes],nodes=nodes.receipts,
                mode_coverage_status=doc['fit'].get('mode_coverage_status'))


def _predict(point,event,k,line,parallel):
    a,b=(np.asarray(event['positions_mm'][j]) for j in event['orders'][k]['order'])
    ray=-np.asarray(point,float) if parallel else a-np.asarray(point,float)
    if not math.hypot(*ray):
        return dict(status='undefined_direction')
    cosine=float((ray/math.hypot(*ray))@((b-a)/math.dist(a,b)))
    p=cells.profile_cosine(event,dict(order_index=k,incident_keV=line),cosine)
    if p['status']!='conditional_voltage_profile':
        return p
    # Complete absorption fixes the second deposit to all remaining
    # energy. Escape takes the infimum on its continuous recoil support.
    e=line-p['first_deposit_keV']
    c=p['second_centre_keV']
    r=p['limiting_recoil_keV']
    scale=p['second_curvature_per_keV2']
    absorption=p['minimum_sse']+scale*((e-c)**2-(r-c)**2)
    return dict(status='conditional_voltage_profile',cosine=cosine,first_keV=p['first_deposit_keV'],
                escape_recoil_keV=r,escape_interior=p['interior'],escape_rms=p['conditional_rms'],
                absorption_rms=math.sqrt(absorption/event['code_count']))


def _point(row,n,x,lines):
    pairs=[]
    for i,mode in enumerate(row['modes']):
        for k,order in enumerate(mode['orders']):
            for line in lines:
                pairs.append(dict(mode=i,order=order['order'],line_keV=line,
                    finite=_predict(x,mode,k,line,False),parallel=_predict(x,mode,k,line,True)))
    def best(field):
        available=[(p[field][kind+'_rms'],i,kind) for i,p in enumerate(pairs)
                   if p[field]['status']=='conditional_voltage_profile' for kind in ('absorption','escape')]
        if available:
            score,i,kind=min(available)
            return dict(rms=score,pair_index=i,terminal=kind)
    return dict(point_index=n,branches=pairs,finite=best('finite'),parallel=best('parallel'))


def run(declaration,folder):
    cfg=read(declaration)
    study=read(cfg['study'])
    old=read(cfg['comparison'])
    union=read(cfg['union'])
    lines=study['incident_lines_keV']
    ids=old['selected_original_trigger_ids']
    original=union['selected_original_trigger_ids']
    archive=shared._path(union['archive'])
    cases=study['candidate_statuses']
    W.require(cfg['kind']==KIND+'_declaration' and old['acquisition']==study['acquisition']
              and union['archive']==study['acquisition']['candidate_archive']
              and original==cfg['selected_original_trigger_ids']
              and cfg['prediction_ids']==[i for i in ids if i not in original]
              and ids==[r['original_trigger_id'] for r in cases] and len(ids)==len(set(ids))
              and all(e['reconstruction']==cases[ids.index(e['original_trigger_id'])]['result'] for e in union['events'])
              and set(lines)=={b['incident_keV'] for e in union['events'] for b in e['branches']}
              and not (folder/'COMPLETE.json').exists(),'Keep the two rosters disjoint on the same acquisition.')
    ref=cases[ids.index(original[0])]['native_response_identity']
    folder.mkdir(parents=True,exist_ok=True)
    records=[]
    for item in cases:
        tid=item['original_trigger_id']
        if tid in original:
            continue
        file=folder/f'original-{tid}.json'
        if not file.exists():
            data=_record(item,archive,ref)
            points=[_point(data,i,p['position_mm'],lines) for i,p in enumerate(union['points'])] if data['modes'] else []
            shared.cells.fit.save(file,dict(data,declaration=declaration,points=points,producer=bind(Path(__file__))))
        row=W.read(file)
        W.require(row['declaration']==declaration and row['reconstruction']==item['result'],'Preserve saved modes.')
        records.append(dict(result=bind(file),original_trigger_id=tid,fit_status=row['fit_status'],
            modes=len(row['modes']),compatible_modes=sum(m['model_compatible'] for m in row['modes']),
            branch_pairs=sum(len(p['branches']) for p in row['points']),
            rms=[[p[f]['rms'] if p[f] else None for f in ('finite','parallel')] for p in row['points']]))
    summary=dict(all_ids=len(ids),generating_ids=original,prediction_ids=len(records),
        available=sum(bool(r['branch_pairs']) for r in records),modes=sum(r['modes'] for r in records),
        branch_pairs=sum(r['branch_pairs'] for r in records),fitted=sum(r['fit_status']=='fitted' for r in records))
    shared.cells.fit.save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,archive=union['archive'],
        selected_original_trigger_ids=original,all_original_trigger_ids=ids,records=records,summary=summary,
        scope=cfg['scope'],status='conditional_extra_records_only',producer=bind(Path(__file__)),
        dependencies=[bind(Path(cells.__file__)),bind(Path(native.__file__))],new_native=0,new_fits=0,
        new_noise=0,new_transport=0,source_position_mm=None,source_distance_mm=None,confidence_interval_mm=None))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    target=args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local'),'Keep the declared calculation under .local.')
    run(bind(args.declaration),target)
